"""Tests for SQLite long-term memory, trip store scoping, and ADK storage factories."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from google.adk.artifacts import FileArtifactService, InMemoryArtifactService
from google.adk.events.event import Event
from google.adk.memory import InMemoryMemoryService
from google.adk.memory.memory_entry import MemoryEntry
from google.adk.sessions import InMemorySessionService
from google.adk.sessions.session import Session
from google.genai import types
from trailcraft.config import Settings
from trailcraft.storage.factories import build_storage_bundle
from trailcraft.storage.memory_service import SqliteMemoryService
from trailcraft.storage.trip_store import SqliteTripStore


def test_sqlite_memory_service_dedup_pii_redaction_and_user_isolation(tmp_path: Path) -> None:
    svc = SqliteMemoryService(tmp_path / "memory.db", ttl_days=30)
    session = Session(
        id="sess-1",
        app_name="trailcraft",
        user_id="alice",
        events=[
            Event(
                author="user",
                content=types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(
                            text="I loved kayaking at Cedar Bay last autumn; reach me at alice@example.com."
                        )
                    ],
                ),
            ),
            Event(
                author="trailcraft_concierge",
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part.from_text(text="Noted your preference for quiet roastery cafes.")
                    ],
                ),
            ),
        ],
    )
    # Ingest twice to verify SHA-256 deduplication does not create duplicate hits.
    asyncio.run(svc.add_session_to_memory(session))
    asyncio.run(svc.add_session_to_memory(session))

    alice_hits = asyncio.run(
        svc.search_memory(app_name="trailcraft", user_id="alice", query="kayaking Cedar Bay")
    )
    assert len(alice_hits.memories) == 1
    text = alice_hits.memories[0].content.parts[0].text or ""
    assert "Cedar Bay" in text
    assert "alice@example.com" not in text
    assert "[REDACTED_EMAIL]" in text

    # Different user must never see Alice's memories.
    bob_hits = asyncio.run(
        svc.search_memory(app_name="trailcraft", user_id="bob", query="kayaking Cedar Bay")
    )
    assert bob_hits.memories == []


def test_sqlite_memory_service_add_memory_and_expiry(tmp_path: Path) -> None:
    svc = SqliteMemoryService(tmp_path / "memory.db", ttl_days=0)
    entry = MemoryEntry(
        author="user",
        content=types.Content(
            role="user",
            parts=[types.Part.from_text(text="Prefers early morning rail departures over buses.")],
        ),
    )
    asyncio.run(svc.add_memory(app_name="trailcraft", user_id="alice", memories=[entry]))
    hits = asyncio.run(
        svc.search_memory(app_name="trailcraft", user_id="alice", query="rail departures")
    )
    assert hits.memories == []


def test_sqlite_trip_store_user_isolation(tmp_path: Path) -> None:
    store = SqliteTripStore(tmp_path / "trips.db")
    base = {
        "trip_id": "riverbend-autumn-2n",
        "user_id": "alice",
        "title": "Riverbend Cycling Escape",
        "destination_id": "riverbend",
        "destination_name": "Riverbend Village",
        "origin_city": "Portland",
        "season": "autumn",
        "nights": 2,
        "travelers": 2,
        "transit_mode": "rail",
        "lodging_id": "stay-rb-01",
        "activity_ids": ["act-rb-01"],
        "total_cost_usd": 490.0,
        "max_budget_usd": 650.0,
        "total_co2_kg": 26.2,
        "eco_score": 91,
        "artifact_filename": None,
        "summary_markdown": "Synthetic weekend cycling plan in Riverbend.",
    }
    _, created = store.upsert(base)
    assert created is True
    assert store.get(user_id="bob", trip_id="riverbend-autumn-2n") is None
    assert store.delete(user_id="bob", trip_id="riverbend-autumn-2n") is False
    assert store.delete(user_id="alice", trip_id="riverbend-autumn-2n") is True


def test_storage_factories_select_configured_backends(tmp_path: Path) -> None:
    mem_cfg = Settings(
        data_dir=tmp_path / "mem",
        session_backend="memory",
        memory_backend="memory",
        artifact_backend="memory",
    )
    mem_bundle = build_storage_bundle(mem_cfg)
    assert isinstance(mem_bundle.session_service, InMemorySessionService)
    assert isinstance(mem_bundle.memory_service, InMemoryMemoryService)
    assert isinstance(mem_bundle.artifact_service, InMemoryArtifactService)

    file_cfg = Settings(
        data_dir=tmp_path / "local",
        session_backend="sqlite",
        memory_backend="sqlite",
        artifact_backend="file",
    )
    file_bundle = build_storage_bundle(file_cfg)
    assert isinstance(file_bundle.memory_service, SqliteMemoryService)
    assert isinstance(file_bundle.artifact_service, FileArtifactService)

    bad_db_cfg = Settings(data_dir=tmp_path / "bad", session_backend="database", database_url=None)
    with pytest.raises(ValueError, match="TRAILCRAFT_DATABASE_URL"):
        build_storage_bundle(bad_db_cfg)
