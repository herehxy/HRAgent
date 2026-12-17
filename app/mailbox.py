"""邮箱接入：把投递到招聘邮箱的简历自动收进人才库。

两种运行模式（`config/mailbox.json` 的 `mode`）：

- `imap`：连企业邮箱的**专用招聘收件箱**，IMAP 只读增量拉取；
- `eml`：读取本地 `.eml` 邮件目录，用于**离线验证与内网隔离环境**，
  与 imap 模式共用完全相同的后续处理链路；
- `off`：关闭抓取（只用手工放文件夹）。

三条不可动摇的安全约束：

1. **只读**：`SELECT ... readonly=True` + `BODY.PEEK[]`，不删信、不改已读、不打标签；
2. **凭据不进代码**：密码从环境变量或密钥文件读取，不写日志、不回显；
3. **先归档再解析**：附件优先落盘到原件区（只增不改），解析失败也不丢件。

统一数据结构（适配 imap / eml 两个来源）::

    {
      "message_id": str, "uid": str, "mailbox": str,
      "from_addr": str, "subject": str, "received_at": str,
      "attachments": [{"filename": str, "mime": str, "data": bytes}],
    }
"""
from __future__ import annotations

import email
import email.policy
import imaplib
import json
import os
import re
import ssl
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .paths import BASE      # 根目录唯一来源（认 TP_HOME）
from .paths import CONFIG_DIR
from .paths import DATA_DIR  # 数据目录（认 TP_DATA_DIR，可能不在 BASE 下）
from .logs import get_logger, log_fields

_LOG = get_logger("mailbox")
CONFIG_PATH = os.path.join(CONFIG_DIR, "mailbox.json")

DEFAULT_CONFIG = {
    "mode": "eml",
    "eml_dir": "data/mail_in",
    "folder_dir": "data/resumes",        # 手工导入简历的本地文件夹（界面上要看得见）
    "archive_dir": "data/archive",
    # v1.27：默认白名单补上图片格式 —— 作品集、成绩单、证书扫描件大量是
    # jpg/png；v5.0.1 再补 webp/bmp/tif/tiff，手机照片、扫描件都可能以这些
    # 格式随邮件投递。**不加就会被 extract_attachments 直接丢弃**，等于"收不到"。
    # 多附件邮件里图片按 kind='other' 归档；单附件（或整封没有更明确的简历）
    # 时会把最大的一份当简历，走 OCR 入库。
    "attachment_ext": [".pdf", ".docx", ".doc", ".txt", ".md",
                       ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff",
                       ".xlsx", ".xls"],
    "max_attachment_mb": 20,
    "imap": {
        "host": "",
        "port": 993,
        "ssl": True,
        "user": "",
        "password_env": "TP_IMAP_PASSWORD",
        "password_file": "config/imap.secret",
        "folder": "INBOX",
        "readonly": True,
    },
    "dedup": {
        # 历史兼容项（默认 365 天）。2026-11-13 起同一个人始终沿用最近一条投递，
        # 不再按天数新建投递；保留该键是为了老配置/界面不报错。
        "same_job_reapply_days": 365,
    },
}

_SAFE_NAME = re.compile(r"[^\w\u4e00-\u9fa5.\-]+")


def normalize_attachment_ext(values) -> list[str]:
    """把附件白名单规整成 `['.pdf', '.docx', ...]`。

    界面上 HR 可能填 `pdf, docx` / `PDF` / 带空格；旧实现直接
    `endswith(("pdf", ...))`，点号缺失或大小写不一致时所有附件都会被
    判成“不在白名单”，看似收信成功其实一份简历都没解析。这里统一清洗。
    """
    out: list[str] = []
    raw_items = values if isinstance(values, (list, tuple, set)) else [values]
    for raw in raw_items:
        for part in str(raw or "").replace("，", ",").split(","):
            s = part.strip().lower()
            if not s:
                continue
            if not s.startswith("."):
                s = "." + s
            if s not in out:
                out.append(s)
    return out


def load_config(path: str | None = None) -> dict:
    target = path or CONFIG_PATH
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # 深拷贝默认值
    if os.path.exists(target):
        try:
            with open(target, encoding="utf-8") as fh:
                user_cfg = json.load(fh)
            for k, v in user_cfg.items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
        except (ValueError, OSError):
            pass
    cfg["attachment_ext"] = normalize_attachment_ext(cfg.get("attachment_ext"))
    return cfg


def resolve_dir(value: str) -> str:
    """把配置里的相对目录解析成绝对路径。

    相对路径里以 `data/` 开头的（eml_dir / folder_dir / archive_dir 的默认值
    都是这个形态），要走 DATA_DIR 而不是 BASE——数据目录可能被挪到用户可写
    位置（TP_DATA_DIR，见 app/paths.py），若仍按 BASE 拼就会又落回只读的
    包内 `data/`，出现"能读不能写"。

    `config/` 开头同理要走 CONFIG_DIR：`imap.password_file` 的默认值就是
    `config/imap.secret`，而打包后 BASE 是 `_internal`，按 BASE 拼会得到
    `_internal/config/imap.secret`——那个文件不存在，于是"邮箱配好了却取不到
    密码"。其余相对路径按 BASE 拼，行为不变。
    """
    if os.path.isabs(value):
        return value
    normalized = value.replace("\\", "/")
    if normalized.startswith("data/"):
        return os.path.join(DATA_DIR, value[5:].replace("/", os.sep))
    if normalized.startswith("config/"):
        return os.path.join(CONFIG_DIR, value[7:].replace("/", os.sep))
    return os.path.join(BASE, value)


# ---------------------------------------------------------------- 配置读写（供界面）

_SECRET_DEFAULT_PATH = os.path.join(CONFIG_DIR, "imap.secret")
# v1.27：发信密码**独立文件**（config/smtp.secret）。
# 为什么必须分开：原来收发信共用 imap.secret，于是"收信 A 邮箱、发信 B 邮箱"
# 这种配置根本配不出来 —— 换发信账号就要把收信账号的授权码顶掉，
# 而同一个服务商下两者授权码往往还不是同一个（企业邮可分开授权）。
# 关键：**老配置不迁移**（见 read_smtp_secret 的回退），避免升级即失效。
_SMTP_SECRET_DEFAULT_PATH = os.path.join(CONFIG_DIR, "smtp.secret")

# UI 可编辑、且允许写回 mailbox.json 的顶层键（白名单，避免误写入口径）
_EDITABLE_KEYS = {"mode", "eml_dir", "folder_dir", "archive_dir", "attachment_ext",
                  "max_attachment_mb", "imap", "dedup",
                  # v1.8.3 发信：SMTP 服务器配置（密码走各自的 .secret 文件，不在这里）
                  "smtp"}


def save_config(updates: dict, path: str | None = None) -> dict:
    """把界面提交的配置深合并进 mailbox.json 并落盘。返回合并后的完整配置。

    安全约束：`imap.password*` 字段一律不写进 mailbox.json——密码只走
    `write_secret()` 落到 0600 的密钥文件。即使调用方误传密码键也会被丢弃。
    """
    target = path or CONFIG_PATH
    cfg = load_config(target)
    updates = updates or {}
    for k, v in updates.items():
        if k not in _EDITABLE_KEYS:
            continue
        if k == "attachment_ext":
            cfg[k] = normalize_attachment_ext(v)
        elif isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    imap = cfg.setdefault("imap", {})
    for drop in ("password", "password_env", "password_file"):
        # 保留 password_env/password_file 的"指向"，但绝不允许写入密码明文
        if drop == "password":
            imap.pop("password", None)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, ensure_ascii=False, indent=2)
    return cfg


