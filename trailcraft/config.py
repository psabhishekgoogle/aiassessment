"""Centralized runtime settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with safe local defaults and cloud overrides."""

    model_config = SettingsConfigDict(
        env_prefix="TRAILCRAFT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="trailcraft", description="ADK application identifier.")
    service_name: str = Field(
        default="trailcraft-agent", description="OpenTelemetry service.name attribute."
    )
    service_version: str = Field(default="0.1.0", description="Semantic version of the service.")
    environment: Literal["local", "test", "staging", "production"] = "local"

    # LLM configuration
    primary_model: str = Field(
        default="gemini-2.5-flash", description="Primary Gemini model for reasoning agents."
    )
    summary_model: str = Field(
        default="gemini-2.5-flash-lite",
        description="Lightweight Gemini model for event compaction summaries.",
    )
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    http_retry_attempts: int = Field(default=4, ge=1, le=8)
    http_retry_initial_delay: float = Field(default=1.0, ge=0.1, le=30.0)
    http_retry_exp_base: float = Field(default=2.0, ge=1.1, le=5.0)
    max_llm_calls_per_turn: int = Field(default=16, ge=1, le=100)
    max_critic_iterations: int = Field(default=3, ge=1, le=6)

    # Storage backends
    data_dir: Path = Field(
        default=Path(".runtime"), description="Directory for local SQLite/files."
    )
    session_backend: Literal["sqlite", "memory", "database", "vertex"] = "sqlite"
    memory_backend: Literal["sqlite", "memory", "vertex"] = "sqlite"
    artifact_backend: Literal["file", "memory", "gcs"] = "file"
    database_url: str | None = Field(
        default=None, description="Async SQLAlchemy DSN for database mode."
    )
    artifact_bucket: str | None = Field(
        default=None, description="GCS bucket for artifact storage."
    )
    agent_engine_id: str | None = Field(
        default=None, description="Vertex AI Agent Engine resource ID."
    )
    memory_ttl_days: int = Field(default=90, ge=1, le=3650)

    # Sliding-window & token-threshold ADK event compaction
    enable_compaction: bool = True
    compaction_interval: int = Field(default=4, ge=1, le=50)
    compaction_overlap: int = Field(default=1, ge=0, le=10)
    compaction_token_threshold: int = Field(default=12000, ge=1000, le=500000)
    compaction_retention_events: int = Field(default=6, ge=1, le=100)

    # Optional Model Context Protocol (MCP) toolset integration
    enable_mcp: bool = False
    mcp_timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)

    # Observability & logging
    telemetry_exporter: Literal["json_file", "console", "otlp", "cloud_trace", "none"] = "json_file"
    otlp_endpoint: str = "http://localhost:4318/v1/traces"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "text"] = "json"

    # Runtime safety guardrails
    enable_pii_redaction: bool = True
    enable_injection_guard: bool = True
    auto_ingest_memory: bool = True

    # HTTP / A2A metadata
    public_base_url: str = "http://localhost:8080"

    @property
    def session_db_path(self) -> Path:
        return self.data_dir / "sessions.db"

    @property
    def memory_db_path(self) -> Path:
        return self.data_dir / "memory.db"

    @property
    def trips_db_path(self) -> Path:
        return self.data_dir / "trips.db"

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @property
    def trace_file_path(self) -> Path:
        return self.data_dir / "traces.jsonl"

    def ensure_data_dir(self) -> Path:
        """Create local runtime persistence directory when required."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    return Settings()


def reset_settings_cache() -> None:
    """Clear the cached Settings singleton (useful in tests)."""
    get_settings.cache_clear()
