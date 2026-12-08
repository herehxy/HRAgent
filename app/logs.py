"""结构化运行日志（v6.6.22）。

目标不是"多打几行 print"，而是让现场能回答三个问题：
  1. **什么时候**出的问题（毫秒时间戳、级别）；
  2. **哪个任务/哪封邮件/哪个附件**（任务、会话、邮件、文件上下文）；
  3. **为什么**（异常类型 + 完整堆栈，而不是只剩一句“处理异常”）。

设计刻意保持轻量：
  · 文件仍然是纯文本，一行一条，`data/hragent.log`，按 20MB × 2 轮转；
  · **默认只写 WARN/ERROR**，避免正常导入每封邮件都刷 INFO；排障时设置
    `HRA_LOG_LEVEL=INFO`（或 DEBUG）即可临时打开详细日志；
  · 格式与 DSH 类似：`时间 [级别] [v=版本] [pid=…] [thread=…] [task=…] [模块] 消息`；
  · `log_context()` 用 contextvars 绑定上下文，线程/协程各自独立，不会串任务；
  · 不把简历正文、密码、API Key 写进日志；调用方只传文件名、长度、错误类型。

旧 `webapp.log` 继续由启动器保存 stdout/stderr；本模块单独写
`data/hragent.log`，两者互不干扰，托盘里可以分别打开。
"""
from __future__ import annotations

import contextlib
import contextvars
import logging
import os
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler
from typing import Any, Iterator

from .version import VERSION

#: 当前上下文字段。用 dict + contextvar：线程池里每个任务可以有自己的 task/mail，
#: 不会像全局变量那样把 A 邮件的附件名写到 B 邮件身上。
_CTX: contextvars.ContextVar[dict[str, Any]] = contextvars.ContextVar(
    "hra_log_context", default={})

#: 日志行里不重复输出的内部字段。
_SKIP_FIELDS = {"message", "asctime", "levelname", "name"}

_lock = threading.RLock()
_state: dict[str, Any] = {"handler": None, "path": "", "level": None}


def _level_name(name: str) -> str:
    # 与 DSH 的 [info]/[warn]/[error] 对齐；WARNING 不写成 warning
    return {"WARNING": "warn", "CRITICAL": "fatal"}.get(
        str(name or "").upper(), str(name or "").lower())


def _fmt_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    text = str(value).replace("\r", " ").replace("\n", "\\n")
    # 单行日志不能因为一个超长文件名/主题变成几百行
    return text if len(text) <= 500 else text[:497] + "..."


class _HraFormatter(logging.Formatter):
    """一行一条：时间 [级别] [版本] [pid] [thread] [上下文字段…] [模块] 消息。"""

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        # 本地时区 + 毫秒，和 DSH 的 2026-12-03T09:35:01.979 对齐
        return datetime.fromtimestamp(record.created).astimezone().isoformat(
            timespec="milliseconds")

    def format(self, record: logging.LogRecord) -> str:
        parts = [
            self.formatTime(record),
            f"[{_level_name(record.levelname)}]",
            f"[v={VERSION}]",
            f"[pid={os.getpid()}]",
            f"[thread={record.threadName}]",
        ]
        fields: dict[str, Any] = dict(_CTX.get() or {})
        fields.update(getattr(record, "hra_fields", None) or {})
        for key, value in fields.items():
            if key in _SKIP_FIELDS or value is None or value == "":
                continue
            parts.append(f"[{key}={_fmt_value(value)}]")
        parts.append(f"[{record.name}]")
        text = " ".join(parts) + " " + record.getMessage()
        if record.exc_info:
            text += "\n" + self.formatException(record.exc_info)
        return text


