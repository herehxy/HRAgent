"""PII 保护：手机号 / 邮箱等个人敏感字段的加密存储与展示脱敏。

设计：
- 加密：AES-256-GCM（`cryptography` 库），随机 12 字节 nonce 前置，密文 + tag 一并 base64。
- 密钥：`config/master.key`（0600 权限，自动生成，**不入版本库**）；
  亦可由环境变量 `TP_MASTER_KEY`（base64 的 32 字节）注入，用于院内部署的集中密钥管理。
- 脱敏：仅用于界面展示，不改变库内密文；脱敏规则对手机号保留前 3 后 4，邮箱保留首字符与域名。

降级策略：若 `cryptography` 不可用（极简环境），退化为"不加密 + 明确标记"，
由 `protection()` 上报真实状态，绝不静默假装已加密。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets

_KEY_BYTES = 32
_ENV_KEY = "TP_MASTER_KEY"

try:  # pragma: no cover - 取决于运行环境
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    _HAVE_AESGCM = True
except Exception:  # pragma: no cover
    AESGCM = None  # type: ignore[assignment]
    _HAVE_AESGCM = False


def _key_path() -> str:
    """主密钥落盘位置。

    优先用户配置目录；为兼容老部署，还会检查程序目录 `config/` 与
    数据根目录。迁移工具会原样复制老密钥，因此不能让这里悄悄新生成一把。
    """
    from .paths import BASE, CONFIG_DIR, DATA_DIR
    candidates = [
        os.path.join(CONFIG_DIR, "master.key"),
        os.path.join(BASE, "config", "master.key"),
        os.path.join(DATA_DIR, "master.key"),
    ]
    seen: set[str] = set()
    for path in candidates:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        if os.path.exists(path):
            return path
    if CONFIG_DIR:
        return os.path.join(CONFIG_DIR, "master.key")
    return os.path.join(DATA_DIR, "master.key")


_CACHE: dict[str, bytes] = {}
_KEY_LOCK = None


def _get_lock():
    global _KEY_LOCK
    if _KEY_LOCK is None:
        import threading
        _KEY_LOCK = threading.Lock()
    return _KEY_LOCK


def _read_key_file(path: str) -> bytes | None:
    try:
        with open(path, "rb") as fh:
            data = fh.read().strip()
        raw = base64.b64decode(data, validate=True)
        if len(raw) == _KEY_BYTES:
            return raw
    except Exception:                                        # noqa: BLE001
        pass
    return None


def get_key(create: bool = True) -> bytes | None:
    """返回 32 字节主密钥；不可用返回 None。

    创建流程加进程内锁并原子落盘（临时文件 + 硬链接/O_EXCL），
    避免并发首启生成两把不同密钥、或崩溃留下半截文件。
    """
    env = os.environ.get(_ENV_KEY)
    if env:
        try:
            raw = base64.b64decode(env)
            if len(raw) == _KEY_BYTES:
                return raw
            # 也允许直接给 32 字符文本
            if len(env.encode()) == _KEY_BYTES:
                return env.encode()
        except Exception:
            pass
        return hashlib.sha256(env.encode()).digest()

    path = _key_path()
    with _get_lock():
        if path in _CACHE:
            return _CACHE[path]
        if os.path.exists(path):
            raw = _read_key_file(path)
            if raw is None:
                import logging
                logging.getLogger("hragent.crypto").error(
                    "主密钥文件损坏或长度不正确，拒绝重新生成：%s", path)
                return None
            _CACHE[path] = raw
            return raw
        if not create:
            return None
        raw = secrets.token_bytes(_KEY_BYTES)
        tmp = ""
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            data = base64.b64encode(raw)
            tmp = f"{path}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
            fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                os.write(fd, data)
                try:
                    os.fsync(fd)
                except OSError:
                    pass
            finally:
                os.close(fd)
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            try:
                # 硬链接在目标已存在时原子失败，跨进程也只有一把胜出
                os.link(tmp, path)
            except FileExistsError:
                existing = _read_key_file(path)
                if existing is None:
                    return None
                _CACHE[path] = existing
                return existing
            except OSError:
                # 文件系统不支持硬链接：退化为 O_EXCL 直接创建
                try:
                    fd2 = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                except FileExistsError:
                    existing = _read_key_file(path)
                    if existing is None:
                        return None
                    _CACHE[path] = existing
                    return existing
                try:
                    os.write(fd2, data)
                    try:
                        os.fsync(fd2)
                    except OSError:
                        pass
                finally:
                    os.close(fd2)
        except OSError:
            # 密钥目录不可写（Program Files / 受限账户）：不抛异常，返回 None 走 plain: 降级。
            return None
        finally:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        _CACHE[path] = raw
        return raw


def protection() -> dict:
    key = get_key()
    return {
        "algorithm": "AES-256-GCM" if _HAVE_AESGCM else "明文（加密库不可用）",
        "encrypted": bool(_HAVE_AESGCM and key),
        "blind_index": bool(key),
        "key_source": (
            "环境变量 " + _ENV_KEY if os.environ.get(_ENV_KEY)
            else ("本地密钥文件 master.key" if key else "无")
        ),
        "degraded": not (_HAVE_AESGCM and key),
        "note": (
            "" if key
            else "未取得密钥：字段以 plain: 明文存储，手机/邮箱盲索引不可用（身份比对退化为姓名等字段）"
        ),
    }


def encrypt(plain: str | None) -> str | None:
    """加密单个字段。空值原样返回；加密不可用时以 'plain:' 前缀显式标记。"""
    if not plain:
        return None
    text = str(plain)
    key = get_key()
    if _HAVE_AESGCM and key:
        nonce = secrets.token_bytes(12)
        blob = AESGCM(key).encrypt(nonce, text.encode("utf-8"), None)
        return "enc:" + base64.b64encode(nonce + blob).decode()
    return "plain:" + text


def decrypt(stored: str | None) -> str | None:
    if not stored:
        return None
    if stored.startswith("plain:"):
        return stored[6:]
    if not stored.startswith("enc:"):
        return stored
    key = get_key(create=False)
    if not (_HAVE_AESGCM and key):
        return None
    try:
        raw = base64.b64decode(stored[4:])
        nonce, blob = raw[:12], raw[12:]
        return AESGCM(key).decrypt(nonce, blob, None).decode("utf-8")
    except Exception:
        return None


# —— 展示脱敏 ——

def mask_phone(value: str | None) -> str:
    if not value:
        return "—"
    digits = "".join(ch for ch in str(value) if ch.isdigit() or ch == "*")
    if len(digits) < 7:
        return "***"
    return digits[:3] + "****" + digits[-4:]


def mask_email(value: str | None) -> str:
    if not value:
        return "—"
    text = str(value)
    if "@" not in text:
        return "***"
    local, _, domain = text.partition("@")
    head = local[0] if local else "*"
    return f"{head}***@{domain}"


def mask_name(value: str | None) -> str:
    """盲筛用：保留姓氏。"""
    if not value:
        return "（已隐藏）"
    text = str(value)
    return text[0] + "*" * max(1, len(text) - 1)


# —— 身份去重键 ——

def hash_field(value: str | None) -> str | None:
    """不可逆散列，供身份比对用（不泄露原值）。"""
    if not value:
        return None
    norm = "".join(str(value).split()).lower()
    if not norm:
        return None
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]


def blind_index(value: str | None) -> str | None:
    """带密钥的盲索引：同一密钥下可比对，脱离密钥不可反推。

    无密钥时返回 None（不写盲索引），而不是退回某个写死在源码里的常量密钥——
    手机/邮箱取值空间小，公开常量密钥等于把盲索引做成可逆字典，违背「脱离密钥不可反推」。
    """
    if not value:
        return None
    norm = "".join(str(value).split()).lower()
    if not norm:
        return None
    key = get_key()
    if not key:
        return None
    return hmac.new(key, norm.encode("utf-8"), hashlib.sha256).hexdigest()[:40]


# —— 密码散列（用户登录）——

def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
    return base64.b64encode(dk).decode(), salt


def verify_password(password: str, stored: str, salt: str) -> bool:
    try:
        calc, _ = hash_password(password, salt)
    except Exception:
        return False
    return hmac.compare_digest(calc, stored)
