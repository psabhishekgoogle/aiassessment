"""FastAPI server exposing HTTP chat, SSE streaming, health/metrics, and A2A endpoints."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from trailcraft.a2a_card import build_agent_card
from trailcraft.config import Settings, get_settings
from trailcraft.observability.metrics import get_metrics_registry
from trailcraft.runtime import TrailCraftRuntime, run_offline_demo
from trailcraft.schemas import ChatRequest, ChatResponse, DemoPlanResponse, TripBrief


class A2ARpcRequest(BaseModel):
    """Minimal JSON-RPC 2.0 envelope for Agent2Agent `message/send` interoperability."""

    jsonrpc: str = "2.0"
    id: str | int = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


def _extract_a2a_text(params: dict[str, Any]) -> str:
    message = params.get("message", {})
    parts = message.get("parts", [])
    chunks = [
        str(p.get("text", "")).strip() for p in parts if isinstance(p, dict) and p.get("text")
    ]
    return " ".join(c for c in chunks if c)


def create_fastapi_app(
    *,
    runtime: TrailCraftRuntime | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Construct the FastAPI HTTP/SSE application with injectable runtime for tests."""
    cfg = settings or (runtime.settings if runtime is not None else get_settings())

    @asynccontextmanager
    async def lifespan(api: FastAPI) -> AsyncIterator[None]:
        if getattr(api.state, "runtime", None) is None:
            api.state.runtime = runtime or TrailCraftRuntime(cfg)
            api.state.owns_runtime = runtime is None
        yield
        if getattr(api.state, "owns_runtime", False):
            await api.state.runtime.close()

    api = FastAPI(
        title="TrailCraft Agent API",
        version=cfg.service_version,
        description="Synthetic Sustainable Weekend Trip Concierge powered by Google ADK.",
        lifespan=lifespan,
    )
    if runtime is not None:
        api.state.runtime = runtime
        api.state.owns_runtime = False

    def _get_runtime(request: Request) -> TrailCraftRuntime:
        rt: TrailCraftRuntime | None = getattr(request.app.state, "runtime", None)
        if rt is None:
            rt = TrailCraftRuntime(cfg)
            request.app.state.runtime = rt
            request.app.state.owns_runtime = True
        return rt

    @api.get("/healthz", tags=["ops"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "service": cfg.service_name, "version": cfg.service_version}

    @api.get("/readyz", tags=["ops"])
    async def readyz(request: Request) -> dict[str, Any]:
        rt = _get_runtime(request)
        return {
            "status": "ready",
            "session_backend": rt.settings.session_backend,
            "memory_backend": rt.settings.memory_backend,
            "artifact_backend": rt.settings.artifact_backend,
            "telemetry_exporter": rt.settings.telemetry_exporter,
        }

    @api.get("/metrics", tags=["ops"])
    async def metrics(fmt: str = Query(default="prometheus", pattern="^(prometheus|json)$")) -> Any:
        registry = get_metrics_registry()
        if fmt == "json":
            return JSONResponse(registry.snapshot())
        return PlainTextResponse(
            registry.render_prometheus(), media_type="text/plain; version=0.0.4"
        )

    @api.post("/v1/chat", response_model=ChatResponse, tags=["agent"])
    async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
        rt = _get_runtime(request)
        return await rt.chat(
            user_id=payload.user_id,
            session_id=payload.session_id,
            message=payload.message,
        )

    @api.post("/v1/chat/stream", tags=["agent"])
    async def chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
        rt = _get_runtime(request)

        async def _sse() -> AsyncIterator[str]:
            async for chunk in rt.stream_chat(
                user_id=payload.user_id,
                session_id=payload.session_id,
                message=payload.message,
            ):
                yield f"data: {json.dumps(chunk, ensure_ascii=True)}\n\n"

        return StreamingResponse(_sse(), media_type="text/event-stream")

    @api.post("/v1/demo/plan", response_model=DemoPlanResponse, tags=["demo"])
    async def demo_plan(brief: TripBrief, request: Request) -> DemoPlanResponse:
        rt = _get_runtime(request)
        try:
            return await run_offline_demo(brief, settings=rt.settings)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @api.get("/v1/sessions/{session_id}", tags=["sessions"])
    async def get_session(
        session_id: str,
        request: Request,
        user_id: str = Query(default="demo-user", min_length=1, max_length=64),
    ) -> dict[str, Any]:
        rt = _get_runtime(request)
        summary = await rt.get_session_summary(user_id=user_id, session_id=session_id)
        if summary is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
        return summary

    @api.get("/v1/trips", tags=["trips"])
    async def list_trips(
        request: Request,
        user_id: str = Query(default="demo-user", min_length=1, max_length=64),
        limit: int = Query(default=20, ge=1, le=50),
    ) -> dict[str, Any]:
        rt = _get_runtime(request)
        records = rt.storage.trip_store.list_for_user(user_id=user_id, limit=limit)
        return {
            "user_id": user_id,
            "count": len(records),
            "trips": [r.model_dump() for r in records],
        }

    @api.get("/.well-known/agent-card.json", tags=["a2a"])
    @api.get("/.well-known/agent.json", tags=["a2a"])
    async def agent_card() -> dict[str, Any]:
        return build_agent_card(cfg)

    @api.post("/a2a", tags=["a2a"])
    async def a2a_rpc(rpc: A2ARpcRequest, request: Request) -> dict[str, Any]:
        if rpc.method not in ("message/send", "tasks/send"):
            return {
                "jsonrpc": "2.0",
                "id": rpc.id,
                "error": {"code": -32601, "message": f"Unsupported method '{rpc.method}'."},
            }
        text = _extract_a2a_text(rpc.params)
        if not text:
            return {
                "jsonrpc": "2.0",
                "id": rpc.id,
                "error": {
                    "code": -32602,
                    "message": "Missing non-empty text part in params.message.parts.",
                },
            }
        user_id = str(rpc.params.get("userId") or "a2a-client")
        session_id = rpc.params.get("contextId") or rpc.params.get("sessionId")
        rt = _get_runtime(request)
        result = await rt.chat(user_id=user_id, session_id=session_id, message=text)
        return {
            "jsonrpc": "2.0",
            "id": rpc.id,
            "result": {
                "id": str(rpc.params.get("id") or f"task-{result.trace_id[:12]}"),
                "contextId": result.session_id,
                "status": {"state": "completed"},
                "message": {
                    "role": "agent",
                    "parts": [{"kind": "text", "text": result.reply}],
                },
                "metadata": {
                    "trace_id": result.trace_id,
                    "agents_invoked": result.agents_invoked,
                    "artifacts": result.artifacts,
                },
            },
        }

    return api


app = create_fastapi_app()
