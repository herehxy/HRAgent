"""来源简历文件：移入回收目录 / 恢复的共享实现。

界面接口（server.py）与 Agent 提案（actions.py）必须走同一套逻辑：
删除前先给指向来源目录的台账补归档、重名不覆盖、逐文件审计、文件名白名单校验。
"""
from __future__ import annotations

import datetime
import os
import shutil

from . import db, ingest as ingest_mod, mailbox as mb
from . import paths as _paths
from .paths import BASE, DATA_DIR
from .pipeline import parse as parse_mod

RESUME_DIR = os.path.join(DATA_DIR, "resumes")
REMOVED_DIR = os.path.join(DATA_DIR, "removed")


class SourceFileError(ValueError):
    """带 HTTP 语义错误码的来源文件校验错误（server 转成 HTTPException）。"""

    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


def rel_or_abs(path: str) -> str:
    try:
        rel = os.path.relpath(path, BASE)
    except ValueError:
        return path
    return path if rel.startswith("..") else rel


def abs_stored(rel: str) -> str:
    return _paths.resolve_data_path(rel)


def removed_month_dir() -> str:
    return os.path.join(REMOVED_DIR, datetime.datetime.now().strftime("%Y-%m"))


def free_path(folder: str, name: str) -> str:
    """回收目录里避免同名互相覆盖（后者会静默盖掉前者，等于丢件）。"""
    stem, ext = os.path.splitext(name)
    path = os.path.join(folder, name)
    i = 2
    while _paths.lp_exists(path):
        path = os.path.join(folder, f"{stem}({i}){ext}")
        i += 1
    return path


_FORBIDDEN_FILENAMES = {"首次登录密码.txt"}
_SENSITIVE_ROOTS = ("/etc", "/proc", "/sys", "/dev", "/root", "/boot", "/private/etc")
#: Windows 主部署平台同样要拦的系统目录（%SystemRoot% / Program Files / ProgramData 等）。
_WIN_SENSITIVE_ENV = ("SystemRoot", "windir", "ProgramFiles",
                      "ProgramFiles(x86)", "ProgramData", "ALLUSERSPROFILE")


def _sensitive_roots() -> tuple[str, ...]:
    """当前平台禁止设为「来源目录」的系统敏感根目录。"""
    if os.name == "nt":
        roots: list[str] = []
        for k in _WIN_SENSITIVE_ENV:
            v = (os.environ.get(k) or "").strip()
            if v and os.path.isabs(v):
                roots.append(v)
        return tuple(roots)
    return _SENSITIVE_ROOTS


def _same_or_under(path: str, root: str) -> bool:
    p = os.path.normcase(os.path.realpath(path))
    r = os.path.normcase(os.path.realpath(root))
    return p == r or p.startswith(r + os.sep)


def validate_source_dir(folder: str) -> str:
    """校验来源目录边界：禁止指向 CONFIG_DIR、DATA_DIR 根、程序根或系统敏感目录。"""
    real = os.path.realpath(folder)
    norm = os.path.normcase(real)
    data_real = os.path.realpath(DATA_DIR)
    base_real = os.path.realpath(BASE)
    data_root = os.path.normcase(data_real)
    base_root = os.path.normcase(base_real)
    cfg_root = os.path.realpath(_paths.CONFIG_DIR)
    if norm == data_root or norm == base_root:
        raise SourceFileError("来源目录不能直接指向数据根目录或程序根目录，请指定子目录（如 data/resumes）", 403)
    if _same_or_under(real, cfg_root):
        raise SourceFileError("来源目录不能指向配置目录 config/", 403)
    for bad in _sensitive_roots():
        # 程序/数据本身装在受保护目录下（如装在 Program Files 里）时，自己的子目录仍要放行。
        if _same_or_under(real, bad) and not (
                _same_or_under(real, data_real) or _same_or_under(real, base_real)):
            raise SourceFileError("来源目录不能指向系统敏感目录", 403)
    return real


def source_dir() -> str:
    cfg = mb.load_config()
    return os.path.realpath(mb.resolve_dir(cfg.get("folder_dir") or RESUME_DIR))


def source_file_path(name: str) -> str:
    """把"来源文件名"解析成磁盘绝对路径（纯文件名 + 后缀白名单 + 目录约束）。"""
    raw = (name or "").strip()
    base = os.path.basename(raw)
    if not raw or base != raw or base.startswith(".") or "/" in raw or "\\" in raw:
        raise SourceFileError("文件名不合法", 400)
    if base in _FORBIDDEN_FILENAMES:
        raise SourceFileError("受保护的系统文件不允许访问", 403)
    if not base.lower().endswith(tuple(parse_mod.SUPPORTED)):
        raise SourceFileError(f"不支持预览/下载该类型：{base}", 400)
    folder = validate_source_dir(source_dir())
    real = os.path.realpath(os.path.join(folder, base))
    if os.path.dirname(real) != folder:
        raise SourceFileError("文件不在允许的来源目录内，已拒绝", 403)
    if not _paths.lp_isfile(real):
        raise SourceFileError(f"文件不存在：{base}", 404)
    return real


