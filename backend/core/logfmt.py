"""Logging helpers (no Django imports: config/settings.py and gunicorn.conf.py
load this while logging is being configured).

- request id: a context variable set by core.middleware.RequestLogMiddleware
  for the duration of a request; RequestIdFilter copies it onto every log
  record (`record.request_id`, "-" outside a request).
- JsonFormatter: LOG_FORMAT=json -> one JSON object per line
  {"ts", "level", "logger", "msg", "requestId", ...extra fields, "exc"?}.
  A record may carry a dict in `record.fields` (the access log does): its keys
  are merged into the object. The plain format ignores them (the message
  already says everything).
"""
import contextvars
import json
import logging
import re
import uuid
from datetime import datetime, timezone

_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

REQUEST_ID_MAX = 64
_REQUEST_ID_BAD = re.compile(r"[^A-Za-z0-9._:\-]")


def sanitize_request_id(value: str | None) -> str | None:
    """Keep [A-Za-z0-9._:-], at most 64 characters; None when nothing is left
    (a new id is generated then). Log lines can never be forged through it."""
    if not value:
        return None
    clean = _REQUEST_ID_BAD.sub("", value)[:REQUEST_ID_MAX]
    return clean or None


def new_request_id() -> str:
    return uuid.uuid4().hex


def set_request_id(value: str) -> contextvars.Token:
    return _request_id.set(value)


def reset_request_id(token: contextvars.Token) -> None:
    _request_id.reset(token)


def current_request_id() -> str:
    return _request_id.get()


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = _request_id.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "requestId": getattr(record, "request_id", None) or _request_id.get(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            for k, v in fields.items():
                out.setdefault(k, v)
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False, default=str)


PLAIN_FORMAT = "%(asctime)s %(levelname)s %(name)s [%(request_id)s]: %(message)s"


def logging_config(level: str, fmt: str) -> dict:
    """The LOGGING dict of config/settings.py: everything to stdout, plain
    (default) or JSON (`fmt == "json"`)."""
    formatter = (
        {"()": "core.logfmt.JsonFormatter"} if fmt == "json" else {"format": PLAIN_FORMAT}
    )
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"request_id": {"()": "core.logfmt.RequestIdFilter"}},
        "formatters": {"main": formatter},
        "handlers": {
            "stdout": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "main",
                "filters": ["request_id"],
            },
        },
        "root": {"handlers": ["stdout"], "level": level},
        "loggers": {
            # Django logs every 4xx/5xx itself; the access log covers them
            "django.request": {"level": "ERROR"},
            "django.server": {"level": "WARNING"},
            "httpx": {"level": "WARNING"},
            "httpcore": {"level": "WARNING"},
        },
    }
