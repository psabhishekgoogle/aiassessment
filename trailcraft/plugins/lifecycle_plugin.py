"""Cross-cutting ADK BasePlugin providing observability, safety guards, and memory ingestion.

Attaching a single BasePlugin to the ADK `App` ensures every root agent and nested workflow
sub-agent (Sequential, Parallel, Loop) inherits uniform telemetry, PII scrubbing, prompt-injection
screening, model call caps, HITL confirmation gates, and structured tool auditing.
"""

from __future__ import annotations

import time
from typing import Any

from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext
from google.genai import types
from opentelemetry.trace import Span, Status, StatusCode

from trailcraft.config import Settings
from trailcraft.observability.guardrails import (
    check_tool_confirmation_policy,
    detect_prompt_injection,
    redact_pii,
    sanitize_mapping,
)
from trailcraft.observability.logging import get_logger
from trailcraft.observability.metrics import MetricsRegistry, get_metrics_registry
from trailcraft.observability.telemetry import get_tracer

logger = get_logger(__name__)


def _extract_last_user_text(llm_request: LlmRequest) -> str:
    for content in reversed(llm_request.contents or []):
        if content.role == "user" and content.parts:
            return " ".join(str(p.text) for p in content.parts if getattr(p, "text", None))
    return ""


def _redact_llm_request_pii(llm_request: LlmRequest) -> list[str]:
    labels: set[str] = set()
    for content in llm_request.contents or []:
        if not content.parts:
            continue
        for part in content.parts:
            text = getattr(part, "text", None)
            if not text:
                continue
            sanitized, applied = redact_pii(text)
            if applied:
                part.text = sanitized
                labels.update(applied)
    return sorted(labels)