def docs_referencing(conn, real: str) -> list[dict]:
    out: list[dict] = []
    for r in conn.execute(
            "SELECT id, file_name, file_path, archived_path FROM documents").fetchall():
        for key in ("file_path", "archived_path"):
            raw = (dict(r).get(key) or "").strip()
            if not raw:
                continue
            full = abs_stored(raw)
            if _paths.long_path(os.path.realpath(full)) == _paths.long_path(real):
                out.append(dict(r))
                break
    return out


def pin_archive(conn, real: str, operator: str, role: str) -> list[int]:
    """把指向来源目录的原件固化到归档区，并把台账改指过去。"""
    docs = docs_referencing(conn, real)
    if not docs:
        return []
    cfg = mb.load_config()
    with open(real, "rb") as fh:
        payload = fh.read()
    archived, _size = ingest_mod.archive_file(
        cfg, docs[0].get("file_name") or os.path.basename(real), payload)
    for d in docs:
        db.update_document(conn, d["id"], archived_path=archived)
        db.add_audit(conn, "document", str(d["id"]), "archive_pinned",
                     str(d.get("archived_path") or ""), archived, operator, role)
    return [d["id"] for d in docs]


def remember_remove(db_path: str, moved: list[dict], operator: str) -> None:
    conn = db.connect(db_path)
    try:
        db.set_setting(conn, "last_remove", {"at": db.now(), "operator": operator,
                                             "moved": moved[:60]})
    finally:
        conn.close()


def remove_sources(db_path: str, names: list[str], operator: str, role: str,
                   max_files: int = 200) -> dict:
    names = [str(n) for n in (names or []) if str(n or "").strip()]
    if not names:
        return {"moved": [], "skipped": [], "recycle_dir": rel_or_abs(REMOVED_DIR),
                "note": "没有选择任何文件"}
    if len(names) > max_files:
        return {"moved": [], "skipped": [{"name": n, "why": f"一次最多处理 {max_files} 份"}
                                        for n in names[:max_files]],
                "recycle_dir": rel_or_abs(REMOVED_DIR), "error": f"一次最多处理 {max_files} 份"}
    folder = removed_month_dir()
    os.makedirs(folder, exist_ok=True)
    moved: list[dict] = []
    skipped: list[dict] = []
    for nm in names:
        try:
            real = source_file_path(nm)
        except SourceFileError as exc:
            skipped.append({"name": nm, "why": str(exc)})
            continue
        base = os.path.basename(real)
        conn = db.connect(db_path)
        try:
            pinned = pin_archive(conn, real, operator, role)
        except OSError as exc:
            skipped.append({"name": base, "why": f"补归档失败，未移动：{exc}"})
            continue
        finally:
            conn.close()
        dest = free_path(folder, base)
        try:
            shutil.move(real, dest)
        except OSError as exc:
            skipped.append({"name": base, "why": f"移入回收目录失败：{exc}"})
            continue
        rel = rel_or_abs(dest)
        conn = db.connect(db_path)
        try:
            db.add_audit(conn, "source_file", base, "remove", base,
                         f"移入回收目录 {rel}"
                         + (f"（原指向来源目录的 {len(pinned)} 条台账已先补归档）"
                            if pinned else ""),
                         operator, role)
        finally:
            conn.close()
        moved.append({"name": base, "removed_to": rel, "pinned_documents": pinned})
    if moved:
        remember_remove(db_path, moved, operator)
    return {"moved": moved, "skipped": skipped,
            "recycle_dir": rel_or_abs(folder),
            "note": ("已移入回收目录，可随时恢复。原件区（data/archive）只增不改，"
                     "已入库的附件下载不受影响。"
                     if moved else "没有任何文件被移动。")}


def restore_sources(db_path: str, names: list[str], operator: str, role: str) -> dict:
    names = [str(n) for n in (names or []) if str(n or "").strip()]
    if not names:
        return {"restored": [], "skipped": [], "note": "没有选择任何文件"}
    dest_dir = source_dir()
    restored: list[dict] = []
    skipped: list[dict] = []
    for nm in names:
        base = os.path.basename((nm or "").strip())
        if base != (nm or "").strip() or base.startswith(".") or not base:
            skipped.append({"name": nm, "why": "文件名不合法"})
            continue
        found = None
        if os.path.isdir(REMOVED_DIR):
            for month in sorted(os.listdir(REMOVED_DIR), reverse=True):
                cand = os.path.join(REMOVED_DIR, month, base)
                if _paths.lp_isfile(cand):
                    found = cand
                    break
        if not found:
            skipped.append({"name": base, "why": "回收目录里没有这份文件"})
            continue
        target = os.path.join(dest_dir, base)
        if _paths.lp_exists(target):
            skipped.append({"name": base, "why": "来源文件夹已有同名文件，未覆盖"})
            continue
        try:
            os.makedirs(dest_dir, exist_ok=True)
            shutil.move(found, target)
        except OSError as exc:
            skipped.append({"name": base, "why": f"恢复失败：{exc}"})
            continue
        conn = db.connect(db_path)
        try:
            db.add_audit(conn, "source_file", base, "restore", "",
                         f"恢复到 {dest_dir}", operator, role)
        finally:
            conn.close()
        restored.append({"name": base, "restored_to": os.path.join(dest_dir, base)})
    return {"restored": restored, "skipped": skipped,
            "note": "已恢复到来源文件夹；如需重新入库，到「导入与来源」点一次导入即可。"}
