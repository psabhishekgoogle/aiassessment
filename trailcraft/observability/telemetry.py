"""OpenTelemetry tracer initialization with pluggable local and cloud exporters."""

from __future__ import annotations

import json
import threading
from collections.abc import Sequence
from pathlib import Path

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)

from trailcraft.config import Settings
from trailcraft.observability.guardrails import sanitize_mapping
from trailcraft.observability.logging import get_logger

logger = get_logger(__name__)
_TELEMETRY_LOCK = threading.Lock()
_CONFIGURED_MODE: str | None = None


class JsonFileSpanExporter(SpanExporter):
    """Append sanitized OpenTelemetry spans as newline-delimited JSON for local audits."""

    def __init__(self, file_path: Path) -> None:
        self._file_path = file_path
        self._file_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        try:
            lines: list[str] = []
            for span in spans:
                ctx = span.get_span_context()
                duration_ms = 0.0
                if span.start_time and span.end_time:
                    duration_ms = round((span.end_time - span.start_time) / 1_000_000.0, 3)
                record = {
                    "name": span.name,
                    "trace_id": format(ctx.trace_id, "032x") if ctx else "",
                    "span_id": format(ctx.span_id, "016x") if ctx else "",
                    "parent_span_id": format(span.parent.span_id, "016x") if span.parent else None,
                    "duration_ms": duration_ms,
                    "status": span.status.status_code.name,
                    "attributes": sanitize_mapping(dict(span.attributes or {})),
                }
                lines.append(json.dumps(record, ensure_ascii=True, default=str))
            with self._write_lock, self._file_path.open("a", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
            return SpanExportResult.SUCCESS
        except OSError:
            return SpanExportResult.FAILURE

    def shutdown(self) -> None:
        return None


def configure_telemetry(settings: Settings) -> trace.Tracer:
    """Configure OpenTelemetry tracing once per process based on runtime settings."""
    global _CONFIGURED_MODE
    with _TELEMETRY_LOCK:
        if _CONFIGURED_MODE is not None:
            return trace.get_tracer(settings.service_name, settings.service_version)

        exporter_mode = settings.telemetry_exporter
        resource = Resource.create(
            {
                "service.name": settings.service_name,
                "service.version": settings.service_version,
                "deployment.environment": settings.environment,
            }
        )
        provider = TracerProvider(resource=resource)

        if exporter_mode == "json_file":
            provider.add_span_processor(
                SimpleSpanProcessor(JsonFileSpanExporter(settings.trace_file_path))
            )
        elif exporter_mode == "console":
            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        elif exporter_mode == "otlp":
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.otlp_endpoint))
            )
        elif exporter_mode == "cloud_trace":
            from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter

            provider.add_span_processor(BatchSpanProcessor(CloudTraceSpanExporter()))

        if exporter_mode != "none":
            trace.set_tracer_provider(provider)
        _CONFIGURED_MODE = exporter_mode
        logger.info("telemetry_configured", extra={"exporter": exporter_mode})
    return trace.get_tracer(settings.service_name, settings.service_version)


def get_tracer() -> trace.Tracer:
    """Return the TrailCraft OpenTelemetry tracer."""
    return trace.get_tracer("trailcraft-agent", "0.1.0")
