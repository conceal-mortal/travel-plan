"""结构化日志配置。

使用标准库 logging，支持纯文本与 JSON 两种格式，输出到 stdout。
避免在业务代码里使用 print()，便于生产环境采集与检索。
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

_CONFIGURED = False

# LogRecord 的保留属性。``logger.info(..., extra={...})`` 中若出现这些键，
# 标准库 ``logging.makeRecord`` 会直接抛
# ``KeyError: "Attempt to overwrite 'message' in LogRecord"``。
# 业务代码里 "message"/"name" 这类词太自然了，必须由日志层兜底。
_RESERVED = {
    "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
    "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
    "created", "msecs", "relativeCreated", "thread", "threadName",
    "processName", "process", "taskName", "message", "asctime",
}

# 冲突字段改名后的前缀，例如 extra={"message": "x"} -> payload["ctx_message"]
_CONTEXT_PREFIX = "ctx_"


class SafeLogger(logging.Logger):
    """把与 LogRecord 冲突的 extra 键自动改名，而不是抛 KeyError。"""

    def makeRecord(  # type: ignore[override]
        self,
        name: str,
        level: int,
        fn: str,
        lno: int,
        msg: object,
        args: object,
        exc_info: object,
        func: str | None = None,
        extra: dict[str, Any] | None = None,
        sinfo: str | None = None,
    ) -> logging.LogRecord:
        if extra:
            extra = {
                (f"{_CONTEXT_PREFIX}{k}" if k in _RESERVED else k): v
                for k, v in extra.items()
            }
        return super().makeRecord(
            name, level, fn, lno, msg, args, exc_info, func, extra, sinfo
        )


class JsonFormatter(logging.Formatter):
    """把日志记录序列化为单行 JSON。"""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        # 附加自定义字段（通过 logger.info(..., extra={...}) 传入）
        for key, value in record.__dict__.items():
            if key in _RESERVED or key.startswith("_"):
                continue
            try:
                json.dumps(value)
            except (TypeError, ValueError):
                value = repr(value)
            payload[key] = value

        return json.dumps(payload, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """人类可读的单行文本格式。"""

    def __init__(self) -> None:
        super().__init__(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        )


_RESERVED = {
    "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
    "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
    "created", "msecs", "relativeCreated", "thread", "threadName",
    "processName", "process", "taskName", "message", "asctime",
}


def setup_logging(level: str = "INFO", json_output: bool = False) -> None:
    """初始化根日志器。重复调用是安全的（幂等）。"""
    global _CONFIGURED

    root = logging.getLogger()
    root.setLevel(level.upper())

    if _CONFIGURED:
        # 仅更新已有 handler 的级别，避免重复添加 handler
        for handler in root.handlers:
            handler.setLevel(level.upper())
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level.upper())
    handler.setFormatter(JsonFormatter() if json_output else TextFormatter())

    root.handlers.clear()
    root.addHandler(handler)

    # 降低第三方库噪音
    for noisy in ("httpx", "httpcore", "openai", "urllib3", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """获取命名日志器。

    统一升级为 :class:`SafeLogger`，使 ``extra`` 中与 ``LogRecord`` 同名的键
    自动改名而不是抛 ``KeyError``。业务代码写 ``extra={"message": ...}`` 是
    很自然的写法，不该让日志调用把正常请求打成 500。
    """
    logger = logging.getLogger(name)
    if not isinstance(logger, SafeLogger):
        logger.__class__ = SafeLogger
    return logger
