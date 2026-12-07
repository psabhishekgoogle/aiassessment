"""FastAPI HTTP, SSE streaming, ops metrics, and A2A protocol endpoint tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from tests.test_agent_and_runtime import StubEchoLlm
from trailcraft.api import create_fastapi_app
from trailcraft.config import Settings
from trailcraft.runtime import TrailCraftRuntime


def _build_test_client(settings: Settings) -> TestClient:
    stub = StubEchoLlm(
        responses=[
            LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part.from_text(text="Synthetic concierge response ready.")],
                ),
                finish_reason=types.FinishReason.STOP,
            )
        ]
    )
    runtime = TrailCraftRuntime(
        settings,
        model_override=stub,
        summary_model_override=stub,
        enable_compaction=False,
    )
    return TestClient(create_fastapi_app(runtime=runtime, settings=settings))


def test_health_ready_metrics_and_agent_card(isolated_settings: Settings) -> None:
    with _build_test_client(isolated_settings) as client:
        assert client.get("/healthz").json()["status"] == "ok"
        assert client.get("/readyz").json()["status"] == "ready"
        assert client.get("/metrics").status_code == 200
        assert "counters" in client.get("/metrics?fmt=json").json()

        card = client.get("/.well-known/agent-card.json")
        assert card.status_code == 200
        body = card.json()
        assert body["url"].endswith("/a2a")
        assert len(body["skills"]) == 3


def test_chat_stream_demo_sessions_trips_and_a2a(isolated_settings: Settings) -> None:
    with _build_test_client(isolated_settings) as client:
        chat_res = client.post(
            "/v1/chat",
            json={
                "user_id": "api-user",
                "session_id": "sess-api-1",
                "message": "Hello TrailCraft!",
            },
        )
        assert chat_res.status_code == 200
        chat_body = chat_res.json()
        assert chat_body["session_id"] == "sess-api-1"
        assert "Synthetic concierge" in chat_body["reply"]

        sess_res = client.get("/v1/sessions/sess-api-1?user_id=api-user")
        assert sess_res.status_code == 200
        assert sess_res.json()["events_count"] >= 2
        assert client.get("/v1/sessions/missing?user_id=api-user").status_code == 404

        trips_res = client.get("/v1/trips?user_id=api-user")
        assert trips_res.status_code == 200
        assert trips_res.json()["count"] == 0

        stream_res = client.post(
            "/v1/chat/stream",
            json={"user_id": "api-user", "session_id": "sess-api-1", "message": "Hi again"},
        )
        assert stream_res.status_code == 200
        assert '"type": "done"' in stream_res.text

        demo_res = client.post(
            "/v1/demo/plan",
            json={
                "origin_city": "Seattle",
                "season": "summer",
                "nights": 2,
                "travelers": 2,
                "max_budget_usd": 800,
            },
        )
        assert demo_res.status_code == 200
        assert demo_res.json()["budget_and_carbon"]["within_budget"] is True

        a2a_ok = client.post(
            "/a2a",
            json={
                "jsonrpc": "2.0",
                "id": "req-1",
                "method": "message/send",
                "params": {
                    "message": {
                        "role": "user",
                        "parts": [{"kind": "text", "text": "Hello via A2A"}],
                    }
                },
            },
        )
        assert a2a_ok.status_code == 200
        assert a2a_ok.json()["result"]["status"]["state"] == "completed"

        a2a_bad = client.post(
            "/a2a", json={"jsonrpc": "2.0", "id": "req-2", "method": "unknown/op"}
        )
        assert a2a_bad.json()["error"]["code"] == -32601
