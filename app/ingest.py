"""入库编排：邮件/文件夹 → 归档 → 解析 → 抽取 → 归一 → 建档 → 分级 → 待 HR 确认。

**不丢件**的三道保险（与设计方案一一对应）：

1. 附件**落盘归档**（原件区只增不改）**在解析之前**——解析崩了原件也在；
   但**判重必须在落盘之前**，否则重复投递会在原件区留下台账无记录的同哈希副本；
2. 解析失败照样建 Candidate + Application，标 `needs_review`，仍可被检索到；
3. 每一封邮件都写收信台账（`email_messages`），失败原因留痕、可重放；
   重复投递另写 `duplicate_skipped` 审计，保证"为什么没入库"可回答。

**三层去重**（保证零重复）：

=================  ==================================  ==============================
层                  去重键                               解决的问题
=================  ==================================  ==============================
邮件层              `message_id`（email_messages）       同一封邮件被重复拉取
文件层              `SHA256(附件)`（documents）          同一份简历不同文件名
内容层              `identity_key`（candidates）         同一个人不同版本的简历
=================  ==================================  ==============================

内容层命中后**不新建投递**，而是把新简历作为该投递的**新版本附件**归档；
若 HR 已确认过档位则**绝不覆盖**，只追加文档并留审计。
"""
from __future__ import annotations

import glob
import hashlib
import html as _html
import json
import os
import re
import sqlite3
import sys
import threading
import time
import traceback
import uuid
from datetime import datetime

from concurrent.futures import ThreadPoolExecutor

from . import db
from . import mailbox as mb
from . import tiers as tiers_mod
from .identity import build_identity_key
from .pipeline import freshness
from .pipeline import parse as parse_mod
from .pipeline import sanitize
from .pipeline.extract import extract, extract_honors
from .pipeline import subject_meta as subject_meta_mod
from .pipeline import major_llm as major_llm_mod
from .pipeline import majors as majors_mod
from .pipeline import tier as tier_mod
from .logs import get_logger, log_context, log_fields

_LOG = get_logger("ingest")


# ---- 后台分析进度表（v1.24.9）：进程级共享，server 的 /api/tasks/{id} 从这里读 ----
# {task_id: {"title","total","done","failed","status","message","started_at"}}
# 导入后的自动分析在后台线程跑，入库 HTTP 已返回，靠这个表让前端轮询到实时进度。
_PROGRESS: dict[str, dict] = {}
_PROGRESS_LOCK = threading.Lock()

#: 可停止任务的中断旗（task_id → Event）。与 _PROGRESS 分开存 ——
#: get_progress 的返回值要能 JSON 序列化（事件对象不能混进去）。
_STOP_FLAGS: dict[str, threading.Event] = {}
_STOP_LOCK = threading.Lock()

#: 任务 → 数据库路径 / 上次落库时间（节流用）。任务进度本身仍在内存里，
#: 数据库只做**重启后可解释**的快照，不能因为写库拖慢每份简历的处理。
_PROGRESS_DB: dict[str, str] = {}
_PROGRESS_LAST: dict[str, float] = {}


def request_stop(task_id: str) -> bool:
    """请求停止一个可停止的后台任务（收取/导入）。返回是否受理。

    语义是**协作式**：执行方在"每处理完一份文件/一封邮件"的边界检查一次，
    读到就停在下一个边界 —— 不会把正在处理的半份砍断，游标也停在
    最后成功处理的那条（下次从那里继续，不重复、不丢件）。
    ⚠️ 已结束的任务不再受理 —— 否则"点停止 → 被回答已请求"会让人以为它还在跑。
    """
    with _STOP_LOCK:
        ev = _STOP_FLAGS.get(task_id)
    if ev is None:
        return False
    with _PROGRESS_LOCK:
        p = _PROGRESS.get(task_id)
    if p is not None and p.get("status") != "running":
        return False
    ev.set()
    return True


def stop_requested(task_id: str | None) -> bool:
    if not task_id:
        return False
    with _STOP_LOCK:
        ev = _STOP_FLAGS.get(task_id)
    return bool(ev and ev.is_set())


def _persist_progress(tid: str, *, force: bool = False) -> None:
    """把任务快照节流写入 background_tasks；失败不影响任务本身。"""
    with _PROGRESS_LOCK:
        p = dict(_PROGRESS.get(tid) or {})
        path = _PROGRESS_DB.get(tid)
        if not p or not path:
            return
        now_t = time.time()
        # 判断与写入必须在同一把锁里，否则两个线程会同时通过节流检查。
        if not force and now_t - _PROGRESS_LAST.get(tid, 0.0) < 1.0:
            return
        _PROGRESS_LAST[tid] = now_t
    data = {k: v for k, v in p.items()
            if k not in ("title", "total", "done", "failed", "status", "message",
                         "started_at", "kind", "meta")}
    db.task_upsert(path, {
        "task_id": tid, "kind": p.get("kind") or "ingest",
        "title": p.get("title") or "", "total": p.get("total") or 0,
        "done": p.get("done") or 0, "failed": p.get("failed") or 0,
        "status": p.get("status") or "running", "message": p.get("message") or "",
        "meta": p.get("meta") or {}, "data": data,
        "started_at": p.get("started_at"),
    })


def _prune_progress() -> None:
    """清掉过期已完成任务的内存记录（数据库快照仍在，按保留期清理）。"""
    cutoff = time.time() - 1800
    with _PROGRESS_LOCK:
        gone = [tid for tid, p in _PROGRESS.items()
                if p.get("status") in ("done", "error")
                and (p.get("finished_at") or 0) < cutoff]
        for tid in gone:
            _PROGRESS.pop(tid, None)
            _PROGRESS_DB.pop(tid, None)
            _PROGRESS_LAST.pop(tid, None)
    if gone:
        with _STOP_LOCK:
            for tid in gone:
                _STOP_FLAGS.pop(tid, None)


def register_progress(title: str, total: int, stoppable: bool = False,
                      db_path: str | None = None,
                      meta: dict | None = None) -> str:
    """登记一个后台任务，返回 task_id（自动分析的进度靠它查询）。

    `stoppable=True` 时同时登记中断旗（收取/导入用，见 `request_stop`）。
    `db_path` 给出时把快照写进 `background_tasks`，页面刷新/服务重启后排障用。
    """
    import uuid
    _prune_progress()
    tid = uuid.uuid4().hex[:12]
    with _PROGRESS_LOCK:
        _PROGRESS[tid] = {"title": title, "total": total, "done": 0,
                          "failed": 0, "status": "running", "message": "",
                          "started_at": time.time(), "kind": "ingest",
                          "meta": dict(meta or {})}
        if db_path:
            _PROGRESS_DB[tid] = db_path
    if stoppable:
        with _STOP_LOCK:
            _STOP_FLAGS[tid] = threading.Event()
    _persist_progress(tid, force=True)
    return tid


def update_progress(tid: str, *, done: int | None = None,
                    failed: int | None = None, status: str | None = None,
                    message: str | None = None, total: int | None = None,
                    extra: dict | None = None) -> None:
    with _PROGRESS_LOCK:
        p = _PROGRESS.get(tid)
        if not p:
            return
        if done is not None:
            p["done"] = done
        if failed is not None:
            p["failed"] = failed
        if status is not None:
            p["status"] = status
            if status in ("done", "error"):
                p["finished_at"] = time.time()
        if message is not None:
            p["message"] = message
        if total is not None:          # v1.29.4：收取任务"统计完数量再报总数"
            p["total"] = total
        if extra:
            p.update(extra)
    _persist_progress(tid, force=status in ("done", "error"))


def get_progress(tid: str) -> dict | None:
    with _PROGRESS_LOCK:
        p = _PROGRESS.get(tid)
        return dict(p) if p else None


#: 进度事件里带给界面的计数项（导入 / 收取共用一套名字，前端只维护一份映射）。
_PROGRESS_COUNT_KEYS = (
    "mails", "scanned", "attachments", "added", "merged_versions",
    "skipped_dup", "skipped_oversize", "failed", "no_attachment",
    "from_mail_body", "parse_failed", "other_saved", "other_failed",
    "attachments_skipped", "dead_lettered",
)


def _progress_counts(report: dict) -> dict:
    return {k: int(report.get(k) or 0) for k in _PROGRESS_COUNT_KEYS
            if k in report}


def _progress_item(detail: dict | None, fallback: str = "") -> dict:
    d = detail if isinstance(detail, dict) else {}
    return {
        "file": str(d.get("file") or d.get("name") or fallback or "")[:160],
        "status": str(d.get("status") or "")[:40],
        "notes": [str(x)[:160] for x in (d.get("notes") or [])[:2]],
    }


def _emit_progress(on_progress, *, phase: str, message: str = "",
                   done: int | None = None, total: int | None = None,
                   current: str = "", status: str = "running",
                   report: dict | None = None,
                   items: list[dict] | None = None,
                   started: float | None = None) -> None:
    """把一条进度推给调用方（助手 SSE / 进度窗口）。

    这是**旁路**：任何异常都不能影响导入本身。没传回调时什么也不做。
    """
    if on_progress is None:
        return
    ev: dict = {"phase": phase, "status": status, "message": message}
    if done is not None:
        ev["done"] = int(done)
    if total is not None:
        ev["total"] = int(total)
    if current:
        ev["current"] = str(current)[:160]
    if report is not None:
        ev["counts"] = _progress_counts(report)
        # 明细直接取报表尾部：前端因此能画出“最近处理了哪几份”，
        # 不需要自己猜或只看到最后一个文件。
        _details = [d for d in (report.get("details") or []) if isinstance(d, dict)]
        if _details:
            items = [_progress_item(d) for d in _details[-8:]]
    if items:
        ev["items"] = [x for x in items[-8:] if x]
    if started is not None:
        ev["elapsed"] = max(0, int(time.time() - started))
    try:
        on_progress(ev)
    except Exception:                                       # noqa: BLE001
        pass


def list_running() -> list[dict]:
    """列出**还在跑**的后台任务（收取 / 导入 / 分析）。

    给"页面刷新、或进度弹窗被误关后重新挂回去"用（v1.29.10，业务方：
    "弹窗关了就无法停止了"）：前端先问一句有没有在跑的，有就挂回进度窗口
    （可停止的带停止按钮），避免重复开任务、也避免傻等。
    排序：可停止的在前、新开的在前。
    """
    with _PROGRESS_LOCK:
        rows = [(tid, dict(p)) for tid, p in _PROGRESS.items()
                if p.get("status") == "running"]
    out = []
    for tid, p in rows:
        with _STOP_LOCK:                      # 不嵌套拿锁，避免与 request_stop 反向死锁
            can_stop = tid in _STOP_FLAGS
        out.append({"task_id": tid, "title": p.get("title") or "",
                    "total": p.get("total") or 0, "done": p.get("done") or 0,
                    "message": p.get("message") or "", "stoppable": can_stop,
                    "kind": p.get("kind") or "ingest",
                    "meta": p.get("meta") or {},
                    "started_at": p.get("started_at") or 0})
    out.sort(key=lambda x: (not x["stoppable"], -(x["started_at"] or 0)))
    return out


def _enrich_major(cand: dict, text: str) -> tuple[dict, str]:
    """专业归一（v1.11）：规则归不出来时，让模型在**学科目录**里选一个真实条目。

    为什么放在这里而不是 extract 里：extract 会按岗位跑多次（每个在招岗位一次），
    模型调用放那里就是 N 倍成本；这里只对**最终画像**做一次，且结果写进
    `major_canonical`（归一后的目录条目）与 `major_via`（来源），后续展示可复核。
    模型不可用/目录里真没有 → 返回原样，不打扰流程。
    """
    major = (cand.get("major") or "").strip()
    if not major:
        return cand, ""
    try:
        if majors_mod.resolve(major):
            cand["major_canonical"] = majors_mod.resolve(major)["canonical"]
            cand["major_via"] = "catalog"
            return cand, ""
    except Exception:                                       # noqa: BLE001
        pass
    r = major_llm_mod.classify_major(major, context=text[:600])
    if not r:
        return cand, ""
    cand["major_canonical"] = r["canonical"]
    cand["major_via"] = "模型归一"
    return cand, (f"专业「{major}」由模型归一到学科目录「{r['canonical']}」"
                  f"（{r.get('category') or '门类未识别'}），专业方向已按归一结果重算")



from .pipeline.tier import grade

CONFIDENTIAL_HINTS = ("涉密", "机密", "秘密", "军工", "军品", "武器装备", "保密资格", "国防")


def _lp_size(path: str) -> int:
    """长路径安全的 os.path.getsize（>260 字符在 Windows 上会直接抛 206）。"""
    from .paths import lp_size
    return lp_size(path)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def archive_file(cfg: dict, filename: str, data: bytes) -> tuple[str, int]:
    """把附件写入原件区（按 年-月 分目录，文件名带内容哈希前缀，只增不改）。

    v2.2.4：文件名按**整条路径预算**压短（`fit_name`）。
    为什么：附件原名动辄 150+ 字符（微信转来的附件尤其长），
    加上数据根与年-月目录就逼近 Windows 的 260 字符上限——
    一旦越线，写文件直接报 WinError 206，简历就"收进来了但没有原件"。
    压短后原名仍完整存在数据库 `file_name` 字段里，界面显示不受影响。
    """
    from .paths import fit_name, lp_exists, lp_makedirs, lp_open
    digest = sha256_bytes(data)
    folder = os.path.join(mb.resolve_dir(cfg.get("archive_dir", "data/archive")),
                          datetime.now().strftime("%Y-%m"))
    lp_makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{digest[:16]}_{mb.safe_filename(filename)}")
    path = os.path.join(folder, fit_name(folder, os.path.basename(path)))
    # 已存在且大小一致才算完整；崩溃/断电留下的半截文件按大小能识别出来。
    if lp_exists(path):
        try:
            if os.path.getsize(path) == len(data):
                return path, len(data)
        except OSError:
            pass
    # 先写 .part 再原子替换：否则半截文件一旦存在，之后 lp_exists 为真就永远
    # 跳过重写，台账大小是完整的、磁盘上却是坏的，解析永远失败。
    from .paths import long_path
    tmp = path + ".part"
    with lp_open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(long_path(tmp), long_path(path))
    return path, len(data)


def detect_confidential(text: str) -> str | None:
    """识别涉密相关表述，用于 `pii_level` 与访问隔离。"""
    for kw in CONFIDENTIAL_HINTS:
        if kw in (text or ""):
            m = re.search(rf"[^\n。；]{{0,40}}{re.escape(kw)}[^\n。；]{{0,40}}", text)
            return m.group(0).strip() if m else kw
    return None


def classify_pii(text: str) -> str:
    """普通 / 敏感（出现涉密相关表述）。"""
    return "敏感" if detect_confidential(text) else "普通"


def apply_tags(conn, cid: int, cand: dict, channel: str, text: str) -> list[str]:
    src_map = {"邮箱": "邮箱投递", "文件夹": "本地导入", "内推": "内推",
               "招聘会": "招聘会", "官网": "官网"}
    specs: list[tuple[str, str, str | None]] = [(src_map.get(channel, channel), "来源", None)]

    edu = cand.get("education")
    if edu:
        specs.append((edu, "类型", None))
    years = cand.get("years")
    if years in (0, None):
        specs.append(("应届生/经验少", "类型", None))
    if cand.get("years") and cand["years"] >= 8:
        specs.append(("资深", "类型", None))
    conf = detect_confidential(text)
    if conf:
        specs.append(("涉密相关", "类型", conf))

    names = []
    for name, category, evidence in specs:
        tid = db.upsert_tag(conn, name, category)
        db.link_tag(conn, cid, tid, evidence, "rule")
        names.append(name)
    return names


def persist_skills(conn, cid: int, cand: dict, doc_id: int | None) -> dict:
    """把归一后的技能写入本体关联表。含未核验项，但 `verified` 标记区分。

    v3.0.3 性能：**整个循环只提交一次**。
    原来 `upsert_skill` / `link_skill` 各自 `commit()`，一个人十几项技能
    = 十几次独立写事务。启动时 `refresh_skills` 要跑几千条投递，
    于是写锁被反复获取/释放几千次 —— 用户在这期间的任何写操作
    （打开档案写审计、改档）都会撞上 busy_timeout。
    这既是启动慢的主因，也是"刚打开就点不动"的主因。

    另外删掉了循环里的 `db.find_skill(conn, canon)`：
    `upsert_skill` 刚刚用**同一个 canon** 建/取过这条记录，
    再查一次必然是命中（多一次 SELECT，结果恒等于"在"）。
    """
    stat = {"verified": 0, "unverified": 0, "skills_in_ontology": 0}
    items = [it for it in (cand.get("skill_detail") or []) if it.get("canonical")]
    if not items:
        return stat
    for item in items:
        canon = item["canonical"]
        sid = db.upsert_skill(conn, canon, item.get("category", "其他"), commit=False)
        stat["skills_in_ontology"] += 1
        db.link_skill(conn, cid, sid, item.get("level"), item.get("evidence"),
                      doc_id, item.get("source", "rule"), commit=False)
        if item.get("verified"):
            stat["verified"] += 1
        else:
            stat["unverified"] += 1
    conn.commit()
    return stat


def _find_doc_by_hash(conn, digest: str) -> dict | None:
    """按文件哈希取既有原件台账（含原文与归档路径）。

    用于两处：① 重复投递时把已有附件编号带出去，界面能直接预览；
    ② **该人已归档后重新投递**时复用这份原件（`documents.file_hash` 是 UNIQUE，
    一份原件只允许一条台账；复用即"磁盘不重复落盘"，账仍然清楚）。
    """
    row = conn.execute("SELECT * FROM documents WHERE file_hash = ? "
                       "ORDER BY id LIMIT 1", (digest,)).fetchone()
    return dict(row) if row else None


def _find_recent_application(conn, cid: int, job_id: int | None, days: int) -> dict | None:
    """找该人近期的既有投递，用于「新版本归档」而非新建投递。

    匹配规则上容易踩的坑：

    - v0.1 迁移过来的投递 `job_id` 是 NULL（当时没有岗位表），严格按 `job_id = ?`
      匹配会漏掉，于是同一个人同一岗位第二次投递被再建一条——正是"零重复"要避免的；
      故明确岗位时用 `job_id = ? OR job_id IS NULL`，命中后由调用方回填真实 job_id。
    - **本次投递未指定岗位**（邮件主题没带岗位名、或文件夹导入）时，无从判断它
      更新的是哪个岗位；此时取该人**最近一条投递**（无论岗位）作为"新版本"宿主，
      避免同一个人因为"更新简历"换了个不带岗位名的主题就被拆成两条投递。
    """
    if not days:
        return None
    cutoff = datetime.now().timestamp() - days * 86400
    if job_id is not None:
        rows = conn.execute(
            "SELECT * FROM applications WHERE candidate_id = ? "
            "AND (job_id = ? OR job_id IS NULL) "
            "ORDER BY COALESCE(applied_at,'') DESC, id DESC", (cid, job_id)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM applications WHERE candidate_id = ? "
            "ORDER BY COALESCE(applied_at,'') DESC, id DESC LIMIT 1", (cid,)
        ).fetchall()
    for a in rows:
        applied = a["applied_at"] or ""
        try:
            ts = datetime.strptime(applied[:19], "%Y-%m-%d %H:%M:%S").timestamp()
        except ValueError:
            ts = 0
        if ts >= cutoff:
            return db.get_application(conn, a["id"])
    return None


def _insert_candidate_or_existing(conn, rec: dict, identity_key: str) -> int:
    """插入新档；若 identity_key 已被“已合并但不可见”的旧档占用，
    解析到根档复用，避免 UNIQUE 冲突把整封邮件/附件处理打断。"""
    try:
        return db.insert_candidate(conn, rec)
    except sqlite3.IntegrityError as exc:
        if "identity_key" not in str(exc).lower():
            raise
        existing = db.find_candidate_by_identity(conn, identity_key)
        if existing:
            return int(existing["id"])
        raise


def ensure_person(conn, cand: dict, channel: str, text: str,
                  doc_digest: str = "") -> tuple[int, bool, dict]:
    """身份归一并建/取人档。返回（candidate_id，是否新建，疑似重复提示）。

    注意：若简历里**没有任何可识别信息**（解析失败、姓名/电话/邮箱全无），
    身份键会退化到 `uk`，此时用文档哈希兜底，
    否则所有解析失败的简历都会挤进同一个人档——那是数据污染，不是"不丢件"。
    """
    phone = (cand.get("contact") or {}).get("phone")
    email = (cand.get("contact") or {}).get("email")
    key = build_identity_key(cand.get("name"), phone, email, cand.get("school"), None)
    if key.startswith("uk:") and doc_digest:
        key = f"uk:{doc_digest[:24]}"

    from .crypto import blind_index, encrypt
    from .identity import normalize_phone

    existing = db.find_candidate_by_identity(conn, key)
    weak_hit: dict | None = None
    if existing:
        # 只有手机号/邮箱这类**强身份键**才能自动并入已有档案。
        # `nm:`（姓名）/`ns:`（姓名+院校）是弱键：同名不同人极其常见
        # （扫描件 OCR 失败、简历没写联系方式时最容易命中），自动并档会把
        # 两个人的简历混进同一份档案，且后续版本还会覆盖原字段。
        # 弱键命中时**新建档案**并返回 suspect 提示，交 HR 人工判断。
        kind = key.split(":", 1)[0]
        if kind in ("ph", "em"):
            cid = existing["id"]
            db.update_candidate(conn, cid, last_active_at=db.now())
            return cid, False, {}
        weak_hit = existing

    # 键不同但手机/邮箱命中 -> 疑似同一人，沿用已有档（不新建），并提示
    # 注意：**脱敏号码（138****1234）不能作为"这是同一个人"的证据**——
    # 它只有前 3 后 4 是真实信息，两个不同的人完全可能撞上。
    # 因此只在号码完整（可归一为 11 位）时才用手机盲索引参与比对，
    # 否则宁可为该简历单独建档，交由 HR 用"疑似重复"提示人工判断。
    pidx = blind_index(phone) if normalize_phone(phone) else None
    eidx = blind_index(email)
    suspects = db.find_by_bidx(conn, pidx, eidx)
    if suspects:
        cid = suspects[0]["id"]
        db.update_candidate(conn, cid, last_active_at=db.now())
        db.add_audit(conn, "candidate", str(cid), "identity_weak_match",
                     existing.get("identity_key") if existing else "",
                     f"新简历身份键 {key} 未命中，但{'手机号' if pidx else '邮箱'}命中本档",
                     "system", "system")
        return cid, False, {"suspect": True, "reason": "手机号/邮箱命中已有档案，已归入已有档案"}

    # `candidates.identity_key` 是 UNIQUE：弱键命中时要另建档，
    # 但不能再写同一个键。加一个随机后缀把两个人分开；
    # 后续同名无联系方式的简历依旧会先查到最早那份（weak_hit）并继续提示。
    insert_key = key
    if weak_hit:
        insert_key = f"{key}#{uuid.uuid4().hex[:8]}"
    cid = _insert_candidate_or_existing(conn, {
        "identity_key": insert_key,
        "name": cand.get("name"),
        "phone_enc": encrypt(phone),
        "email_enc": encrypt(email),
        "phone_bidx": pidx,
        "email_bidx": eidx,
        "edu_level": cand.get("education"),
        # 毕业时间：从原文里带"毕业"上下文的年月取，供"应届/往届未就业"判定
        "grad_date": freshness.find_grad_date(text),
        # v1.29.4（业务方 2026-10-16）：在读判定 —— 硕士「2024.9-至今」这类还没毕业的
        # 学生，不能被本科毕业年份判成"往届未就业"；在读按应届处理（见 freshness.find_in_school）。
        "in_school": 1 if freshness.find_in_school(text) else 0,
        "school": cand.get("school"),
        "major": cand.get("major"),
        "years_exp": cand.get("years"),
        "current_org": cand.get("current_org"),
        # 性别：仅当简历明写标签行时才有值；**不参与任何评分/分级**，
        # 只用于界面标签与可开关的筛选（见 server 的 gender_filter_enabled）。
        "gender": cand.get("gender"),
        # v1.27：英语四六级原文表述（HR 拿它做硬筛选）。归一在读取侧做
        # （`pipeline.extract.cet_level`），这里只存"简历上写了什么"。
        "cet": cand.get("cet"),
        # v1.29：第一学历（本科）院校。与 school（最高学历院校）**分开存** ——
        # 拿 school 当第一学历会把"本科双非、硕士985"的人筛进「本科985」。
        # 抽不到就是空，界面显示「未识别（可补录）」、筛选落独立的「未识别」档。
        "first_degree_school": cand.get("first_degree_school"),
        # v1.29.2：完整学历院校经历（本科/硕士/博士各一段）。存 JSON 字符串 ——
        # 只随简历抽取一次、只读不编辑，建子表不划算（读时 loads 一次即可）。
        "edu_history": (json.dumps(_edu_hist or [], ensure_ascii=False)
                        if (_edu_hist := cand.get("education_history")) else None),
        "work_history_json": (json.dumps(_wh or [], ensure_ascii=False)
                              if (_wh := cand.get("work_history")) else None),
        "source_first": channel,
        "pii_level": classify_pii(text),
    }, insert_key)
    db.add_audit(conn, "candidate", str(cid), "create", "", f"新建档案：{cand.get('name')}",
                 "system", "system")
    if weak_hit:
        # 弱键同名：已单独建档，但必须让 HR 知道"库里有同名的另一份档案"。
        return cid, True, {
            "suspect": True,
            "reason": (f"按姓名命中了已有档案 #{weak_hit['id']}（{weak_hit.get('name') or ''}），"
                       "但简历没有手机/邮箱，无法确认是同一人；已单独建档，请人工核实"),
        }
    return cid, True, {}