class _ContextFilter(logging.Filter):
    """把上下文挂到 record 上（formatter 读取；也方便以后接 JSON handler）。"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.hra_context = dict(_CTX.get() or {})
        return True


def _level_of(value: str | int | None) -> int:
    if isinstance(value, int):
        return value
    name = str(value or os.environ.get("HRA_LOG_LEVEL") or "WARNING").upper()
    return getattr(logging, name, logging.WARNING)


def setup_logging(data_dir: str | None = None, *, level: str | int | None = None,
                  console: bool | None = None, force: bool = False) -> str:
    """初始化 `data/hragent.log`；重复调用是幂等的。

    返回日志文件路径（失败返回空串，但绝不让日志初始化阻断程序启动）。
    """
    global _state
    if data_dir is None:
        try:
            from .paths import DATA_DIR
            data_dir = DATA_DIR
        except Exception:                                    # noqa: BLE001
            data_dir = os.path.join(os.getcwd(), "data")
    path = os.path.join(str(data_dir), "hragent.log")
    desired_level = _level_of(level)
    with _lock:
        logger = logging.getLogger("hra")
        logger.setLevel(desired_level)
        logger.propagate = False
        if (not force and _state.get("handler") is not None
                and _state.get("path") == path):
            # 同路径改级别：logger 和已有 handler 都要改。
            # 只改 logger 会被 handler 自身的 level 丢掉（"临时开 INFO"失效）。
            logger.setLevel(desired_level)
            for _h in logger.handlers:
                _h.setLevel(desired_level)
            _state["level"] = desired_level
            return path
        # 换数据目录/显式 force：先摘掉旧 handler，避免两份日志或写旧目录
        for h in list(logger.handlers):
            logger.removeHandler(h)
            try:
                h.close()
            except Exception:                                # noqa: BLE001
                pass
        for _uname in ("uvicorn.error", "uvicorn.access"):
            _ulog = logging.getLogger(_uname)
            _ulog.handlers = []
            _ulog.propagate = True
        handler = None
        try:
            os.makedirs(str(data_dir), exist_ok=True)
            handler = RotatingFileHandler(
                path, maxBytes=20 * 1024 * 1024,
                backupCount=max(0, int(os.environ.get("HRA_LOG_BACKUPS", "2"))),
                encoding="utf-8", delay=True)
            handler.setLevel(desired_level)
            handler.setFormatter(_HraFormatter())
            handler.addFilter(_ContextFilter())
            logger.addHandler(handler)
        except Exception:                                    # noqa: BLE001
            handler = None
        # 开发/源码模式可选控制台；打包后 stdout 已进 webapp.log，默认不重复打
        use_console = bool(console) if console is not None else (
            os.environ.get("HRA_LOG_CONSOLE") == "1")
        if use_console:
            sh = logging.StreamHandler()
            sh.setLevel(desired_level)
            sh.setFormatter(_HraFormatter())
            sh.addFilter(_ContextFilter())
            logger.addHandler(sh)
        # uvicorn 的启动/绑定失败只走它自己的 logger；不接过来，
        # 详细日志里就只剩“服务没起来”，看不到端口/绑定异常。
        if handler is not None:
            for name, lv in (("uvicorn.error", desired_level),
                             ("uvicorn.access", logging.WARNING)):
                ulog = logging.getLogger(name)
                ulog.handlers = [handler]
                ulog.setLevel(lv)
                ulog.propagate = False
        _state = {"handler": handler, "path": path if handler else "",
                  "level": desired_level}
        return path if handler else ""


def get_logger(name: str) -> logging.Logger:
    """取应用 logger；name 会自动挂到 `hra.` 下（如 hra.ingest / hra.mailbox）。"""
    short = str(name or "app")
    if short.startswith("hra."):
        return logging.getLogger(short)
    return logging.getLogger("hra." + short)


@contextlib.contextmanager
def log_context(**fields: Any) -> Iterator[None]:
    """在 with 块内给本线程/协程的所有日志加上 `[task=…] [mail=…]` 上下文。"""
    old = dict(_CTX.get() or {})
    merged = dict(old)
    merged.update({k: v for k, v in fields.items() if v is not None})
    token = _CTX.set(merged)
    try:
        yield
    finally:
        _CTX.reset(token)


def log_fields(**fields: Any):
    """给单条日志附加字段（不改上下文）的便捷方式：`logger.info(..., extra=log_fields(...))`。"""
    return {"hra_fields": fields}


def current_context() -> dict[str, Any]:
    return dict(_CTX.get() or {})
