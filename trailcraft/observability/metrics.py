"""In-process thread-safe metrics registry with OpenTelemetry bridging and Prometheus output."""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any

from opentelemetry import metrics as otel_metrics


class MetricsRegistry:
    """Collect agent, model, tool, guardrail, and critic-loop operational metrics."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
        self._latencies: dict[tuple[str, tuple[tuple[str, str], ...]], list[float]] = defaultdict(
            list
        )
        meter = otel_metrics.get_meter("trailcraft.metrics", "0.1.0")
        self._otel_counters: dict[str, Any] = {}
        self._otel_histograms: dict[str, Any] = {}
        self._meter = meter

    def inc(self, name: str, value: float = 1.0, labels: dict[str, str] | None = None) -> None:
        """Increment a monotonic counter metric."""
        label_map = {k: str(v) for k, v in (labels or {}).items()}
        key = (name, tuple(sorted(label_map.items())))
        with self._lock:
            self._counters[key] += value
            counter = self._otel_counters.get(name)
            if counter is None:
                counter = self._meter.create_counter(name)
                self._otel_counters[name] = counter
        counter.add(value, attributes=label_map)

    def observe_ms(
        self, name: str, duration_ms: float, labels: dict[str, str] | None = None
    ) -> None:
        """Record a duration sample in milliseconds."""
        bounded = max(0.0, float(duration_ms))
        label_map = {k: str(v) for k, v in (labels or {}).items()}
        key = (name, tuple(sorted(label_map.items())))
        with self._lock:
            samples = self._latencies[key]
            samples.append(bounded)
            if len(samples) > 1000:
                del samples[: len(samples) - 1000]
            hist = self._otel_histograms.get(name)
            if hist is None:
                hist = self._meter.create_histogram(name, unit="ms")
                self._otel_histograms[name] = hist
        hist.record(bounded, attributes=label_map)

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable summary of all recorded counters and latencies."""
        with self._lock:
            counters_out: dict[str, float] = {
                _format_key(name, labels): round(val, 3)
                for (name, labels), val in sorted(self._counters.items())
            }
            latencies_out: dict[str, dict[str, float | int]] = {}
            for (name, labels), samples in sorted(self._latencies.items()):
                if not samples:
                    continue
                ordered = sorted(samples)
                p95_idx = min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))
                latencies_out[_format_key(name, labels)] = {
                    "count": len(ordered),
                    "avg_ms": round(sum(ordered) / len(ordered), 2),
                    "p95_ms": round(ordered[p95_idx], 2),
                    "max_ms": round(ordered[-1], 2),
                }
        return {"counters": counters_out, "latencies_ms": latencies_out}

    def render_prometheus(self) -> str:
        """Render counters and latency sums/counts in Prometheus text exposition format."""
        lines: list[str] = []
        with self._lock:
            for (name, labels), val in sorted(self._counters.items()):
                prom_name = f"trailcraft_{name.replace('.', '_')}"
                lines.append(f"{prom_name}{_prom_labels(labels)} {val}")
            for (name, labels), samples in sorted(self._latencies.items()):
                prom_name = f"trailcraft_{name.replace('.', '_')}"
                lbl = _prom_labels(labels)
                lines.append(f"{prom_name}_count{lbl} {len(samples)}")
                lines.append(f"{prom_name}_sum{lbl} {round(sum(samples), 3)}")
        return "\n".join(lines) + ("\n" if lines else "")

    def reset(self) -> None:
        """Clear accumulated in-process samples (intended for isolated tests)."""
        with self._lock:
            self._counters.clear()
            self._latencies.clear()


def _format_key(name: str, labels: tuple[tuple[str, str], ...]) -> str:
    if not labels:
        return name
    joined = ",".join(f"{k}={v}" for k, v in labels)
    return f"{name}[{joined}]"


def _prom_labels(labels: tuple[tuple[str, str], ...]) -> str:
    if not labels:
        return ""
    escaped = [f'{k}="{v.replace(chr(34), chr(39))}"' for k, v in labels]
    return "{" + ",".join(escaped) + "}"


_REGISTRY = MetricsRegistry()


def get_metrics_registry() -> MetricsRegistry:
    """Return the process-wide metrics registry."""
    return _REGISTRY
