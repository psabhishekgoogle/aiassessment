"""Shared pytest fixtures providing isolated temporary SQLite/artifact storage and fake contexts."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from trailcraft.config import Settings, reset_settings_cache
from trailcraft.observability.metrics import MetricsRegistry, get_metrics_registry
from trailcraft.storage.trip_store import SqliteTripStore
from trailcraft.tools.trip_tools import set_trip_store


@dataclass
class FakeActions:
    """Minimal stand-in matching ADK EventActions fields touched by tools."""

    escalate: bool = False


@dataclass
class FakeToolContext:
    """Lightweight synchronous/async stand-in matching the ToolContext interface used in tools."""

    user_id: str = "traveler-1"
    agent_name: str = "test_agent"
    invocation_id: str = "inv-001"
    function_call_id: str = "fc-001"
    state: dict[str, Any] = field(default_factory=dict)
    actions: FakeActions = field(default_factory=FakeActions)
    saved_artifacts: dict[str, list[tuple[Any, dict[str, Any] | None]]] = field(
        default_factory=dict
    )

    async def save_artifact(
        self,
        filename: str,
        artifact: Any,
        custom_metadata: dict[str, Any] | None = None,
    ) -> int:
        versions = self.saved_artifacts.setdefault(filename, [])
        version = len(versions)
        versions.append((artifact, custom_metadata))
        return version


@pytest.fixture
def isolated_settings(tmp_path: Path) -> Settings:
    """Return isolated runtime settings writing exclusively under pytest's tmp_path."""
    reset_settings_cache()
    settings = Settings(
        data_dir=tmp_path / "runtime",
        session_backend="sqlite",
        memory_backend="sqlite",
        artifact_backend="file",
        telemetry_exporter="none",
        log_level="WARNING",
        log_format="json",
        environment="test",
    )
    settings.ensure_data_dir()
    get_metrics_registry().reset()
    set_trip_store(SqliteTripStore(settings.trips_db_path))
    yield settings  # type: ignore[misc]
    set_trip_store(None)
    reset_settings_cache()


@pytest.fixture
def metrics_registry() -> MetricsRegistry:
    """Provide a fresh MetricsRegistry for isolated assertions."""
    return MetricsRegistry()


@pytest.fixture
def tool_ctx() -> FakeToolContext:
    """Provide an isolated FakeToolContext."""
    return FakeToolContext()
