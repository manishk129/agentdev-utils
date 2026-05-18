# agentdev_utils/logger.py

import logging
import json
import sys
import os
from pathlib import Path
from logging.handlers import RotatingFileHandler


class JSONFormatter(logging.Formatter):
    """Structured JSON formatter for production / file output."""

    def format(self, record: logging.LogRecord) -> str:
        log = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "name": record.name,
            "level": record.levelname,
            "message": record.getMessage(),
        }

        # include any extra fields passed via extra={}
        skip = {
            "name", "msg", "args", "levelname", "levelno",
            "pathname", "filename", "module", "exc_info",
            "exc_text", "stack_info", "lineno", "funcName",
            "created", "msecs", "relativeCreated", "thread",
            "threadName", "processName", "process", "message",
            "taskName",
        }
        for key, value in record.__dict__.items():
            if key not in skip:
                log[key] = value

        if record.exc_info:
            log["exception"] = self.formatException(record.exc_info)

        return json.dumps(log)


class PlainTextFormatter(logging.Formatter):
    """Human-readable formatter for development console."""

    LEVEL_COLORS = {
        "DEBUG":    "\033[36m",     # cyan
        "INFO":     "\033[32m",     # green
        "WARNING":  "\033[33m",     # yellow
        "ERROR":    "\033[31m",     # red
        "CRITICAL": "\033[35m",     # magenta
    }
    RESET = "\033[0m"
    DIM = "\033[2m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.LEVEL_COLORS.get(record.levelname, "")
        reset = self.RESET
        dim = self.DIM

        # base message
        timestamp = self.formatTime(record, "%H:%M:%S")
        line = (
            f"{dim}{timestamp}{reset} "
            f"{color}{record.levelname:<8}{reset} "
            f"{dim}{record.name}{reset} "
            f"{record.getMessage()}"
        )

        # append extra fields inline
        skip = {
            "name", "msg", "args", "levelname", "levelno",
            "pathname", "filename", "module", "exc_info",
            "exc_text", "stack_info", "lineno", "funcName",
            "created", "msecs", "relativeCreated", "thread",
            "threadName", "processName", "process", "message",
            "taskName",
        }
        extras = {
            k: v for k, v in record.__dict__.items()
            if k not in skip
        }
        if extras:
            extras_str = "  ".join(f"{k}={v}" for k, v in extras.items())
            line += f"  {dim}{extras_str}{reset}"

        if record.exc_info:
            line += f"\n{self.formatException(record.exc_info)}"

        return line


def get_logger(name: str, level: str = "INFO") -> logging.Logger:
    """
    Returns a logger configured based on APP_ENV.

    Development:
        - console → plain colored text

    Production:
        - console → JSON
        - file    → JSON (rotating, in ./logs/)

    Usage:
        from agentdev_utils.logger import get_logger
        logger = get_logger(__name__)
        logger.info("agent started", extra={"session_id": "abc"})
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger   # already configured

    env = os.getenv("APP_ENV", "development").lower()
    log_level = getattr(logging, os.getenv("LOG_LEVEL", level).upper(), logging.INFO)

    logger.setLevel(log_level)

    if env == "production":
        _add_production_handlers(logger)
    else:
        _add_development_handlers(logger)

    logger.propagate = False
    return logger


def _add_development_handlers(logger: logging.Logger):
    """Console only — plain colored text."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(PlainTextFormatter())
    logger.addHandler(handler)


def _add_production_handlers(logger: logging.Logger):
    """Console JSON + rotating file JSON."""

    # console — JSON
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(JSONFormatter())
    logger.addHandler(console_handler)

    # file — JSON, rotating
    log_dir = Path(os.getenv("LOG_DIR", "./logs"))
    log_dir.mkdir(parents=True, exist_ok=True)

    file_handler = RotatingFileHandler(
        filename=log_dir / f"{logger.name}.log",
        maxBytes=10 * 1024 * 1024,     # 10MB per file
        backupCount=5,                  # keep 5 rotated files
        encoding="utf-8",
    )
    file_handler.setFormatter(JSONFormatter())
    logger.addHandler(file_handler)