def read_secret(path: str | None = None) -> str | None:
    """读取**收信**（IMAP）密码（config/imap.secret，0600）。不存在返回 None。"""
    full = path or _SECRET_DEFAULT_PATH
    if os.path.exists(full):
        with open(full, encoding="utf-8") as fh:
            v = fh.read().strip()
            return v or None
    return None


def write_secret(password: str, path: str | None = None) -> None:
    """写入**收信**（IMAP）密码到密钥文件，权限收紧为 0600（仅本用户可读）。"""
    full = path or _SECRET_DEFAULT_PATH
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write((password or "").strip())
    try:
        os.chmod(full, 0o600)
    except OSError:
        pass  # 某些挂载不支持 chmod，不强求


def read_smtp_secret(path: str | None = None) -> str | None:
    """读取**发信**（SMTP）密码（config/smtp.secret，0600）。

    回退规则（v1.27）：`smtp.secret` 不存在时**回退读 imap.secret**。
    为什么回退而不是直接判无：v1.26 及之前收发信共用一个密码文件，
    升级后若一律判"没密码"，**已经能正常发信的部署会立刻发不出去**。
    一旦 HR 在界面上单独保存了发信授权码，就落到 smtp.secret，两边彻底分开。

    ⚠️ 回退时传的必须是**同一个目录**下的 imap.secret：
    传了 `path` 就不能用无参 `read_secret()`（那会跳到 BASE 下，
    测试里用临时目录时会读到"不存在"→ 回退静默失效，正是本次实测抓到的那条）。
    """
    full = path or _SMTP_SECRET_DEFAULT_PATH
    if os.path.exists(full):
        with open(full, encoding="utf-8") as fh:
            v = fh.read().strip()
            if v:
                return v
    return read_secret(_imap_secret_beside(full))


def _imap_secret_beside(smtp_path: str) -> str:
    """与 `smtp_path` 同目录的 imap.secret 路径。"""
    return os.path.join(os.path.dirname(smtp_path), "imap.secret")


def write_smtp_secret(password: str, path: str | None = None) -> None:
    """写入**发信**（SMTP）密码到独立密钥文件（config/smtp.secret，0600）。"""
    full = path or _SMTP_SECRET_DEFAULT_PATH
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write((password or "").strip())
    try:
        os.chmod(full, 0o600)
    except OSError:
        pass  # 某些挂载不支持 chmod，不强求


_IMAP4_ERROR = imaplib.IMAP4.error


def _imap_open(host: str, port: int, ssl_on: bool, timeout: int, ctx):
    """建立 IMAP 连接。非 SSL 端口强制 STARTTLS 成功后才允许登录（fail closed）。"""
    if ssl_on:
        return imaplib.IMAP4_SSL(host, port, ssl_context=ctx, timeout=timeout)
    conn = imaplib.IMAP4(host, port, timeout=timeout)
    try:
        r = conn.starttls(ssl_context=ctx)
        typ = r[0] if isinstance(r, tuple) else "OK"
        if typ != "OK":
            raise _IMAP4_ERROR(f"STARTTLS 被拒绝：{r}")
    except _IMAP4_ERROR as exc:
        try:
            conn.logout()
        except Exception:                                    # noqa: BLE001
            pass
        if "STARTTLS 被拒绝" in str(exc):
            raise
        raise _IMAP4_ERROR(
            "服务器不支持 STARTTLS，已拒绝明文登录（请改用 SSL 端口如 993，"
            "或在邮箱服务端开启 STARTTLS）") from exc
    except Exception as exc:
        try:
            conn.logout()
        except Exception:                                    # noqa: BLE001
            pass
        raise _IMAP4_ERROR(
            "服务器不支持 STARTTLS，已拒绝明文登录（请改用 SSL 端口如 993，"
            "或在邮箱服务端开启 STARTTLS）") from exc
    return conn


def test_imap(host: str, port: int, ssl_on: bool, user: str, password: str,
              folder: str = "INBOX", timeout: int = 15) -> dict:
    """测试 IMAP 连接与登录。**绝不回显密码**，只返回 ok/error。"""
    host = (host or "").strip()
    if not host:
        return {"ok": False, "error": "未填写 IMAP 服务器地址"}
    if not password:
        return {"ok": False, "error": "未填写授权码/密码"}
    try:
        ctx = ssl.create_default_context()
        _timeout = max(3, int(timeout or 15))
        conn = _imap_open(host, int(port or (993 if ssl_on else 143)),
                          ssl_on, _timeout, ctx)
    except Exception as exc:
        return {"ok": False, "error": f"连接失败：{type(exc).__name__}: {exc}"}
    try:
        conn.login(user, password)
        typ, _data = conn.select(folder or "INBOX", readonly=True)
        if typ != "OK":
            return {"ok": False, "error": f"登录成功但无法打开文件夹「{folder or 'INBOX'}」"}
        return {"ok": True, "message": f"连接成功，已只读打开「{folder or 'INBOX'}」"}
    except Exception as exc:
        return {"ok": False, "error": f"登录失败：{type(exc).__name__}: {exc}"}
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def _imap_count(data) -> int:
    """把 `IMAP4.select()` 的应答解析成邮件总数（解析不出来返回 0）。

    ⚠️ **必须同时吃 bytes 和 str**。`imaplib` 返回的是 **bytes**
    （`select()` → `[b'2']`），而原来写的是 `str(data[0]).isdigit()`
    —— `str(b'2')` 是 `"b'2'"`，`.isdigit()` **恒为 False**，
    于是 total 永远算成 0。症状是企业微信邮箱/腾讯企业邮上都显示
    「连接成功：INBOX 共 **0** 封，已列出最近 2 封」——**自相矛盾**，
    HR 会以为收件箱是空的、进而怀疑整个配置没生效。
    这个错误与邮箱服务商无关，任何 IMAP 服务器都会中；因为只在连真实
    邮箱时才走到，自检套件（不联网）没有覆盖到，所以一直没被发现。

    抽成独立纯函数是为了能被**离线判据**直接调用（见 tests/selftest.py 的邮件组）。
    """
    if not data:
        return 0
    v = data[0]
    if isinstance(v, (bytes, bytearray)):
        v = v.decode("ascii", "ignore")
    return int(v) if str(v).strip().isdigit() else 0


