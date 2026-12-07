"""SQLite repository for confirmed, user-scoped synthetic saved trips."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from trailcraft.schemas import SavedTripRecord


class SqliteTripStore:
    """Idempotent CRUD repository storing saved trip plans scoped by `user_id`."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS saved_trips (
                    trip_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    destination_id TEXT NOT NULL,
                    destination_name TEXT NOT NULL,
                    origin_city TEXT NOT NULL,
                    season TEXT NOT NULL,
                    nights INTEGER NOT NULL,
                    travelers INTEGER NOT NULL,
                    transit_mode TEXT NOT NULL,
                    lodging_id TEXT NOT NULL,
                    activity_ids_json TEXT NOT NULL,
                    total_cost_usd REAL NOT NULL,
                    max_budget_usd REAL NOT NULL,
                    total_co2_kg REAL NOT NULL,
                    eco_score INTEGER NOT NULL,
                    artifact_filename TEXT,
                    summary_markdown TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, trip_id)
                )
                """
            )

    def upsert(self, payload: dict[str, Any]) -> tuple[SavedTripRecord, bool]:
        """Insert or update a saved trip idempotently. Returns `(record, created)`."""
        now = datetime.now(timezone.utc).isoformat()
        existing = self.get(user_id=payload["user_id"], trip_id=payload["trip_id"])
        created = existing is None
        record = SavedTripRecord(
            **payload,
            created_at=existing.created_at if existing else now,
            updated_at=now,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO saved_trips (
                    trip_id, user_id, title, destination_id, destination_name,
                    origin_city, season, nights, travelers, transit_mode,
                    lodging_id, activity_ids_json, total_cost_usd, max_budget_usd,
                    total_co2_kg, eco_score, artifact_filename, summary_markdown,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, trip_id) DO UPDATE SET
                    title = excluded.title,
                    destination_id = excluded.destination_id,
                    destination_name = excluded.destination_name,
                    origin_city = excluded.origin_city,
                    season = excluded.season,
                    nights = excluded.nights,
                    travelers = excluded.travelers,
                    transit_mode = excluded.transit_mode,
                    lodging_id = excluded.lodging_id,
                    activity_ids_json = excluded.activity_ids_json,
                    total_cost_usd = excluded.total_cost_usd,
                    max_budget_usd = excluded.max_budget_usd,
                    total_co2_kg = excluded.total_co2_kg,
                    eco_score = excluded.eco_score,
                    artifact_filename = excluded.artifact_filename,
                    summary_markdown = excluded.summary_markdown,
                    updated_at = excluded.updated_at
                """,
                (
                    record.trip_id,
                    record.user_id,
                    record.title,
                    record.destination_id,
                    record.destination_name,
                    record.origin_city,
                    record.season,
                    record.nights,
                    record.travelers,
                    record.transit_mode,
                    record.lodging_id,
                    json.dumps(record.activity_ids),
                    record.total_cost_usd,
                    record.max_budget_usd,
                    record.total_co2_kg,
                    record.eco_score,
                    record.artifact_filename,
                    record.summary_markdown,
                    record.created_at,
                    record.updated_at,
                ),
            )
        return record, created

    def list_for_user(self, *, user_id: str, limit: int = 20) -> list[SavedTripRecord]:
        """List saved trips ordered from most recently updated."""
        bounded_limit = max(1, min(limit, 100))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM saved_trips
                WHERE user_id = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (user_id, bounded_limit),
            ).fetchall()
        return [_row_to_record(row) for row in rows]

    def get(self, *, user_id: str, trip_id: str) -> SavedTripRecord | None:
        """Fetch a single saved trip strictly scoped to `user_id`."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM saved_trips WHERE user_id = ? AND trip_id = ?",
                (user_id, trip_id),
            ).fetchone()
        return _row_to_record(row) if row is not None else None

    def delete(self, *, user_id: str, trip_id: str) -> bool:
        """Delete a saved trip if owned by `user_id`. Returns True when deleted."""
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM saved_trips WHERE user_id = ? AND trip_id = ?",
                (user_id, trip_id),
            )
            return cursor.rowcount > 0


def _row_to_record(row: sqlite3.Row) -> SavedTripRecord:
    return SavedTripRecord(
        trip_id=row["trip_id"],
        user_id=row["user_id"],
        title=row["title"],
        destination_id=row["destination_id"],
        destination_name=row["destination_name"],
        origin_city=row["origin_city"],
        season=row["season"],
        nights=int(row["nights"]),
        travelers=int(row["travelers"]),
        transit_mode=row["transit_mode"],
        lodging_id=row["lodging_id"],
        activity_ids=json.loads(row["activity_ids_json"]),
        total_cost_usd=float(row["total_cost_usd"]),
        max_budget_usd=float(row["max_budget_usd"]),
        total_co2_kg=float(row["total_co2_kg"]),
        eco_score=int(row["eco_score"]),
        artifact_filename=row["artifact_filename"],
        summary_markdown=row["summary_markdown"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
