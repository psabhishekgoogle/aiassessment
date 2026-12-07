"""Backend factory functions decoupling agent wiring from session/memory/artifact storage."""

from __future__ import annotations

import os
from dataclasses import dataclass

from google.adk.artifacts import (
    BaseArtifactService,
    FileArtifactService,
    GcsArtifactService,
    InMemoryArtifactService,
)
from google.adk.memory import BaseMemoryService, InMemoryMemoryService
from google.adk.sessions import (
    BaseSessionService,
    DatabaseSessionService,
    InMemorySessionService,
    VertexAiSessionService,
)
from google.adk.sessions.sqlite_session_service import SqliteSessionService

from trailcraft.config import Settings
from trailcraft.storage.memory_service import SqliteMemoryService
from trailcraft.storage.trip_store import SqliteTripStore


@dataclass(slots=True)
class StorageBundle:
    """Resolved storage services injected into the ADK Runner."""

    session_service: BaseSessionService
    memory_service: BaseMemoryService
    artifact_service: BaseArtifactService
    trip_store: SqliteTripStore


def build_session_service(settings: Settings) -> BaseSessionService:
    """Create the configured ADK SessionService."""
    if settings.session_backend == "memory":
        return InMemorySessionService()
    if settings.session_backend == "sqlite":
        settings.ensure_data_dir()
        return SqliteSessionService(db_path=str(settings.session_db_path))
    if settings.session_backend == "database":
        if not settings.database_url:
            raise ValueError("TRAILCRAFT_DATABASE_URL is required when session_backend='database'.")
        return DatabaseSessionService(db_url=settings.database_url)
    project = os.getenv("GOOGLE_CLOUD_PROJECT")
    location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    if not project:
        raise ValueError("GOOGLE_CLOUD_PROJECT is required when session_backend='vertex'.")
    return VertexAiSessionService(
        project=project,
        location=location,
        agent_engine_id=settings.agent_engine_id,
    )


def build_memory_service(settings: Settings) -> BaseMemoryService:
    """Create the configured ADK MemoryService."""
    if settings.memory_backend == "memory":
        return InMemoryMemoryService()
    if settings.memory_backend == "sqlite":
        settings.ensure_data_dir()
        return SqliteMemoryService(
            db_path=settings.memory_db_path,
            ttl_days=settings.memory_ttl_days,
        )
    from google.adk.memory import VertexAiMemoryBankService

    project = os.getenv("GOOGLE_CLOUD_PROJECT")
    location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    if not project or not settings.agent_engine_id:
        raise ValueError(
            "GOOGLE_CLOUD_PROJECT and TRAILCRAFT_AGENT_ENGINE_ID are required when memory_backend='vertex'."
        )
    return VertexAiMemoryBankService(
        project=project,
        location=location,
        agent_engine_id=settings.agent_engine_id,
    )


def build_artifact_service(settings: Settings) -> BaseArtifactService:
    """Create the configured ADK ArtifactService."""
    if settings.artifact_backend == "memory":
        return InMemoryArtifactService()
    if settings.artifact_backend == "file":
        settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
        return FileArtifactService(root_dir=settings.artifacts_dir)
    if not settings.artifact_bucket:
        raise ValueError("TRAILCRAFT_ARTIFACT_BUCKET is required when artifact_backend='gcs'.")
    return GcsArtifactService(bucket_name=settings.artifact_bucket)


def build_storage_bundle(settings: Settings) -> StorageBundle:
    """Instantiate all persistence backends coherently from runtime Settings."""
    settings.ensure_data_dir()
    return StorageBundle(
        session_service=build_session_service(settings),
        memory_service=build_memory_service(settings),
        artifact_service=build_artifact_service(settings),
        trip_store=SqliteTripStore(settings.trips_db_path),
    )