def _regrade_if_unconfirmed(conn, app: dict, g: dict, cand: dict | None = None) -> bool:
    """同一投递收到新版本简历时刷新系统建议——但**不触碰 HR 已确认的结果**。"""
    cand = cand or {}
    if app.get("tier_final") or (app.get("status") or "") == "已确认":
        return False
    conn.execute(
        """UPDATE applications SET score = ?, tier_suggested = ?, needs_review = ?,
           reasons = ?, risks = ?, hits = ?, miss = ?, preferred_hit = ?, breakdown = ?,
           extract_mode = ?, confidence = ?, updated_at = ?
           WHERE id = ?""",
        (g.get("score"),
         g.get("tier_suggested") or app.get("tier_suggested"),
         1 if g.get("needs_review") else 0,
         json.dumps(g["reasons"], ensure_ascii=False),
         json.dumps(g["risks"], ensure_ascii=False),
         json.dumps(g["hit"], ensure_ascii=False),
         json.dumps(g["miss"], ensure_ascii=False),
         json.dumps(g["preferred_hit"], ensure_ascii=False),
         json.dumps(g["breakdown"], ensure_ascii=False),
         cand.get("extract_mode"), cand.get("confidence"), db.now(), app["id"]),
    )
    conn.commit()
    return True


def _fill_missing_gender(conn, cid: int, gender: str | None) -> bool:
    """已有档案缺性别时，用新版本简历里的标签补上（**只在原值为空时写**）。

    刻意不做反向覆盖：HR 看到的是简历上明写的标签，新版本没写性别（或写了别的）
    不该把已有值改掉——真需要改由 HR 在档案里手动改并留痕。
    """
    if not gender:
        return False
    row = conn.execute("SELECT gender FROM candidates WHERE id = ?", (cid,)).fetchone()
    if not row or (row["gender"] or "").strip():
        return False
    conn.execute("UPDATE candidates SET gender = ?, updated_at = ? WHERE id = ?",
                 (gender, db.now(), cid))
    conn.commit()
    return True


def _open_jobs_with_jd(conn) -> list[dict]:
    """当前可投递的岗位 + 已解析的 JD（实现在数据层，与存量重算共用一份口径）。"""
    return db.open_jobs_with_jd(conn)


def _route_by_open_jobs(conn, text: str, jd_default: dict,
                        filename: str | None = None,
                        prefer_text: str | None = None, use_llm: bool = False,
                        llm_conf: dict | None = None) -> dict | None:
    """给未归岗的简历找「建议岗位」：**关键词已在上游试过**（没命中才走到这里），这一步问模型。

    v1.12 改口径（原来轮询每个在招岗位打分、取最高分）：
    1. 加权打分已删（HR 反馈打分是噪音），**没有分数就选不出"最高分岗位"**——
       所有岗位并列后按 id 排序，等于随机归岗，比不推荐更糟；
    2. 规则能回答"技能对上几项"，回答不了"这个人该去哪个团队"——后者是模型擅长的；
    3. 成本可控：只在关键词匹不到时调**一次**（不是每个岗位各一次）。

    模型说不出来 → `usable=False`，保持"待指定"由 HR 手动归岗。
    """
    jobs = _open_jobs_with_jd(conn)
    if not jobs:
        return None
    empty = {"id": None, "title": "", "jd": None, "cand": None,
             "usable": False, "considered": len(jobs), "why": ""}
    # v1.29.5（业务方）：**投递标题/文件名里的应聘方向优先做"建议岗位"** ——
    # 本人写下的意向，只要能和在招岗位"对应上"（宽口径 match_job_soft），
    # 就优先于按正文内容让模型去猜。⚠️ 产物仍是**建议**（只进 suggested_job_id），
    # 不直接归岗；"完全对应"的情形在上游就已经直接归岗了，走不到这里。
    wish = (prefer_text or "").strip()
    if not wish and filename:
        try:
            wish = str((subject_meta_mod.parse(filename).get("fields") or {})
                       .get("direction") or "")
        except Exception:                                    # noqa: BLE001
            wish = ""
    if wish:
        _sjid, _sjd = db.match_job_soft(conn, wish)
        _sjob = next((j for j in jobs if j["id"] == _sjid), None) if _sjid else None
        if _sjob is not None:
            _scand = extract(text, _sjob["jd"], use_llm=use_llm, llm_conf=llm_conf,
                             filename=filename)
            return {**_sjob, "cand": _scand, "usable": True, "considered": len(jobs),
                    "why": f"按投递标题/文件名的应聘方向「{wish}」对应到本岗位"}
    if not use_llm:
        # 模型未启用时不猜岗位：宁可待指定，也不要随机塞一个
        return {**empty, "why": "模型未启用，未做归岗判断"}
    from .pipeline import analyze as analyze_mod
    # 先用默认尺子抽一份画像（**故意不调模型**，便宜）——只为让模型读懂这份简历。
    # 注意：它的结果**不落库**，只喂给 suggest_job()。
    cand0 = extract(text, jd_default, use_llm=False, filename=filename)
    pick = analyze_mod.suggest_job(cand0, jobs)
    if not pick:
        # 判不出岗位 → 返回 cand=None，让调用方**保留自己那次带模型的抽取结果**。
        # （v1.23.3 修：原来这里返回 cand0，把上游用模型抽好的字段覆盖成了规则版本，
        #   结果"模型明明跑了，落库的抽取方式却是 heuristic"。）
        return {**empty, "cand": None, "why": "模型没能判断出对应岗位"}
    job = next((j for j in jobs if str(j.get("title") or "").strip() == pick["title"]), None)
    if not job:
        return {**empty, "cand": None, "why": "模型给出的岗位不在在招清单里（已丢弃）"}
    # 用该岗位的 JD 尺子重抽一次：技能词表来自岗位 JD，命中口径才与岗位一致。
    # **必须把 llm_conf 传下去**，否则 use_llm=True 也走规则通道（静默降级）。
    cand = extract(text, job["jd"], use_llm=use_llm, llm_conf=llm_conf, filename=filename)
    return {**job, "cand": cand, "usable": True, "considered": len(jobs),
            "why": pick.get("reason") or ""}


def _record_submission_event(conn, *, candidate_id, application_id, document_id,
                             file_hash, file_name, channel, submitted_at,
                             source_message_id, duplicate: bool, note: str = "") -> None:
    """记录投递时间线；失败只告警，不能影响入库/去重主流程。"""
    if not candidate_id:
        return
    try:
        db.record_submission(conn, {
            "candidate_id": int(candidate_id),
            "application_id": application_id,
            "document_id": document_id,
            "file_hash": file_hash,
            "file_name": file_name,
            "channel": channel,
            "submitted_at": submitted_at,
            "source_message_id": source_message_id,
            "duplicate": bool(duplicate),
            "note": note,
        })
    except Exception as exc:                                # noqa: BLE001
        print(f"[ingest] 投递时间线记录失败（不影响入库）：{type(exc).__name__}: {exc}",
              file=sys.stderr)


def ingest_one(conn, cfg: dict, jd: dict, tiers: dict, *, filename: str, data: bytes | None,
               local_path: str | None, channel: str, applied_at: str,
               source_message_id: str | None, job_id: int | None,
               use_llm: bool = False, llm_conf: dict | None = None,
               subject_meta: dict | None = None,
               preparsed: tuple[str, str, bool] | None = None) -> dict:
    """单份简历的完整处理链路，返回一条结果记录。

    `subject_meta`：邮件主题/文件名按 `方向+学历+学校+专业+姓名+性别` 解析出的字段
    （见 `pipeline/subject_meta.py`）。它主要用于**岗位方向**；个人字段只在简历
    完全缺失时补空，**绝不覆盖**简历正文/模型抽取出的姓名、学历、学校、专业、性别。
    """
    result: dict = {"file": filename, "status": "unknown", "name": None, "tier": None,
                    "score": None, "notes": []}

    digest = sha256_bytes(data) if data is not None else _hash_path(local_path)
    result["hash"] = digest

    # —— 第二层去重：文件层 ——
    # 关键顺序：**先判重、后落盘**。若先落盘再判重，每一份重复投递都会在原件区
    # 留下一个台账（documents）里没有记录的同哈希副本——磁盘上出现"无账野文件"，
    # 审计时无法解释来源。内容逐字节相同的原件已有一份，重复投递的事实由
    # email_messages 台账与审计记录承担（谁、何时、又投了一次），信息并未丢失。
    #
    # 例外（2026-12-31 重新确认）：**该人已归档**时，相同哈希不在这里直接幂等跳过——
    # 还要看是不是新邮件（source_message_id 变了）；有新简历/新邮件的新投递会在后面
    # 新建投递并自动取消归档回到人才库；完全无变化的重复投递在 ensure_person 之后按
    # “未变化”跳过、继续保持归档。
    prior_doc: dict | None = None
    orphan_doc = False
    if db.exists_hash(conn, digest):
        prior_doc = _find_doc_by_hash(conn, digest)
        prev_cand = (db.get_candidate(conn, prior_doc["candidate_id"])
                     if prior_doc and prior_doc.get("candidate_id") else None)
        # 孤儿文档：`candidate_id` 为空（以前作为“未挂人附件”原样归档的
        # other 文档）或指向已不存在的候选人。它并不代表“这个人已经入过库”——
        # 如果按 skipped_dup 直接跳过，这一次真正以简历投递的同内容原件就会
        # 连同候选人一起被永远吞掉（0 容忍数据丢失）。必须重新解析/补挂。
        orphan_doc = bool(prior_doc and prev_cand is None)
        if not orphan_doc and not (prev_cand and prev_cand.get("archived_at")):
            # 原件被手工删了/被杀软隔离：重复判定不能只看库里的哈希，
            # 否则一次次 skipped_dup，原件永远不补回来。
            from .paths import lp_isfile as _lp_isfile
            _prior_path = (prior_doc or {}).get("archived_path") or ""
            if prior_doc and _prior_path and not _lp_isfile(_prior_path):
                try:
                    _payload = data
                    if _payload is None and local_path:
                        from .paths import lp_open as _lp_open
                        with _lp_open(local_path, "rb") as _fh:
                            _payload = _fh.read()
                    if _payload is not None:
                        _new_path, _new_size = archive_file(cfg, filename, _payload)
                        conn.execute(
                            "UPDATE documents SET archived_path=?, size=? WHERE id=?",
                            (_new_path, _new_size, prior_doc["id"]))
                        conn.commit()
                        prior_doc["archived_path"] = _new_path
                        result["notes"].append("原原件已不在磁盘上，本次已补回归档")
                except Exception as _exc:                    # noqa: BLE001
                    result["notes"].append(
                        f"原件缺失且补回失败：{type(_exc).__name__}: {_exc}")
            result["status"] = "skipped_dup"
            result["notes"].append("同一份简历已入库（SHA256 相同），本次不重复导入")
            if prior_doc:
                # 重复的这份原件虽然不落盘，但库里已有一份：把它的附件编号带出去，
                # 界面才能在"逐份明细"里直接预览/下载（否则 HR 只能看到文件名）
                result["document_id"] = prior_doc["id"]
                # 同一封邮件里的其他附件要挂到这个已有档案下；否则重复收取时
                # 补充材料会因为拿不到 candidate_id 而变成"未挂人"。
                result["candidate_id"] = prior_doc.get("candidate_id")
                # 即使原件完全相同、没有新建文档，这次投递本身也是"最近一次收到简历"。
                # 列表按 `last_active_at` 排序，这里必须刷新；否则 HR 刚收到的重复简历
                # 仍沉在旧位置，看起来像没收进来。
                if prior_doc.get("candidate_id"):
                    db.update_candidate(conn, prior_doc["candidate_id"],
                                        last_active_at=db.now())
                    # 同一份简历只保留一份原件，但**每一次投递时间**要可追溯
                    _record_submission_event(
                        conn, candidate_id=prior_doc.get("candidate_id"),
                        application_id=prior_doc.get("application_id"),
                        document_id=prior_doc.get("id"), file_hash=digest,
                        file_name=filename, channel=channel, submitted_at=applied_at,
                        source_message_id=source_message_id, duplicate=True,
                        note="同一份简历重复投递（SHA256 相同），未重复落盘",
                    )
            db.add_audit(conn, "document", digest[:16], "duplicate_skipped", "",
                         f"重复投递的附件 {filename} 未重复落盘（原件已在库）",
                         "system", "system")
            return result
        if orphan_doc:
            result["notes"].append(
                "同一份原件此前归档但未挂到任何候选人，本次重新解析并补挂建档")
        else:
            result["notes"].append(
                "该人此前已归档，本次投递复用既有原件（不重复落盘）")

    if prior_doc is not None:
        archived = prior_doc.get("archived_path") or ""
        size = prior_doc.get("size") or 0
        if orphan_doc:
            # 孤儿原件之前可能只是作为 other 附件原样归档（raw_text 为空、
            # parse_ok=NULL），必须按简历重新解析，不能复用旧的“未解析”状态。
            from .paths import lp_isfile as _lp_isfile_o
            if not (archived and _lp_isfile_o(archived)):
                try:
                    _payload = data
                    if _payload is None and local_path:
                        from .paths import lp_open as _lp_open_o
                        with _lp_open_o(local_path, "rb") as _fho:
                            _payload = _fho.read()
                    if _payload is not None:
                        archived, size = archive_file(cfg, filename, _payload)
                        result["notes"].append("孤儿原件磁盘文件缺失，本次已重新归档")
                except Exception as _exc:                    # noqa: BLE001
                    result["notes"].append(
                        f"孤儿原件补回归档失败：{type(_exc).__name__}: {_exc}")
            if preparsed is not None:
                text, engine, ok = preparsed
                text = str(text or "")
                ok = bool(ok and text.strip())
            elif archived and _lp_isfile_o(archived):
                text, engine, ok = parse_mod.parse_file_ex(archived)
            else:
                text, engine, ok = "", "orphan_unavailable", False
        else:
            # 归档后重新投递：原件与原文都已在本库，直接复用——
            # **不重复落盘、不重复解析**（同一份文件再解析一次结果必然相同），
            # 同时保证新投递的档位/岗位建议仍按当前口径重算。
            text = prior_doc.get("raw_text") or ""
            engine = prior_doc.get("parse_engine") or "复用既有原件"
            ok = bool(prior_doc.get("parse_ok", 1))
        reuse_doc = True
    else:
        reuse_doc = False
        # —— 归档（**任何来源都要落一份到原件区**）——
        #
        # 早先的写法是「本地文件本身就是原件区」，直接拿扫描目录里的路径当 archived_path。
        # 那样一来，HR 只要清理或挪动一次来源目录，库里的「原件」就集体 404——
        # 而模块开头写的正是「原件区只增不改」。所以文件夹导入同样复制一份归档，
        # `file_path` 仍记原始出处（可追溯从哪来），`archived_path` 指向归档副本（可长期取用）。
        if data is not None:
            archived, size = archive_file(cfg, filename, data)
        elif local_path:
            from .paths import lp_open as _lp_open2
            with _lp_open2(local_path, "rb") as fh:
                payload = fh.read()
            archived, size = archive_file(cfg, filename, payload)
        else:
            archived, size = "", 0

        # —— 解析（失败不阻断）——
        # 邮件路径会先在 `_prepare_attachments()` 里解析一次并传进来，
        # 避免同一份图片被 OCR 两遍；文件夹导入等旧路径仍在这里解析。
        _parse_started = time.time()
        if preparsed is not None:
            text, engine, ok = preparsed
            text = str(text or "")
            ok = bool(ok and text.strip())
        else:
            text, engine, ok = parse_mod.parse_file_ex(archived)
        _LOG.info("简历解析完成", extra=log_fields(
            file=filename, engine=engine, ok=bool(ok), chars=len(text or ""),
            elapsed_ms=int((time.time() - _parse_started) * 1000)))
    if not ok:
        result["notes"].append(f"解析未成功（{engine}），已标『简历读不出』，原件保留")

    # 一次带模型的抽取作为**默认结果**（v1.23.3：原来这里抽一次、else 分支又抽一次，
    # 白花一次模型调用；且路由失败时会被规则结果覆盖）。
    # 复用同一份原件（归档后重投）时不再调模型抽取：文本/字段没有变化，
    # 只需按当前岗位规则重算，避免同一份简历反复消耗模型。
    cand = extract(text, jd, use_llm=use_llm and not reuse_doc,
                   llm_conf=llm_conf, filename=filename)

    # —— 归岗口径（v1.12）：**没有岗位名就问模型，问不出来就待指定** ——
    # 旧做法（v1.5–v1.11）：把每个在招岗位的 JD 各试算一遍、取分数最高者作「建议岗位」。
    # 为什么改掉：加权打分在 v1.12 被删（HR 反馈那是噪音），**没有分数就选不出"最高分"**，
    # 所有岗位并列后按 id 排序 → 等于随机归岗。现在改成：
    #   ① 文件名/邮件标题里有岗位名 → 上游已直接归岗（走不到这里）；
    #   ② 没有 → 请模型判断最像哪个在招岗位（一次调用）；
    #   ③ 模型也说不出 → 保持待指定、不出建议，由 HR 手动归岗。
    # 岗位本身仍然不落 `job_id`——系统只建议，HR 点「采纳」才真正归岗。
    route = (_route_by_open_jobs(conn, text, jd, filename=filename,
                                 prefer_text=((subject_meta or {}).get("fields") or {})
                                 .get("direction"),
                                 use_llm=use_llm and not reuse_doc,
                                 llm_conf=llm_conf)
             if job_id is None else None)
    if route and route.get("cand") is not None:
        # 画像用"胜出岗位"那一轮抽取的结果：技能清单里会包含该岗位 JD 写的词
        # （例如软件岗的 Java/Spring Boot），HR 点开档案看到的技能才与岗位对得上。
        cand = route["cand"]
        g = grade(cand, route["jd"] or jd)
    else:
        # 判不出岗位 / 无在招岗位 → **保留上面那次带模型的抽取结果**，不重抽、不覆盖。
    # 学历门槛判"最差档"的口径见 pipeline/tier.py（v1.24.15 起不再要求已归岗；
    # v1.29 起档位字母来自 config/tiers.json，当前硬门槛档是 C）。
        g = grade(cand, jd, job_confirmed=(job_id is not None))

    # —— 邮件主题 / 文件名里的结构化字段（v1.9）——
    # 业务方 2026-11-13：**个人信息以简历为准**。标题/文件名只补简历里缺失的字段，
    # 已有值一律不覆盖；岗位方向仍按标题归岗（见 `_route_by_open_jobs`）。
    # 技能与年限一律以正文+证据为准，标题不碰。
    if subject_meta:
        cand, _used = subject_meta_mod.apply_to_candidate(cand, subject_meta, raw_text=text)
        if _used:
            result["notes"].append("邮件标题/文件名补充了简历中缺失的 "
                                   + "、".join(_used))
        for _c in (cand.get("title_override_notes") or []):
            result["notes"].append(_c)

    # —— 专业归一（v1.11）：规则归不出来时，让模型在**学科目录**里选 ——
    # 模型只做"归一"（把"材化/材料成型"这类写法归到目录条目），打分仍走规则；
    # 归一后专业方向判定可能变化，所以**用归一结果重算一次**（纯规则，零成本）。
    # 模型不可用/归不出来时返回空，一切照旧。
    if use_llm and not reuse_doc:
        cand, major_note = _enrich_major(cand, text)
        if major_note:
            result["notes"].append(major_note)
            if route:
                # route["jd"] 可能是 None（岗位没填 JD/解析失败），必须回退默认尺子，
                # 否则 grade() 里 jd.get 直接 AttributeError，整封邮件入库失败。
                g = grade(cand, route["jd"] or jd)
            else:
                g = grade(cand, jd, job_confirmed=(job_id is not None))
            result["tier"] = g["tier_suggested"]
            result["score"] = g["score"]

    if not ok:
        # **解析失败**与**信息缺失**是两条线（v1.24.9 拆分）：
        # 这里是"原文根本读不出来"，走 parse_failed；needs_review 留给
        # "读出来了但姓名/年限/技能没抽到"。过去两者共用一个字段，
        # 界面上只能统称"待人工判读"，HR 不知道该补字段还是修文件。
        g["parse_failed"] = True
        g["risks"] = list(g.get("risks") or []) + ["原文未能解析，需人工查看附件原件"]
    result["name"] = cand.get("name")
    result["tier"] = g["tier_suggested"]
    result["score"] = g["score"]
    # v6.6.22：明细/日志里能直接看到本份简历走的是模型还是规则，
    # 不用再去 applications 表反查；规则降级时这里就是 heuristic。
    result["extract_mode"] = cand.get("extract_mode")
    result["confidence"] = cand.get("confidence")
    # v1.24.9：详情行也带上parse_failed，上层统计用**字段**判断，
    # 不再靠匹配 notes 里的文案（文案一改统计就静默归零，这个坑踩过）。
    result["parse_failed"] = bool(g.get("parse_failed"))
    if route:
        result["suggested_job"] = {"job_id": route["id"] if route["usable"] else None,
                                   "title": route["title"],
                                   "reason": route.get("why") or "",
                                   "tier_suggested": route.get("tier_suggested"),
                                   "considered": route["considered"]}
        result["notes"].append(
            f"未归岗：文件名/邮件标题里没有岗位名（关键词匹不到），"
            + (f"已请模型判断，最像「{route['title']}」"
               + (f"（依据：{route['why']}）" if route.get("why") else "")
               + "，待 HR 采纳"
               if route["usable"] else
               f"模型也未判断出对应岗位（在招 {route['considered']} 个），"
               "保持待指定、不出建议——硬凑一个岗位比不推荐更糟"))

    # —— 第三层去重：内容层（人）——
    cid, is_new, hint = ensure_person(conn, cand, channel, text, doc_digest=digest)
    if hint.get("suspect"):
        result["notes"].append(hint["reason"])

    # 该档案此前是否已归档：归档后收到**新的简历/新的邮件**才新建投递并自动
    # 取消归档回到人才库；完全相同的重复投递（同一份简历、又不是新邮件）不新建
    # 投递、继续保持归档。未归档的人始终沿用原投递（2026-11-13 口径）。
    _row = db.get_candidate(conn, cid) or {}
    was_archived = bool(_row.get("archived_at"))
    if was_archived:
        _new_resume = not reuse_doc          # 文件哈希不同 = 简历有变化
        _prior_msg = str((prior_doc or {}).get("source_message_id") or "").strip()
        _new_msg = str(source_message_id or "").strip()
        _new_mail = bool(_new_msg and _new_msg != _prior_msg)
        if not (_new_resume or _new_mail):
            # 已归档 + 同一份简历 + 不是新邮件：无变化，不新建投递、不恢复归档
            result["status"] = "skipped_dup"
            result["candidate_id"] = cid
            if prior_doc:
                result["document_id"] = prior_doc["id"]
            result["archived_remains"] = True
            result["notes"].append(
                "该人此前已归档；本次简历与既有原件相同且没有新邮件，"
                "未新建投递，档案仍保持归档")
            db.add_audit(conn, "document", digest[:16], "duplicate_skipped", "",
                         f"归档档案重复投递（无变化）：{filename} 未新建投递",
                         "system", "system")
            return result

    # 专业归一结果落到候选人行（v1.11）：重算、重开应用、卡片展示都要用，
    # 不能只留在本次内存里的画像上。
    if cand.get("major_canonical"):
        db.update_candidate(conn, cid,
                            major_canonical=cand["major_canonical"],
                            major_via=cand.get("major_via") or "规则")
    # v1.17：奖学金/荣誉/论文/专利（规则抽取 + 原文片段）。只在有内容时写库，
    # 免得每次导入都把空数组刷进 honors_json。
    # v1.18：优先用**模型那次分析**里已经抽好的荣誉（，
    # 每条都过了"证据必须逐字在原文里"的校验）；拿不到才退回规则抽取。
    try:
        _hon = cand.get("honors") or extract_honors(text)
        if not isinstance(_hon, list):
            _hon = extract_honors(text)
    except Exception as exc:                                # noqa: BLE001
        _hon = []
        print(f"[ingest] 荣誉抽取失败（不影响入库）：{type(exc).__name__}: {exc}",
              file=sys.stderr)
    if _hon:
        import json as _json
        db.update_candidate(conn, cid,
                            honors_json=_json.dumps(_hon, ensure_ascii=False))
        result["notes"].append(f"识别到荣誉/论文/专利 {len(_hon)} 项")
    # v5.1.1：资格类证书（中级职称/PMP/注册安全工程师…）。抽取器早已有这份数据，
    # 但过去没有落库，导致档案和助手都看不到。有内容才写，避免把空数组刷进库。
    _certs = [str(x).strip() for x in (cand.get("certificates") or []) if str(x).strip()]
    if _certs:
        import json as _json
        db.update_candidate(conn, cid,
                            certificates_json=_json.dumps(_certs, ensure_ascii=False))
        result["notes"].append("识别到证书：" + "、".join(_certs[:8]))

    # v1.27.1：四六级由模型判定，但它给的档位/证据没通过原文自证时已退回规则值 ——
    # 这种情况必须留痕，否则 HR 看到的其实是规则值却以为是模型判的（不留静默降级）。
    if "cet" in (cand.get("unverified_fields") or []):
        result["notes"].append("英语四六级的模型判定未能在简历原文中核实，已改按原文抽取")

    if is_new:
        apply_tags(conn, cid, cand, channel, text)
    skill_stat = persist_skills(conn, cid, cand, None)
    if skill_stat["unverified"]:
        result["notes"].append(f"{skill_stat['unverified']} 项技能未能在原文定位证据，未计入命中")

    # —— 投递：同一个人（未归档）始终沿用最近一条投递，不再新建投递 ——
    # 业务方 2026-11-13：只要身份命中同一个人，不论换了岗位、隔了多久，
    # 后续简历都作为该投递的新版本附件；个人信息始终按最新简历刷新。
    # 例外：**已归档的人收到新简历/新邮件**要新建一条投递（上面已把无变化的
    # 重复投递提前跳过）；旧投递与附件保留，档案自动取消归档回到人才库。
    existing = None if was_archived else db.latest_application(conn, cid)

    if existing:
        # 既有投递没有岗位（v0.1 迁移数据）时回填，避免同一个人长期挂着"未指定岗位"的投递
        if existing.get("job_id") is None and job_id is not None:
            conn.execute("UPDATE applications SET job_id = ?, updated_at = ? WHERE id = ?",
                         (job_id, db.now(), existing["id"]))
            conn.commit()
            db.add_audit(conn, "application", str(existing["id"]), "job_bound",
                         "岗位未指定", f"按本次投递回填岗位 #{job_id}", "system", "system")
            existing = db.get_application(conn, existing["id"])
        elif job_id is not None and existing.get("job_id") not in (None, job_id):
            # 同一人只有一条投递：新简历若带的是另一个岗位，不自动改岗（避免
            # 悄悄把已有面试/阶段记录挪到别的岗位），只提示 HR 按需在档案里调整。
            result["notes"].append("本次简历带岗位信息，但同一人沿用原投递岗位；如需改岗请在档案里调整")

        # 仍「待指定」的投递：刷新建议岗位（新人新简历可能更匹配别的岗位，
        # 岗位表也可能新增/停用了岗位——建议是"当前在招岗位里的最适者"，本就不是定值）
        if route and existing.get("job_id") is None:
            # 建议岗位与**判断理由**一起落库：列表/卡片直接读库展示，不必每次现算
            # （现算一次 6-8 秒且烧 token，见 server 列表接口的说明）
            conn.execute("UPDATE applications SET suggested_job_id = ?, "
                         "suggested_job_reason = ?, updated_at = ? WHERE id = ?",
                         (route["id"] if route["usable"] else None,
                          (route.get("why") or None) if route["usable"] else None,
                          db.now(), existing["id"]))
            conn.commit()
            existing = db.get_application(conn, existing["id"])

        # 新版本简历的原文若与上一版不同，先清掉旧项目经历缓存；
        # 随后的 analyze_one 会按新原文重炼（否则会一直显示旧简历的项目）。
        _proj_reset = _reset_projects_cache_if_new_text(conn, cid, text)
        if orphan_doc and prior_doc is not None:
            # 不能走 insert_document：旧台账若还挂着已删除候选人的 id，
            # insert_document 的跨人保护会抛 ValueError 把本次入库打断。
            doc_id = prior_doc["id"]
        else:
            doc_id = db.insert_document(conn, {
                "file_hash": digest, "candidate_id": cid, "application_id": existing["id"],
                "file_name": filename, "file_path": local_path or archived, "archived_path": archived,
                "mime": parse_mod.mime_of(filename), "size": size, "received_at": applied_at,
                "source_message_id": source_message_id, "raw_text": text,
                "parse_engine": engine, "parse_ok": ok,
                # 送进模型前剔除了什么（隐私红线要可核查），落库供档案页展示
                "sensitive_found": json.dumps(cand.get("sensitive_found") or {},
                                              ensure_ascii=False),
            })
        if orphan_doc:
            # 命中同哈希旧行时 insert_document 不会更新字段（尤其 candidate_id
            # 仍为 NULL/旧值），必须显式把孤儿台账补改成简历并挂人。
            db.update_document(
                conn, doc_id, candidate_id=cid, application_id=existing["id"],
                kind="resume", file_name=filename, file_path=local_path or archived,
                archived_path=archived, mime=parse_mod.mime_of(filename), size=size,
                received_at=applied_at, source_message_id=source_message_id,
                raw_text=text, text_len=len(text or ""), parse_engine=engine,
                parse_ok=(1 if ok else 0),
                sensitive_found=json.dumps(cand.get("sensitive_found") or {},
                                           ensure_ascii=False))
            db.add_audit(conn, "document", str(doc_id), "orphan_adopted",
                         "未挂人原件",
                         f"同一份原件此前未挂候选人，本次补挂到 #{cid} 并作为简历版本",
                         "system", "system")
        # 让"当前简历"指针始终指向这一份最新版本；否则按岗位重算/导出仍会读旧版。
        conn.execute("UPDATE applications SET resume_doc_id = ?, updated_at = ? WHERE id = ?",
                     (doc_id, db.now(), existing["id"]))
        conn.commit()
        _record_submission_event(
            conn, candidate_id=cid, application_id=existing["id"], document_id=doc_id,
            file_hash=digest, file_name=filename, channel=channel,
            submitted_at=applied_at, source_message_id=source_message_id,
            duplicate=bool(reuse_doc),
            note=("未挂人原件补挂到既有投递" if orphan_doc else
                  ("归档后重新投递，复用同一份原件" if reuse_doc
                   else "新版本简历（内容与上一版不同）")),
        )
        updated_fields = _apply_resume_fields(conn, cid, cand, text)
        result["candidate_id"] = cid
        result["application_id"] = existing["id"]
        result["document_id"] = doc_id
        result["reused_document"] = bool(reuse_doc)
        if _proj_reset:
            result["notes"].append("新简历原文有变化，项目经历缓存已清空，分析阶段会重新提炼")
        if updated_fields:
            result["notes"].append("已按最新简历刷新档案：" + "、".join(
                db.AUDIT_FIELD_LABEL.get(k, k) for k in updated_fields))
        refreshed = _regrade_if_unconfirmed(conn, existing, g, cand)
        _fill_missing_gender(conn, cid, cand.get("gender"))
        if refreshed:
            result["status"] = "merged_version"
            result["notes"].append("同一人已有投递，本次作为新版本附件并刷新系统建议")
            db.add_audit(conn, "application", str(existing["id"]), "new_version",
                         f"档 {existing.get('tier_suggested')}",
                         f"新简历版本，系统建议更新为 {g['tier_suggested']}", "system", "system")
        else:
            result["status"] = "merged_version"
            result["notes"].append("同一人已有投递，新版本已归档；HR 已确认的档位未被覆盖")
            db.add_audit(conn, "application", str(existing["id"]), "new_version_archived",
                         existing.get("tier_final") or "",
                         "新简历版本已归档，保留 HR 已确认档位", "system", "system")
        return result

    app_id = db.insert_application(conn, {
        "candidate_id": cid, "job_id": job_id,
        "suggested_job_id": route["id"] if (route and route["usable"]) else None,
        "channel": channel,
        "applied_at": applied_at, "score": g["score"], "tier_suggested": g["tier_suggested"],
        "needs_review": g["needs_review"], "reasons": g["reasons"], "risks": g["risks"],
        "hit": g["hit"], "miss": g["miss"], "preferred_hit": g["preferred_hit"],
        "breakdown": g["breakdown"], "extract_mode": cand.get("extract_mode"),
        "confidence": cand.get("confidence"),
    })
    # 历史档案补投/归档后重新投递：同样要判断项目经历缓存是否过期。
    _proj_reset = _reset_projects_cache_if_new_text(conn, cid, text)
    if reuse_doc and prior_doc is not None:
        # 复用既有原件：`documents.file_hash` 是 UNIQUE，同一份文件只允许一条台账，
        # 因此不新建 document（磁盘上也确实只有一份文件），把已有附件挂到新投递上。
        doc_id = prior_doc["id"]
        if orphan_doc:
            # 孤儿台账（candidate_id 为空/指向已删候选人）要完整改成这份简历的台账：
            # 否则档案页/时间线/预览都找不到这份原件，原件区还会显示“未挂人”。
            db.update_document(
                conn, doc_id, candidate_id=cid, application_id=app_id, kind="resume",
                file_name=filename, file_path=local_path or archived,
                archived_path=archived, mime=parse_mod.mime_of(filename), size=size,
                received_at=applied_at, source_message_id=source_message_id,
                raw_text=text, text_len=len(text or ""), parse_engine=engine,
                parse_ok=(1 if ok else 0),
                sensitive_found=json.dumps(cand.get("sensitive_found") or {},
                                           ensure_ascii=False))
            db.add_audit(conn, "document", str(doc_id), "orphan_adopted",
                         "未挂人原件",
                         f"同一份原件此前未挂候选人，本次补挂到 #{cid} 并建档",
                         "system", "system")
        else:
            conn.execute("UPDATE documents SET application_id = ? WHERE id = ?",
                         (doc_id, app_id))
    else:
        doc_id = db.insert_document(conn, {
            "file_hash": digest, "candidate_id": cid, "application_id": app_id,
            "file_name": filename, "file_path": local_path or archived, "archived_path": archived,
            "mime": parse_mod.mime_of(filename), "size": size, "received_at": applied_at,
            "source_message_id": source_message_id, "raw_text": text,
            "parse_engine": engine, "parse_ok": ok,
            # 送进模型前剔除了什么（隐私红线要可核查），落库供档案页展示
            "sensitive_found": json.dumps(cand.get("sensitive_found") or {},
                                          ensure_ascii=False),
        })
    conn.execute("UPDATE applications SET resume_doc_id = ? WHERE id = ?", (doc_id, app_id))
    _record_submission_event(
        conn, candidate_id=cid, application_id=app_id, document_id=doc_id,
        file_hash=digest, file_name=filename, channel=channel,
        submitted_at=applied_at, source_message_id=source_message_id,
        duplicate=bool(reuse_doc),
        note=("未挂人原件补挂并首次建档" if orphan_doc else
              ("归档后重新投递，复用同一份原件" if reuse_doc else "首次投递/新投递")),
    )
    if not is_new:
        # 历史档案没有投递、或已归档后重新投递时，按最新简历刷新一次主档。
        _updated = _apply_resume_fields(conn, cid, cand, text)
        if _proj_reset:
            result["notes"].append("新简历原文有变化，项目经历缓存已清空，分析阶段会重新提炼")
        if _updated:
            result["notes"].append("已按最新简历刷新档案：" + "、".join(
                db.AUDIT_FIELD_LABEL.get(k, k) for k in _updated))
    if route and route["usable"]:
        conn.execute("UPDATE applications SET suggested_job_id = ?, "
                     "suggested_job_reason = ? WHERE id = ?",
                     (route["id"], route.get("why") or None, app_id))
    conn.commit()
    db.add_audit(conn, "application", str(app_id), "ingest", "",
                 f"入库，系统建议档位 {g['tier_suggested'] or '待分析'}"
                 + (f"，建议岗位「{route['title']}」#{route['id']}" if route
                    and route.get("usable") else ""),
                 "system", "system")

    # 归档后收到新简历/新邮件：同一档案新建投递，并**自动取消归档**回到人才库
    # （不重复建档：同一手机/邮箱保持一人一档，历史投递与原件全部保留）。
    if was_archived:
        _ts = db.now()
        _cur = conn.execute(
            "UPDATE candidates SET archived_at = NULL, last_active_at = ?, updated_at = ? "
            "WHERE id = ? AND COALESCE(archived_at,'') != ''", (_ts, _ts, cid))
        conn.commit()
        _restored = (_cur.rowcount or 0) == 1
        _why = "新简历" if not reuse_doc else "新邮件"
        db.add_audit(conn, "candidate", str(cid), "unarchive_on_reapply", "已归档",
                     f"归档状态下收到新投递 #{app_id}（{_why}），已新建投递"
                     + ("并自动取消归档" if _restored else "；档案已被其他操作取消归档"),
                     "system", "system")
        result["notes"].append(
            "该人此前已归档，本次为" + _why + "：已新建一条投递"
            + ("并自动取消归档，回到人才库（原投递与历史附件全部保留）"
               if _restored else "（档案已被其他操作取消归档）"))
        result["auto_unarchived"] = bool(_restored)

    result["status"] = "added"
    result["candidate_id"] = cid
    result["application_id"] = app_id
    # 明细里带上附件编号，界面这一行才能直接「预览 / 下载」原件
    result["document_id"] = doc_id
    result["reused_document"] = bool(reuse_doc)
    return result


