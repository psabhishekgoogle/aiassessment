"""Shared structured response builders and validation helpers for ADK tools."""

from __future__ import annotations

import re
from typing import Any

from trailcraft.schemas import ToolEnvelope

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def ok(
    data: dict[str, Any],
    *,
    message: str,
    source_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Return a uniform successful tool payload conforming to ToolEnvelope."""
    return ToolEnvelope(
        status="success",
        data=data,
        message=message,
        error_code=None,
        recoverable=True,
        source_ids=sorted(set(source_ids or [])),
    ).model_dump()


def err(
    *,
    error_code: str,
    message: str,
    data: dict[str, Any] | None = None,
    recoverable: bool = True,
) -> dict[str, Any]:
    """Return a uniform error tool payload designed for graceful LLM self-recovery."""
    return ToolEnvelope(
        status="error",
        data=data or {},
        message=message,
        error_code=error_code,
        recoverable=recoverable,
        source_ids=[],
    ).model_dump()


def slugify(value: str, *, fallback: str = "item", max_length: int = 48) -> str:
    """Convert arbitrary user or destination strings into safe lowercase URL/file slugs."""
    cleaned = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    if not cleaned:
        return fallback
    return cleaned[:max_length].rstrip("-") or fallback


def normalize_tags(values: list[str] | None) -> list[str]:
    """Normalize interest/dietary/accessibility lists into unique lowercase snake_case strings."""
    if not values:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for raw in values:
        cleaned = _SLUG_RE.sub("_", raw.strip().lower()).strip("_")
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result