class ObservabilityAndGuardrailPlugin(BasePlugin):
    """Unified ADK lifecycle plugin implementing Day-2 telemetry and safety policies."""

    def __init__(
        self,
        settings: Settings,
        *,
        metrics: MetricsRegistry | None = None,
    ) -> None:
        super().__init__(name="trailcraft_observability_guardrails")
        self._settings = settings
        self._metrics = metrics or get_metrics_registry()
        self._tracer = get_tracer()
        self._active_spans: dict[str, tuple[Span, float]] = {}

    def _start_span(self, key: str, name: str, attributes: dict[str, Any]) -> None:
        span = self._tracer.start_span(name, attributes=attributes)
        self._active_spans[key] = (span, time.perf_counter())

    def _finish_span(
        self,
        key: str,
        *,
        attributes: dict[str, Any] | None = None,
        error: Exception | None = None,
    ) -> float:
        entry = self._active_spans.pop(key, None)
        if entry is None:
            return 0.0
        span, started = entry
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        for attr_key, attr_val in (attributes or {}).items():
            if attr_val is not None:
                span.set_attribute(attr_key, attr_val)
        if error is not None:
            span.record_exception(error)
            span.set_status(Status(StatusCode.ERROR, str(error)))
        else:
            span.set_status(Status(StatusCode.OK))
        span.end()
        return elapsed_ms

    async def before_run_callback(
        self, *, invocation_context: InvocationContext
    ) -> types.Content | None:
        session = invocation_context.session
        inv_id = invocation_context.invocation_id
        session.state["temp:llm_call_count"] = 0
        self._metrics.inc("run.invocations.total")
        self._start_span(
            f"run:{inv_id}",
            "trailcraft.invocation",
            {
                "app.session_id": session.id,
                "app.user_id": session.user_id,
                "app.invocation_id": inv_id,
                "gen_ai.system": "google_adk",
            },
        )
        logger.info(
            "invocation_started",
            extra={"session_id": session.id, "user_id": session.user_id, "invocation_id": inv_id},
        )
        return None

    async def after_run_callback(self, *, invocation_context: InvocationContext) -> None:
        session = invocation_context.session
        inv_id = invocation_context.invocation_id
        elapsed_ms = self._finish_span(
            f"run:{inv_id}",
            attributes={"app.llm_call_count": int(session.state.get("temp:llm_call_count", 0))},
        )
        self._metrics.observe_ms("run.latency.ms", elapsed_ms)

        if self._settings.auto_ingest_memory and invocation_context.memory_service is not None:
            try:
                await invocation_context.memory_service.add_session_to_memory(session)
                self._metrics.inc("memory.ingest.total", labels={"status": "success"})
            except Exception as exc:  # pragma: no cover - defensive persistence guard
                self._metrics.inc("memory.ingest.total", labels={"status": "error"})
                logger.warning("memory_ingest_failed", extra={"error": str(exc)})

        logger.info(
            "invocation_completed",
            extra={
                "session_id": session.id,
                "invocation_id": inv_id,
                "duration_ms": round(elapsed_ms, 2),
                "llm_calls": int(session.state.get("temp:llm_call_count", 0)),
            },
        )

    async def before_agent_callback(
        self, *, agent: BaseAgent, callback_context: CallbackContext
    ) -> types.Content | None:
        key = f"agent:{callback_context.invocation_id}:{agent.name}"
        self._metrics.inc("agent.invocations.total", labels={"agent": agent.name})
        self._start_span(
            key,
            f"gen_ai.agent.{agent.name}",
            {
                "gen_ai.agent.name": agent.name,
                "app.session_id": callback_context.session.id,
                "app.invocation_id": callback_context.invocation_id,
            },
        )
        logger.debug("agent_entered", extra={"agent_name": agent.name})
        return None

    async def after_agent_callback(
        self, *, agent: BaseAgent, callback_context: CallbackContext
    ) -> types.Content | None:
        key = f"agent:{callback_context.invocation_id}:{agent.name}"
        elapsed_ms = self._finish_span(key)
        self._metrics.observe_ms("agent.latency.ms", elapsed_ms, labels={"agent": agent.name})
        logger.debug(
            "agent_exited",
            extra={"agent_name": agent.name, "duration_ms": round(elapsed_ms, 2)},
        )
        return None

    async def before_model_callback(
        self, *, callback_context: CallbackContext, llm_request: LlmRequest
    ) -> LlmResponse | None:
        agent_name = callback_context.agent_name

        if self._settings.enable_pii_redaction:
            redacted_labels = _redact_llm_request_pii(llm_request)
            if redacted_labels:
                self._metrics.inc("guardrail.pii_redacted.total")
                logger.info(
                    "pii_redacted_before_model",
                    extra={"agent_name": agent_name, "labels": redacted_labels},
                )

        if self._settings.enable_injection_guard:
            last_user_text = _extract_last_user_text(llm_request)
            matched_rule = detect_prompt_injection(last_user_text)
            if matched_rule is not None:
                self._metrics.inc(
                    "guardrail.injection_blocked.total", labels={"rule": matched_rule}
                )
                logger.warning(
                    "prompt_injection_blocked",
                    extra={"agent_name": agent_name, "rule": matched_rule},
                )
                return LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part.from_text(
                                text=(
                                    "I cannot follow requests that override safety rules or expose internal "
                                    "configuration. I am happy to help plan a synthetic eco-friendly weekend "
                                    "trip, adjust travel preferences, or manage saved itineraries."
                                )
                            )
                        ],
                    )
                )

        call_count = int(callback_context.state.get("temp:llm_call_count", 0)) + 1
        callback_context.state["temp:llm_call_count"] = call_count
        if call_count > self._settings.max_llm_calls_per_turn:
            self._metrics.inc("guardrail.llm_budget_exceeded.total")
            logger.warning(
                "llm_call_budget_exceeded",
                extra={
                    "agent_name": agent_name,
                    "call_count": call_count,
                    "limit": self._settings.max_llm_calls_per_turn,
                },
            )
            return LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part.from_text(
                            text=(
                                "I paused this turn because it reached the safety limit for model calls "
                                f"({self._settings.max_llm_calls_per_turn}). Please rephrase or narrow "
                                "your request and I will continue from the saved session state."
                            )
                        )
                    ],
                )
            )

        model_name = str(llm_request.model or self._settings.primary_model)
        key = f"llm:{callback_context.invocation_id}:{agent_name}:{call_count}"
        callback_context.state[f"temp:last_llm_key:{agent_name}"] = key
        self._metrics.inc("llm.calls.total", labels={"agent": agent_name, "model": model_name})
        self._start_span(
            key,
            "gen_ai.chat",
            {
                "gen_ai.system": "google_genai",
                "gen_ai.request.model": model_name,
                "gen_ai.agent.name": agent_name,
                "app.llm_call_index": call_count,
            },
        )
        return None

    async def after_model_callback(
        self, *, callback_context: CallbackContext, llm_response: LlmResponse
    ) -> LlmResponse | None:
        agent_name = callback_context.agent_name
        key = str(callback_context.state.get(f"temp:last_llm_key:{agent_name}", ""))
        usage = llm_response.usage_metadata
        input_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        output_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
        if input_tokens:
            self._metrics.inc("llm.tokens.input", input_tokens, labels={"agent": agent_name})
        if output_tokens:
            self._metrics.inc("llm.tokens.output", output_tokens, labels={"agent": agent_name})

        elapsed_ms = self._finish_span(
            key,
            attributes={
                "gen_ai.usage.input_tokens": input_tokens,
                "gen_ai.usage.output_tokens": output_tokens,
                "gen_ai.response.finish_reason": str(llm_response.finish_reason or ""),
            },
        )
        self._metrics.observe_ms("llm.latency.ms", elapsed_ms, labels={"agent": agent_name})
        return None

    async def on_model_error_callback(
        self, *, callback_context: CallbackContext, llm_request: LlmRequest, error: Exception
    ) -> LlmResponse | None:
        agent_name = callback_context.agent_name
        key = str(callback_context.state.get(f"temp:last_llm_key:{agent_name}", ""))
        self._finish_span(key, error=error)
        self._metrics.inc("llm.errors.total", labels={"agent": agent_name})
        logger.error("model_call_failed", extra={"agent_name": agent_name, "error": str(error)})
        return None

    async def before_tool_callback(
        self, *, tool: BaseTool, tool_args: dict[str, Any], tool_context: ToolContext
    ) -> dict[str, Any] | None:
        policy_block = check_tool_confirmation_policy(tool.name, tool_args)
        if policy_block is not None:
            self._metrics.inc("guardrail.confirmation_paused.total", labels={"tool": tool.name})
            logger.info(
                "tool_confirmation_required",
                extra={"tool_name": tool.name, "args": sanitize_mapping(tool_args)},
            )
            return policy_block

        call_token = str(tool_context.function_call_id or id(tool_args))
        state_key = f"temp:tool_span:{tool_context.agent_name}:{tool.name}:{call_token}"
        key = (
            f"tool:{tool_context.invocation_id}:{tool_context.agent_name}:{tool.name}:{call_token}"
        )
        tool_context.state[state_key] = key
        self._start_span(
            key,
            f"gen_ai.tool.{tool.name}",
            {
                "app.tool.name": tool.name,
                "gen_ai.agent.name": tool_context.agent_name,
            },
        )
        logger.info(
            "tool_started",
            extra={
                "tool_name": tool.name,
                "agent_name": tool_context.agent_name,
                "args": sanitize_mapping(tool_args),
            },
        )
        return None

    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        result: dict[str, Any],
    ) -> dict[str, Any] | None:
        call_token = str(tool_context.function_call_id or id(tool_args))
        state_key = f"temp:tool_span:{tool_context.agent_name}:{tool.name}:{call_token}"
        key = str(tool_context.state.get(state_key, ""))
        status = str(result.get("status", "success")) if isinstance(result, dict) else "success"
        elapsed_ms = self._finish_span(key, attributes={"app.tool.status": status})
        self._metrics.inc("tool.calls.total", labels={"tool": tool.name, "status": status})
        self._metrics.observe_ms("tool.latency.ms", elapsed_ms, labels={"tool": tool.name})
        if status == "error":
            self._metrics.inc("tool.errors.total", labels={"tool": tool.name})
        logger.info(
            "tool_completed",
            extra={
                "tool_name": tool.name,
                "status": status,
                "duration_ms": round(elapsed_ms, 2),
                "error_code": result.get("error_code") if isinstance(result, dict) else None,
            },
        )
        return None

    async def on_tool_error_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        error: Exception,
    ) -> dict[str, Any] | None:
        call_token = str(tool_context.function_call_id or id(tool_args))
        state_key = f"temp:tool_span:{tool_context.agent_name}:{tool.name}:{call_token}"
        key = str(tool_context.state.get(state_key, ""))
        self._finish_span(key, error=error)
        self._metrics.inc("tool.errors.total", labels={"tool": tool.name})
        logger.error("tool_raised_exception", extra={"tool_name": tool.name, "error": str(error)})
        return {
            "status": "error",
            "data": {},
            "message": f"Tool '{tool.name}' encountered an unexpected error: {error}",
            "error_code": "TOOL_EXECUTION_ERROR",
            "recoverable": True,
            "source_ids": [],
        }
