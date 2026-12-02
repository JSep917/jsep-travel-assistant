"""日志配置：控制台 + 滚动文件。"""
from logging.handlers import RotatingFileHandler
from pathlib import Path
import logging
import sys

from settings import settings


# app/core/logging.py → 上溯三级是项目根；LOG_DIR 可写绝对路径覆盖
ROOT = Path(__file__).resolve().parents[2]
LOG_DIR = ROOT / settings.log_dir
LOG_FILE = LOG_DIR / "app.log"

_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

_QUIET_LOGGERS = ("httpx", "httpcore", "openai", "langsmith")


def _level_from_env() -> int:
    """LOG_LEVEL 支持 INFO / DEBUG / WARNING 这类名字，写错则退回 INFO"""
    raw = (settings.log_level or "INFO").strip().upper()
    return getattr(logging, raw, logging.INFO)


def setup_logging(level: int | None = None) -> None:
    """配置控制台 + 滚动文件日志，重复调用不会重复添加 handler。"""
    root = logging.getLogger()

    if getattr(root, "_app_logging_configured", False):
        return

    target_level = level if level is not None else _level_from_env()

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    formatter = logging.Formatter(_FORMAT, datefmt="%Y-%m-%d %H:%M:%S")

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    root.setLevel(target_level)
    root.addHandler(console)
    root.addHandler(file_handler)
    root._app_logging_configured = True

    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