def preview_imap(host: str, port: int, ssl_on: bool, user: str, password: str,
                 folder: str = "INBOX", limit: int = 10, timeout: int = 20,
                 exts: tuple[str, ...] = (".pdf", ".docx", ".doc", ".txt", ".md")) -> dict:
    """连上邮箱，列出**最近几封邮件**的主题/发件人/时间/附件名。

    用途：收信之前先确认"连的是不是那个邮箱、里面有没有简历"。
    **只读打开、只取邮件头与结构，不下载正文、不改任何标记、绝不回显密码。**
    """
    host = (host or "").strip()
    if not host:
        return {"ok": False, "error": "未填写 IMAP 服务器地址"}
    if not user:
        return {"ok": False, "error": "未填写邮箱账号"}
    if not password:
        return {"ok": False, "error": "未填写授权码/密码"}
    try:
        _timeout = max(3, int(timeout or 20))
        conn = _imap_open(host, int(port or (993 if ssl_on else 143)),
                          ssl_on, _timeout, ssl.create_default_context())
    except Exception as exc:
        return {"ok": False, "error": f"连接失败：{type(exc).__name__}: {exc}"}
    try:
        conn.login(user, password)
        typ, data = conn.select(folder or "INBOX", readonly=True)
        if typ != "OK":
            return {"ok": False, "error": f"登录成功但无法打开文件夹「{folder or 'INBOX'}」"}
        total = _imap_count(data)
        # ---- v3.1.2：把"为什么这个数"摊开给 HR 看 ----
        # 业务方反馈"有的邮箱显示 1000 封、有的只有 700 封，总数都不对"。
        # 三个数含义不同，混在一起就会互相矛盾：
        #   · exists   —— SELECT 的 EXISTS，**这个文件夹里全部邮件**（含已读/无附件）
        #   · all_ids  —— SEARCH ALL 的结果数，正常应与 exists 相同；
        #                 不等说明服务器对"可搜索范围"有限制（少见）
        #   · resume   —— 其中**带简历附件**的封数，这才是"能收到多少人"
        # 把三者都返回，界面就能写清"共 1000 封，其中 700 封带简历附件"。
        typ, box = conn.search(None, "ALL")
        ids = (box[0].split() if typ == "OK" and box and box[0] else [])
        searchable = len(ids)
        recent = ids[-int(limit):] if ids else []
        mails: list[dict] = []
        for num in reversed(recent):
            try:
                typ, raw = conn.fetch(num, "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)] FLAGS)")
                if typ != "OK" or not raw or not isinstance(raw[0], tuple):
                    continue
                msg = email.message_from_bytes(raw[0][1])
                atts = _attachment_names(conn, num)
                mails.append({
                    "subject": _decode_header(msg.get("Subject")) or "（无主题）",
                    "from": _decode_header(msg.get("From")) or "",
                    "date": (msg.get("Date") or "").strip(),
                    "attachments": atts,
                    "has_resume": any(a.lower().endswith(exts) for a in atts),
                })
            except Exception:
                continue
        # 预览的这几封里带简历附件的数量（只是抽样，不是全量统计）
        _resume_in_sample = sum(1 for m in mails if m.get("has_resume"))
        _note = ""
        if searchable and searchable != total:
            _note = (f"（注意：服务器报告可搜索 {searchable} 封，与文件夹总数 {total} 封"
                     f"不一致 —— 通常不影响收取）")
        return {"ok": True, "account": f"{user} @ {host}", "folder": folder or "INBOX",
                "total": total,
                "searchable": searchable,
                "resume_in_sample": _resume_in_sample,
                "sample_size": len(mails),
                "mails": mails,
                "message": (f"连接成功：{folder or 'INBOX'} 共 {total} 封"
                            f"（这是**这个文件夹里的全部邮件**，含已读、无附件的）；"
                            f"下面列出最近 {len(mails)} 封，其中 {_resume_in_sample} 封带简历附件。"
                            + _note)}
    except Exception as exc:
        return {"ok": False, "error": f"登录失败：{type(exc).__name__}: {exc}"}
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def _attachment_names(conn, num: bytes) -> list[str]:
    """只取附件文件名（不下载附件本体）。"""
    import email as _email

    try:
        typ, raw = conn.fetch(num, "(BODY.PEEK[STRUCTURE])")
        if typ != "OK" or not raw or not isinstance(raw[0], tuple):
            return []
        head = raw[0][1].decode("utf-8", "replace")
        parts = re.findall(r'"(?:NAME|FILENAME)"\s+"([^"]*)"', head, re.I)
        if parts:
            return [_decode_header(p) for p in parts if p]
        # 退化路径：拉一次正文结构，只读文件名
        typ, raw = conn.fetch(num, "(BODY.PEEK[])")
        if typ != "OK" or not raw or not isinstance(raw[0], tuple):
            return []
        msg = _email.message_from_bytes(raw[0][1])
        out = []
        for part in msg.walk():
            fn = part.get_filename()
            if fn:
                out.append(_decode_header(fn))
        return out
    except Exception:
        return []


def safe_filename(name: str, fallback: str = "attachment") -> str:
    name = os.path.basename((name or "").replace("\\", "/")).strip() or fallback
    name = _SAFE_NAME.sub("_", name)
    if len(name) > 120:
        root, ext = os.path.splitext(name)
        name = root[:100] + ext
    return name


def _decode_header(value: str | None) -> str:
    if not value:
        return ""
    try:
        parts = email.header.decode_header(value)
    except Exception:
        return str(value)
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            try:
                out.append(text.decode(enc or "utf-8", errors="ignore"))
            except (LookupError, TypeError):
                out.append(text.decode("utf-8", errors="ignore"))
        else:
            out.append(text)
    return "".join(out).strip()


def _dt(value: str | None) -> str:
    if not value:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        d = parsedate_to_datetime(value)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- 附件分类（v1.27）
#
# 问题：求职邮件除简历外常带作品集、成绩单、证书扫描件、身份证/学位证照片。
# 过去**所有**白名单附件都走完整入库链路，于是这些文件解析不出姓名电话，
# 会各自被当成一个"解析失败的新人"塞进人才库 —— 一封多附件邮件能凭空多出几个人。
#
# 判定必须**保守**（宁可漏判成简历，也不要把真简历当附件丢掉）：
#   命中任一"是简历"的强特征 → resume（进完整链路）
#   命中任一"确定不是简历"的强特征 → other（只归档）
#   都不命中 → **看这封邮件有几个附件**：只有一个 → 当简历（保住"单附件裸投"这种
#   最常见的情况）；有多个 → 仍当简历，因为把真简历误判成附件等于丢件，
#   多出来的人可以在人才库里看到并归档，代价远小于丢简历。
_RESUME_HINTS = ("简历", "resume", "cv", "求职信", "自荐信", "应聘")
_OTHER_HINTS = ("作品", "作品集", "成绩单", "学位证", "毕业证", "身份证", "学位证书",
                "毕业证书", "获奖", "证书", "证明", "推荐信", "职称", "论文",
                "专利", "附件材料", "支撑材料", "个人陈述", "transcript", "portfolio")


