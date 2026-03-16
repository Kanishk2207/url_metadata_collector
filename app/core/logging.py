import json
import logging
import sys
from datetime import datetime, timezone


class JsonFormatter(logging.Formatter):
    """Outputs log records as single-line JSON for structured log aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.fromtimestamp(
                record.created, tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info and record.exc_info[1] is not None:
            log_entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_entry, default=str)


class LoggerSetup:
    """Configures application-wide logging using a class-based approach.

    Instantiate with desired level/format and call `configure()` once
    at startup to wire up the root logger, handlers, and formatters.
    """

    _NOISY_LOGGERS = ("uvicorn.access", "motor", "httpx", "httpcore")

    def __init__(self, level: str = "INFO", json_output: bool = False) -> None:
        self._level = getattr(logging, level.upper(), logging.INFO)
        self._json_output = json_output

    def configure(self) -> None:
        root = logging.getLogger()
        root.setLevel(self._level)
        root.handlers.clear()

        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(self._get_formatter())
        root.addHandler(handler)

        for name in self._NOISY_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)

    def _get_formatter(self) -> logging.Formatter:
        if self._json_output:
            return JsonFormatter()
        return logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )


def get_logger(name: str) -> logging.Logger:
    """Return a named logger. Modules should call ``get_logger(__name__)``."""
    return logging.getLogger(name)
