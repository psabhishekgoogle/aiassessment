"""Persistent SQLite implementation of Google ADK's BaseMemoryService.

Features:
- Scoped strictly by `(app_name, user_id)` so user memories never bleed across tenants.
- SHA-256 content deduplication prevents repeated ingestion of unchanged session turns.
- Configurable TTL automatically expires stale memories on query.
- Lightweight lexical IDF-weighted overlap ranking with recency boost (zero external vector DB required locally).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import re
import sqlite3
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from google.adk.events.event import Event
from google.adk.memory.base_memory_service import BaseMemoryService, SearchMemoryResponse
from google.adk.memory.memory_entry import MemoryEntry
from google.adk.sessions.session import Session
from google.genai import types

from trailcraft.observability.guardrails import redact_pii

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "have",
        "want",
        "would",
        "like",
        "trip",
        "plan",
        "please",
        "about",
        "what",
        "when",
        "where",
        "your",
        "into",
        "just",
    }
)


def _tokenize(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS}


def _extract_event_text(event: Event) -> str:
    if not event.content or not event.content.parts:
        return ""
    fragments: list[str] = []
    for part in event.content.parts:
        if getattr(part, "text", None):
            fragments.append(str(part.text).strip())
    return " ".join(frag for frag in fragments if frag)


class SqliteMemoryService(BaseMemoryService):
    """Durable SQLite-backed long-term memory service compatible with ADK Runner."""

    def __init__(self, db_path: Path | str, *, ttl_days: int = 90, max_results: int = 6) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ttl_days = ttl_days
        self._max_results = max_results
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    app_name TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    session_id TEXT,
                    author TEXT NOT NULL,
                    text TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    UNIQUE(app_name, user_id, content_hash)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_scope ON memories (app_name, user_id, expires_at)"
            )

    def _store_rows(
        self, rows: list[tuple[str, str, str | None, str, str, str, str, str, str]]
    ) -> None:
        if not rows:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO memories (
                    app_name, user_id, session_id, author, text,
                    content_hash, metadata_json, created_at, expires_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(app_name, user_id, content_hash)
                DO UPDATE SET expires_at = excluded.expires_at
                """,
                rows,
            )

    def _prepare_rows_from_events(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str | None,
        events: Sequence[Event],
        custom_metadata: Mapping[str, object] | None = None,
    ) -> list[tuple[str, str, str | None, str, str, str, str, str, str]]:
        now = datetime.now(UTC)
        expires = now + timedelta(days=self._ttl_days)
        rows: list[tuple[str, str, str | None, str, str, str, str, str, str]] = []
        base_meta = dict(custom_metadata or {})
        for event in events:
            raw_text = _extract_event_text(event)
            if len(raw_text) < 12:
                continue
            redacted, _ = redact_pii(raw_text)
            trimmed = redacted[:1200]
            digest = hashlib.sha256(trimmed.lower().encode("utf-8")).hexdigest()
            meta = {
                **base_meta,
                "session_id": session_id or "",
                "event_id": getattr(event, "id", ""),
            }
            rows.append(
                (
                    app_name,
                    user_id,
                    session_id,
                    event.author or "agent",
                    trimmed,
                    digest,
                    json.dumps(meta, ensure_ascii=True, default=str),
                    now.isoformat(),
                    expires.isoformat(),
                )
            )
        return rows

    async def add_session_to_memory(self, session: Session) -> None:
        """Ingest textual conversation events from an ADK session into durable memory."""
        rows = self._prepare_rows_from_events(
            app_name=session.app_name,
            user_id=session.user_id,
            session_id=session.id,
            events=session.events,
        )
        await asyncio.to_thread(self._store_rows, rows)

    async def add_events_to_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        events: Sequence[Event],
        session_id: str | None = None,
        custom_metadata: Mapping[str, object] | None = None,
    ) -> None:
        """Incrementally ingest a slice of ADK events into durable memory."""
        rows = self._prepare_rows_from_events(
            app_name=app_name,
            user_id=user_id,
            session_id=session_id,
            events=events,
            custom_metadata=custom_metadata,
        )
        await asyncio.to_thread(self._store_rows, rows)

    async def add_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        memories: Sequence[MemoryEntry],
        custom_metadata: Mapping[str, object] | None = None,
    ) -> None:
        """Insert explicit MemoryEntry records directly."""
        now = datetime.now(UTC)
        expires = now + timedelta(days=self._ttl_days)
        rows: list[tuple[str, str, str | None, str, str, str, str, str, str]] = []
        for entry in memories:
            parts = entry.content.parts if entry.content and entry.content.parts else []
            raw_text = " ".join(str(p.text).strip() for p in parts if getattr(p, "text", None))
            if not raw_text:
                continue
            redacted, _ = redact_pii(raw_text)
            trimmed = redacted[:1200]
            digest = hashlib.sha256(trimmed.lower().encode("utf-8")).hexdigest()
            meta = {**(custom_metadata or {}), **(entry.custom_metadata or {})}
            rows.append(
                (
                    app_name,
                    user_id,
                    str(meta.get("session_id")) if meta.get("session_id") else None,
                    entry.author or "user",
                    trimmed,
                    digest,
                    json.dumps(meta, ensure_ascii=True, default=str),
                    entry.timestamp or now.isoformat(),
                    expires.isoformat(),
                )
            )
        await asyncio.to_thread(self._store_rows, rows)

    def _query_sync(self, *, app_name: str, user_id: str, query: str) -> list[MemoryEntry]:
        now_iso = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute("DELETE FROM memories WHERE expires_at <= ?", (now_iso,))
            records = conn.execute(
                """
                SELECT id, author, text, metadata_json, created_at
                FROM memories
                WHERE app_name = ? AND user_id = ? AND expires_at > ?
                ORDER BY created_at DESC
                LIMIT 250
                """,
                (app_name, user_id, now_iso),
            ).fetchall()

        if not records:
            return []

        query_tokens = _tokenize(query)
        doc_tokens = [_tokenize(row["text"]) for row in records]
        total_docs = len(records)

        scored: list[tuple[float, sqlite3.Row]] = []
        for idx, (row, tokens) in enumerate(zip(records, doc_tokens, strict=True)):
            recency_bonus = 0.05 / (1 + idx)
            if not query_tokens:
                scored.append((recency_bonus, row))
                continue
            overlap = query_tokens.intersection(tokens)
            if not overlap:
                continue
            idf_sum = 0.0
            for tok in overlap:
                df = sum(1 for dt in doc_tokens if tok in dt)
                idf_sum += math.log((total_docs + 1) / (df + 1)) + 1.0
            score = (idf_sum / len(query_tokens)) + recency_bonus
            scored.append((score, row))

        scored.sort(key=lambda item: item[0], reverse=True)
        entries: list[MemoryEntry] = []
        for score, row in scored[: self._max_results]:
            metadata: dict[str, Any] = json.loads(row["metadata_json"])
            metadata["relevance_score"] = round(score, 3)
            entries.append(
                MemoryEntry(
                    id=str(row["id"]),
                    author=row["author"],
                    timestamp=row["created_at"],
                    custom_metadata=metadata,
                    content=types.Content(
                        role="user" if row["author"] == "user" else "model",
                        parts=[types.Part.from_text(text=row["text"])],
                    ),
                )
            )
        return entries

    async def search_memory(
        self,
        *,
        app_name: str,
        user_id: str,
        query: str,
    ) -> SearchMemoryResponse:
        """Search user-scoped memories ranked by IDF token overlap and recency."""
        entries = await asyncio.to_thread(
            self._query_sync, app_name=app_name, user_id=user_id, query=query
        )
        return SearchMemoryResponse(memories=entries)