def classify_attachment(filename: str, total: int = 1) -> str:
    """判断一个附件是简历还是其他材料。返回 'resume' / 'other'。

    ⚠️ v3.1.1：`total` 现在**真的参与判定**了（以前收下参数却没用）。

    为什么改：一封邮件带 `张三.pdf` + `张三-详细版.pdf` 时，两个都不命中
    `_OTHER_HINTS`、都带 .pdf 扩展名 → 都被判成简历 → **建出两个人**。
    HR 的反馈很直接：「同一个人的多份附件应该挂在一个人下面」。

    新口径（`total > 1` 即"这封邮件带了多个附件"）：
      · 命中 `_OTHER_HINTS` → other（确定不是简历）
      · 命中 `_RESUME_HINTS` → resume（明确写了"简历"）
      · 其余 → **other**：多附件邮件里的第二份起，默认当作补充材料。

    这与原来"宁可多建一个人"的取向相反，是**刻意**的：
    原取向的理由是"把真简历误判成附件等于丢件"，但那发生在"一封邮件里
    只有一份文件、它却不是简历"的极端情况；而实际数据里更常见的是
    "一份简历 + 若干补充材料"，误判的代价是人才库里凭空多出几个
    "解析失败的新人"，且会污染统计、去重和岗位计数。
    补充材料归档后在档案的「其他附件」里能看到，不会真的丢。

    `total == 1`（单附件裸投）保持原样：只要不命中 `_OTHER_HINTS` 就当简历 ——
    这是最常见也最不能出错的情况。
    """
    name = (filename or "").lower()
    if any(h in name for h in _OTHER_HINTS):
        return "other"
    if any(h in name for h in _RESUME_HINTS):
        return "resume"
    # 无扩展名/未知类型（如 `1`、`image`）：不猜，当附件
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in ("pdf", "doc", "docx", "txt", "md", "rtf",
                   "jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff"):
        return "other"
    # 多附件邮件里，第二份及以后默认是补充材料（见 docstring）
    if total > 1:
        return "other"
    return "resume"