def cleanup_stale_temp_dirs(max_age_hours: int = 24) -> int:
    """清理 6.0.2 遗留的简历临时目录（清理失败时会被留在系统临时目录）。

    只删超过 max_age_hours 的 `hragent-att-*` / `hra_doc_*`，避开正在处理的批次；
    删除失败（仍被占用）留待下次启动，不抛异常。
    """
    import glob
    import shutil
    import tempfile

    cutoff = time.time() - max(1, int(max_age_hours)) * 3600
    removed = 0
    root = tempfile.gettempdir()
    for pattern in ("hragent-att-*", "hra_doc_*"):
        for path in glob.glob(os.path.join(root, pattern)):
            try:
                if os.path.isdir(path) and os.path.getmtime(path) < cutoff:
                    shutil.rmtree(path, ignore_errors=True)
                    removed += 1
            except OSError:
                continue
    return removed


def _hash_path(path: str | None) -> str:
    if not path or not os.path.exists(path):
        # 返回空文件的哈希会让"文件在 glob 后消失"被误判为重复投递、串到
        # 别的 0 字节文档上；直接失败交给上层记 failed 更安全。
        raise FileNotFoundError(f"来源文件不存在：{path or '（空路径）'}")
    h = hashlib.sha256()
    from .paths import lp_open as _lp_open3
    with _lp_open3(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


# ============================================================
# 对外入口
# ============================================================


def _hr_edited_fields(conn, cid: int) -> set[str]:
    """HR 手动改过哪些字段（`audit_log.action='edit_fields'`）。

    重分析要保住这些值：HR 之所以手动改，就是因为抽取抽错了
    （姓名在图片里、学校写简称……）。让重分析把改对的冲掉，
    等于每重跑一次就毁一次人工成果。
    """
    try:
        rows = conn.execute(
            "SELECT before, after FROM audit_log WHERE entity='candidate' AND entity_id=? "
            "AND action='edit_fields'", (str(cid),)).fetchall()
    except Exception:                                         # noqa: BLE001
        return set()
    keys: set[str] = set()
    for r in rows:
        for part in f"{r[0] or ''}；{r[1] or ''}".split("；"):
            if "=" in part:
                keys.add(part.split("=", 1)[0].strip())
    # 审计里用的是中文标签，映射回字段名（必须覆盖全部可编辑字段，
    # 旧写法漏了毕业时间/在读状态/现单位等，HR 改过的值会被重分析冲掉）
    label2field = {v: k for k, v in db.AUDIT_FIELD_LABEL.items()}
    label2field.update({"电话": "phone_enc", "邮箱": "email_enc"})
    return {label2field.get(k, k) for k in keys if k}


def _apply_resume_fields(conn, cid: int, cand: dict, text: str) -> list[str]:
    """把**最新一份简历**的抽取结果写回候选人主档。

    业务口径（2026-11-13）：同一个人后续收到任何简历，都沿用同一条档案/投递，
    并且始终以最新简历为准刷新个人信息。这里只写有值的字段，避免一份缺字段的
    新简历把已有信息清空；HR 手工改过的字段仍然保留（`_hr_edited_fields`）。

    返回实际更新的字段名，供明细里如实展示。
    """
    hr_touched = _hr_edited_fields(conn, cid)
    edu_hist = cand.get("education_history") or []
    _rank = {"大专": 1, "本科": 2, "硕士": 3, "博士": 4}
    _valid = [x for x in edu_hist if isinstance(x, dict)
              and x.get("degree") in _rank and x.get("school")]
    _top = max(_valid, key=lambda x: _rank[x["degree"]]) if _valid else None
    _bachelor = next((x for x in _valid if x["degree"] == "本科"), None)
    want = {
        "name": cand.get("name"),
        # 模型没给最高学历时，用已通过证据校验的教育经历兜底；不凭空猜。
        "edu_level": cand.get("education") or (_top.get("degree") if _top else None),
        "school": cand.get("school") or (_top.get("school") if _top else None),
        "major": cand.get("major") or (_top.get("major") if _top else None),
        "years_exp": cand.get("years"),
        "gender": cand.get("gender"),
        "grad_date": freshness.find_grad_date(text),
        "in_school": 1 if freshness.find_in_school(text) else 0,
        "current_org": cand.get("current_org"),
        "cet": cand.get("cet"),
        "first_degree_school": (cand.get("first_degree_school")
                                or (_bachelor.get("school") if _bachelor else None)),
        "edu_history": (json.dumps(edu_hist, ensure_ascii=False) if edu_hist else None),
        "work_history_json": (json.dumps(cand.get("work_history"), ensure_ascii=False)
                              if cand.get("work_history") else None),
    }
    # 联系方式也要随最新简历刷新（v6.0.0 审查 B10）。原白名单漏了
    # phone_enc/email_enc/phone_bidx/email_bidx：同一人换了手机或邮箱再投，
    # 档案里仍是旧号码，新号码也不进盲索引，检索/去重都用不上。
    # 只在**值确实变化**时写（盲索引比对；AES-GCM 每次密文都不同，不能比密文），
    # HR 手工改过的联系方式继续保留。
    from .crypto import blind_index, encrypt
    from .identity import normalize_email, normalize_phone
    _contact = cand.get("contact") or {}
    _cur = db.get_candidate(conn, cid) or {}
    _ph = normalize_phone(_contact.get("phone"))
    _em = normalize_email(_contact.get("email"))
    if _ph and not ({"phone", "phone_enc"} & hr_touched):
        _pidx = blind_index(_ph)
        if _pidx and _pidx != (_cur.get("phone_bidx") or ""):
            want["phone_enc"] = encrypt(_ph)
            want["phone_bidx"] = _pidx
    if _em and not ({"email", "email_enc"} & hr_touched):
        _eidx = blind_index(_em)
        if _eidx and _eidx != (_cur.get("email_bidx") or ""):
            want["email_enc"] = encrypt(_em)
            want["email_bidx"] = _eidx
    upd: dict = {}
    for k, v in want.items():
        if v in (None, "", []):
            continue
        if k in hr_touched:
            continue
        upd[k] = v
    if upd:
        db.update_candidate(conn, cid, **upd)
        labels = "、".join(db.AUDIT_FIELD_LABEL.get(k, k) for k in sorted(upd))
        db.add_audit(conn, "candidate", str(cid), "resume_refresh", "",
                     f"最新简历自动刷新档案：{labels}", "system", "system")
    return sorted(upd)


def _reset_projects_cache_if_new_text(conn, cid: int, new_text: str) -> bool:
    """新简历原文变化时清空项目经历缓存，让后续 `analyze_one` 按新原文重炼。

    为什么需要（v6.0.1）：项目经历从 v5.0.1 起在入库自动分析阶段预提炼并缓存，
    `analyze_one` 只在 `projects_json IS NULL` 时调模型。但同一人的新版本简历
    走的是 `merged_version` 分支，原实现从不清理缓存 → HR 看到的一直是旧简历的
    项目经历，只有点「完整重新分析」才会刷新。

    **必须在插入新 document 之前调用**：本函数用"当前最新一份 document"作为旧原文，
    插入后它就会变成新原文，比较永远相等。
    原文为空（解析失败）时不清理，避免把还能用的旧摘要清掉又补不回来。
    """
    if not cid or not str(new_text or "").strip():
        return False
    row = conn.execute("SELECT projects_json FROM candidates WHERE id = ?", (cid,)).fetchone()
    if not row or row["projects_json"] is None:
        return False
    prev = conn.execute(
        "SELECT raw_text FROM documents WHERE candidate_id = ? ORDER BY id DESC LIMIT 1",
        (cid,)).fetchone()
    prev_text = str(prev["raw_text"] or "") if prev else ""
    if prev_text == str(new_text):
        return False
    db.update_candidate(conn, cid, projects_json=None)
    db.add_audit(conn, "candidate", str(cid), "projects_cache_reset", "",
                 "新简历原文有变化，已清空旧项目经历缓存（等待重新提炼）",
                 "system", "system")
    return True


def reanalyze_full(conn, cfg: dict, jd_default: dict, tiers: dict, candidate_id: int, *,
                   use_llm: bool = True, llm_conf: dict | None = None,
                   wlock: threading.RLock | None = None) -> dict:
    """把一份已有档案按当前配置**完整重跑**一遍（不产生新投递）。

    返回 {ok, steps[], changes{}, kept_hr[], error?}，供界面如实展示每一步做了什么。

    `wlock`（v1.24.8）：批量重跑并发时传入共享连接的写锁。这里各处写入分散，
    逐段加锁改动大且易漏；改为用一把 RLock 把每个**写段**包住，读与模型调用
    仍不持锁。不传就是单线程用法，行为不变。
    """
    lk = wlock or threading.RLock()
    from .pipeline import parse as parse_mod
    from .pipeline.tier import grade

    steps: list[str] = []
    # ----读也必须持锁（v1.24.8 补）----
    # 踩过的坑：最初只给"写段"加锁，读段留在锁外，结果并发照样炸
    # `sqlite3.InterfaceError: bad parameter or other API misuse`，
    # 堆栈落在 db.candidate_detail 里的 conn.execute(...).fetchall()。
    #
    # 为什么读也要锁：**共享的是同一条连接**，而 Connection 上的游标是
    # 连接级共享状态——多个线程各自 execute 后交替 fetch，sqlite3 判定为
    # API 误用。**这跟事务隔离无关，是连接对象的线程安全问题。**
    # 注意：这不损失并发——读段是毫秒级查询，耗时的模型调用在锁外。
    with lk:
        d = db.candidate_detail(conn, candidate_id)
        if not d:
            return {"ok": False, "error": "未找到该候选人"}
        # 只从简历附件里选，不能把成绩单/证书/作品集当成简历重解析。
        # `resume_documents` 已按 id 倒序（最新在前）；老调用方没有这个键时再退回全量。
        docs = d.get("resume_documents") or d.get("documents") or []
        apps = d.get("applications") or []
        app_row = apps[0] if apps else {}
        app_id = app_row.get("id") or 0

    # ---- ① 找到磁盘上的原件并重新解析 ----
    doc = None
    src_path = ""
    for x in docs:
        for key in ("archived_path", "file_path"):
            p = x.get(key) or ""
            if p and os.path.exists(p):
                doc, src_path = x, p
                break
        if doc:
            break
    if not doc:
        return {"ok": False,
                "error": "原件不在磁盘上，无法完整重新分析；请重新导入这份简历"}

    text, engine, ok = parse_mod.parse_file_ex(src_path)
    if not ok or not (text or "").strip():
        return {"ok": False,
                "error": f"原件重新解析失败（{engine}），未改动任何数据"}
    steps.append(f"重新解析原件（{engine}，{len(text)} 字）")

    # ---- ② 归岗口径：已归岗沿用该岗位（不擅自换岗），未归岗才问模型 ----
    with lk:                                    # 读段持锁（同上：共享连接必须）
        jd_used, job_meta = db.resolve_candidate_job(conn, d)
    route = None
    if not jd_used:
        route = _route_by_open_jobs(conn, text, jd_default, filename=doc.get("file_name"),
                                    use_llm=use_llm, llm_conf=llm_conf)
        if route and route.get("cand") is not None:
            jd_used = route.get("jd") or jd_default
            steps.append(f"模型建议岗位：{route.get('title') or '—'}"
                         + ("（已采纳为建议）" if route.get("usable") else ""))
        else:
            jd_used = jd_default
            if route:
                steps.append("未归岗：模型也没判断出对应岗位，保持待指定")
    else:
        steps.append(f"沿用已归岗岗位：{job_meta.get('job_title') or job_meta.get('source')}")

    # ---- ③ 重新抽取字段（模型）----
    cand = extract(text, jd_used, use_llm=use_llm, llm_conf=llm_conf,
                   filename=doc.get("file_name"))
    steps.append(f"重新抽取字段（{cand.get('extract_mode')}）")
    # 毕业时间与"在读"由**原文**重算（extract 不产出这两个；不补的话下面 want
    # 取到 None 会把已算好的值冲掉）。与入库时（ensure_person）同一口径。
    cand["grad_date"] = freshness.find_grad_date(text)
    cand["in_school"] = 1 if freshness.find_in_school(text) else 0

    # ---- ④ 写回字段：保住 HR 人工更正过的 ----
    kept_hr: list[str] = []
    hr_touched = _hr_edited_fields(conn, candidate_id)
    want = {"name": cand.get("name"), "edu_level": cand.get("education"),
            "school": cand.get("school"), "major": cand.get("major"),
            "years_exp": cand.get("years"), "gender": cand.get("gender"),
            "grad_date": cand.get("grad_date"), "current_org": cand.get("current_org"),
            # v1.29.4：在读状态一起重算（换了份没写"至今"的简历不能还挂着在读）
            "in_school": cand.get("in_school"),
            # v1.27：四六级一起重算。漏掉的后果很隐蔽 —— 首次入库抽到了、
            # 换了一份没写四六级的简历后重新分析就会静默清空，HR 筛六级时人不见了。
            "cet": cand.get("cet"),
            # v1.29：第一学历同理一起重算（同一个坑）
            "first_degree_school": cand.get("first_degree_school"),
            # v1.29.2：完整学历院校经历同样重算（换了一份没写教育经历的简历就会空）
            "edu_history": (json.dumps(_eh or [], ensure_ascii=False)
                            if (_eh := cand.get("education_history")) else None),
            "work_history_json": (json.dumps(_wh2 or [], ensure_ascii=False)
                                  if (_wh2 := cand.get("work_history")) else None)}
    changes: dict[str, list] = {}
    upd: dict = {}
    for k, v in want.items():
        cur = d.get(k)
        if v in (None, "", []) or v == cur:
            continue
        if k in hr_touched:
            kept_hr.append(k)
            continue
        upd[k] = v
        changes[k] = [cur, v]
    if upd:
        with lk:                                # 写段持锁（v1.24.8）
            db.update_candidate(conn, candidate_id, **upd)
        steps.append("更新字段：" + "、".join(db.AUDIT_FIELD_LABEL.get(k, k) for k in upd))
    if kept_hr:
        steps.append("保留人工更正：" + "、".join(db.AUDIT_FIELD_LABEL.get(k, k) for k in kept_hr))
    _certs = [str(x).strip() for x in (cand.get("certificates") or []) if str(x).strip()]
    if _certs:
        with lk:
            db.update_candidate(conn, candidate_id,
                                certificates_json=json.dumps(_certs, ensure_ascii=False))
        steps.append("更新证书：" + "、".join(_certs[:6]))

    # ---- ⑤ 重挂技能（新抽取到技能才重建，避免模型挂了把旧技能清空）----
    sk = cand.get("skill_detail") or []
    if sk:
        with lk:                                # 写段持锁（v1.24.8）
            conn.execute("DELETE FROM candidate_skills WHERE candidate_id=?", (candidate_id,))
            persist_skills(conn, candidate_id, cand, doc.get("id"))
            conn.commit()
        steps.append(f"重建技能：{len(sk)} 项（含未核验）")

    # ---- ⑥ 重判档（只写建议档，绝不动 HR 定档与阶段）----
    g = grade(cand, jd_used, job_confirmed=bool(app_row.get("job_id")))
    # ⚠️ v2.0.1：`grade()` 在"学历门槛之外"已经**不再产出档位**（返回 None）——
    # 三档制下 A/B/C 由模型定，规则只负责学历门槛那条硬规则。
    # 而这里原来无条件把 `g.get("tier_suggested")` 写回去，等于**先抹成空**，
    # 全靠下面第 ⑧ 步模型成功返回才补回来；模型超时/不可用就永久留空。
    # 实测：副本上重跑张思瑞，档位由 C 变成 None。所以规则没给档时**保留原值**。
    _keep_tier = g.get("tier_suggested") or app_row.get("tier_suggested")
    if app_id:
        with lk:                                # 写段持锁（v1.24.8）
            conn.execute(
                """UPDATE applications SET score=?, tier_suggested=?, extract_mode=?,
                       confidence=?, needs_review=?,
                       reasons=?, risks=?, hits=?, miss=?, preferred_hit=?, breakdown=?,
                       suggested_job_id=COALESCE(?, suggested_job_id),
                       suggested_job_reason=COALESCE(?, suggested_job_reason),
                       updated_at=? WHERE id=?""",
                (g.get("score"), _keep_tier, cand.get("extract_mode"),
                 cand.get("confidence"), 1 if g.get("needs_review") else 0,
                 json.dumps(g.get("reasons") or [], ensure_ascii=False),
                 json.dumps(g.get("risks") or [], ensure_ascii=False),
                 json.dumps(g.get("hit") or [], ensure_ascii=False),
                 json.dumps(g.get("miss") or [], ensure_ascii=False),
                 json.dumps(g.get("preferred_hit") or [], ensure_ascii=False),
                 json.dumps(g.get("breakdown") or [], ensure_ascii=False),
                 (route.get("id") if (route and route.get("usable")) else None),
                 (route.get("why") if route else None),
                 db.now(), app_id))
            conn.commit()
        steps.append(f"重算建议档：{g.get('tier_suggested') or '—（规则不产档，保留原值）'}")

    # ---- ⑦ 附件台账补清洗记录与解析引擎 ----
    if doc:
        with lk:                                # 写段持锁（v1.24.8）
            conn.execute("UPDATE documents SET sensitive_found=?, parse_engine=?, "
                         "parse_ok=1, raw_text=?, text_len=? WHERE id=?",
                         (json.dumps(cand.get("sensitive_found") or {}, ensure_ascii=False),
                          engine, text, len(text), doc.get("id")))
            conn.commit()

    # ---- ⑧ 重算分析结论（画像 + 建议档同步）----
    # 原件已重新解析：旧的项目经历摘要可能来自上一版简历，先清缓存，
    # 让 analyze_one 在下面按新原文重炼（它只在 projects_json 为 NULL 时调模型）。
    with lk:
        db.update_candidate(conn, candidate_id, projects_json=None)
    analyze_one(conn, candidate_id, app_id, source="manual_reanalyze", wlock=lk,
                job_id=(app_row.get("job_id") or None))
    steps.append("重算系统自动分析（含项目经历）")

    with lk:                                    # 审计也是写，v1.24.8
        def _fmt_value(v):
            return '（空）' if v in (None, '') else v
        db.add_audit(conn, "candidate", str(candidate_id), "reanalyze_full",
                     "；".join(f"{db.AUDIT_FIELD_LABEL.get(k, k)}={_fmt_value(v[0])}"
                               for k, v in changes.items()) or "（字段无变化）",
                     "；".join(f"{db.AUDIT_FIELD_LABEL.get(k, k)}={_fmt_value(v[1])}"
                               for k, v in changes.items()) or "（字段无变化）",
                     "hr", "hr")
    return {"ok": True, "steps": steps, "changes": changes, "kept_hr": kept_hr,
            "extract_mode": cand.get("extract_mode"),
            "tier_suggested": g.get("tier_suggested"), "job": job_meta}



def _prepare_attachments(atts: list[dict]) -> list[dict]:
    """先把每份附件解析一次，供“选哪份是简历”和后续入库复用。

    为什么不能只看文件名：`技术研发岗-硕士-西安科技大学-电子信息-淡永康-男.pdf`
    不含“简历”二字，而 `CD389237_CODE5705....png` 可能是一张身份证照片。
    只有读内容，才能把真简历和补充材料分开。

    解析结果挂在 `_text / _engine / _ok`：
    - `ingest_one()` 用 `preparsed=` 复用，避免选中简历后再次 OCR；
    - `_save_other_attachments()` 直接落库，其他图片也因此“可读取”。

    解析失败不抛出：某一份附件坏了，不能拖垮整封邮件。
    """
    import tempfile

    mime_ext = {
        "application/pdf": ".pdf",
        "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png",
        "image/webp": ".webp", "image/bmp": ".bmp", "image/tiff": ".tif",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    }
    out: list[dict] = []
    # Windows 上解析器/杀毒/索引器可能还短暂占用临时文件；TemporaryDirectory
    # 在退出时清理失败会抛 PermissionError，把**整批收取**打断（现场两次）。
    # 清理失败只留下临时目录，不能影响入库结果。
    with tempfile.TemporaryDirectory(prefix="hragent-att-",
                                     ignore_cleanup_errors=True) as td:
        for i, att in enumerate(atts or []):
            item = dict(att)
            name = str(item.get("filename") or f"attachment-{i}")
            ext = os.path.splitext(name)[1].lower()
            if ext not in parse_mod.SUPPORTED:
                ext = mime_ext.get(str(item.get("mime") or "").lower(), "")
            path = os.path.join(td, f"{i}{ext}")
            data = item.get("data") or b""
            _t0 = time.time()
            _LOG.info("附件预解析开始", extra=log_fields(
                file=name, bytes=len(data), ext=ext or "(未知)"))
            try:
                with open(path, "wb") as fh:
                    fh.write(data)
                text, engine, ok = parse_mod.parse_file_ex(path)
            except Exception as exc:                          # noqa: BLE001
                text, engine, ok = "", f"preparse_failed:{type(exc).__name__}", False
                _LOG.exception("附件预解析异常", extra=log_fields(
                    file=name, bytes=len(data),
                    elapsed_ms=int((time.time() - _t0) * 1000)))
            item["_text"] = str(text or "")
            item["_engine"] = str(engine or "")
            item["_ok"] = bool(ok and item["_text"].strip())
            _LOG.info("附件预解析完成", extra=log_fields(
                file=name, bytes=len(data), engine=item["_engine"],
                ok=item["_ok"], chars=len(item["_text"]),
                elapsed_ms=int((time.time() - _t0) * 1000)))
            out.append(item)
    return out


def _save_other_attachments(conn, cfg: dict, atts: list[dict],
                            candidate_id: int | None, message_id: str | None,
                            received_at: str | None = None) -> dict:
    """归档**非简历附件**（v1.27）。返回 `{"saved": [...], "failed": [...]}`。

    做的事：按内容哈希落一份到原件区 + 写一条 `documents(kind='other')` 台账。
    刻意**不做**的事：不解析、不建档、不参与任何评分与去重判断。

    幂等：`documents.file_hash` 是 UNIQUE，重复收取同一份作品集只留一条台账、
    磁盘上也只有一份（`archive_file` 按内容哈希命名）。

    `candidate_id` 为 None 时照样归档 —— 本封邮件没有可归属的简历（比如简历本身
    被白名单过滤掉了），此时台账的 candidate_id 为空，"完整档案"里看不到，
    但原件仍在库里且可按 `source_message_id` 追溯。**宁可暂存也不丢件**。

    ⚠️ 归档失败不再静默 `continue`：每个失败都带回文件名+原因，调用方据此
    保持邮件未处理并重试（死信机制兜底），否则 HR 永远不知道少了哪份材料。
    """
    from .paths import lp_exists
    saved: list[str] = []
    failed: list[dict] = []
    reused: list[dict] = []
    for att in atts or []:
        name = att.get("filename") or "attachment"
        data = att.get("data")
        if not data:
            failed.append({"filename": name, "error": "附件内容为空"})
            continue
        try:
            digest = sha256_bytes(data)
            # **先查已有哈希再落盘**：同一份材料换个文件名再投，不应该在
            # 原件区留下第二份“无台账野文件”。命中已有台账时直接复用路径；
            # 跨候选人/未挂人也在这一步判断，避免先写文件再报冲突。
            _existing = conn.execute(
                "SELECT id, candidate_id, archived_path "
                "FROM documents WHERE file_hash = ?", (digest,)).fetchone()
            if _existing and _existing["archived_path"] \
                    and lp_exists(_existing["archived_path"]):
                _ecid = _existing["candidate_id"]
                if (_ecid is not None and candidate_id is not None
                        and int(_ecid) != int(candidate_id)):
                    # 旧台账挂着已删除的候选人 id 时，应视为孤儿台账并可补挂
                    if db.get_candidate(conn, int(_ecid)) is None:
                        conn.execute(
                            "UPDATE documents SET candidate_id = ? WHERE id = ?",
                            (candidate_id, _existing["id"]))
                        conn.commit()
                        saved.append(name)
                        continue
                    reused.append({
                        "filename": name,
                        "note": f"同一份文件已归档到候选人 #{_ecid}",
                    })
                    continue
                if _ecid is None and candidate_id is not None:
                    conn.execute(
                        "UPDATE documents SET candidate_id = ? "
                        "WHERE id = ? AND candidate_id IS NULL",
                        (candidate_id, _existing["id"]))
                    conn.commit()
                saved.append(name)
                continue
            archived, size = archive_file(cfg, name, data)
            if _existing:
                # 旧台账原件已丢失：**先修复旧台账路径再 insert**。
                # 否则跨候选人同哈希时 insert_document 抛 ValueError 被当
                # “reused”吞掉，新文件成野文件、旧候选人依旧 404。
                conn.execute(
                    "UPDATE documents SET archived_path = ?, size = ? WHERE id = ?",
                    (archived, size, _existing["id"]))
                conn.commit()
            # 邮件路径已经预解析过：图片在这里已经 OCR，文本一并落库。
            # 没有预解析的旧调用方保持原行为（raw_text 空、parse_ok=None），
            # 界面仍显示“未解析”，不会把“没尝试”误报成“解析失败”。
            text = str(att.get("_text") or "")
            engine = str(att.get("_engine") or "")
            prepared = "_ok" in att
            if prepared:
                ok = bool(att.get("_ok") and text.strip())
                if not engine:
                    engine = "ocr_empty" if not ok else "parsed"
            else:
                ok = None
                engine = att.get("_archive_note") or "非简历附件，未解析"
            _did = db.insert_document(conn, {
                "file_hash": digest, "candidate_id": candidate_id,
                "application_id": None,
                "file_name": name, "file_path": archived, "archived_path": archived,
                "mime": att.get("mime") or parse_mod.mime_of(name), "size": size,
                "received_at": received_at or db.now(),
                "source_message_id": message_id,
                "raw_text": text, "parse_engine": engine,
                "parse_ok": ok, "kind": "other",
            })
            if _existing:
                # 旧台账的原件已丢失：本次 archive_file 写出的新副本要回写到
                # 那条台账，否则文件成“无账野文件”，页面仍指向 404。
                conn.execute(
                    "UPDATE documents SET archived_path=?, size=?, "
                    "parse_engine=?, parse_ok=? WHERE id=?",
                    (archived, size, engine, ok, _existing["id"]))
                conn.commit()
            # 同一份文件先在“无简历邮件”里以 candidate_id=NULL 归档，后来
            # 又随某人的简历投递：insert_document 命中旧行直接返回，若不回填，
            # 这个人永远在档案里看不到这份材料。
            try:
                _row = conn.execute(
                    "SELECT candidate_id FROM documents WHERE id = ?", (_did,)).fetchone()
                if (_row and _row["candidate_id"] is None and candidate_id is not None):
                    conn.execute(
                        "UPDATE documents SET candidate_id = ? "
                        "WHERE id = ? AND candidate_id IS NULL",
                        (candidate_id, _did))
                    conn.commit()
            except Exception:                                # noqa: BLE001
                pass
            saved.append(name)
        except ValueError as exc:
            # 同一份内容已归档在**另一个候选人**名下（例如单位统一的证明模板）。
            # documents.file_hash 是全局唯一，不能再挂第二个人；这不是“归档失败”，
            # 更不能让整封邮件永远重试。如实记一条“已在原件库”即可。
            if "同一份文件已归档到候选人" in str(exc):
                reused.append({"filename": name, "note": str(exc)})
            else:
                failed.append({"filename": name,
                               "error": f"{type(exc).__name__}: {exc}"})
        except Exception as exc:                             # noqa: BLE001
            failed.append({"filename": name,
                           "error": f"{type(exc).__name__}: {exc}"})
    return {"saved": saved, "failed": failed, "reused": reused}


_SKIP_REASON_LABEL = {
    "extension_not_allowed": "格式不在白名单，按原件归档（未解析）",
    "oversize": "超过附件体积上限，未收取",
    "empty": "空附件，未收取",
    "decode_failed": "附件解码失败，未收取",
    "inline_image_ignored": "内嵌小图（签名/图标）未收取",
}
# 带字节的附件即使超过解析上限也会原样归档，说明文案不能写成“未收取”。
_ARCHIVE_SKIP_LABEL = dict(_SKIP_REASON_LABEL, oversize="超过附件体积上限，按原件归档（未解析）")


def _attachment_skip_meta(items: list[dict]) -> list[dict]:
    """给邮件台账的 JSON 清单：只留可展示字段，绝不把附件字节写进库。"""
    out: list[dict] = []
    for x in items or []:
        out.append({
            "filename": str(x.get("filename") or ""),
            "status": "skipped",
            "reason": str(x.get("reason") or ""),
            "label": _SKIP_REASON_LABEL.get(str(x.get("reason") or ""), "未收取"),
            "size": int(x.get("size") or 0),
            "mime": str(x.get("mime") or ""),
        })
    return out


def _mail_body_text(mail: dict) -> str:
    """邮件正文纯文本。优先 body_text；只有 HTML 时去标签、反转义。"""
    txt = str(mail.get("body_text") or "").strip()
    if not txt:
        raw = str(mail.get("body_html") or "")
        if raw:
            raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
            raw = re.sub(r"(?s)<[^>]+>", " ", raw)
            txt = _html.unescape(raw)
    txt = re.sub(r"[ \t\r\f\v]+", " ", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()[:30000]


def _mail_profile_text(mail: dict, meta: dict | None = None) -> str:
    """把主题/发件人/正文拼成一份可分析的“简历文本”。

    主题若按固定投递格式解析出字段（方向+学历+学校+专业+姓名+性别），
    额外写成「姓名：XX」这类独立行——否则姓名只出现在含“大学/硕士”的
    主题行里，会被 `subject_meta._name_evidence` 当成教育上下文而拒收。
    """
    subj = str(mail.get("subject") or "").strip()
    body = _mail_body_text(mail)
    _from = str(mail.get("from_addr") or "").strip()
    _when = str(mail.get("received_at") or "").strip()
    fields = (meta or {}).get("fields") or {}
    known = []
    for k, label in (("name", "姓名"), ("education", "学历"),
                     ("school", "毕业院校"), ("major", "专业"),
                     ("gender", "性别")):
        if fields.get(k):
            known.append(f"{label}：{fields[k]}")
    head = known + [
        f"邮件主题：{subj}" if subj else "",
        f"发件人：{_from}" if _from else "",
        f"收件时间：{_when}" if _when else "",
    ]
    return "\n".join(x for x in head if x) + "\n\n" + body


def _looks_like_application(subject: str, body: str, meta: dict) -> bool:
    """没有附件时，只有“看起来像投递”的邮件才按正文建档。

    不把通知、简报、系统告警也建成候选人：主题解析出姓名/方向，或正文同时出现
    “应聘/求职/简历”与“姓名/电话/邮箱/学校/专业”两类信号，才算投递。
    """
    fields = (meta or {}).get("fields") or {}
    if fields.get("name") or fields.get("direction"):
        return True
    text = f"{subject or ''}\n{body or ''}"
    intent = re.search(r"(应聘|求职|报名|投递|申请|简历)", text)
    info = re.search(r"(姓\s*名|电\s*话|手\s*机|邮\s*箱|毕业|学\s*校|专\s*业)", text)
    return bool(intent and info)


def _has_mail_identity(subject: str, body: str, meta: dict) -> bool:
    """至少能识别出一种身份信息，避免把“您好，我想应聘”建成一个空档案。"""
    fields = (meta or {}).get("fields") or {}
    if fields.get("name"):
        return True
    text = f"{subject or ''}\n{body or ''}"
    if re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text):
        return True
    if re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", text):
        return True
    if re.search(r"姓\s*名\s*[:：]\s*[一-龥A-Za-z]{2,}", text):
        return True
    return False


_RESUMEISH_LABEL_HINTS = ("简历", "resume", "cv", "求职信", "自荐信")
_RESUME_NAME_STOP = {
    "模板", "样本", "范例", "空白", "通用", "下载", "附件", "文档", "表格",
    "应聘者", "求职者", "个人简历", "个人信息", "招聘", "应聘", "求职",
}


def _resumeish_label(name: str) -> bool:
    """文件名/主题是否明确写着“简历”（不把普通的“应聘通知”算进来）。"""
    low = str(name or "").lower()
    return any(h in low for h in _RESUMEISH_LABEL_HINTS)


def _infer_name_from_label(text: str) -> str:
    """从“张三简历.pdf”“个人简历-李四.ofd”这类文件名/主题里取姓名。

    只在标题/文件名明确带“简历”类字样时使用；取不到就返回空，绝不硬猜。
    """
    s = str(text or "").strip()
    s = re.sub(r"\.(pdf|docx?|txt|md|wps|ofd|rtf|xlsx?|pptx?|zip|rar|7z|"
               r"png|jpe?g|webp|bmp|tiff?)$", "", s, flags=re.IGNORECASE)
    pats = (
        r"(?:个人|求职|应聘)?(?:简历|resume|cv)[\s_\-—:：]*([一-龥]{2,4})",
        r"([一-龥]{2,4})[\s_\-—:：]*(?:的)?(?:个人|求职|应聘)?(?:简历|resume|cv)",
        r"([一-龥]{2,4})[\s_\-—:：]*(?:求职|应聘)",
        r"(?:求职|应聘)[\s_\-—:：]*([一-龥]{2,4})",
    )
    for pat in pats:
        for m in re.finditer(pat, s, flags=re.IGNORECASE):
            nm = m.group(1)
            if nm in _RESUME_NAME_STOP:
                continue
            if any(w in nm for w in ("简历", "模板", "求职", "应聘", "个人", "信息", "招聘")):
                continue
            return nm
    return ""


def _fallback_resume_meta(meta: dict | None, subject: str,
                          names: list[str]) -> dict:
    """邮件主题没有解析出完整字段时，从附件文件名补齐字段（尤其姓名）。"""
    fields = dict((meta or {}).get("fields") or {})
    for nm in list(names or []) + [str(subject or "")]:
        try:
            _f = (subject_meta_mod.parse(nm).get("fields") or {})
        except Exception:                                    # noqa: BLE001
            _f = {}
        for k, v in _f.items():
            fields.setdefault(k, v)
    if not fields.get("name"):
        for src in list(names or []) + [str(subject or "")]:
            if _resumeish_label(src):
                _nm = _infer_name_from_label(src)
                if _nm:
                    fields["name"] = _nm
                    break
    return {"fields": fields,
            "note": (meta or {}).get("note") or "",
            "segments": (meta or {}).get("segments") or []}


def _meta_with_filename_name(meta: dict | None, filename: str) -> dict | None:
    """给单份/批量压缩包附件补一份带姓名的 meta（邮件主题缺姓名时用文件名补）。"""
    try:
        _fm = subject_meta_mod.parse(str(filename or ""))
    except Exception:                                        # noqa: BLE001
        _fm = {"fields": {}, "note": "", "segments": []}
    merged = dict((meta or {}).get("fields") or {})
    for k, v in (_fm.get("fields") or {}).items():
        merged.setdefault(k, v)
    if not merged.get("name") and _resumeish_label(filename):
        _nm = _infer_name_from_label(filename)
        if _nm:
            merged["name"] = _nm
    if not merged:
        return meta
    return {"fields": merged,
            "note": (meta or {}).get("note") or _fm.get("note") or "",
            "segments": (meta or {}).get("segments") or []}


def ingest_mails(mails: list[dict], cfg: dict, jd: dict, tiers: dict, db_path: str,
                 job_id: int | None = None, use_llm: bool = False,
                 llm_conf: dict | None = None, report: dict | None = None,
                 spawn: bool = True) -> dict:
    """邮件批次入库。

    归岗口径：**只看邮件标题**。标题里出现某个在招岗位名 → 该封简历归到那个岗位，
    并用该岗位自己的 JD 评分；标题里没有岗位名（或岗位已停用）→ 投递落「所属岗位待指定」，
    由 HR 事后在界面上指定。

    因此 `job_id` 参数**不参与归岗**（保留仅为兼容调用签名）：显式传一个岗位 id
    也不会让标题没写岗位名的简历自动挂上去 —— 否则一次误传就会把整批简历写错岗位。

    `report` / `spawn`（v1.29.4）：逐封调用时把一个**累积报表**传进来（计数与
    details 往它上面累加），并把 `spawn=False`（整批结束后由调用方挂一次分析）——
    避免"收一封分析一批"把进度和提示窗口搅乱。
    """
    conn = db.connect(db_path)
    if report is None:
        report = {"mails": 0, "attachments": 0, "added": 0, "merged_versions": 0,
                  "skipped_dup": 0, "failed": 0, "no_attachment": 0, "parse_failed": 0,
                  "routed": 0, "unassigned": 0, "from_mail_body": 0,
                  # v1.27：非简历附件计数（收到几个 / 归档成功几个）
                  "other_attachments": 0, "other_saved": 0, "other_failed": 0,
                  "other_reused": 0,
                  # 白名单外/超限/空附件：必须留下“哪份、为什么”的痕迹
                  "attachments_skipped": 0,
                  "details": []}
    report["mails"] = int(report.get("mails") or 0) + len(mails)
    _mail_ids: list[str] = []
    try:
        for mail in mails:
            # 每封邮件独立初始化：不能沿用上一封正文建档失败留下的 True。
            _body_failed = False
            mid = mail.get("message_id")
            prev = conn.execute("SELECT processed FROM email_messages WHERE message_id = ?",
                                (mid,)).fetchone()
            if prev and prev["processed"]:
                report["skipped_dup"] += 1
                continue

            # —— 邮件标题：① 归岗 ② 结构化字段 ——
            # 主题格式 `应聘方向+学历+学校+专业+姓名+性别`（单位招聘邮箱的固定投递格式）。
            # 归岗先用"岗位名出现在主题里"的强匹配；没命中再拿「应聘方向」段做弱匹配——
            # 方向常写成"材料工艺"这类与岗位名不完全一致的词。
            meta = subject_meta_mod.parse(mail.get("subject"))
            route_job_id, route_jd = db.match_job_by_subject(conn, mail.get("subject"))
            if not route_job_id and (meta["fields"].get("direction")):
                route_job_id, route_jd = db.match_job_by_direction(
                    conn, meta["fields"]["direction"])
            eff_job_id = route_job_id if route_job_id else None
            eff_jd = route_jd or jd
            if eff_job_id:
                report["routed"] += 1
            else:
                report["unassigned"] += 1

            atts = mail.get("attachments") or []
            _att_skipped = list(mail.get("attachments_skipped") or [])
            # 格式不在白名单的附件带原始字节，后面原样归档；
            # 超限/空/解码失败没有可用字节，只记原因。
            # 带字节的被拒附件（白名单外/超限/解码失败）一律原样归档：
            # 不解析也要保住原件，否则“收到了但没存”就是永久丢件。
            _skip_archive = [s for s in _att_skipped if s.get("data")]
            _skip_rejected = [s for s in _att_skipped if not s.get("data")]
            # 台账里的附件清单要等**实际归档结果**出来后再写，不能先写“已归档”。
            _manifest = _attachment_skip_meta(_skip_rejected)
            db.record_email(conn, {
                "message_id": mid, "uid": mail.get("uid"), "mailbox": mail.get("mailbox"),
                "uidvalidity": mail.get("uidvalidity"),
                "from_addr": mail.get("from_addr"), "subject": mail.get("subject"),
                "body_text": mail.get("body_text"), "body_html": mail.get("body_html"),
                "received_at": mail.get("received_at"),
                "has_attachment": bool(atts or _att_skipped),
                "attachment_count": len(atts) + len(_att_skipped),
                "error": mail.get("error"),
            })

            # ZIP 简历包：邮件只带 zip（或配置把 .zip 放进了白名单）时，
            # 安全解压出里面的简历按简历附件入库；zip 原件仍然留在
            # `_skip_archive` 里原样归档，不会丢。
            _zip_resume_mode = False
            _zip_notes: list[str] = []
            if atts:
                _keep_atts = []
                for _a in atts:
                    if (str(_a.get("filename") or "").lower().endswith(".zip")
                            and _a.get("data")):
                        _a["kind"] = "other"
                        _a.setdefault("reason", "extension_not_allowed")
                        _a["_archive_note"] = _SKIP_REASON_LABEL["extension_not_allowed"]
                        _skip_archive.append(_a)
                    else:
                        _keep_atts.append(_a)
                atts = _keep_atts
            if not atts and _skip_archive:
                _zip_atts = [s for s in _skip_archive
                             if str(s.get("filename") or "").lower().endswith(".zip")
                             and s.get("data")]
                if _zip_atts:
                    _zip_extracted, _zip_notes = _extract_email_zip_resumes(_zip_atts)
                    if _zip_extracted:
                        atts = _zip_extracted
                        _zip_resume_mode = True

            if not atts and not _skip_archive:
                if _skip_rejected:
                    # 有附件，但都被白名单/体积/解码挡下了：不能报“无附件”。
                    report["attachments_skipped"] = (
                        int(report.get("attachments_skipped") or 0) + len(_skip_rejected))
                    report["details"].append({
                        "file": mail.get("subject") or "（附件未收邮件）",
                        "status": "attachment_skipped",
                        "name": None,
                        "notes": [f"发件人：{mail.get('from_addr') or '未知'}"]
                                 + [f"{s.get('filename') or '（未命名）'}："
                                    f"{_SKIP_REASON_LABEL.get(s.get('reason'), '未收取')}"
                                    for s in _skip_rejected],
                    })
                if not _skip_rejected:
                    report["no_attachment"] += 1
                _body = _mail_body_text(mail)
                _subj = str(mail.get("subject") or "")
                _created = False
                # 没有附件 ≠ 没有投递信息。邮件标题/正文里常写着姓名、电话、
                # 学校、专业 —— 这类“正文投递”也建档，否则 HR 只看到“无附件”，
                # 人却永远进不了人才库。通知/简报不满足投递特征，不会误建。
                if (_looks_like_application(_subj, _body, meta)
                        and _has_mail_identity(_subj, _body, meta)):
                    _fname = re.sub(r'[\\/:*?"<>|]+', "_", _subj).strip()[:80]
                    _fname = (_fname or "无附件邮件") + ".txt"
                    _text = _mail_profile_text(mail, meta)
                    _body_failed = False
                    try:
                        _r = ingest_one(
                            conn, cfg, eff_jd, tiers, filename=_fname,
                            data=_text.encode("utf-8"), local_path=None,
                            channel="邮件正文",
                            applied_at=mail.get("received_at") or db.now(),
                            source_message_id=mid, job_id=eff_job_id,
                            use_llm=use_llm, llm_conf=llm_conf,
                            subject_meta=meta,
                            preparsed=(_text, "邮件正文", True))
                        if _r.get("status") in ("added", "merged_version"):
                            _created = True
                            report["from_mail_body"] = int(
                                report.get("from_mail_body") or 0) + 1
                            if _r["status"] == "added":
                                report["added"] += 1
                            else:
                                report["merged_versions"] += 1
                            _r.setdefault("notes", []).append(
                                "无简历附件：已按邮件主题与正文建档，建议 HR 复核")
                            report["details"].append(_r)
                        else:
                            report["skipped_dup"] += 1
                            report["details"].append(_r)
                            _created = True  # 已按正文处理过，不再重复记“无附件”
                    except Exception as exc:              # noqa: BLE001
                        report["failed"] += 1
                        _body_failed = True
                        report["details"].append({
                            "file": _subj or "（无附件邮件）",
                            "status": "failed",
                            "notes": [f"按邮件正文建档失败：{exc}"],
                        })
                if not _created:
                    # 让完成弹窗能列出"哪封邮件没有附件"，而不是只给一个数字。
                    report["details"].append({
                        "file": _subj or "（无附件邮件）",
                        "status": "no_attachment",
                        "name": None,
                        "notes": [f"发件人：{mail.get('from_addr') or '未知'}；"
                                  f"{mail.get('error') or '没有简历附件'}"],
                    })
                    if _skip_rejected or mail.get("error"):
                        # 附件被超限/解码挡下，或这封邮件本身解析失败（eml-error）：
                        # 正文也没建出人时不能标已处理，否则下次被 processed 跳过、
                        # 原件永远没有，候选人永久丢失。
                        report["failed"] += 1
                        _body_failed = True
                        if mail.get("error") and not _skip_rejected:
                            report["details"][-1]["status"] = "failed"
                if _body_failed:
                    # 正文建档失败不能标 processed=1，否则下次被跳过、人永久丢失。
                    db.bump_email_retry(conn, mid, "按邮件正文建档失败")
                    db.update_email(
                        conn, mid, processed=0, processed_at=None,
                        error="按邮件正文建档失败，等待下次同步重试")
                else:
                    db.update_email(
                        conn, mid, processed=1, processed_at=db.now(),
                        attachment_skipped_json=(
                            json.dumps(_manifest, ensure_ascii=False) if _manifest else None),
                        error=mail.get("error") or (
                            "有附件未收取" if _skip_rejected else "无简历附件"))
                    db.update_email(conn, mid, dead_letter=0, dead_at=None,
                                    retry_count=0)
                    db.clear_dead_by_uid(conn, mail.get("mailbox"), mail.get("uid"))
                continue
            # 被拒收的附件（超限/空/解码失败）：重试也不会变好，只留痕。
            if _skip_rejected:
                report["attachments_skipped"] = (
                    int(report.get("attachments_skipped") or 0) + len(_skip_rejected))
                for s in _skip_rejected:
                    report["details"].append({
                        "file": s.get("filename") or "（未命名附件）",
                        "status": "attachment_skipped",
                        "notes": [_SKIP_REASON_LABEL.get(s.get("reason"), "未收取")
                                  + (f"（{s.get('size')} 字节）" if s.get("size") else "")],
                    })

            added = mm = skipped = failed = pf = other_saved = other_failed = other_reused = 0
            # v1.27：先按 kind 分流。非简历附件（作品集/成绩单/证书扫描件…）
            # **不建档、不解析** —— 解析它们只会得到一堆空字段，
            # 然后各自变成一个"解析失败的新人"混进人才库。
            # 它们在下面统一挂到本封邮件**那位投递人**的档案上。
            # 先解析一遍全部附件，再按**内容**选简历。
            # 文件名只作线索：`技术研发岗-...-淡永康-男.pdf` 不含“简历”，
            # 而 `CD389237_....png` 也可能是一张身份证照片。
            # 一封邮件仍然只选一份简历、只建一个档案，其余作为补充材料归档；
            # 但补充材料也会 OCR/解析并落 raw_text，不再是“无法读取”。
            try:
                atts = _prepare_attachments(atts)
            except Exception as exc:                      # noqa: BLE001
                # 预处理失败只跳过这封邮件，不能让整批收取一起失败。
                # processed 保持 0：下次同步会重试这封（附件还在邮箱里）。
                report["failed"] += 1
                report["details"].append({
                    "file": mail.get("subject") or mid or "（未知邮件）",
                    "status": "failed",
                    "notes": [f"附件预处理失败：{type(exc).__name__}: {exc}"],
                })
                db.bump_email_retry(
                    conn, mid, f"附件预处理失败：{type(exc).__name__}: {exc}")
                db.update_email(conn, mid, error=f"附件预处理失败：{exc}")
                continue
            if _zip_resume_mode:
                # 压缩包里可能是单份简历，也可能是多人的批量包：全部按简历入库
                _resume_atts = list(atts)
                _other_atts = []
                for _a in _resume_atts:
                    _a["kind"] = "resume"
            else:
                _resume_idx = mb.choose_resume_attachment(atts)
                for _i, _a in enumerate(atts):
                    _a["kind"] = "resume" if _i == _resume_idx else "other"
                _resume_atts = [atts[_resume_idx]] if _resume_idx >= 0 else []
                _other_atts = [a for _i, a in enumerate(atts) if _i != _resume_idx]
            # 白名单外但拿到字节的附件：原样归档，不解析、不参与“谁是简历”。
            # 保留每个附件的原始拒绝原因（oversize / extension_not_allowed…），
            # 不能在清单里一律写成“格式不在白名单”。
            _skip_reason = {
                str(s.get("filename") or ""): str(s.get("reason") or "extension_not_allowed")
                for s in _skip_archive
            }
            _skip_names = set(_skip_reason)
            for _s in _skip_archive:
                _s["kind"] = "other"
                _s["_archive_note"] = _ARCHIVE_SKIP_LABEL.get(
                    str(_s.get("reason") or ""),
                    _ARCHIVE_SKIP_LABEL["extension_not_allowed"])
                _other_atts.append(_s)
            # 本封邮件建出来的人（**局部变量**）。不能回头扫 `report["details"]` ——
            # 那个列表是**整批累积**的，会把上一封邮件的人挂到这封的附件上。
            _mail_cid: int | None = None
            _failed_names: list[str] = []

            for att in _resume_atts:
                report["attachments"] += 1
                _att_started = time.time()
                _att_name = att.get("filename") or "（未命名简历附件）"
                _LOG.info("附件入库开始", extra=log_fields(
                    file=_att_name, bytes=len(att.get("data") or b""),
                    parse_engine=att.get("_engine") or "",
                    parse_ok=att.get("_ok") if "_ok" in att else None))
                try:
                    _att_meta = meta
                    if _zip_resume_mode:
                        # 压缩包里可能是批量包（每份简历姓名/方向不同，不能套用
                        # 邮件主题里某一个人的元信息），也可能是一份无法解析的
                        # 非常规格式（.wps/.ofd，需要从压缩包内文件名补姓名）。
                        if len(_resume_atts) > 1:
                            _att_meta = _meta_with_filename_name(None, str(
                                att.get("filename") or ""))
                        else:
                            _att_meta = _meta_with_filename_name(
                                meta, str(att.get("filename") or ""))
                    r = ingest_one(conn, cfg, eff_jd, tiers,
                                   filename=att["filename"], data=att["data"],
                                   local_path=None, channel="邮箱",
                                   applied_at=mail.get("received_at") or db.now(),
                                   source_message_id=mid, job_id=eff_job_id,
                                   use_llm=use_llm, llm_conf=llm_conf,
                                   subject_meta=_att_meta,
                                   preparsed=((att.get("_text") or "",
                                               att.get("_engine") or "",
                                               bool(att.get("_ok")))
                                              if "_ok" in att else None))
                    if att.get("_from_zip"):
                        r.setdefault("notes", []).append(
                            "来自邮件压缩包：" + str(att.get("_from_zip")))
                    if r["status"] == "added":
                        added += 1
                    elif r["status"] == "merged_version":
                        mm += 1
                    else:
                        skipped += 1
                    # 判"解析失败"用 parse_failed 字段，不靠匹配 notes 文案——
                    # v1.24.9 文案改成「简历读不出」后，按字符串匹配会静默失效。
                    if r.get("parse_failed"):
                        pf += 1
                    if _mail_cid is None and r.get("candidate_id"):
                        _mail_cid = r["candidate_id"]
                    _LOG.info("附件入库结束", extra=log_fields(
                        file=_att_name, status=r.get("status"),
                        candidate_id=r.get("candidate_id"),
                        extract_mode=r.get("extract_mode"),
                        tier=r.get("tier"),
                        elapsed_ms=int((time.time() - _att_started) * 1000)))
                    report["details"].append(r)
                except Exception as exc:  # 单份附件失败不影响整批
                    failed += 1
                    _failed_names.append(_att_name)
                    # 以前只写进界面报表，运行日志里看不到，排障时无从下手。
                    _LOG.exception("附件入库异常", extra=log_fields(
                        file=_att_name, error=f"{type(exc).__name__}: {exc}",
                        elapsed_ms=int((time.time() - _att_started) * 1000)))
                    print(f"[ingest] 邮件「{mail.get('subject')}」附件"
                          f"「{_att_name}」处理失败："
                          f"{type(exc).__name__}: {exc}", file=sys.stderr)
                    traceback.print_exc()
                    _manifest.append({
                        "filename": att.get("filename") or "",
                        "status": "failed", "reason": "resume",
                        "size": len(att.get("data") or b""),
                        "mime": att.get("mime") or "",
                        "error": f"{type(exc).__name__}: {exc}",
                    })
                    report["details"].append({"file": att.get("filename"), "status": "failed",
                                              "notes": [f"处理异常：{exc}"]})

            # 若附件格式无法直接解析出简历（zip 里只有补充材料、rar/ofd/wps 等
            # 任意格式），但邮件主题/正文看起来就是投递（例如固定投递格式
            # 「方向+学历+学校+专业+姓名+性别」）：仍然按邮件信息建档，
            # 并把已归档的附件挂到这个档案下，绝不出现“附件已归档但未挂人”。
            if _mail_cid is None and not _resume_atts:
                _subj = str(mail.get("subject") or "")
                _body = _mail_body_text(mail)
                _from_addr = str(mail.get("from_addr") or "")
                # 附件格式不在解析白名单（ofd/wps/rar…）或压缩包里只有材料时：
                # 除了看邮件主题/正文，也要看附件文件名——像「张三简历.ofd」
                # 这种一眼就是简历的，必须建档，不能因为格式不认识就丢人。
                _all_att_names = [
                    str(_a.get("filename") or "")
                    for _a in (list(atts or []) + list(_skip_archive or []))
                    if _a.get("filename")
                ]
                _fb_meta = _fallback_resume_meta(meta, _subj, _all_att_names)
                _resumeish = (_resumeish_label(_subj)
                              or any(_resumeish_label(_n) for _n in _all_att_names))
                if ((_looks_like_application(_subj, _body, _fb_meta) or _resumeish)
                        and (_has_mail_identity(_subj + "\n" + _from_addr,
                                                _body, _fb_meta)
                             or _resumeish)):
                    _fname = re.sub(r'[\\/:*?"<>|]+', "_", _subj).strip()[:80]
                    if not _fname and _all_att_names:
                        _fname = re.sub(r'[\\/:*?"<>|]+', "_", _all_att_names[0]).strip()[:80]
                    _fname = (_fname or "无附件邮件") + ".txt"
                    _text = _mail_profile_text(mail, _fb_meta)
                    try:
                        _r = ingest_one(
                            conn, cfg, eff_jd, tiers, filename=_fname,
                            data=_text.encode("utf-8"), local_path=None,
                            channel="邮件正文",
                            applied_at=mail.get("received_at") or db.now(),
                            source_message_id=mid, job_id=eff_job_id,
                            use_llm=use_llm, llm_conf=llm_conf,
                            subject_meta=_fb_meta,
                            preparsed=(_text, "邮件正文", True))
                        _r.setdefault("notes", []).append(
                            "附件格式未能直接解析：已按邮件主题与正文建档，建议 HR 核对原件")
                        if _r.get("status") in ("added", "merged_version"):
                            report["from_mail_body"] = int(
                                report.get("from_mail_body") or 0) + 1
                            if _r["status"] == "added":
                                added += 1
                            else:
                                mm += 1
                        else:
                            skipped += 1
                        if _r.get("candidate_id"):
                            _mail_cid = _r["candidate_id"]
                        report["details"].append(_r)
                    except Exception as exc:               # noqa: BLE001
                        failed += 1
                        report["details"].append({
                            "file": _subj or "（邮件正文建档）",
                            "status": "failed",
                            "notes": [f"按邮件正文建档失败：{exc}"],
                        })

            # 非简历附件：挂到**这封邮件建出来的人**下面。
            # 挂不上的（本封没有任何简历成功建档）也要归档，只是暂时找不到归属
            # —— 不能静默丢弃，那等于"收到了但没存"。
            if _other_atts:
                _save_res = _save_other_attachments(
                    conn, cfg, _other_atts, candidate_id=_mail_cid, message_id=mid,
                    received_at=mail.get("received_at"))
                other_saved += len(_save_res.get("saved") or [])
                report["other_attachments"] += len(_other_atts)
                _notes = list(_zip_notes)
                for n in (_save_res.get("saved") or []):
                    _sreason = _skip_reason.get(n)
                    _snote = (_ARCHIVE_SKIP_LABEL.get(_sreason, "原样归档（未解析）")
                              if _sreason else "")
                    _notes.append(
                        f"{n}已归档"
                        + (f"（{_snote}）" if _sreason else "")
                        + ("" if _mail_cid else "（本封没有可归属的简历，暂存未挂人）"))
                    _manifest.append({
                        "filename": n, "status": "archived",
                        "reason": _sreason or "other",
                        "note": (_snote if _sreason else "已解析/已归档"),
                    })
                for f in (_save_res.get("failed") or []):
                    other_failed += 1
                    _failed_names.append(f.get("filename") or "（未命名附件）")
                    _notes.append(f"{f.get('filename')}归档失败：{f.get('error')}")
                    _manifest.append({
                        "filename": f.get("filename") or "",
                        "status": "failed", "reason": "other",
                        "error": f.get("error") or "",
                    })
                    report["details"].append({
                        "file": f.get("filename") or "（未命名附件）",
                        "status": "other_failed",
                        "notes": [f"非简历附件归档失败：{f.get('error')}"],
                    })
                for f in (_save_res.get("reused") or []):
                    other_reused += 1
                    _notes.append(f"{f.get('filename')}已在原件库（同一文件归在他人档案下，"
                                  "未重复挂载）")
                    _manifest.append({
                        "filename": f.get("filename") or "",
                        "status": "reused", "reason": "other",
                        "note": "同一文件已在原件库（未重复挂载）",
                    })
                    report["details"].append({
                        "file": f.get("filename") or "（未命名附件）",
                        "status": "other_reused",
                        "notes": ["同一份文件已归档在其他人档案下，未重复挂载；"
                                  "如确属本人材料，请让候选人重命名后重发"],
                    })
                # 口径（业务方 2026-10-27 明确）：**一封邮件只建一个档案**。
                # 同封邮件里的其余文件一律视为这个人的补充材料，挂在他的
                # 「其他附件」下。真有两个人的简历被塞进同一封邮件，
                # 那是投递方的问题 —— 不做自动拆分，也不额外解析去猜。
                report["details"].append({
                    "file": f"（本封共 {len(_other_atts)} 个非简历附件）",
                    # 单个失败已在上面的 details 里逐条列出；这里是汇总行，
                    # 不再重复标成 other_failed，避免弹窗出现两遍。
                    # 没有可归属简历时，已归档材料也不会出现在任何人档案里，
                    # 必须让 HR 看到“已归档但未挂人”。
                    "status": ("other_unassigned" if _mail_cid is None
                               and (_save_res.get("saved") or [])
                               else "other_saved"),
                    "candidate_id": _mail_cid,
                    "notes": _notes,
                })
                if _zip_notes:
                    # 压缩包条目损坏/超限被跳过时，即使已建出人也要让 HR 看到
                    # “压缩包未完整解压”（原压缩包已归档，仍可手工取出）。
                    report["details"].append({
                        "file": "邮件压缩包",
                        "status": "zip_warning",
                        "notes": list(_zip_notes),
                    })
            report["added"] += added
            report["merged_versions"] += mm
            report["skipped_dup"] += skipped
            report["failed"] += failed
            report["parse_failed"] += pf
            report["other_saved"] = int(report.get("other_saved") or 0) + other_saved
            report["other_failed"] = int(report.get("other_failed") or 0) + other_failed
            report["other_reused"] = int(report.get("other_reused") or 0) + other_reused
            # 简历附件或非简历附件归档失败时保持 processed=0：游标不越过这封，
            # 下次同步重新拉取重试；成功才标记已处理（P2 数据修复）。
            _mail_ok = failed == 0 and other_failed == 0
            _err_text = ""
            if not _mail_ok:
                _fail_bits = []
                if failed:
                    _fail_bits.append(f"{failed} 份简历附件")
                if other_failed:
                    _fail_bits.append(f"{other_failed} 份补充附件")
                _names_txt = ("：" + "、".join(_failed_names[:5])) if _failed_names else ""
                _err_text = (f"{'、'.join(_fail_bits)}处理失败{_names_txt}；"
                             "等待下次同步重试")
                report["blocked_files"] = _failed_names[:20]
                db.bump_email_retry(conn, mid, _err_text)
            db.update_email(
                conn, mid,
                processed=1 if _mail_ok else 0,
                processed_at=db.now() if _mail_ok else None,
                added=added, skipped=skipped,
                failed=int(failed or 0) + int(other_failed or 0),
                attachment_skipped_json=(
                    json.dumps(_manifest, ensure_ascii=False) if _manifest else None),
                error=(_err_text or None),
            )
            if _mail_ok:
                if mid:
                    _mail_ids.append(str(mid))
                # 成功即清零失败计数：否则 retry_count 只增不减，"连续失败 3 次转死信"
                # 会退化成"历史累计 3 次"——失败过两次后成功，下一次瞬时失败就直接进死信。
                db.update_email(conn, mid, dead_letter=0, dead_at=None,
                                retry_count=0)
                # FETCH 失败留下的 `imap:...:uid` 占位行可能另有 message_id，
                # 按 uid 一起清，否则它每一批都会被当死信重新抓。
                db.clear_dead_by_uid(conn, mail.get("mailbox"), mail.get("uid"))
        # 入库完成 → 后台异步做分析（不阻断本次返回，失败也不影响上面这些计数）。
        # spawn=False 时（逐封调用的批次或单测）不启动后台线程，由整批结束时统一触发。
        if spawn:
            spawn_auto_analysis(db_path, report)
            if _mail_ids:
                try:
                    from .agent import mail_agent as _mail_agent
                    threading.Thread(
                        target=_mail_agent.auto_classify_pending,
                        args=(db_path, _mail_ids, 30),
                        name="mail-agent-auto", daemon=True).start()
                except Exception as _exc:                       # noqa: BLE001
                    print(f"[mail_agent] 自动分类线程启动失败：{type(_exc).__name__}: {_exc}",
                          file=sys.stderr)
        return report
    finally:
        conn.close()


def source_roots(cfg: dict | None = None) -> list[str]:
    """允许作为「导入目录」的根：配置的三个来源目录 + 数据目录本身。"""
    from .paths import DATA_DIR
    roots = [os.path.join(DATA_DIR, "resumes"), DATA_DIR]
    for k in ("folder_dir", "eml_dir", "archive_dir"):
        v = (cfg or {}).get(k)
        if v:
            roots.append(mb.resolve_dir(v))
    out: list[str] = []
    for r in roots:
        try:
            rp = os.path.realpath(r)
        except OSError:
            continue
        if rp not in out:
            out.append(rp)
    return out


def resolve_source_dir(value: str | None, cfg: dict | None = None) -> str:
    """把导入目录解析成绝对路径，并**收口在允许的来源目录内**（代码审查 P1-12）。

    `folder` 这类参数直接来自请求体/模型参数，而 `mb.resolve_dir` 对**绝对路径
    原样返回**——不校验就等于开一个本地任意文件读取口子：谁都能让服务去扫
    （并入库）本机任意目录里的 PDF / Word。
    不传值时走配置的 `folder_dir`（界面「导入本地文件夹」就走这条），行为不变。

    越界抛 `ValueError`，由调用方决定怎么告诉用户（接口转 4xx、助手回一句话）。
    """
    from .paths import DATA_DIR
    raw = (value or "").strip()
    if not raw:
        return mb.resolve_dir((cfg or {}).get("folder_dir") or os.path.join(DATA_DIR, "resumes"))
    if ".." in raw.replace("\\", "/").split("/"):
        raise ValueError("导入目录不合法（不接受 ..）")
    real = os.path.realpath(mb.resolve_dir(raw))
    for root in source_roots(cfg):
        if real == root or real.startswith(root + os.sep):
            return real
    raise ValueError(f"导入目录不在允许的来源目录内：{real}"
                     "（可在系统配置里改「导入文件夹」后再导入）")


#: 入库/分析并发度（1–4）。默认 1 = 保留已验证的串行路径。
#: 8GB 以上内存、SSD 的机器可在「系统配置 → 运行设置」调到 2–3；
#: 并发只并行“解析 + 模型抽取”这类耗时等待，写库失败会自动退回串行。
INGEST_CONCURRENCY_KEY = "ingest_concurrency"
ANALYZE_CONCURRENCY_KEY = "analysis_concurrency"


def _setting_int(db_path: str, key: str, default: int,
                 lo: int = 1, hi: int = 4) -> int:
    """读一个整数设置并夹到 [lo, hi]；读失败用默认值，绝不抛。"""
    try:
        conn = db.connect(db_path)
        try:
            v = int(db.get_setting(conn, key, default) or default)
        finally:
            conn.close()
    except Exception:                                        # noqa: BLE001
        v = default
    return max(lo, min(hi, v))


def ingest_concurrency(db_path: str) -> int:
    return _setting_int(db_path, INGEST_CONCURRENCY_KEY, 1, 1, 4)


def analyze_concurrency(db_path: str) -> int:
    return _setting_int(db_path, ANALYZE_CONCURRENCY_KEY, 1, 1, 6)


_DB_BUSY_MARKERS = ("locked", "readonly", "busy", "database is locked",
                    "数据库", "无法访问")


def _db_retry(fn, *args, **kwargs):
    """执行一次写库操作；遇到 Windows WAL 常见的 locked/readonly 短暂冲突时重试。

    并发入库时多个线程各自持连接写同一个库，偶发 `database is locked` /
    `attempt to write a readonly database`。这类错误等几百毫秒就会恢复，
    重试 3 次仍失败才交给上层（上层会把并发退回串行，不丢件）。
    """
    for attempt in range(3):
        try:
            return fn(*args, **kwargs)
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if attempt == 2 or not any(m in msg for m in _DB_BUSY_MARKERS):
                raise
            time.sleep(0.4 * (attempt + 1))


def _ingest_dir_file(path: str, *, db_path: str, cfg: dict, jd: dict,
                     tiers: dict, channel: str, job_id: int | None,
                     use_llm: bool, llm_conf: dict | None, limit: int,
                     display_name: str | None = None) -> dict:
    """处理一个文件（**不共享连接**，每个并发线程自己开自己的）。

    返回 `{"kind": added/merged/skipped_dup/oversize/failed, "detail": …,
           "routed": bool, "parse_failed": bool}`，由调用方汇总，
    这样串行与并发两条路共用同一份解析逻辑，不会长歪。
    """
    # 压缩包解压出来的临时文件带 z0001_ 前缀防重名；台账/解析用的文件名
    # 必须是压缩包里的原始文件名，否则文件名里的姓名/岗位都读不出来。
    base = display_name or os.path.basename(path)
    try:
        size = _lp_size(path)
    except OSError as exc:
        return {"kind": "failed", "routed": False, "parse_failed": False,
                "detail": {"file": base, "status": "failed",
                           "notes": [f"读取文件失败：{exc}"]}}
    if size > limit:
        try:
            _c = db.connect(db_path)
            try:
                db.add_audit(_c, "source_file", base, "oversize_skipped", "",
                             f"{size} 字节 > {limit} 字节，未导入", "system", "system")
            finally:
                _c.close()
        except Exception:                                    # noqa: BLE001
            pass
        return {"kind": "oversize", "routed": False, "parse_failed": False,
                "detail": {"file": base, "status": "skipped_oversize", "size": size,
                           "notes": [f"超过体积上限：{size / 1024 / 1024:.1f} MB > "
                                     f"{limit // (1024 * 1024)} MB，未导入（文件仍在原处，未删）"]}}
    conn = None
    try:
        conn = db.connect(db_path)
        fj_id, fj_jd = _db_retry(db.match_job_by_subject, conn, base)
        fmeta = subject_meta_mod.parse(base)
        if not (fmeta.get("fields") or {}).get("name"):
            fmeta = _meta_with_filename_name(fmeta, base)
        if not fj_id and fmeta["fields"].get("direction"):
            fj_id, fj_jd = _db_retry(db.match_job_by_direction, conn,
                                     fmeta["fields"]["direction"])
        eff_job_id = fj_id if fj_id else job_id
        eff_jd = fj_jd if fj_jd else jd
        r = _db_retry(ingest_one, conn, cfg, eff_jd, tiers,
                      filename=base, data=None, local_path=path,
                      channel=channel, applied_at=db.now(), source_message_id=None,
                      job_id=eff_job_id, use_llm=use_llm, llm_conf=llm_conf,
                      subject_meta=fmeta)
        kind = {"added": "added", "merged_version": "merged",
                "skipped_dup": "skipped_dup"}.get(r["status"], "failed")
        return {"kind": kind, "routed": bool(fj_id), "detail": r,
                "parse_failed": bool(r.get("parse_failed"))}
    except Exception as exc:                                 # noqa: BLE001
        return {"kind": "failed", "routed": False, "parse_failed": False,
                "detail": {"file": base, "status": "failed",
                           "notes": [f"处理异常：{exc}"]}}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:                                # noqa: BLE001
                pass


def _infer_channel_from_hint(path_hint: str, default_channel: str = "文件夹") -> str:
    """根据目录名、ZIP 包名或文件名自动识别常见招聘渠道（如国聘）。"""
    h = str(path_hint or "").lower()
    if any(k in h for k in ("国聘", "iguopin", "guopin")):
        return "国聘"
    if any(k in h for k in ("智联", "zhaopin")):
        return "智联招聘"
    if any(k in h for k in ("前程无忧", "51job")):
        return "前程无忧"
    if any(k in h for k in ("boss直聘", "zhipin")):
        return "BOSS直聘"
    if any(k in h for k in ("猎聘", "liepin")):
        return "猎聘"
    return default_channel


def _safe_extract_zip(zip_path: str, dest_dir: str, *,
                      max_total_bytes: int = 1024 * 1024 * 1024,
                      max_files: int = 5000,
                      allow_any_ext: bool = False,
                      warnings: list[str] | None = None) -> list[tuple[str, str]]:
    """安全解压 ZIP 中的简历文件，返回 [(本地路径, 原始路径提示), ...]。

    防护：
      - 防 Zip Slip 路径穿越（直接跳过含 `..`/绝对路径/盘符的条目，扁平落盘 + realpath 边界校验）
      - 防压缩炸弹（总解压字节上限 + 文件数上限）
      - 自动兼容 Windows GBK 编码中文文件名（常见于国聘后台批量导出）
      - 自动跳过 __MACOSX / 隐藏文件与非简历格式

    `warnings`：任何一个条目读取失败、超限被跳过都会写入原因，绝不静默截断。
    单个坏条目不中断其余条目的解压（旧实现一个异常就 `return out`，后面的
    简历会全部丢失）。
    """
    import zipfile as _zf

    out: list[tuple[str, str]] = []
    dest_real = os.path.realpath(dest_dir)
    zip_base = os.path.basename(zip_path)
    total_written = 0

    def _warn(msg: str) -> None:
        if warnings is not None:
            warnings.append(msg)

    try:
        zf = _zf.ZipFile(zip_path, "r")
    except Exception as exc:                                 # noqa: BLE001
        _warn(f"{zip_base} 无法打开压缩包：{type(exc).__name__}: {exc}")
        return out
    try:
        with zf:
            oversized: list[str] = []
            for idx, info in enumerate(zf.infolist(), 1):
                if info.is_dir():
                    continue
                raw_name = info.filename
                if not (info.flag_bits & 0x800):
                    try:
                        raw_name = raw_name.encode("cp437").decode("gbk")
                    except Exception:  # noqa: BLE001
                        raw_name = info.filename
                norm = raw_name.replace("\\", "/")
                if "\x00" in norm:
                    continue
                # 路径穿越/绝对路径/盘符条目直接丢弃：不能把 `../../x` 删掉 `..` 后
                # 当成正常简历解压入库（否则恶意压缩包可批量污染人才库）。
                if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
                    continue
                parts = norm.split("/")
                if (not parts
                        or any(p in ("", ".", "..") for p in parts)
                        or any(p.startswith("__MACOSX") or p.startswith(".") for p in parts)):
                    continue
                leaf = parts[-1]
                if leaf.startswith("~$") or leaf.lower() in ("thumbs.db", "desktop.ini"):
                    continue
                if not allow_any_ext and not leaf.lower().endswith(parse_mod.SUPPORTED):
                    continue
                if len(out) >= max_files:
                    _warn(f"{zip_base} 内文件超过单次解压上限 {max_files} 个，"
                          "其余条目未解压（原压缩包仍保留，未丢失）")
                    break
                if info.file_size > 0 and total_written + info.file_size > max_total_bytes:
                    oversized.append(leaf)
                    continue
                safe_leaf = re.sub(r'[\\/:*?"<>|]+', "_", leaf).strip() or f"resume_{idx}"
                target = os.path.join(dest_dir, f"z{idx:04d}_{safe_leaf}")
                if not os.path.realpath(target).startswith(dest_real + os.sep):
                    continue
                written = 0
                try:
                    with zf.open(info, "r") as src, open(target, "wb") as dst:
                        while True:
                            chunk = src.read(65536)
                            if not chunk:
                                break
                            written += len(chunk)
                            if total_written + written > max_total_bytes:
                                try:
                                    os.remove(target)
                                except OSError:
                                    pass
                                written = -1
                                break
                            dst.write(chunk)
                except Exception as exc:                     # noqa: BLE001
                    try:
                        if os.path.exists(target):
                            os.remove(target)
                    except OSError:
                        pass
                    _warn(f"{zip_base}/{leaf} 读取失败已跳过："
                          f"{type(exc).__name__}: {exc}")
                    continue
                if written == -1:
                    oversized.append(leaf)
                elif written >= 0:
                    total_written += written
                    out.append((target, f"{zip_base}/{norm}"))
            if oversized:
                _warn(f"{zip_base} 内有 {len(oversized)} 个文件超过单次解压"
                      f"总字节上限（{max_total_bytes // (1024 * 1024)} MB），未解压："
                      + "、".join(oversized[:5])
                      + ("…" if len(oversized) > 5 else "")
                      + "（原压缩包仍保留，未丢失）")
    except Exception as exc:                                 # noqa: BLE001
        _warn(f"{zip_base} 解压中断：{type(exc).__name__}: {exc}")
    return out


def _extract_email_zip_resumes(zip_atts: list[dict]) -> tuple[list[dict], list[str]]:
    """从邮件附件里的 .zip 安全解压出简历，返回 (简历附件列表, 说明)。

    典型国聘/招聘邮箱压缩包 = 一份简历 + 成绩单/学籍验证/证书等材料：
    优先只取文件名明确是简历（含“简历/resume/cv/求职信”等）的条目；没有明确
    简历名时，再排除成绩单/推荐表/学籍/证书等补充材料，剩余条目作为简历
    （单个或批量）。解压复用 `_safe_extract_zip`（拒绝路径穿越/绝对路径、
    防压缩炸弹、兼容 GBK）。
    """
    import tempfile as _tmp

    extracted: list[dict] = []
    notes: list[str] = []
    non_resume_hints = set(mb._OTHER_HINTS) | {
        "成绩", "推荐表", "学籍", "验证报告", "在线验证", "就业推荐", "就业推荐表",
        "四六级", "四级", "六级", "登记表", "报名表", "审批表", "鉴定表",
        "体检", "证件照", "获奖", "奖励", "证明", "鉴定", "证书", "成绩单",
    }

    def _named_resume(leaf: str) -> bool:
        low = leaf.lower()
        # 明确写着“简历/resume/cv”的文件优先当简历（即使文件名里还带
        # “证书/证明”等材料词，如「张三简历及证书.pdf」，也不能因此丢掉）。
        if any(h in low for h in ("简历", "resume", "cv", "求职信", "自荐信")):
            return True
        if any(h in low for h in non_resume_hints):
            return False
        return any(h in low for h in mb._RESUME_HINTS)

    with _tmp.TemporaryDirectory(prefix="hragent-mailzip-",
                                 ignore_cleanup_errors=True) as td:
        for zi, z in enumerate(zip_atts):
            zname = str(z.get("filename") or f"attachment-{zi}.zip")
            data = z.get("data") or b""
            if not data:
                continue
            zpath = os.path.join(td, f"in_{zi}.zip")
            dest = os.path.join(td, f"out_{zi}")
            _zw: list[str] = []
            try:
                os.makedirs(dest, exist_ok=True)
                with open(zpath, "wb") as fh:
                    fh.write(data)
                raw_items = _safe_extract_zip(zpath, dest, allow_any_ext=True,
                                              warnings=_zw)
            except Exception as exc:                       # noqa: BLE001
                notes.append(f"{zname} 解压失败：{type(exc).__name__}: {exc}")
                continue
            if _zw:
                notes.extend(_zw)
            if not raw_items:
                if not _zw:
                    notes.append(f"{zname} 内没有可识别的简历文件")
                continue
            items: list[tuple[str, str, str]] = []
            for local, hint in raw_items:
                rel = hint.split("/", 1)[1] if "/" in hint else hint
                leaf = rel.rsplit("/", 1)[-1] or os.path.basename(local)
                items.append((local, rel, leaf))
            chosen = [it for it in items if _named_resume(it[2])]
            if not chosen:
                # 没有明确叫“简历”的文件：排除成绩单/推荐表/学籍/证书等
                # 明显补充材料，剩下的作为简历（单份或批量）。
                chosen = [it for it in items
                          if not any(h in it[2].lower() for h in non_resume_hints)]
            if not chosen:
                notes.append(f"{zname} 内未找到简历文件（仅含补充材料，已随压缩包归档）")
                continue
            for local, rel, leaf in chosen:
                try:
                    with open(local, "rb") as fh:
                        blob = fh.read()
                except OSError as exc:
                    notes.append(f"{zname}/{leaf} 读取失败：{exc}")
                    continue
                if not blob:
                    continue
                extracted.append({
                    "filename": leaf,
                    "mime": parse_mod.mime_of(leaf),
                    "data": blob,
                    "_from_zip": zname,
                    "_zip_inner": rel,
                })
    return extracted, notes


def ingest_dir(folder: str, jd: dict, tiers: dict, db_path: str,
               cfg: dict | None = None, channel: str = "文件夹",
               job_id: int | None = None, use_llm: bool = False,
               llm_conf: dict | None = None, progress_tid: str | None = None,
               on_progress=None) -> dict:
    """手工导入文件夹中的简历（离线可用，不依赖邮箱）。

    支持递归扫描子目录与自动安全解压 `.zip` 批量简历包（如国聘后台导出），
    并按目录/压缩包名自动识别渠道。体积上限与邮件附件**同一口径**（`max_attachment_mb`）。
    """
    import shutil as _shutil
    import tempfile as _tmp

    cfg = cfg or mb.load_config()
    started = time.time()
    limit = int(cfg.get("max_attachment_mb", 20) or 20) * 1024 * 1024

    # 递归扫描：收集常规简历 + 自动安全解压 .zip 压缩包
    entries: list[tuple[str, str]] = []  # (filepath, channel_hint)
    zip_files: list[str] = []
    for root, dirs, fnames in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__MACOSX")
        for fn in sorted(fnames):
            if fn.startswith(".") or fn.startswith("~$") \
                    or fn.lower() in ("thumbs.db", "desktop.ini"):
                continue
            fp = os.path.join(root, fn)
            low = fn.lower()
            if low.endswith(".zip"):
                zip_files.append(fp)
            else:
                # 所有格式都收（wps/ofd/rtf/pptx…）：解析器不认识的格式
                # 仍按原件归档、建档并标记“简历读不出”，不能因为后缀直接丢人。
                entries.append((fp, fp))

    zip_tmp_dir = ""
    zip_warnings: list[str] = []
    try:
        if zip_files:
            zip_tmp_dir = _tmp.mkdtemp(prefix="hragent-zip-")
            for zi, zfp in enumerate(zip_files):
                sub_dir = os.path.join(zip_tmp_dir, f"pkg_{zi}")
                os.makedirs(sub_dir, exist_ok=True)
                _zw: list[str] = []
                for ex_path, hint in _safe_extract_zip(
                        zfp, sub_dir, allow_any_ext=True, warnings=_zw):
                    entries.append((ex_path, f"{zfp}/{hint}"))
                zip_warnings.extend(_zw)

        files = [e[0] for e in entries]
        hint_map = {e[0]: e[1] for e in entries}
        name_map = {e[0]: os.path.basename(str(e[1]).replace("\\", "/")) for e in entries}
        report = {"scanned": len(files), "added": 0, "merged_versions": 0,
                  "skipped_dup": 0, "skipped_oversize": 0, "failed": 0,
                  "parse_failed": 0, "max_attachment_mb": limit // (1024 * 1024),
                  "zips_unpacked": len(zip_files), "zip_warnings": zip_warnings,
                  "details": []}
        for _zw_msg in zip_warnings:
            report["details"].append({
                "file": _zw_msg.split("：", 1)[0][:120],
                "status": "zip_warning",
                "notes": [_zw_msg],
            })
        # 并发度：1 = 老行为（逐份）；2–4 由系统配置开启。
        # 每个文件独立连接，偶发 locked/readonly 由 `_db_retry` 吸收；
        # 并发只影响解析/模型等待，不会让两个线程共用一条连接。
        conc = ingest_concurrency(db_path) if progress_tid else 1
        report["ingest_concurrency"] = conc
        # v1.29.4（业务方）：带 progress_tid 时 = "先报总数、再逐份推进 + 可停止"。
        # 停止是**读完当前文件**到下一个循环边界才停（不会把半份文件砍断）；
        # 不带进度的旧调用方（助手工具 / 自检）行为与原来完全一致。
        if progress_tid:
            update_progress(progress_tid, total=len(files),
                            message=f"已发现 {len(files)} 份文件，开始读取…")
        _emit_progress(
            on_progress, phase="scan", total=len(files), report=report,
            started=started,
            message=(f"已发现 {len(files)} 份简历，开始导入…" if files
                     else "导入目录里没有可导入的简历"))

        def _one(path: str) -> dict:
            _ch = _infer_channel_from_hint(hint_map.get(path, path), channel)
            return _ingest_dir_file(
                path, db_path=db_path, cfg=cfg, jd=jd, tiers=tiers,
                channel=_ch, job_id=job_id, use_llm=use_llm,
                llm_conf=llm_conf, limit=limit,
                display_name=name_map.get(path))

        def _apply(res: dict) -> None:
            kind = res.get("kind")
            if kind == "oversize":
                report["skipped_oversize"] += 1
            elif kind == "added":
                report["added"] += 1
            elif kind == "merged":
                report["merged_versions"] += 1
            elif kind == "skipped_dup":
                report["skipped_dup"] += 1
            else:
                report["failed"] += 1
            if res.get("parse_failed"):
                report["parse_failed"] += 1
            if res.get("routed"):
                report["routed"] = int(report.get("routed") or 0) + 1
            if res.get("detail"):
                report["details"].append(res["detail"])

        done = 0
        if conc <= 1:
            for _i, path in enumerate(files):
                if stop_requested(progress_tid):
                    report["stopped"] = True
                    if progress_tid:
                        update_progress(progress_tid,
                                        message=f"已停止：完成 {_i} / {len(files)} 份后按你的要求停下")
                    _emit_progress(
                        on_progress, phase="done", done=_i, total=len(files),
                        status="stopped", report=report, started=started,
                        message=f"已停止：完成 {_i} / {len(files)} 份")
                    break
                _base = os.path.basename(path)
                _emit_progress(
                    on_progress, phase="parse", done=_i, total=len(files),
                    current=_base, report=report, started=started,
                    message=f"正在解析第 {_i + 1}/{len(files)} 份：{_base}")
                _res = _one(path)
                _apply(_res)
                done = _i + 1
                if progress_tid:
                    update_progress(progress_tid, done=done)
                _emit_progress(
                    on_progress, phase="item", done=done, total=len(files),
                    current=_base, status=str(_res.get("kind") or "failed"),
                    report=report, started=started,
                    items=[_progress_item(_res.get("detail"), _base)],
                    message=f"已处理 {done}/{len(files)} 份：{_base}")
        else:
            idx = 0
            with ThreadPoolExecutor(max_workers=conc,
                                    thread_name_prefix="ingest-file") as ex:
                while idx < len(files):
                    if stop_requested(progress_tid):
                        report["stopped"] = True
                        if progress_tid:
                            update_progress(
                                progress_tid,
                                message=f"已停止：完成 {done} / {len(files)} 份后按你的要求停下")
                        _emit_progress(
                            on_progress, phase="done", done=done, total=len(files),
                            status="stopped", report=report, started=started,
                            message=f"已停止：完成 {done} / {len(files)} 份")
                        break
                    batch = files[idx:idx + conc]
                    _bases = [os.path.basename(p) for p in batch]
                    _emit_progress(
                        on_progress, phase="parse", done=done, total=len(files),
                        current="、".join(_bases[:3]), report=report,
                        started=started,
                        message=(f"正在解析 {len(batch)} 份（第 {idx + 1}–"
                                 f"{idx + len(batch)} 份）：{'、'.join(_bases[:3])}"))
                    futures = [ex.submit(_one, p) for p in batch]
                    for pth, fut in zip(batch, futures):
                        _base = os.path.basename(pth)
                        try:
                            _res = fut.result()
                        except Exception as exc:                # noqa: BLE001
                            _res = {"kind": "failed", "detail": {
                                "file": _base, "status": "failed",
                                "notes": [f"处理异常：{exc}"]}}
                        _apply(_res)
                        done += 1
                        if progress_tid:
                            update_progress(progress_tid, done=done)
                        _emit_progress(
                            on_progress, phase="item", done=done, total=len(files),
                            current=_base, status=str(_res.get("kind") or "failed"),
                            report=report, started=started,
                            items=[_progress_item(_res.get("detail"), _base)],
                            message=f"已处理 {done}/{len(files)} 份：{_base}")
                    idx += len(batch)
        # 与邮件路径同一处钩子：文件夹导入同样"进门就有判断"
        spawn_auto_analysis(db_path, report)
        _emit_progress(
            on_progress, phase="done", done=done, total=len(files),
            status="stopped" if report.get("stopped") else "done",
            report=report, started=started,
            message=(f"导入结束：扫描 {report['scanned']} 份，新增 {report['added']} 人，"
                     f"同人新版本 {report['merged_versions']} 份，"
                     f"重复 {report['skipped_dup']} 份，失败 {report['failed']} 份"))
        return report
    finally:
        if zip_tmp_dir:
            _shutil.rmtree(zip_tmp_dir, ignore_errors=True)


def _cursor_load(raw, account: str) -> str:
    """读收信游标（v1.29.4：游标**按账号隔离**）。

    新格式 {"account": "user@host", "uid": "403"}：账号不一致 → 当没有游标，
    重扫一遍（去重兜底，不丢不重）—— 换账号后拿旧账号的 UID 去跳邮件 = 静默漏收，
    这是比"多扫一遍"严重得多的事故。
    历史格式（纯 UID 字符串、没有账号信息）：沿用一次，下次保存自动升级为新格式
    —— 升级当天的行为与以前完全一致，不做任何隐式清零。
    """
    if isinstance(raw, dict):
        return str(raw.get("uid") or "") if str(raw.get("account") or "") == account else ""
    # 历史纯数字游标没有账号信息，无法确认是不是当前账号的 UID；跨账号
    # 沿用会静默跳邮件。老格式一律当作"没有游标"，重扫一遍（按内容去重）。
    return ""


def _cursor_save(db_path: str, folder: str, account: str, uid: str,
                 uidvalidity: str = "") -> tuple[bool, str]:
    """写收信游标（best-effort）。返回 (是否成功, 错误文本)。

    游标只是"上次收到哪"的备忘，**写不进去不该让整条收取报错**：
    邮件此刻已经收到并入库了，让 HR 看到 500 反而以为白跑了。
    v1.24.11：实测"目录刚复制完、进程刚启动"瞬间 SQLite 还在建 WAL，
    这里会抛 attempt to write a readonly database —— 降级为警告即可，
    最坏后果只是下次重扫一遍（入库侧按内容去重）。中途停止时也照常落盘。
    """
    try:
        conn = db.connect(db_path)
        try:
            payload = {"account": account, "uid": str(uid)}
            if uidvalidity:
                payload["uidvalidity"] = str(uidvalidity)
            db.set_email_cursor(conn, folder, payload)
        finally:
            conn.close()
        return True, ""
    except Exception as exc:                             # noqa: BLE001
        print(f"[ingest] 邮件游标写入失败（不影响本次收取结果）：{exc}")
        return False, str(exc)


def _is_transient_imap_error(exc: Exception) -> bool:
    """连接断开、超时、代理暂时不可用 → 可以重试。

    认证失败、密码没配置、域名解析失败、端口拒绝、证书错误这类是永久
    错误，重试只会刷日志并把收取任务一直挂住，必须直接报错。
    """
    import imaplib
    import socket
    import ssl

    # 这些 OSError 子类不是"网络暂时抖动"，重试不会自己好。
    if isinstance(exc, (socket.gaierror, ConnectionRefusedError,
                        ssl.SSLCertVerificationError)):
        return False
    if isinstance(exc, (OSError, EOFError, TimeoutError)):
        return True
    if isinstance(exc, imaplib.IMAP4.abort):
        return True
    if isinstance(exc, imaplib.IMAP4.error):
        text = str(exc).lower()
        return any(k in text for k in
                   ("unavailable", "timeout", "try again", "temporarily",
                    "connection", "eof", "bye"))
    return False


#: 同一封邮件连续失败多少次后转死信。达到上限后游标越过它，后续邮件继续收；
#: 死信保留在 email_messages（dead_letter=1），可从「邮件记录」里手动重试。
MAX_EMAIL_RETRIES = 3


def _email_retry_count(db_path: str, message_id: str) -> int:
    if not message_id:
        return 0
    try:
        conn = db.connect(db_path)
        try:
            return db.get_email_retry(conn, message_id)
        finally:
            conn.close()
    except Exception:                                    # noqa: BLE001
        return 0


def _empty_mail_report() -> dict:
    return {"mails": 0, "attachments": 0, "added": 0, "merged_versions": 0,
            "skipped_dup": 0, "failed": 0, "no_attachment": 0, "from_mail_body": 0,
            "parse_failed": 0, "routed": 0, "unassigned": 0,
            "other_attachments": 0, "other_saved": 0, "other_failed": 0,
            "other_reused": 0, "attachments_skipped": 0, "details": []}


_MAIL_COUNT_KEYS = ("mails", "attachments", "added", "merged_versions",
                    "skipped_dup", "failed", "no_attachment", "from_mail_body",
                    "parse_failed",
                    "routed", "unassigned", "other_attachments", "other_saved",
                    "other_failed", "other_reused", "attachments_skipped",
                    "dead_lettered")


def _ingest_mail_item(item: dict, *, cfg: dict, jd: dict, tiers: dict,
                      db_path: str, job_id: int | None, use_llm: bool,
                      llm_conf: dict | None) -> dict:
    """处理一封邮件；**用自己的一份局部报表**，便于并发后按顺序合并。"""
    local = _empty_mail_report()
    local["blocked_files"] = []
    _subject = str(item.get("subject") or "")
    _uid = str(item.get("uid") or "")
    _atts = item.get("attachments") or []
    _started = time.time()
    with log_context(mail_uid=_uid or None, subject=_subject or None):
        _LOG.info("邮件入库开始", extra=log_fields(
            attachments=len(_atts), use_llm=bool(use_llm)))
        try:
            ingest_mails([item], cfg, jd, tiers, db_path, job_id,
                         use_llm, llm_conf, report=local, spawn=False)
        except Exception as exc:                             # noqa: BLE001
            local["_exc"] = f"{type(exc).__name__}: {exc}"
            _LOG.exception("邮件入库异常", extra=log_fields(
                error=f"{type(exc).__name__}: {exc}",
                elapsed_ms=int((time.time() - _started) * 1000)))
            print(f"[ingest] 邮件「{_subject}」入库异常："
                  f"{type(exc).__name__}: {exc}", file=sys.stderr)
            traceback.print_exc()
        else:
            _LOG.info("邮件入库结束", extra=log_fields(
                added=local.get("added"),
                merged_versions=local.get("merged_versions"),
                skipped_dup=local.get("skipped_dup"),
                failed=local.get("failed"),
                parse_failed=local.get("parse_failed"),
                elapsed_ms=int((time.time() - _started) * 1000)))
    return local


def _merge_mail_report(dst: dict, src: dict) -> None:
    for k in _MAIL_COUNT_KEYS:
        if src.get(k):
            dst[k] = int(dst.get(k) or 0) + int(src.get(k) or 0)
    for k in ("batch_limit_hit", "retry_pending", "uidvalidity_reset"):
        if src.get(k):
            dst[k] = src[k]
    if src.get("blocked_files"):
        dst["blocked_files"] = list(src["blocked_files"])
    if src.get("details"):
        dst.setdefault("details", []).extend(src["details"])


def sync_mailbox(jd: dict, tiers: dict, db_path: str, job_id: int | None = None,
                 use_llm: bool = False, llm_conf: dict | None = None,
                 cfg: dict | None = None, progress_tid: str | None = None,
                 limit: int = 200, on_progress=None) -> dict:
    """拉取邮箱 → 入库。统一的"收简历"动作。

    v1.29.4（业务方）：带 `progress_tid`（且 imap 模式）时按**逐封**处理 ——
      · 先生出总数（"已发现 N 封"），再每收完一封报一次进度；
      · 每封之间检查中断旗（`request_stop`），"读完当前这封"就停下，
        游标停在最后成功处理的那封（下次从这里继续，不重复、不丢件）；
      · 每封入库**不单独挂分析**，整批结束后挂一次 —— "抓一个分析一个"
        会把进度与提示窗口搅乱，业务方点名不要。
    不带 progress_tid 时行为与旧版一致（一次性拉全再入库，分析钩子在 ingest_mails 里）。
    """
    cfg = cfg or mb.load_config()
    started = time.time()
    if cfg.get("mode") == "off":
        return {"mode": "off", "mails": 0, "added": 0,
                "message": "邮箱抓取已在 config/mailbox.json 中关闭"}
    ic = cfg.get("imap") or {}
    folder_name = ic.get("folder", "INBOX")
    # v1.29.4：游标按账号隔离（换收信账号不再共享同一个 UID 游标）
    account = f"{ic.get('user') or ''}@{ic.get('host') or ''}"
    conn = db.connect(db_path)
    cursor_raw = db.email_cursor(conn, folder_name)
    cursor = _cursor_load(cursor_raw, account)
    # UIDVALIDITY 是 UID 的命名空间；邮箱重建/迁移后它会变，旧 UID 游标失效。
    old_uidvalidity = (str(cursor_raw.get("uidvalidity") or "")
                       if isinstance(cursor_raw, dict) else "")
    cursor_uidvalidity = old_uidvalidity
    # 死信自动重试：每次收取额外带上少量已转死信的 UID（在游标之前，
    # 正常增量搜索拿不到）。限量 + 只重试未超过上限的，坏邮件不会每批都拖很久。
    retry_uids: list[str] = []
    if cfg.get("mode") == "imap":
        try:
            retry_uids = db.dead_letter_retry_uids(
                conn, folder_name, limit=5, max_retry=10,
                uidvalidity=old_uidvalidity)
        except Exception as exc:                             # noqa: BLE001
            print(f"[ingest] 读取死信重试清单失败（不影响正常收取）："
                  f"{type(exc).__name__}: {exc}", file=sys.stderr)
    conn.close()

    newest = cursor or ""
    stopped = False
    _LOG.info("邮箱收取开始", extra=log_fields(
        mode=cfg.get("mode"), account=account or "(未配置)", folder=folder_name,
        task=progress_tid, cursor=cursor or "(无)", limit=limit,
        retry_dead=len(retry_uids), use_llm=bool(use_llm)))
    if retry_uids:
        _emit_progress(on_progress, phase="download", started=started,
                       message=f"本批附带重试 {len(retry_uids)} 封死信邮件…")
    def _mb_progress(msg, done=None, total=None):
        """IMAP 阶段进度：连接 → 登录 → 搜索 → 下载第 N 封。
        以前整段只写“正在连接邮箱并下载新邮件…”，大邮箱会被误认为卡死。"""
        update_progress(progress_tid, message=msg, done=done, total=total)
        _emit_progress(on_progress, phase="download", started=started,
                       message=msg, done=done, total=total)
    _emit_progress(
        on_progress, phase="download", started=started,
        message=("正在连接邮箱并下载新邮件…"
                 if cfg.get("mode") == "imap" else "正在读取演练目录中的邮件…"))

    if cfg.get("mode") == "imap" and (progress_tid or on_progress):
        # ---- 逐封模式：先总数、再逐封（可停止、可接力分析）----
        report: dict = {"mails": 0, "attachments": 0, "added": 0, "merged_versions": 0,
                        "skipped_dup": 0, "failed": 0, "no_attachment": 0,
                        "from_mail_body": 0,
                        "parse_failed": 0, "routed": 0, "unassigned": 0,
                        "other_attachments": 0, "other_saved": 0, "other_failed": 0,
                        "other_reused": 0, "attachments_skipped": 0, "details": []}
        total = 0
        done = 0
        mailbox_total = 0
        # 关键：**先把新邮件全部下载完，再离线入库**。
        #
        # 以前是"下载一封 → OCR/模型处理几十秒 → 再下载下一封"：IMAP
        # 连接在 OCR 期间空闲，企业邮/代理会按空闲超时把它断掉，表现就是
        # 收了几封后 ConnectionResetError，然后靠重连硬撑。
        #
        # 现在先一次性下载（连接一直有数据流动，不会被空闲超时），
        # 下载完关闭连接，再慢慢入库。下载失败仍按退避无限重试；
        # 用户停止、服务关闭、全部收完是仅有的三种结束条件。
        retries = 0
        mails: list[dict] = []
        uv_reset_done = False
        fetch_error: dict = {}
        while True:
            try:
                update_progress(progress_tid, message="正在连接邮箱并下载新邮件…")
                _emit_progress(on_progress, phase="download", started=started,
                               message="正在连接邮箱并下载新邮件…")
                _meta: dict = {}
                mails, _downloaded_upto = mb.fetch_imap(
                    cfg, cursor, limit,
                    should_stop=lambda: stop_requested(progress_tid),
                    meta=_meta, progress_cb=_mb_progress,
                    extra_uids=retry_uids)
                if _meta.get("batch_limit_hit"):
                    report["batch_limit_hit"] = True
                    report["note"] = ("本批达到内存上限，已先处理下载到的邮件；"
                                      "再点一次收取会从游标继续")
                _uv = str(_meta.get("uidvalidity") or "")
                fetch_error = _meta.get("fetch_error") or {}
                # 旧格式游标没有 uidvalidity，无法判断邮箱是否重建过：
                # 安全起见做一次全量重扫（已入库的按 message_id 去重）。
                _legacy_no_uv = bool(cursor) and not old_uidvalidity
                if (_uv and not uv_reset_done
                        and not stop_requested(progress_tid)
                        and ((old_uidvalidity and _uv != old_uidvalidity)
                             or _legacy_no_uv)):
                    # 邮箱 UID 命名空间已重置：旧游标不能再用，从第一封重扫。
                    uv_reset_done = True
                    cursor = ""
                    newest = ""
                    cursor_uidvalidity = _uv
                    retry_uids = []        # 旧命名空间的 UID 不能再拿去重试
                    report["uidvalidity_reset"] = True
                    continue
                if _uv:
                    cursor_uidvalidity = _uv
                break
            except Exception as exc:
                _LOG.warning("邮箱下载异常", extra=log_fields(
                    error=f"{type(exc).__name__}: {exc}",
                    retries=retries, elapsed_ms=int((time.time() - started) * 1000)))
                if stop_requested(progress_tid):
                    stopped = True
                    report.pop("error", None)
                    break
                if not _is_transient_imap_error(exc):
                    report["error"] = str(exc)
                    break
                retries += 1
                report["reconnects"] = retries
                report.pop("error", None)
                if retries >= 8:
                    report["error"] = (
                        f"连接邮箱连续失败 {retries} 次：{type(exc).__name__}: {exc}。"
                        "请检查这台电脑的代理/VPN、杀毒软件是否拦截了 IMAP 下载，"
                        "或稍后重试；已下载的邮件不会丢失。")
                    update_progress(progress_tid, status="error",
                                    message=report["error"])
                    _LOG.error("邮箱下载连续失败，停止重试", extra=log_fields(
                        retries=retries, error=report["error"]))
                    break
                delay = min(60, 2 ** min(retries, 6))
                update_progress(
                    progress_tid,
                    message=(f"连接中断（{type(exc).__name__}），"
                             f"{delay} 秒后第 {retries} 次重试；"
                             f"正在重新下载…"))
                # 退避期间也响应"停止"，不能睡死。
                for _ in range(delay):
                    if stop_requested(progress_tid):
                        stopped = True
                        break
                    time.sleep(1)
                if stopped:
                    break
                continue

        # 下载阶段用户点了停止：立刻停止，不再把刚下载的整批逐封入库。
        # 游标保持不变，下次收取会重新拉取这批邮件（已入库的按 message_id 去重），
        # 不会丢件，也不会让“停止”按钮看起来无效。
        _stopped_during_download = bool(stop_requested(progress_tid))
        if _stopped_during_download:
            stopped = True
            report["note"] = ("下载阶段已停止：本批未入库、游标未推进，"
                              "下次收取会重新拉取这批邮件")
        if not report.get("error") and not stopped:
            total = len(mails)
            # ⚠️ **不要在这里把 newest 推到下载到的最新 UID**。
            # `fetch_imap` 会先把新邮件全部下载完再返回；若用户在此期间
            # 点停止，邮件还没入库，游标却已推到最大 UID —— 下次就从
            # 最大 UID 之后开始，这批邮件永久漏收。游标只跟"成功入库的
            # 最后一封"走（下面的 newest = item["uid"]）。
            report["new_mails"] = total
            _LOG.info("邮件下载完成，开始入库", extra=log_fields(
                task=progress_tid, new_mails=total,
                elapsed_ms=int((time.time() - started) * 1000)))
            update_progress(
                progress_tid, total=total,
                message=(f"已下载 {total} 封新邮件，开始入库…" if total
                         else "没有新邮件"))
            _emit_progress(
                on_progress, phase="parse", done=0, total=total,
                report=report, started=started,
                message=(f"已下载 {total} 封新邮件，开始逐封解析…" if total
                         else "没有新邮件"))
            conc = ingest_concurrency(db_path)
            report["ingest_concurrency"] = conc

            def _mail_subject(item: dict) -> str:
                return str(item.get("subject") or item.get("file_name")
                           or f"UID {item.get('uid') or '?'}")[:120]

            _retry_set = {str(x) for x in retry_uids}

            def _cursor_uid(uid) -> str:
                """死信重试的 UID 不是本批连续区间的终点，不能拿来推进游标。

                否则换账号/空游标时，旧账号一条 UID 5000 的死信会把游标直接
                推到 5000，UID 201..4999 永远拉不到。
                """
                return "" if str(uid) in _retry_set else str(uid or "")

            def _uid_max(cur: str, uid) -> str:
                """游标只进不退（调用方传 `_cursor_uid()` 过滤过的 UID）。"""
                try:
                    return str(uid) if int(uid) > int(cur or 0) else (cur or "")
                except (TypeError, ValueError):
                    return str(uid or cur or "")

            def _mail_items(local: dict, item: dict) -> list[dict]:
                rows = [_progress_item(d) for d in (local.get("details") or [])]
                if rows:
                    return rows
                if local.get("_exc") or local.get("failed") or local.get("other_failed"):
                    st = "failed"
                elif int(local.get("added") or 0):
                    st = "added"
                elif int(local.get("merged_versions") or 0):
                    st = "merged_version"
                elif int(local.get("skipped_dup") or 0):
                    st = "skipped_dup"
                elif int(local.get("no_attachment") or 0):
                    st = "no_attachment"
                else:
                    st = "ok"
                return [{"file": _mail_subject(item), "status": st, "notes": []}]

            def _mail_status(local: dict, item: dict) -> str:
                rows = _mail_items(local, item)
                return str(rows[0].get("status") or "ok") if rows else "ok"

            def _mail_failed(item: dict, local: dict, done_n: int,
                             kind: str) -> tuple[str, int]:
                """处理一封失败邮件：连续失败转死信（越过继续）或停在它之前。

                返回 ("dead"|"stop", 新的 done 计数)。
                kind = "exc"（入库抛异常）或 "att"（附件/补充附件失败）。
                """
                _mid = item.get("message_id") or ""
                _err = str(local.get("_exc") or "")
                if kind == "exc":
                    report["failed"] = int(report.get("failed") or 0) + 1
                _retry = _email_retry_count(db_path, _mid)
                # 本次失败必须且只能记一次：
                #  · 正常在 ingest_mails 里已 bump（_retry>0）→ 不再加；
                #  · record_email 之前就抛异常时台账行根本不存在，UPDATE 永远 0 行，
                #    会永久卡在 retry=0、转不了死信 → 先 INSERT OR IGNORE 占位再记。
                if _mid and _retry <= 0:
                    try:
                        _c = db.connect(db_path)
                        try:
                            db.record_email(_c, {
                                "message_id": _mid,
                                "uid": item.get("uid"),
                                "mailbox": item.get("mailbox"),
                                "uidvalidity": item.get("uidvalidity"),
                                "from_addr": item.get("from_addr"),
                                "subject": item.get("subject"),
                                "received_at": item.get("received_at"),
                                "has_attachment": bool(item.get("attachments")),
                                "attachment_count": len(item.get("attachments") or []),
                            })
                            _retry = db.bump_email_retry(
                                _c, _mid,
                                f"{'入库异常' if kind == 'exc' else '入库失败'}：{_err}".strip("："))
                        finally:
                            _c.close()
                    except Exception:                        # noqa: BLE001
                        pass
                # 只用本封的失败清单：report 里的是整批累计值，会把上一封的附件名
                # 串进这一封的死信文案，HR 会去补错文件。
                _names = local.get("blocked_files") or []
                _names_txt = ("：" + "、".join(_names[:5])) if _names else ""
                _word = "入库异常" if kind == "exc" else "入库失败"
                _marked = False
                if _mid and _retry >= MAX_EMAIL_RETRIES:
                    try:
                        _c = db.connect(db_path)
                        try:
                            _marked = bool(db.mark_email_dead(
                                _c, _mid,
                                f"连续 {_retry} 次{_word}{_names_txt}，已转入死信"))
                        finally:
                            _c.close()
                    except Exception:                        # noqa: BLE001
                        _marked = False
                if _marked:
                    report["dead_lettered"] = int(
                        report.get("dead_lettered") or 0) + 1
                    report["details"].append({
                        "file": item.get("subject") or f"UID {item.get('uid')}",
                        "status": "dead_letter",
                        "uid": item.get("uid"),
                        "message_id": _mid,
                        "notes": [f"连续 {_retry} 次失败{_names_txt}，"
                                  "已跳过并保留为死信；可在邮件记录里手动重试"],
                    })
                    done_n += 1
                    if progress_tid:
                        update_progress(
                            progress_tid, done=done_n,
                            message=f"第 {done_n} 封连续失败，已转入死信并继续")
                    _emit_progress(
                        on_progress, phase="item", done=done_n, total=total,
                        current=_mail_subject(item), status="dead_letter",
                        report=report, started=started,
                        items=[{"file": _mail_subject(item),
                                "status": "dead_letter",
                                "notes": [f"连续 {_retry} 次失败，已转入死信"]}],
                        message=f"第 {done_n} 封连续失败，已转入死信并继续")
                    return "dead", done_n
                report["retry_pending"] = True
                report["blocked_uid"] = item.get("uid") or ""
                report["blocked_message_id"] = _mid
                report["retry_count"] = _retry
                if kind == "exc":
                    report["error"] = f"第 {done_n + 1} 封入库异常：{_err}"
                elif progress_tid:
                    update_progress(
                        progress_tid,
                        message=(f"第 {done_n + 1} 封处理失败，已停在上一封"
                                 f"（第 {_retry} 次；连续 {MAX_EMAIL_RETRIES} 次后自动跳过）"))
                _emit_progress(
                    on_progress, phase="item", done=done_n, total=total,
                    current=_mail_subject(item), status="failed",
                    report=report, started=started,
                    items=[{"file": _mail_subject(item), "status": "failed",
                            "notes": [f"第 {done_n + 1} 封处理失败，已停在上一封"]}],
                    message=(f"第 {done_n + 1} 封处理失败，已停在上一封"
                             f"（第 {_retry} 次；连续 {MAX_EMAIL_RETRIES} 次后自动跳过）"))
                return "stop", done_n

            # 按**有序批次**并发：一批 N 封并行解析，再按原顺序结算游标。
            # 这样中途失败时游标只推进到失败那封之前，后面的邮件下次重扫，
            # 已入库的按 message_id 去重——不丢件，最坏只是重复解析几封。
            idx = 0
            abort = False
            while idx < len(mails) and not abort:
                if stop_requested(progress_tid):
                    stopped = True
                    if progress_tid:
                        update_progress(
                            progress_tid,
                            message=f"已停止：完成 {done} / {total} 封后按你的要求停下")
                    break
                batch = mails[idx:idx + conc]
                _subjects = [_mail_subject(it) for it in batch]
                _emit_progress(
                    on_progress, phase="parse", done=done, total=total,
                    current="、".join(_subjects[:2]), report=report,
                    started=started,
                    message=(f"正在解析第 {idx + 1}–{idx + len(batch)} 封"
                             f"（共 {total} 封）：{_subjects[0] if _subjects else ''}"))
                if conc <= 1:
                    outs = [_ingest_mail_item(
                        it, cfg=cfg, jd=jd, tiers=tiers, db_path=db_path,
                        job_id=job_id, use_llm=use_llm, llm_conf=llm_conf)
                        for it in batch]
                else:
                    with ThreadPoolExecutor(
                            max_workers=conc,
                            thread_name_prefix="ingest-mail") as ex:
                        outs = list(ex.map(
                            lambda it: _ingest_mail_item(
                                it, cfg=cfg, jd=jd, tiers=tiers,
                                db_path=db_path, job_id=job_id,
                                use_llm=use_llm, llm_conf=llm_conf),
                            batch))
                idx += len(batch)
                for item, local in zip(batch, outs):
                    _merge_mail_report(report, local)
                    if local.get("_exc"):
                        action, done = _mail_failed(item, local, done, "exc")
                        if action == "dead":
                            newest = _uid_max(newest, _cursor_uid(item.get("uid")))
                            continue
                        abort = True
                        break
                    if int(local.get("failed") or 0) or int(local.get("other_failed") or 0):
                        action, done = _mail_failed(item, local, done, "att")
                        if action == "dead":
                            newest = _uid_max(newest, _cursor_uid(item.get("uid")))
                            continue
                        abort = True
                        break
                    newest = _uid_max(newest, _cursor_uid(item.get("uid")))
                    done += 1
                    if progress_tid:
                        update_progress(progress_tid, done=done)
                    _emit_progress(
                        on_progress, phase="item", done=done, total=total,
                        current=_mail_subject(item),
                        status=_mail_status(local, item), report=report,
                        started=started, items=_mail_items(local, item),
                        message=f"已处理 {done}/{total} 封：{_mail_subject(item)}")
                    # 长批次每 25 封落一次游标；被强杀后下次从断点继续。
                    if done % 25 == 0 and newest:
                        _cursor_save(db_path, folder_name, account, newest,
                                     cursor_uidvalidity)
        # 单封 FETCH/解析失败：已下载并在它之前的邮件已经入库，游标停在
        # 最后一封成功处；这一封及之后的邮件下次重试，不能静默越过。
        if fetch_error and not stopped and not report.get("error"):
            _eu = str(fetch_error.get("uid") or "?")
            _er = str(fetch_error.get("reason") or "未知原因")
            _fmid = (f"imap:{folder_name}:{cursor_uidvalidity}:{_eu}"
                     if cursor_uidvalidity
                     else f"imap:{folder_name}:{_eu}")
            _fretry = 0
            if _eu.isdigit():
                try:
                    _c = db.connect(db_path)
                    try:
                        if not _c.execute(
                                "SELECT 1 FROM email_messages WHERE message_id=?",
                                (_fmid,)).fetchone():
                            db.record_email(_c, {
                                "message_id": _fmid, "uid": _eu,
                                "mailbox": folder_name,
                                "uidvalidity": cursor_uidvalidity,
                                "from_addr": "", "subject": "（无法下载/解析的邮件）",
                                "received_at": db.now(), "has_attachment": False,
                                "attachment_count": 0, "error": _er,
                            })
                        _fretry = db.bump_email_retry(_c, _fmid, _er)
                    finally:
                        _c.close()
                except Exception:                            # noqa: BLE001
                    _fretry = 0
            report["blocked_uid"] = _eu
            report["blocked_message_id"] = _fmid
            report["retry_count"] = _fretry
            _marked = False
            if _fretry >= MAX_EMAIL_RETRIES and _eu.isdigit():
                try:
                    _c = db.connect(db_path)
                    try:
                        _marked = bool(db.mark_email_dead(
                            _c, _fmid,
                            f"连续 {_fretry} 次下载/解析失败，已转入死信"))
                    finally:
                        _c.close()
                except Exception:                            # noqa: BLE001
                    _marked = False
            if _marked:
                # 越过这封继续拉后面的；下次收取从它的下一封开始。
                # 注意：不能同时改 cursor，否则函数末尾的
                # `newest != cursor` 会认为“没有变化”而不落盘。
                newest = _uid_max(newest, _cursor_uid(_eu))
                report["dead_lettered"] = int(report.get("dead_lettered") or 0) + 1
                report["details"].append({
                    "file": f"UID {_eu}", "status": "dead_letter",
                    "uid": _eu, "message_id": _fmid,
                    "notes": [f"连续 {_fretry} 次下载/解析失败，已跳过并保留为死信；"
                              "可在邮件记录里手动重试"],
                })
                report["retry_pending"] = True
            else:
                report["error"] = (f"邮件 UID {_eu} 下载/解析失败：{_er}；"
                                   "已停在它之前，下次会重试")
                report["retry_pending"] = True
        # 整批结束后挂一次分析（中途停止时分析"已收到的这批"）
        _emit_progress(
            on_progress, phase="done", done=done, total=total,
            status=("stopped" if stopped else ("error" if report.get("error") else "done")),
            report=report, started=started,
            message=(f"邮箱收取结束：新邮件 {total} 封，新增 {report.get('added', 0)} 人，"
                     f"同人新版本 {report.get('merged_versions', 0)} 份，"
                     f"重复 {report.get('skipped_dup', 0)} 份，"
                     f"失败 {report.get('failed', 0)} 份"))
        spawn_auto_analysis(db_path, report)
    else:
        # ---- 旧路径（eml 演练模式 / 不带进度的调用）----
        _uv_reset_done = False
        try:
            if cfg.get("mode") == "imap":
                # 无进度条调用（助手 / CLI）也要尊重 limit 与 UIDVALIDITY：
                # 旧版走 mb.incoming() 固定 200 封，且邮箱重建后旧游标只会回显
                # 最大 UID、被过滤成空结果，新邮件永远收不进来。
                while True:
                    _meta: dict = {}
                    mails, new_cursor = mb.fetch_imap(
                        cfg, cursor, limit, meta=_meta, extra_uids=retry_uids)
                    _uv = str(_meta.get("uidvalidity") or "")
                    if (_uv and not _uv_reset_done
                            and ((old_uidvalidity and _uv != old_uidvalidity)
                                 or (cursor and not old_uidvalidity))):
                        _uv_reset_done = True
                        cursor = ""
                        newest = ""
                        cursor_uidvalidity = _uv
                        retry_uids = []
                        report["uidvalidity_reset"] = True
                        continue
                    if _uv:
                        cursor_uidvalidity = _uv
                    break
            else:
                mails, new_cursor = mb.incoming(cfg, cursor)
        except Exception as exc:
            return {"mode": cfg.get("mode"), "mails": 0, "added": 0, "error": str(exc)}
        if progress_tid:
            update_progress(progress_tid, total=len(mails),
                            message=f"已发现 {len(mails)} 封邮件，开始收取…")
        _emit_progress(on_progress, phase="parse", done=0, total=len(mails),
                       started=started,
                       message=f"已发现 {len(mails)} 封邮件，正在收取…")
        report = ingest_mails(mails, cfg, jd, tiers, db_path, job_id, use_llm, llm_conf)
        # 旧路径没有逐封 `_mail_failed`：这里按台账补上同样的死信语义。
        # 只把游标推进到「已处理 或 已转死信」的最后一封 —— 永久失败的邮件
        # 连续 MAX_EMAIL_RETRIES 次后转死信并越过；否则游标永远停在同一封，
        # 后面的邮件每次重扫都收不进来。
        _ok_uid = cursor or ""
        _dead = 0
        _blocked = False
        _retry_set_old = {str(x) for x in retry_uids}

        def _old_uid_max(cur, uid) -> str:
            """旧路径游标也只进不退；死信重试 UID 不参与推进游标。"""
            raw = str(uid or "")
            if not raw or raw in _retry_set_old:
                return cur or ""
            try:
                return raw if int(raw) > int(cur or 0) else (cur or "")
            except (TypeError, ValueError):
                return raw or (cur or "")

        try:
            _c = db.connect(db_path)
            try:
                for _it in mails:
                    _u = str(_it.get("uid") or "")
                    if not _u or _u in _retry_set_old:
                        continue                             # 死信重试不决定本批游标
                    _row = _c.execute(
                        "SELECT processed, dead_letter, retry_count "
                        "FROM email_messages WHERE message_id=?",
                        (_it.get("message_id") or "",)).fetchone()
                    if _row is not None and (_row["processed"] or _row["dead_letter"]):
                        if not _blocked:
                            _ok_uid = _old_uid_max(_ok_uid, _u)
                        continue
                    _retry = int((_row["retry_count"] if _row is not None else 0) or 0)
                    if _row is not None and _retry >= MAX_EMAIL_RETRIES:
                        db.mark_email_dead(
                            _c, _it.get("message_id") or "",
                            f"连续 {_retry} 次失败，已转入死信")
                        _report_item = {
                            "file": _it.get("subject") or f"UID {_u}",
                            "status": "dead_letter",
                            "notes": [f"连续 {_retry} 次失败，已转入死信"]}
                        report.setdefault("details", []).append(_report_item)
                        _dead += 1
                        if not _blocked:
                            _ok_uid = _old_uid_max(_ok_uid, _u)
                    else:
                        # 还有重试预算：游标停在这封之前，下次继续重试它。
                        _blocked = True
            finally:
                _c.close()
        except Exception as exc:                             # noqa: BLE001
            print(f"[ingest] 旧路径死信结算失败（不影响已入库邮件）："
                  f"{type(exc).__name__}: {exc}", file=sys.stderr)
        if _dead:
            report["dead_lettered"] = _dead
        # 还有失败的邮件没转死信：游标只能停在它之前，不能用 new_cursor 越过。
        newest = (_old_uid_max(newest, _ok_uid) if _blocked
                  else _old_uid_max(_old_uid_max(newest, _ok_uid),
                                    new_cursor))
        if report.get("failed") or report.get("other_failed"):
            report["retry_pending"] = True
        if progress_tid:
            update_progress(progress_tid, done=len(mails))
        _emit_progress(
            on_progress, phase="done", done=len(mails), total=len(mails),
            status=("error" if report.get("error") else "done"),
            report=report, started=started,
            message=(f"邮箱收取结束：新邮件 {len(mails)} 封，"
                     f"新增 {report.get('added', 0)} 人，"
                     f"同人新版本 {report.get('merged_versions', 0)} 份，"
                     f"重复 {report.get('skipped_dup', 0)} 份，"
                     f"失败 {report.get('failed', 0)} 份"))

    report["mode"] = cfg.get("mode")
    if stopped:
        report["stopped"] = True
    # ⚠️ 中途停止/报错也走这里：游标停在"最后成功处理的那封"，下次继续。
    # 写失败只降级为警告（v1.24.11 口径不变），报告里带 cursor_saved=False。
    if cfg.get("mode") == "imap" and newest and newest != (cursor or ""):
        _ok, _err = _cursor_save(db_path, folder_name, account, newest,
                                 cursor_uidvalidity)
        if not _ok:
            report["cursor_saved"] = False
            report["cursor_error"] = _err
    _LOG.info("邮箱收取结束", extra=log_fields(
        mode=cfg.get("mode"), task=progress_tid, mails=report.get("mails"),
        added=report.get("added"), merged_versions=report.get("merged_versions"),
        skipped_dup=report.get("skipped_dup"), failed=report.get("failed"),
        parse_failed=report.get("parse_failed"),
        stopped=bool(report.get("stopped")),
        error=report.get("error") or report.get("cursor_error") or None,
        elapsed_ms=int((time.time() - started) * 1000)))
    return report


# ============================================================
# 入库即分析（v1.8）：把"人点一下才出分析"变成"进门就有判断"
# ============================================================

def _insight_targets(report: dict) -> list[dict]:
    """挑出需要自动分析的结果：新增（added）与新版本归档（merged_version）。

    跳过重复件与失败件——它们没有新的候选人信息，分析也没有意义。
    """
    out: list[dict] = []
    seen: set[tuple[int, int]] = set()
    for d in report.get("details") or []:
        if (d.get("status") in ("added", "merged_version")
                and not d.get("reused_document")
                and d.get("candidate_id") and d.get("application_id")):
            key = (int(d["candidate_id"]), int(d["application_id"]))
            # 增量：同一人同一投递在同一批里只分析一次（重复解析同一份简历、
            # 或多封邮件指向同一人时，不会把模型调用打两遍）。
            if key in seen:
                continue
            seen.add(key)
            out.append({"candidate_id": key[0], "application_id": key[1]})
    return out


def _mark_insight_state(conn, application_id: int, state: str) -> None:
    """记录一条投递的大模型分析状态（v6.6.11）。

    只写 `insight_state`（done/failed）与 `insight_at`，**不动档位、阶段、岗位**。
    `insight_at` 只在模型真的给出结论时写（`done`）；规则降级写 `failed`，
    这样「待分析」仍只留给从没进过大模型的人——用户明确要求的口径：
    **只有没进过 LLM 分析的人，才显示「待分析」**。
    """
    if not application_id:
        return
    try:
        _now = db.now()
        if state == "done":
            conn.execute(
                "UPDATE applications SET insight_state='done', insight_at=?, "
                "updated_at=? WHERE id=?", (_now, _now, int(application_id)))
        else:
            conn.execute(
                "UPDATE applications SET insight_state=?, updated_at=? WHERE id=?",
                (state, _now, int(application_id)))
        conn.commit()
    except Exception as exc:                               # noqa: BLE001
        print(f"[analyze] 写分析状态失败（分析结论不受影响）："
              f"{type(exc).__name__}: {exc}", file=sys.stderr)


def analyze_one(conn, candidate_id: int, application_id: int,
                source: str = "auto_ingest",
                wlock: threading.RLock | None = None,
                job_id: int | None = None) -> dict | None:
    """给一位候选人跑一次分析并落库，返回落库的 insight（失败返回 None）。

    **自动与手动共用这一份逻辑**（v1.13.4）："入库即分析"开关关掉后，HR 手动批量
    触发走的是同一段代码——不然两条路会各自漂移，最后"手动分析出来的"和
    "自动分析的"口径不一致，那比没有开关更糟。
    分析只写 `candidate_insights` 与「系统建议档位」，**不动 HR 已确认的档位、
    不动阶段、不动岗位**。

    `job_id`（v6.6.11）：归岗/改岗位后的重算。必须**显式指定刚归的岗位**，
    不能走 `resolve_candidate_job` 按"最近一条已归岗投递"猜——一个人有多条投递时，
    那条规则可能选到另一个岗位的 JD，分析结论就会张冠李戴。

    `wlock`（v1.24.8）：并发分析时传入共享连接的写锁。**只在落库那一小段加锁**，
    读与模型调用都不持锁——并发收益 99.98% 来自"并行等模型"，不要自己掐掉。
    不传 wlock 就是单线程用法（手动触发、单元测试），行为不变。
    """
    from .pipeline.analyze import auto_insight     # 延迟导入，避免模块环
    lk = wlock or threading.RLock()
    with lk:
        cand = db.candidate_detail(conn, candidate_id)
        if not cand:
            _mark_insight_state(conn, application_id, "failed")
            return None
        apps = cand.get("applications") or []
        app_row = next((a for a in apps if a.get("id") == application_id),
                       apps[0] if apps else {})
        if job_id:
            # 已明确归到这个岗位：JD 就是它，别再按"最近一条"猜
            _job = db.get_job(conn, int(job_id)) or {}
            jd = db._fill_jd_meta(db.job_of(conn, int(job_id)), _job)
        else:
            # 未归岗时 jd 为 None —— 不硬套默认尺子，但仍产出简历画像
            jd, _meta = db.resolve_candidate_job(conn, cand)
        # 读完收一次事务，别把只读事务带进后面的网络等待
        try:
            conn.commit()
        except Exception:                 # noqa: BLE001 — 兜底即可
            pass

    # ↓ 这一段**不持锁**：耗时 6~15 秒的网络调用，并发全靠它
    ins = auto_insight(cand, jd, app_row)
    if not ins:
        _mark_insight_state(conn, application_id, "failed")
        return None

    # 项目经历：**入库分析阶段一并提炼并缓存**（v5.0.1）。
    # 过去只在前端打开档案时按需调模型，HR 每点一个人都要等十几秒；
    # 现在随自动分析预先算好，点开档案直接命中缓存。已有缓存不重复调用；
    # 完整重分析会先清空缓存（server.reanalyze），因此换简历后仍会重炼。
    proj_payload = None
    if not cand.get("projects_checked"):
        raw_text = str(cand.get("raw_text") or "").strip()
        if raw_text:
            try:
                from .agent import llm as _llm
                _cfg = _llm.load_cfg() or {}
                if _cfg.get("enabled", True) and _cfg.get("api_key"):
                    from .pipeline import projects as projects_mod
                    proj_payload = projects_mod.summarize(raw_text, _cfg)
            except Exception as exc:                       # noqa: BLE001
                print(f"[projects] 候选人#{candidate_id} 项目经历预提炼失败："
                      f"{type(exc).__name__}: {exc}", file=sys.stderr)

    # 落库：只包住写操作，串行化的成本约 1.7ms，可忽略
    with lk:
        # v6.6.11：调用期间岗位被改/被取消 → 本次结论按旧岗位算，整条作废。
        # 不写 insight、不写档位，交给最新一次归岗任务重跑（避免"新岗位 + 旧结论"）。
        if job_id:
            _cur_job = conn.execute(
                "SELECT job_id FROM applications WHERE id = ?",
                (application_id,)).fetchone()
            if _cur_job is not None and _cur_job["job_id"] != int(job_id):
                print(f"[analyze] 候选人#{candidate_id} 投递#{application_id} "
                      f"分析期间岗位已变更，本次结论作废", file=sys.stderr)
                _mark_insight_state(conn, application_id, "failed")
                return None
        db.upsert_insight(conn, candidate_id, application_id,
                          summary=ins.get("summary") or "",
                          reasons=ins.get("reasons"),
                          risks=ins.get("risks"),
                          evidence=ins.get("evidence"),
                          source=ins.get("source") or source,
                          model=ins.get("model") or "",
                          business_direction=ins.get("business_direction"))
        if proj_payload is not None:
            db.update_candidate(conn, candidate_id,
                                projects_json=json.dumps(proj_payload, ensure_ascii=False))
        # 模型建议档位 → 更新 tier_suggested（HR 未确认时才更新）
        mt = ins.get("suggested_tier")
        if mt and mt in tiers_mod.all_tiers() and application_id:
            ar = conn.execute(
                "SELECT tier_suggested, tier_final, job_id FROM applications WHERE id=?",
                (application_id,)).fetchone()
            # v6.6.11：归岗后重算期间，HR 可能又改了岗位/取消了归岗。
            # 这时本次结论是按**旧岗位**算的，不能再写回档位（会张冠李戴）。
            _stale_job = bool(job_id and ar and ar["job_id"] != int(job_id))
            # v1.24.15：这里曾经只有"HR 未确认"一个条件，而注释写着「D 不覆盖」——
            # 代码根本没实现。学历不够的人若因未归岗被存成 C，模型就能改成 A。
            # 现在由 auto_insight 产出的 `edu_gate` 现算裁决，
            # 并且**只有学历门槛判出的 D 才冻结**——模型自己判的 D
            # （学历达标但业务方向不对口）在后续分析里仍可改写，
            # 否则会把正常的重判一并锁死。
            gate = ins.get("edu_gate") or tier_mod.edu_gate(cand, jd or {})
            _edu_locked = bool(gate.get("failed"))
            _t, _src = tier_mod.lock_tier(mt if _edu_locked else None,
                                          None if _edu_locked else mt, gate)
            if _t != mt:
                print(f"[analyze] 候选人#{candidate_id} 模型建议 {mt} 档被学历门槛否决"
                      f"（{gate.get('edu')}<{gate.get('edu_min')}），保留 {_t}", file=sys.stderr)
                mt = _t
            if ar and not ar["tier_final"] and not _stale_job \
                    and ar["tier_suggested"] != mt \
                    and not (_edu_locked and ar["tier_suggested"] == tiers_mod.hard_shortfall_tier()
                             and mt != tiers_mod.hard_shortfall_tier()):
                conn.execute(
                    "UPDATE applications SET tier_suggested=?, updated_at=? WHERE id=?",
                    (mt, db.now(), application_id))
                conn.commit()
                print(f"[analyze] 候选人#{candidate_id} 档位 "
                      f"{ar['tier_suggested']} → {mt}（{_src}）", file=sys.stderr)
        # v6.6.11：只有模型真的给出了结论才记「分析过」（insight_at）。
        # 规则降级（model 为空）不能算——否则一个从没进过模型的人会被当成已分析，
        # 状态从「待分析」变成「待重算」，反而掩盖了"模型没跑"这件事。
        _mark_insight_state(conn, application_id,
                            "done" if ins.get("model") else "failed")
    return ins


def spawn_auto_analysis(db_path: str, report: dict, limit: int = 0) -> int:
    """把入库结果排入后台分析队列，返回排队条数。

    `limit=0`（默认）= **本次导入的全部**都分析（v1.23.4）。
    原来默认 20：一次导入 200 份只分析前 20 份，剩下的要 HR 手动点
    「分析待分析的人」——HR 的原话是「我导入的全部分析就好了，反正我是有开关的」。
    关掉自动分析有专门的开关（`auto_insight_on_ingest`），不需要再用条数隐式截断。

    并发度由「系统配置 → 运行设置 → 分析并发」控制（`analysis_concurrency`，
    默认 1，可设 1–6）。每个分析线程用自己的连接；偶发的 SQLite 锁冲突
    由重试吸收，连续失败则记录并继续下一个人，不影响已入库结果。

    设计约束：
    1) **异步且不阻断**：分析再慢、模型再挂，入库结果都已返回，
       HR 看到的"新增 4"就是真的新增了 4；
    2) **不碰档位**：只写候选人的分析文本（`candidate_insights`），
       档位/阶段/岗位一律不动——自动分析不等于自动决定；
    3) **失败只记录**：单条失败不影响其余，也不会让入库报错；
    4) **可用 `TP_AUTO_INSIGHT=0` 关闭**（自检用），也可用**产品开关**
       `auto_insight_on_ingest` 关闭（v1.13.4，HR 自己在界面上关）。
       关掉时把**跳过条数**写进 report，让入库结果如实说明"这几个人没分析"，
       并提示可手动批量触发——不能让人误以为"已经分析过了"。
    """
    if os.environ.get("TP_AUTO_INSIGHT", "1") == "0":
        return 0
    targets_all = _insight_targets(report)
    # 产品开关：默认开（保持既有行为）；关掉时入库不自动调模型
    try:
        _c = db.connect(db_path)
        _on = bool(db.get_setting(_c, "auto_insight_on_ingest", True))
        _c.close()
    except Exception as exc:                               # noqa: BLE001
        print(f"[auto_insight] 读开关失败，按默认开启处理："
              f"{type(exc).__name__}: {exc}", file=sys.stderr)
        _on = True
    if not _on:
        report["insight_skipped"] = len(targets_all)
        return 0
    # limit<=0 = 不截断（全部分析）
    targets = targets_all if int(limit) <= 0 else targets_all[:int(limit)]
    if not targets:
        return 0

    # 先读并发度（主线程），报告里如实写出去；线程里不再改这个字段。
    conc = analyze_concurrency(db_path)
    report["insight_concurrency"] = conc

    def _work(tid: str) -> None:
        # 每人一条自己的连接；默认串行（v1.24.8 的稳定路径），
        # 在「系统配置 → 运行设置」把分析并发调到 2–6 后走线程池。
        # 并发时写库冲突由 `_one` 内的重试吸收；单条失败只记数，不影响其余。
        # 进度（v1.24.9）：每完成一人就 update_progress，前端轮询画进度条。
        done = {"ok": 0, "fail": 0}
        _lock = threading.Lock()

        def _one(t: dict) -> bool:
            conn = None
            try:
                conn = db.connect(db_path)
                # 并发写同一个 WAL 库时偶发 locked/readonly：重试一次即可。
                for attempt in range(2):
                    try:
                        analyze_one(conn, t["candidate_id"], t["application_id"],
                                    source="auto_ingest")
                        break
                    except sqlite3.OperationalError as exc:
                        if attempt == 1 or not any(
                                m in str(exc).lower() for m in _DB_BUSY_MARKERS):
                            raise
                        time.sleep(0.6)
                return True
            except Exception as exc:                   # noqa: BLE001 — 单条失败不扩散
                print(f"[auto_insight] 候选人#{t['candidate_id']} 分析失败："
                      f"{type(exc).__name__}: {exc}", file=sys.stderr)
                traceback.print_exc()                  # 堆栈落盘，便于定位
                return False
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:                  # noqa: BLE001
                        pass

        def _note(ok: bool) -> None:
            with _lock:
                done["ok" if ok else "fail"] += 1
                update_progress(tid, done=done["ok"] + done["fail"],
                                failed=done["fail"])

        try:
            if conc <= 1:
                for t in targets:
                    _note(_one(t))
            else:
                with ThreadPoolExecutor(
                        max_workers=conc,
                        thread_name_prefix="auto-insight") as ex:
                    for ok in ex.map(_one, targets):
                        _note(ok)
        finally:
            update_progress(tid, status="done",
                            message=(f"成功 {done['ok']} 人"
                                     + (f"，失败 {done['fail']} 人"
                                        if done["fail"] else "")))
        print(f"[auto_insight] 完成 {done['ok']} 条，失败 {done['fail']} 条"
              f"（并发 {conc}）", file=sys.stderr)
        # 事件触发：本批分析完成后做一次轻量主动巡检（去重窗口防止重复提醒）
        try:
            from .agent import proactive as _proactive
            _pconn = db.connect(db_path)
            try:
                _proactive.scan_and_propose(_pconn, max_per_run=5)
            finally:
                _pconn.close()
        except Exception as _exc:                       # noqa: BLE001
            print(f"[auto_insight] 主动巡检跳过：{type(_exc).__name__}: {_exc}",
                  file=sys.stderr)

    # 登记进度任务，task_id 写进 report，前端轮询 /api/tasks/{task_id}（v1.24.9）
    # meta 带上 phase 与上一阶段 report：页面刷新/服务重启后能直接认出
    # "这是分析阶段"，而不是误当成收取阶段、把统计全显示成 0。
    tid = register_progress("入库后自动分析", len(targets), db_path=db_path,
                            meta={"phase": "insight", "report": dict(report)})
    report["insight_task_id"] = tid

    # 后台异步跑，不阻断入库结果返回（HR 看到的"新增 N"是真的新增）
    threading.Thread(target=_work, name="auto-insight", daemon=True,
                     args=(tid,)).start()

    report["insight_queued"] = len(targets)
    report["insight_concurrency"] = conc
    return len(targets)


# ============================================================
# 归岗/改岗位后自动重算档位（v6.6.11）
# ============================================================

_ASSIGN_ANALYSIS_LOCK = threading.Lock()
#: 正在排队/运行中的 (库路径, application_id)。同一投递重复归岗只跑一次，
#: 避免 HR 连点两下就在后台重复调用两次模型。
_ASSIGN_ANALYSIS_INFLIGHT: set[tuple[str, int]] = set()
#: 每个投递**最近一次**的分析请求（seq + entry）。为什么需要它：
#: 分析跑到一半 HR 又把岗位改成另一个时，不能直接丢弃新请求——
#: 否则跑完的是旧岗位的结论，档案显示的就是"新岗位 + 旧岗位分析"。
#: 记下最新请求，当前这次跑完后按最新岗位再跑一次。
_ASSIGN_ANALYSIS_LATEST: dict[tuple, dict] = {}
_ASSIGN_ANALYSIS_SEQ = 0


def spawn_assign_analysis(db_path: str, targets: list[dict],
                          source: str = "assign_job") -> int:
    """归岗/改岗位后，后台按**新岗位 JD** 重跑一次大模型分析，返回排队条数。

    为什么归岗必须自动分析：`assign_job` 只跑规则通道（学历门槛 + 技能命中），
    档位本来要模型给；不触发分析，归岗后档位就是空的，界面只能显示「待分析」，
    看起来像这个人从没被分析过——HR 已明确指出这是错的。

    约束与入库自动分析完全一致：
      · 只写 `candidate_insights` 与「系统建议档位」，不动阶段/岗位/HR 已定档；
      · 后台异步、**不阻断归岗接口返回**（模型一次 6~15 秒，批量归岗不能逐个等）；
      · 模型未启用 / `TP_AUTO_INSIGHT=0` 时直接跳过（不排队，避免界面永远「分析中」）。
    """
    if not targets:
        return 0
    if os.environ.get("TP_AUTO_INSIGHT", "1") == "0":
        return 0
    try:
        from .agent import llm as _llm
        _cfg = _llm.load_cfg() or {}
        if not (_cfg.get("enabled", True) and _cfg.get("api_key")):
            return 0
    except Exception as exc:                               # noqa: BLE001
        print(f"[assign_insight] 读取模型配置失败，跳过自动分析："
              f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 0

    key_db = os.path.abspath(db_path) if db_path and db_path != ":memory:" else db_path
    global _ASSIGN_ANALYSIS_SEQ
    queued: list[dict] = []
    deferred = 0
    with _ASSIGN_ANALYSIS_LOCK:
        for t in targets:
            try:
                aid = int(t.get("application_id") or 0)
            except (TypeError, ValueError):
                continue
            if not aid:
                continue
            key = (key_db, aid)
            entry = {"application_id": aid,
                     "candidate_id": int(t.get("candidate_id") or 0),
                     "job_id": t.get("job_id")}
            _ASSIGN_ANALYSIS_SEQ += 1
            _ASSIGN_ANALYSIS_LATEST[key] = {"seq": _ASSIGN_ANALYSIS_SEQ,
                                            "entry": entry}
            if key in _ASSIGN_ANALYSIS_INFLIGHT:
                deferred += 1     # 已在跑：跑完会按最新请求再跑，这里不重复排队
                continue
            _ASSIGN_ANALYSIS_INFLIGHT.add(key)
            queued.append(entry)
    if not queued:
        return deferred

    # 先把状态写成 queued（同步可见，刷新页面就能看到「分析中」），再起后台线程
    try:
        _c = db.connect(db_path)
        try:
            _now = db.now()
            for t in queued:
                _c.execute("UPDATE applications SET insight_state='queued', "
                           "updated_at=? WHERE id=?", (_now, t["application_id"]))
            _c.commit()
        finally:
            _c.close()
    except Exception as exc:                               # noqa: BLE001
        print(f"[assign_insight] 写队列状态失败（分析照常进行）："
              f"{type(exc).__name__}: {exc}", file=sys.stderr)

    conc = analyze_concurrency(db_path) if db_path else 1

    def _one(t: dict) -> bool:
        aid = int(t["application_id"])
        key = (key_db, aid)
        while True:
            # 取这次要跑的"最新请求"：如果上一次跑的时候 HR 又改了岗位，
            # 最新请求已经换成新岗位，这一次结束会再跑一遍（见下面 seq 比较）。
            with _ASSIGN_ANALYSIS_LOCK:
                _latest = _ASSIGN_ANALYSIS_LATEST.get(key)
                _seq = _latest["seq"] if _latest else 0
                cur = dict(_latest["entry"]) if _latest else dict(t)
            conn = None
            ok = True
            try:
                conn = db.connect(db_path)
                conn.execute("UPDATE applications SET insight_state='running', "
                             "updated_at=? WHERE id=?", (db.now(), aid))
                conn.commit()
                analyze_one(conn, int(cur["candidate_id"]), aid, source=source,
                            job_id=cur.get("job_id"))
            except Exception as exc:                       # noqa: BLE001 — 单条失败不扩散
                ok = False
                print(f"[assign_insight] 投递#{aid} 分析失败："
                      f"{type(exc).__name__}: {exc}", file=sys.stderr)
                traceback.print_exc()
                try:
                    if conn is None:
                        conn = db.connect(db_path)
                    # 失败要落状态：否则界面会一直停在「分析中」，看起来像卡死
                    _mark_insight_state(conn, aid, "failed")
                except Exception:                          # noqa: BLE001
                    pass
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:                      # noqa: BLE001
                        pass
            with _ASSIGN_ANALYSIS_LOCK:
                _latest2 = _ASSIGN_ANALYSIS_LATEST.get(key)
                if _latest2 and _latest2["seq"] != _seq:
                    continue       # 有新请求（岗位又改了）：按最新岗位再跑一次
                _ASSIGN_ANALYSIS_INFLIGHT.discard(key)
                _ASSIGN_ANALYSIS_LATEST.pop(key, None)
            return ok

    def _work() -> None:
        ok = fail = 0
        try:
            if conc <= 1:
                for t in queued:
                    if _one(t):
                        ok += 1
                    else:
                        fail += 1
            else:
                with ThreadPoolExecutor(max_workers=conc,
                                        thread_name_prefix="assign-insight") as ex:
                    for r in ex.map(_one, queued):
                        if r:
                            ok += 1
                        else:
                            fail += 1
        finally:
            print(f"[assign_insight] 归岗后分析完成 {ok} 条，失败 {fail} 条"
                  f"（并发 {conc}）", file=sys.stderr)

    threading.Thread(target=_work, name="assign-insight", daemon=True).start()
    return len(queued) + deferred
