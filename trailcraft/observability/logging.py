"""Structured JSON logging with trace/session correlation contextvars and PII scrubbing."""

from __future__ import annotations

import contextvars
import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace

from trailcraft.observability.guardrails import redact_pii, sanitize_mapping

_log_context: contextvars.ContextVar[dict[str, str] | None] = contextvars.ContextVar(
    "trailcraft_log_context", default=None
)

_STANDARD_RECORD_ATTRS = frozenset(logging.makeLogRecord({}).__dict__.keys())


def bind_log_context(**fields: str | None) -> contextvars.Token[dict[str, str] | None]:
    """Bind request/session/agent metadata into the current async execution context."""
    current = dict(_log_context.get() or {})
    for key, value in fields.items():
        if value is not None:
            current[key] = value
    return _log_context.set(current)


def reset_log_context(token: contextvars.Token[dict[str, str] | None]) -> None:
    """Restore previous contextvar log correlation bindings."""
    _log_context.reset(token)


def get_log_context() -> dict[str, str]:
    """Return active correlation context bindings."""
    return dict(_log_context.get() or {})


class JsonFormatter(logging.Formatter):
    """Render log records as single-line, PII-redacted JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        message, _ = redact_pii(record.getMessage())
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": message,
        }
        payload.update(_log_context.get() or {})

        span = trace.get_current_span()
        span_ctx = span.get_span_context() if span is not None else None
        if span_ctx and span_ctx.is_valid:
            payload.setdefault("trace_id", format(span_ctx.trace_id, "032x"))
            payload["span_id"] = format(span_ctx.span_id, "016x")

        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_ATTRS and not key.startswith("_"):
                payload[key] = sanitize_mapping(value)

        if record.exc_info:
            exc_text, _ = redact_pii(self.formatException(record.exc_info))
            payload["exception"] = exc_text

        return json.dumps(payload, ensure_ascii=True, default=str)


class RedactingTextFormatter(logging.Formatter):
    """Readable single-line local log formatter that still scrubs PII."""

    def format(self, record: logging.LogRecord) -> str:
        ctx = _log_context.get() or {}
        trace_id = ctx.get("trace_id", "-")
        message, _ = redact_pii(record.getMessage())
        return f"{datetime.now(UTC).strftime('%H:%M:%S')} [{record.levelname}] trace={trace_id} {record.name}: {message}"


def configure_logging(*, level: str = "INFO", log_format: str = "json") -> None:
    """Configure the `trailcraft` logger hierarchy without duplicating handlers."""
    root_pkg_logger = logging.getLogger("trailcraft")
    root_pkg_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    root_pkg_logger.propagate = False

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter() if log_format == "json" else RedactingTextFormatter())
    root_pkg_logger.handlers.clear()
    root_pkg_logger.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a child logger within the `trailcraft` namespace."""
    return logging.getLogger(name)