# ---------------------------------------------------------------- 附件内容判定
#
# 文件名只作为线索，不再作为“谁是简历”的唯一依据：
# `技术研发岗-硕士-西安科技大学-电子信息-淡永康-男.pdf` 不含“简历”二字，
# `CD389237_CODE5705....png` 也可能是一张身份证照片。多附件邮件必须看正文：
# 有手机/邮箱/教育/工作/项目等特征的才是简历；身份证/毕业证/成绩单要排除。
#
# `_prepare_attachments()`（ingest.py）会先对每份附件解析一次，把文本挂到
# `_text`，这里只做评分与排序；同一封邮件最终只选一份简历，其余仍走
# `kind='other'` 归档，不重复建档（业务口径：一封邮件最多一个人）。
_RESUME_TEXT_HINTS = (
    "教育经历", "教育背景", "工作经历", "工作经验", "项目经历", "项目经验",
    "实习经历", "自我评价", "求职意向", "专业技能", "技能特长", "主修课程",
)
_OTHER_TEXT_HINTS = (
    "公民身份号码", "签发机关", "有效期限",
    "毕业证书", "学位证书", "成绩单", "荣誉证书", "获奖证书",
    "作品集", "portfolio",
)
_PHONE_RE = re.compile(r"1[3-9]\d{9}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_STRUCTURED_RESUME_RE = re.compile(r"(技术研发|研发岗|工程师|应聘|求职)")
_SCHOOL_RE = re.compile(r"(大学|学院|学校)")
_DEGREE_RE = re.compile(r"(博士|硕士|本科|大专|专科)")

#: 正文分数达到这个值，才认为“这份附件读出来确实像简历”。
#: 低于它的（身份证/证书/空 OCR）不参与“内容选简历”，改走文件名兜底。
RESUME_SCORE_MIN = 20.0


def attachment_resume_score(filename: str, text: str = "") -> float:
    """同一封邮件内，给“这份附件有多像简历”打分。只用于排序，不做最终裁决。"""
    name = os.path.basename(str(filename or "")).lower()
    body = str(text or "")
    score = 0.0
    if not body.strip():
        score -= 100.0
    else:
        compact = re.sub(r"\s+", "", body)
        score += min(25.0, len(compact) / 40.0)          # 1000 字约 25 分
        if _PHONE_RE.search(body):
            score += 25.0
        if _EMAIL_RE.search(body):
            score += 12.0
        hits = sum(1 for h in _RESUME_TEXT_HINTS if h in body)
        score += min(30.0, hits * 6.0)
        if "姓名" in body:
            score += 6.0
        if "学历" in body or "毕业院校" in body or "学校" in body:
            score += 6.0
        other_hits = sum(1 for h in _OTHER_TEXT_HINTS if h in body)
        score -= min(60.0, other_hits * 20.0)
    # 文件名线索：明确写“简历/应聘/求职”加分；写“证书/成绩单/作品集”扣分。
    if any(h in name for h in _RESUME_HINTS):
        score += 80.0
    if any(h in name for h in _OTHER_HINTS):
        score -= 45.0
    if _STRUCTURED_RESUME_RE.search(name):
        score += 20.0
    if _SCHOOL_RE.search(name):
        score += 8.0
    if _DEGREE_RE.search(name):
        score += 5.0
    # 同等内容下，正式文档比图片更像简历（图片多为补充材料）。
    ext = os.path.splitext(name)[1]
    if ext in (".pdf", ".doc", ".docx", ".rtf"):
        score += 12.0
    elif ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"):
        score += 4.0
    return score


#: 能当“简历”候选的附件格式。旧版只列了解析器读得了的格式，导致单份
#: .xls/.wps/.ofd 简历被当成 -1（other）归档、永远不建档；现在即使解析器
#: 读不出内容，只要被选中就由 ingest_one 原样归档并建档标“简历读不出”。
_RESUME_PARSE_EXTS = (
    ".pdf", ".doc", ".docx", ".rtf", ".txt", ".md", ".xlsx", ".xls",
    ".wps", ".ofd", ".pptx", ".ppt", ".odt", ".ods", ".et", ".dps", ".csv",
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff",
)


def choose_resume_attachment(atts: list[dict]) -> int:
    """从一封邮件的附件里选出最像简历的那份，返回下标；没有可解析附件返回 -1。

    `atts` 里的 `_text` / `_ok` 由 `ingest._prepare_attachments()` 填好。
    规则分两段：
      1. 有正文且分数 >= `RESUME_SCORE_MIN` 的，按分数/是否解析成功/
         是否正式文档/体积排序 —— 内容优先，避免把身份证照片当简历；
      2. 一份都读不出“像简历”的，退回文件名与扩展名兜底：优先 PDF/Word，
         其次体积最大的图片 —— 保住“扫描件 OCR 失败也要建档”的旧行为。
    """
    if not atts:
        return -1

    def _is_parseable(i: int) -> bool:
        ext = os.path.splitext(str(atts[i].get("filename") or "").lower())[1]
        return ext in _RESUME_PARSE_EXTS

    parseable = [i for i in range(len(atts)) if _is_parseable(i)]
    if not parseable:
        return -1
    if len(atts) == 1:
        return 0

    def _text(i: int) -> str:
        a = atts[i]
        val = a.get("_text")
        return str(val if val is not None else a.get("text") or "")

    def _ok(i: int) -> bool:
        a = atts[i]
        val = a.get("_ok")
        if val is None:
            return bool(_text(i).strip())
        return bool(val)

    def _is_doc(i: int) -> bool:
        ext = os.path.splitext(str(atts[i].get("filename") or "").lower())[1]
        return ext in (".pdf", ".doc", ".docx", ".rtf", ".txt", ".md")

    scored = [attachment_resume_score(atts[i].get("filename"), _text(i))
              for i in range(len(atts))]
    readable = [i for i in parseable
                if _ok(i) and _text(i).strip() and scored[i] >= RESUME_SCORE_MIN]
    if readable:
        return max(readable, key=lambda i: (scored[i], 1 if _is_doc(i) else 0,
                                            len(atts[i].get("data") or b""), -i))
    # 内容都不可用时：文件名明确不是简历的（证书/成绩单）尽量不选。
    candidates = [i for i in parseable
                  if not any(h in str(atts[i].get("filename") or "").lower()
                             for h in _OTHER_HINTS)]
    pool = candidates or parseable
    return max(pool, key=lambda i: (1 if _is_doc(i) else 0,
                                    scored[i],
                                    len(atts[i].get("data") or b""), -i))


def extract_attachments_ex(msg: email.message.Message,
                           cfg: dict) -> tuple[list[dict], list[dict]]:
    """抽取附件，返回 `(白名单内的附件, 被跳过的附件及原因)`。

    白名单内：`[{filename, mime, data, kind}]`；`kind` 由 `classify_attachment` 判定。
    被跳过：`[{filename, mime, size, reason, data?}]`。`reason`：
      - `extension_not_allowed`：格式不在 `attachment_ext`，**带原始字节**，
        上层会原样归档为 `kind='other'`，不解析也不丢件；
      - `oversize`：超过 `max_attachment_mb`，不保留字节（避免内存/磁盘失控）；
      - `empty` / `decode_failed`：空附件或解码失败。

    以前这些情况直接 `continue`，HR 只看到“无附件/附件少了几份”，
    不知道是哪份、为什么。现在每一种都带回原因。
    """
    exts = tuple(normalize_attachment_ext(cfg.get("attachment_ext", [])))
    limit = int(cfg.get("max_attachment_mb", 20)) * 1024 * 1024
    # 正文里直接粘贴/嵌入的照片：很多客户端不给文件名，只给 image/* 和 inline。
    # 按 MIME 补扩展名；小于 16KB 的 inline 图片当作签名 logo/图标跳过，
    # 避免把每一封邮件都拆出一堆"照片附件"。
    _inline_min = 16 * 1024
    _image_suffix = {"image/jpeg": ".jpg", "image/jpg": ".jpg",
                     "image/png": ".png", "image/webp": ".webp",
                     "image/bmp": ".bmp", "image/tiff": ".tif"}
    out: list[dict] = []
    skipped: list[dict] = []
    inline_small: list[dict] = []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        disp = (part.get("Content-Disposition") or "").lower()
        ctype = part.get_content_type()
        filename = part.get_filename()
        if filename:
            filename = _decode_header(filename)
        if not filename:
            # 少数客户端把附件当 inline 且不带文件名，按内容类型兜底。
            # 正文里直接贴的照片常常只有 Content-ID、没有 Content-Disposition，
            # 这类也要收（下面按 16KB 门槛排除签名 logo/图标）。
            if ("attachment" not in disp and "inline" not in disp
                    and not part.get("Content-ID")):
                continue
            guess = {"application/pdf": ".pdf",
                     "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx"}
            if ctype in _image_suffix:
                filename = "照片" + _image_suffix[ctype]
            else:
                filename = "attachment" + guess.get(ctype, "")
        try:
            if ctype == "message/rfc822":
                # 转发的 .eml：get_payload(decode=True) 返回 None，必须取子消息字节。
                _sub = part.get_payload(0)
                data = _sub.as_bytes() if _sub is not None else b""
                if data and not str(filename).lower().endswith(".eml"):
                    filename = str(filename) + ".eml"
            else:
                data = part.get_payload(decode=True) or b""
        except Exception:
            skipped.append({"filename": safe_filename(filename), "mime": ctype,
                            "size": 0, "reason": "decode_failed"})
            continue
        if not data:
            skipped.append({"filename": safe_filename(filename), "mime": ctype,
                            "size": 0, "reason": "empty"})
            continue
        if (ctype.startswith("image/") and len(data) < _inline_min
                and ("inline" in disp or part.get("Content-ID"))):
            # 小图先不立即丢弃：有些客户端给真实证件照/照片简历也带
            # Content-ID，甚至 disposition=attachment。整封没有任何其它附件时
            # 会挑最大的一张当简历；有其它附件时才按“签名/图标”记录跳过。
            inline_small.append({
                "filename": safe_filename(filename), "mime": ctype,
                "size": len(data), "data": data,
            })
            continue
        if len(data) > limit:
            # 超限也把字节带出去：解析可以不做，但原件必须先落盘，
            # 否则邮箱被清/邮件被删后这份简历就彻底没了。
            skipped.append({"filename": safe_filename(filename), "mime": ctype,
                            "size": len(data), "reason": "oversize",
                            "data": data})
            continue
        if not filename.lower().endswith(exts):
            # 不在解析白名单，但**原件仍然有价值**（作品集/证书/压缩包）。
            # 带上字节交给上层归档，避免“收到了但没存”。
            skipped.append({"filename": safe_filename(filename), "mime": ctype,
                            "size": len(data), "reason": "extension_not_allowed",
                            "data": data})
            continue
        out.append({
            "filename": safe_filename(filename),
            "mime": ctype,
            "data": data,
        })
    if inline_small:
        if not out and not skipped:
            # 整封只有这些小图：最大的那张很可能就是手机拍的简历/证件照，
            # 不能因为它小于 16KB 就把它静默丢掉。
            pick = max(inline_small, key=lambda a: len(a.get("data") or b""))
            out.append({"filename": pick["filename"], "mime": pick["mime"],
                        "data": pick["data"]})
            inline_small = [a for a in inline_small if a is not pick]
        for a in inline_small:
            skipped.append({"filename": a["filename"], "mime": a["mime"],
                            "size": a["size"], "reason": "inline_image_ignored"})
    # 先抽完再定 kind：`classify_attachment` 需要知道本封邮件共有几个附件。
    #
    # ⚠️ v3.1.1：**一封邮件最多只认一份简历**。
    # 逐个调用 `classify_attachment` 时它看不到"这是第几份"，于是
    # `张三.pdf` + `张三-详细版.pdf` 两份都被判成简历 → 建出两个人。
    # 这里按顺序走一遍，第一个被判为 resume 的留下，之后即使也命中
    # "简历"字样，只要本封已经有一份了就不再建档（避免重复）。
    _total = len(out)
    _has_resume = False
    for _a in out:
        _kind = classify_attachment(_a["filename"], _total)
        if _kind == "resume" and _has_resume:
            _kind = "other"        # 本封已经有简历了，这份当补充材料
        elif _kind == "resume":
            _has_resume = True
        _a["kind"] = _kind
    # 如果整封邮件一个 resume 都没有（例如只拍了张照片、或全是"成绩单/证书"），
    # 仍要选一份当简历 —— 否则这封邮件就完全没人可建档，附件散落在"未挂人"
    # 状态，比多建一个人更糟。
    #
    # v5.0.1：不再机械地取第一份。优先排除文件名明确写着证书/成绩单/作品集的
    # 附件，再按体积取最大的一份 —— 手机拍的照片简历通常比签名 logo、
    # 证书缩略图大得多；把 logo 当简历去 OCR，只会得到一份空档案。
    if out and not _has_resume:
        candidates = [a for a in out
                      if not any(h in a["filename"].lower() for h in _OTHER_HINTS)]
        # 有正式文档（PDF/Word）时优先当简历：一封邮件同时带「张三.pdf」和
        # 一张大照片时，PDF 更可能是简历，照片是补充材料。只有全是图片时，
        # 才按体积挑最大的一张（手机照片通常远大于签名 logo）。
        _doc_exts = (".pdf", ".doc", ".docx", ".rtf", ".txt", ".md")
        docs = [a for a in candidates if a["filename"].lower().endswith(_doc_exts)]
        pool = docs or candidates or out
        pick = max(pool, key=lambda a: len(a.get("data") or b""))
        pick["kind"] = "resume"
    return out, skipped


def extract_attachments(msg: email.message.Message, cfg: dict) -> list[dict]:
    """兼容旧调用方：只要白名单内的附件列表（被跳过的用 `extract_attachments_ex`）。"""
    return extract_attachments_ex(msg, cfg)[0]


def _extract_body(msg: email.message.Message) -> tuple[str, str]:
    """邮件正文 → (纯文本, HTML)。只取正文 part，附件与内嵌图片不算正文。

    为什么要入库：之前只存主题/发件人，HR 问「邮件正文里提到已录用的投递人」
    时助手只能回答查不到——数据其实在收信时已经解析过，只是被丢掉了。
    """
    texts: list[str] = []
    htmls: list[str] = []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart":
            continue
        if part.get_filename():
            continue
        disp = (part.get("Content-Disposition") or "").lower()
        if "attachment" in disp:
            continue
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            data = part.get_payload(decode=True) or b""
            charset = part.get_content_charset() or "utf-8"
            text = data.decode(charset, errors="replace")
        except Exception:                                      # noqa: BLE001
            try:
                text = part.get_content()
            except Exception:                                  # noqa: BLE001
                continue
        if not str(text).strip():
            continue
        (htmls if ctype == "text/html" else texts).append(str(text))
    return ("\n".join(texts)[:200000], "\n".join(htmls)[:200000])


def _body_part(payload) -> tuple | None:
    """从 FETCH 响应里取正文元组。

    服务器可能先推一条未请求的 `* n FETCH (FLAGS ...)`（另一客户端改旗标），
    payload[0] 就是 bytes 而不是 tuple；只认 payload[0] 会误判下载失败。
    """
    for item in payload or []:
        if isinstance(item, tuple) and len(item) > 1:
            return item
    return None


def parse_eml_bytes(raw: bytes, cfg: dict, fallback_id: str = "") -> dict:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    message_id = (msg.get("Message-ID") or "").strip() or fallback_id
    body_text, body_html = _extract_body(msg)
    attachments, skipped = extract_attachments_ex(msg, cfg)
    return {
        "message_id": message_id,
        "uid": fallback_id,
        "mailbox": "eml",
        "from_addr": email.utils.parseaddr(_decode_header(msg.get("From")))[1] or "",
        "subject": _decode_header(msg.get("Subject")),
        "received_at": _dt(msg.get("Date")),
        "attachments": attachments,
        "attachments_skipped": skipped,
        "body_text": body_text,
        "body_html": body_html,
    }


# ---------------------------------------------------------------- eml 模式

def fetch_eml(cfg: dict) -> list[dict]:
    """读取本地 .eml 目录（离线/演练模式）。文件名排序保证顺序稳定。"""
    folder = resolve_dir(cfg.get("eml_dir", "data/mail_in"))
    if not os.path.isdir(folder):
        return []
    mails: list[dict] = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not os.path.isfile(path) or not name.lower().endswith((".eml", ".txt")):
            continue
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
            mail = parse_eml_bytes(raw, cfg, fallback_id=f"eml:{name}")
            mail["eml_file"] = path
            mail["message_id"] = mail["message_id"] or f"eml:{name}"
            mails.append(mail)
        except Exception as exc:  # 单个邮件坏掉不影响其他邮件
            mails.append({
                "message_id": f"eml-error:{name}", "uid": f"eml:{name}", "mailbox": "eml",
                "from_addr": "", "subject": name,
                "received_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "attachments": [], "attachments_skipped": [],
                "error": f"邮件解析失败：{exc}",
            })
    return mails


# ---------------------------------------------------------------- imap 模式

def _imap_password(imap_cfg: dict) -> str | None:
    """取 IMAP 密码：环境变量 → mailbox.json 指定的文件 → 默认 imap.secret。

    最后一档回退不能省：`password_file` 只在 mailbox.json 里写了才生效，
    而界面保存配置时会把它从白名单外剔除（`_EDITABLE_KEYS` 不含它），
    老库/手工编辑过的 mailbox.json 也可能整条缺失。没有这一档，
    "config/imap.secret 明明存在、界面也显示已配置"，收信却报"未取到密码"。
    """
    env_key = imap_cfg.get("password_env", "TP_IMAP_PASSWORD")
    if os.environ.get(env_key):
        return os.environ[env_key]
    path = imap_cfg.get("password_file")
    if path:
        full = resolve_dir(path)
        if os.path.exists(full):
            with open(full, encoding="utf-8") as fh:
                value = fh.read().strip()
                if value:
                    return value
    return read_secret()


def iter_imap(cfg: dict, cursor: str | None = None, limit: int = 200,
              should_stop=None, progress_cb=None, extra_uids=None):
    """IMAP 只读增量拉取（**生成器版**，v1.29.4）。

    `progress_cb(message, done, total)`（v6.6.19）：把“连接 / 登录 / 搜索 /
    正在下载第 N 封”逐阶段报给调用方。大邮箱首次全量拉取时，界面不能
    一直停在“正在连接邮箱”——**连接成功和逐封下载必须分开显示**。

    `extra_uids`：游标之前、但需要重试的死信 UID，和本次新邮件一起下载。

    为什么拆成生成器：收取进度要"先报总数、再实时报每一封"（业务方要求），
    并且要支持"读完当前这封就停"。原 `fetch_imap` 一次性循环完才返回，
    中途既报不了进度、也没法停。连接持有在生成器生命周期内，
    调用方停止迭代 / close 时 finally 里正常 logout。

    `should_stop` 是可选回调：每下载一封前检查一次，返回 True 就停止，
    已下载的部分由调用方决定是否入库；**不推进游标**（游标只由调用方
    在处理成功后推进），所以中途停止不会跳过未处理的邮件。

    产出：
      ("total", N)   —— 先给总数（随后开始逐封下载）
      ("mail", dict) —— 每封解析好的邮件（含 uid / mailbox）

    只读保证与 `fetch_imap` 完全一致：`select(readonly=True)` 使服务端不会因
    本次会话置位 \\Seen；取正文用 `BODY.PEEK[]`（不带 PEEK 的 BODY[] 会隐式置已读）。
    """
    ic = cfg.get("imap", {})
    if not ic.get("host"):
        raise RuntimeError("未配置 IMAP 服务器（config/mailbox.json -> imap.host）")
    password = _imap_password(ic)
    if not password:
        secret_path = resolve_dir(ic.get("password_file") or "config/imap.secret")
        raise RuntimeError(
            f"未取到邮箱密码：请设置环境变量 {ic.get('password_env', 'TP_IMAP_PASSWORD')} "
            f"或把授权码写入 {secret_path}（该文件不应提交到版本库）")

    ctx = ssl.create_default_context()
    imap_timeout = max(5, int(ic.get("timeout") or 30))
    def _report(msg, done=None, total=None):
        if progress_cb:
            try:
                progress_cb(msg, done, total)
            except Exception:                                # noqa: BLE001
                pass
    _report(f"正在连接邮箱 {ic.get('host')}:{int(ic.get('port', 993))}…")
    _LOG.info("IMAP 开始连接", extra=log_fields(
        host=ic.get("host"), port=int(ic.get("port", 993)),
        ssl=bool(ic.get("ssl", True)), folder=ic.get("folder", "INBOX"),
        cursor=cursor or "(无)"))
    conn = _imap_open(ic["host"], int(ic.get("port", 993 if ic.get("ssl", True) else 143)),
                      bool(ic.get("ssl", True)), imap_timeout, ctx)
    try:
        conn.login(ic.get("user", ""), password)
        _LOG.info("IMAP 登录成功", extra=log_fields(user=ic.get("user")))
        _report("邮箱登录成功，正在打开收件箱…")
        folder = ic.get("folder", "INBOX")
        try:
            _sel_typ, _sel_data = conn.select(
                folder, readonly=bool(ic.get("readonly", True)))
        except UnicodeEncodeError:
            raise RuntimeError(
                f"文件夹名「{folder}」含非 ASCII 字符，imaplib 无法直接发送；"
                "请改用 INBOX 或邮箱端的英文别名")
        if _sel_typ != "OK":
            _why = (_sel_data[0].decode("utf-8", "ignore")
                    if _sel_data and isinstance(_sel_data[0], bytes)
                    else str(_sel_data))
            raise RuntimeError(f"打不开文件夹「{folder}」：{_why}")
        _LOG.info("IMAP 收件箱已打开", extra=log_fields(folder=folder))
        _report("已打开收件箱，正在读取邮件列表…")
        # UID 只在同一个 UIDVALIDITY 命名空间内有效。邮箱被重建/迁移后
        # UID 可能从头开始；如果还拿旧游标去比，会把新邮件全部跳过。
        # 把当前值报给调用方，由它决定是否把游标清零重扫。
        uidvalidity = ""
        try:
            _uv_typ, _uv_data = conn.response("UIDVALIDITY")
            if _uv_typ == "UIDVALIDITY" and _uv_data:
                _uv = _uv_data[0]
                if isinstance(_uv, bytes):
                    _uv = _uv.decode("ascii", "ignore")
                if _uv:
                    uidvalidity = str(_uv)
                    yield ("uidvalidity", uidvalidity)
        except Exception:                                    # noqa: BLE001
            pass
        # ---- 邮箱里一共有多少封（用于界面显示，与"这次要拉几封"是两件事）----
        # v3.1.2：原来只发一个 `total`，值是**本次待拉数**，界面却当"邮箱总数"
        # 显示。于是"第一次收 800 封、第二次收 3 封"看起来像邮箱里的邮件
        # 忽多忽少 —— 实际是增量拉取正常工作。现在两个数分开报。
        try:
            _t, _d = conn.uid("search", None, "ALL")
            mailbox_total = len([u for u in ((_d[0] if _d else b"") or b"").split() if u]) \
                if _t == "OK" else 0
        except Exception:                                    # noqa: BLE001
            mailbox_total = 0
        _report(f"邮箱共 {mailbox_total} 封，正在查找新邮件…")
        _LOG.info("IMAP 邮箱总数", extra=log_fields(mailbox_total=mailbox_total))

        start = (int(cursor) + 1) if (cursor or "").isdigit() else 1
        # 用户可能在连接/搜索阶段就点了停止：不再继续下载。
        if should_stop and should_stop():
            return
        # **先报总数，再报本次待拉数** —— 顺序不能反：
        # 调用方收到 `total` 时要能立刻拼出"邮箱共 N 封，本次新增 M 封"，
        # 否则消息里只有一个数字，又回到"看起来忽多忽少"的老问题。
        yield ("mailbox_total", mailbox_total)
        typ, data = conn.uid("search", None, f"UID {start}:*")
        if typ != "OK":
            yield ("total", 0)
            return
        uids = [u for u in (data[0] or b"").split() if u]
        # ⚠️ **必须在这里过滤掉"回显"的那一封**（v3.1.2 修）。
        # RFC 3501 6.4.8：`UID n:*` 里当 n **大于**邮箱最大 UID 时，
        # 服务器仍会返回**最大 UID 那一封**（`*` 指"当前最大值"，
        # 而 range 两端都含）。后果：游标已经推进到最新之后，
        # **每次点「收取」都会把最后一封重新拉一遍、重新入库一次** ——
        # 带附件的邮件会被反复解析，邮件台账 processed 计数也一直涨。
        # 判据很简单：UID 小于 start 的一律不是"新邮件"。
        uids = [u for u in uids if u.isdigit() and int(u) >= start]
        # 不信任服务器返回顺序：必须先按 UID 升序再截取最旧的 limit 封，
        # 否则某些返回倒序的 IMAP 服务器会让游标直接跳到最大 UID，
        # 较旧的未下载邮件永久漏收。
        uids.sort(key=lambda _u: int(_u))
        # 死信重试：这些 UID 在游标之前，正常搜索不会返回，定点追加。
        # 必须去重后按 UID 升序，游标逻辑才继续成立。
        # 取**最旧**的一批（uids[:limit]），不能取最新的（uids[-limit:]）。
        # UID 升序返回，首次接入存量邮箱时 cursor 为空 → start=1 → 返回全部；
        # 若只保留最新 limit 封、又把游标推到最大 UID，最旧的一批简历就
        # **永久漏收**（下次 start = max+1 直接空结果）。取最旧 + 游标停在
        # 最后成功处理的那封，才保证多轮拉取不丢件。
        uids = uids if int(limit) <= 0 else uids[:int(limit)]   # v1.29.4：limit<=0 = 不限量（"一次收完"用）
        # 死信重试排在**新邮件之后**：新邮件先入库并推进游标；死信再失败也不会
        # 把这一批新邮件卡掉（游标只进不退，下次仍会自动重试它）。
        if extra_uids:
            _known = {u.decode() if isinstance(u, bytes) else str(u) for u in uids}
            for _u in extra_uids:
                _us = str(_u)
                if not _us.isdigit() or _us in _known:
                    continue
                # 死信可能已被删除：先确认 UID 还在，避免 FETCH 空响应把整批打断。
                try:
                    _st, _sd = conn.uid("search", None, f"UID {_us}")
                    if _st == "OK" and _sd and _us.encode() in (_sd[0] or b"").split():
                        uids.append(_us.encode())
                        _known.add(_us)
                except Exception:                            # noqa: BLE001
                    continue
        _LOG.info("IMAP 待下载", extra=log_fields(
            new_mails=len(uids), start_uid=start, limit=limit))
        yield ("total", len(uids))
        _report((f"本次待下载 {len(uids)} 封邮件，开始下载…" if uids
                 else "没有新邮件，收件箱已是最新"), 0, len(uids))
        for _i, uid in enumerate(uids):
            if should_stop and should_stop():
                return
            uid_str = uid.decode()
            _LOG.debug("IMAP 下载邮件", extra=log_fields(
                uid=uid_str, index=f"{_i + 1}/{len(uids)}"))
            _report(f"正在下载第 {_i + 1}/{len(uids)} 封邮件…", _i, len(uids))
            typ, payload = conn.uid("fetch", uid, "(BODY.PEEK[])")
            _part = _body_part(payload)
            if typ != "OK" or _part is None:
                # 不能 continue：这一封没下载成功却继续往后走，调用方会把
                # 游标推到最后成功的一封，这封就永久漏收。交给调用方停在
                # 它之前并报错/重试。
                _LOG.warning("IMAP 下载邮件失败", extra=log_fields(
                    uid=uid_str, index=f"{_i + 1}/{len(uids)}", reason=typ))
                yield ("fetch_error", {"uid": uid_str,
                                       "reason": f"FETCH 返回 {typ}"})
                _report(f"第 {_i + 1}/{len(uids)} 封下载失败（{typ}）", _i, len(uids))
                return
            try:
                # 兜底 message_id 带上 UIDVALIDITY：邮箱重建后 UID 可能复用，
                # 不带命名空间会让新邮件撞上旧记录而被去重逻辑跳过。
                # 没有 UIDVALIDITY 时把原始字节长度也带进兜底 id：邮箱重建后
                # UID 复用、邮件又没有 Message-ID 时，不会撞上旧记录被静默去重。
                _fb = (f"imap:{folder}:{uidvalidity}:{uid_str}"
                       if uidvalidity
                       else f"imap:{folder}:{uid_str}:{len(_part[1])}")
                mail = parse_eml_bytes(_part[1], cfg, fallback_id=_fb)
            except Exception as exc:                         # noqa: BLE001
                # 单封 MIME 解析异常不能炸掉整批连接；同样停在它之前。
                yield ("fetch_error", {"uid": uid_str,
                                       "reason": f"{type(exc).__name__}: {exc}"})
                return
            mail["uid"] = uid_str
            mail["mailbox"] = folder
            mail["uidvalidity"] = uidvalidity
            yield ("mail", mail)
            _report(f"已下载 {_i + 1}/{len(uids)} 封邮件…", _i + 1, len(uids))
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def fetch_imap_body(cfg: dict, uid: str, folder: str | None = None) -> dict | None:
    """按 UID 补取一封老邮件的正文（只读，不改已读）。

    升级前收的邮件只存了标题/发件人；HR 点开某封时按 UID 回服务器取一次正文，
    取到后写回 email_messages，下次就不用再取。
    """
    ic = cfg.get("imap") or {}
    if not ic.get("host") or not str(uid or "").strip():
        return None
    password = _imap_password(ic)
    if not password:
        return None
    ctx = ssl.create_default_context()
    imap_timeout = max(5, int(ic.get("timeout") or 30))
    conn = None
    try:
        conn = _imap_open(ic["host"], int(ic.get("port", 993 if ic.get("ssl", True) else 143)),
                          bool(ic.get("ssl", True)), imap_timeout, ctx)
        conn.login(ic.get("user", ""), password)
        conn.select(folder or ic.get("folder", "INBOX"), readonly=True)
        uidvalidity = ""
        try:
            _uv_typ, _uv_data = conn.response("UIDVALIDITY")
            if _uv_typ == "UIDVALIDITY" and _uv_data:
                _uv = _uv_data[0].decode("ascii", "ignore") \
                    if isinstance(_uv_data[0], bytes) else str(_uv_data[0])
                uidvalidity = str(_uv or "")
        except Exception:                                    # noqa: BLE001
            pass
        typ, payload = conn.uid("fetch", str(uid), "(BODY.PEEK[])")
        _part = _body_part(payload)
        if typ != "OK" or _part is None:
            return None
        _folder = folder or "INBOX"
        _fb = (f"imap:{_folder}:{uidvalidity}:{uid}"
               if uidvalidity else f"imap:{_folder}:{uid}")
        mail = parse_eml_bytes(_part[1], cfg, fallback_id=_fb)
        return {"body_text": mail.get("body_text") or "",
                "body_html": mail.get("body_html") or "",
                "subject": mail.get("subject") or "",
                "from_addr": mail.get("from_addr") or "",
                "received_at": mail.get("received_at") or "",
                "message_id": mail.get("message_id") or "",
                "uidvalidity": uidvalidity}
    except Exception:                                          # noqa: BLE001
        return None
    finally:
        try:
            if conn is not None:
                conn.logout()
        except Exception:
            pass


def fetch_imap(cfg: dict, cursor: str | None = None, limit: int = 200,
               should_stop=None, meta: dict | None = None,
               max_bytes: int | None = 256 * 1024 * 1024,
               progress_cb=None, extra_uids=None) -> tuple[list[dict], str]:
    """IMAP 只读增量拉取（一次性版）。返回（邮件列表，下载到的最大 UID）。

    注意第二个返回值只是"这次下载到哪"，**不是"处理完到哪"**：
    调用方必须按实际入库成功的最后一封推进游标，不能直接拿它存游标；
    否则用户中途点停止时，下载了但还没入库的邮件会被永久跳过。

    `meta` 可选：会把本次连接的 UIDVALIDITY 写进 `meta["uidvalidity"]`，
    供调用方判断邮箱命名空间是否被重置。
    """
    mails: list[dict] = []
    newest = cursor or ""
    total_bytes = 0
    _iter_kw = {"should_stop": should_stop}
    if progress_cb:
        _iter_kw["progress_cb"] = progress_cb
    if extra_uids:
        _iter_kw["extra_uids"] = extra_uids
    for kind, item in iter_imap(cfg, cursor, limit, **_iter_kw):
        if kind == "uidvalidity":
            if meta is not None:
                meta["uidvalidity"] = str(item)
            continue
        if kind == "fetch_error":
            if meta is not None:
                meta["fetch_error"] = item if isinstance(item, dict) else {"reason": str(item)}
            # 已经下载好的邮件由调用方先入库，游标停在这封之前。
            break
        if kind == "mail":
            # 单批内存上限：首次接入大邮箱时，200 封 × 20MB 同时驻留会 OOM。
            # 达到上限就停在这一封之前，已下载的先入库并保存游标，下次继续。
            _mb = (sum(len(a.get("data") or b"") for a in item.get("attachments") or [])
                   # 白名单外的附件也带原始字节（attachments_skipped[].data），
                   # 漏算它们会让 256MB 上限永不触发。
                   + sum(len(s.get("data") or b"")
                         for s in item.get("attachments_skipped") or [])
                   + len(str(item.get("body_text") or ""))
                   + len(str(item.get("body_html") or "")))
            if max_bytes and mails and total_bytes + _mb > max_bytes:
                if meta is not None:
                    meta["batch_limit_hit"] = True
                break
            mails.append(item)
            total_bytes += _mb
            # 只进不退：死信重试 UID（在游标之前）会追加在列表末尾，
            # 直接赋值会把“本次下载到哪”倒退回旧 UID，导致游标卡住、
            # 每批重复下载同一批新邮件。取数值最大 UID。
            _u = str(item.get("uid") or "")
            if _u:
                try:
                    if not newest or int(_u) > int(newest):
                        newest = _u
                except (TypeError, ValueError):
                    if not str(newest or "").isdigit():
                        newest = _u
        # "total" / "mailbox_total" 是给逐封进度模式用的统计事件，
        # 一次性版只关心邮件本身，忽略即可（v3.1.2 新增了后者）。
    return mails, newest


# ---------------------------------------------------------------- 统一入口

def incoming(cfg: dict | None = None, cursor: str | None = None) -> tuple[list[dict], str]:
    cfg = cfg or load_config()
    mode = cfg.get("mode", "eml")
    if mode == "imap":
        return fetch_imap(cfg, cursor)
    if mode == "eml":
        mails = fetch_eml(cfg)
        return mails, (mails[-1]["uid"] if mails else (cursor or ""))
    return [], cursor or ""
