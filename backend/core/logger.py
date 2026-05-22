import logging
import sys
from pathlib import Path
import contextvars
from datetime import datetime
import json
import re

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")

LOGGER_CONFIG = {
    "finance_rag": logging.INFO,
    "langgraph": logging.WARNING,
    "langchain": logging.WARNING,
    "httpx": logging.WARNING,
    "httpcore": logging.WARNING,

}

SENSITIVE_PATTERNS = [
    (re.compile(r'(api[_-]?key["\']?\s*[:=]\s*["\']?)([\w-]+)', re.I), r'\1***REDACTED***'),
    (re.compile(r'(password["\']?\s*[:=]\s*["\']?)([^"\',\s]+)', re.I), r'\1***REDACTED***'),
    (re.compile(r'(token["\']?\s*[:=]\s*["\']?)([\w-]+)', re.I), r'\1***REDACTED***'),
]


RESERVED_LOG_ATTRS = {
    'args', 'asctime', 'created', 'exc_info', 'exc_text', 'filename',
    'funcName', 'levelname', 'levelno', 'lineno', 'message', 'module',
    'msecs', 'msg', 'name', 'pathname', 'process', 'processName',
    'relativeCreated', 'stack_info', 'thread', 'threadName', 'taskName',
    'color_message',
    'trace_id', 'timestamp'
}


def set_trace_id(trace_id: str) -> None:
    """设置当前请求的 trace_id"""
    trace_id_var.set(trace_id)


def get_trace_id() -> str:
    """获取当前请求的 trace_id"""
    return trace_id_var.get()


def redact_sensitive(message: str) -> str:
    """脱敏敏感信息"""
    for pattern, replacement in SENSITIVE_PATTERNS:
        message = pattern.sub(replacement, message)
    return message


def get_extra_fields(record: logging.LogRecord) -> dict:
    """提取 record 中通过 extra= 传入的所有自定义字段"""
    return {
        k: v for k, v in record.__dict__.items()
        if k not in RESERVED_LOG_ATTRS and not k.startswith('_')
    }


class StructuredFormatter(logging.Formatter):
    """结构化日志格式化器（用于输出到文件）"""

    def __init__(self, use_json: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.use_json = use_json

    def format(self, record: logging.LogRecord) -> str:
        record.trace_id = get_trace_id()
        record.timestamp = datetime.now().isoformat()

        if self.use_json:
            log_data = {
                "timestamp": record.timestamp,
                "level": record.levelname,
                "logger": record.name,
                "trace_id": record.trace_id,
                "message": redact_sensitive(record.getMessage()),
                "module": record.module,
                "function": record.funcName,
                "line": record.lineno
            }

            if record.exc_info:
                log_data["exception"] = self.formatException(record.exc_info)
            return json.dumps(log_data, ensure_ascii=False)

        base_msg = super().format(record)
        return base_msg


class StandardFormatter(logging.Formatter):
    """标准日志格式化器（针对终端控制台）"""

    def format(self, record: logging.LogRecord) -> str:
        record.trace_id = get_trace_id()
        base_msg = super().format(record)
        return base_msg


def setup_logger(
        name: str = "backend",
        level: int = logging.INFO
) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(level)
    formatter = StandardFormatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    for log_name, log_level in LOGGER_CONFIG.items():
        logging.getLogger(log_name).setLevel(log_level)
    return logger


def setup_file_handler(log_file: str, use_json: bool = False, logger_name: str = "backend"):
    target = logging.getLogger(logger_name)
    for h in target.handlers[:]:
        if isinstance(h, logging.FileHandler):
            target.removeHandler(h)
    log_path = _PROJECT_ROOT / log_file
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(
        filename=str(log_path),
        mode='w',
        encoding="utf-8"
    )
    file_formatter = StructuredFormatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        use_json=use_json
    )
    file_handler.setFormatter(file_formatter)
    target.addHandler(file_handler)


def get_logger(name: str) -> logging.Logger:
    """获取统一配置的应用日志器"""
    return logging.getLogger(name)


default_logger = setup_logger()