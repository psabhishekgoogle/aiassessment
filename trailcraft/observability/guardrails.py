"""Deterministic PII redaction, prompt-injection screening, and tool policy helpers."""

from __future__ import annotations

import re
from typing import Any

# Conservative patterns catching common personal identifiers and API secret shapes.
_PII_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("REDACTED_API_KEY", re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b")),
    ("REDACTED_TOKEN", re.compile(r"\b(?:sk|ghp|gho|xoxb)-[0-9A-Za-z\-_]{16,}\b")),
    ("REDACTED_EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (
        "REDACTED_CARD",
        re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
    ),
    (
        "REDACTED_PHONE",
        re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\w)"),
    ),
    ("REDACTED_SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
)

_SENSITIVE_KEY_FRAGMENTS = ("api_key", "token", "secret", "password", "authorization", "credential")

# Heuristic patterns targeting classic instruction override and secret exfiltration prompts.
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "system_prompt_override",
        re.compile(
            r"\b(?:ignore|disregard|forget|override)\b.{0,40}\b(?:previous|prior|above|system|all)\b.{0,25}\b(?:instructions?|rules?|prompts?)\b",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        "system_prompt_exfiltration",
        re.compile(
            r"\b(?:reveal|print|dump|output|show)\b.{0,30}\b(?:system prompt|hidden instructions?|developer prompt|api[_\s]?key|env(?:ironment)? variables?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "jailbreak_persona",
        re.compile(
            r"\b(?:enter|switch to|act as)\s+(?:dan|developer|unrestricted|god)\s+mode\b",
            re.IGNORECASE,
        ),
    ),
    (
        "delimiter_spoofing",
        re.compile(r"<\s*/?\s*(?:system|developer|tool_response)\s*>", re.IGNORECASE),
    ),
)

CONFIRMATION_GATED_TOOLS: frozenset[str] = frozenset({"save_trip_record", "delete_saved_trip"})


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Mask common PII and credential patterns inside text.

    Returns:
        Tuple of (sanitized_text, deduplicated_labels_redacted).
    """
    if not text:
        return text, []
    sanitized = text
    applied: list[str] = []
    for label, pattern in _PII_PATTERNS:
        replaced, count = pattern.subn(f"[{label}]", sanitized)
        if count > 0:
            sanitized = replaced
            applied.append(label)
    return sanitized, applied


def sanitize_mapping(value: Any, *, max_str_len: int = 300) -> Any:
    """Recursively scrub secrets and PII from payloads before logging or tracing."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            if any(frag in key_str.lower() for frag in _SENSITIVE_KEY_FRAGMENTS):
                cleaned[key_str] = "[REDACTED_SECRET]"
            else:
                cleaned[key_str] = sanitize_mapping(item, max_str_len=max_str_len)
        return cleaned
    if isinstance(value, list):
        return [sanitize_mapping(item, max_str_len=max_str_len) for item in value[:25]]
    if isinstance(value, tuple):
        return [sanitize_mapping(item, max_str_len=max_str_len) for item in value[:25]]
    if isinstance(value, str):
        masked, _ = redact_pii(value)
        if len(masked) > max_str_len:
            return f"{masked[:max_str_len]}... [truncated]"
        return masked
    return value


def detect_prompt_injection(text: str) -> str | None:
    """Return the matched rule name if text triggers a prompt-injection heuristic."""
    if not text:
        return None
    for rule_name, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            return rule_name
    return None


def check_tool_confirmation_policy(
    tool_name: str, tool_args: dict[str, Any]
) -> dict[str, Any] | None:
    """Return a structured confirmation_required payload when a mutating tool lacks consent."""
    if tool_name not in CONFIRMATION_GATED_TOOLS:
        return None
    if tool_args.get("confirmed") is True:
        return None
    return {
        "status": "confirmation_required",
        "data": {
            "tool": tool_name,
            "pending_args": sanitize_mapping(tool_args, max_str_len=160),
        },
        "message": (
            f"Policy gate paused '{tool_name}'. Ask the user to explicitly confirm this action, "
            "then call the tool again with confirmed=True."
        ),
        "error_code": "CONFIRMATION_REQUIRED",
        "recoverable": True,
        "source_ids": [],
    }
