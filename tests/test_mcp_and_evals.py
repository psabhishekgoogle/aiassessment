"""Tests for synthetic MCP server handlers and the golden offline evaluation suite."""

from __future__ import annotations

import asyncio

from evals.run_eval import run_evaluation
from trailcraft.mcp_server import create_mcp_server, get_emission_factor, lookup_eco_certification


def test_mcp_tool_handlers_and_server_construction() -> None:
    cert = lookup_eco_certification("green-leaf-gold")
    assert cert["status"] == "success"
    assert cert["data"]["score_bonus"] == 15

    bad_cert = lookup_eco_certification("unknown-badge")
    assert bad_cert["status"] == "error"
    assert bad_cert["error_code"] == "UNKNOWN_CERTIFICATION"

    ef = get_emission_factor("rail")
    assert ef["status"] == "success"
    assert ef["data"]["kg_co2e_per_passenger_km"] < 0.05

    bad_ef = get_emission_factor("teleporter")
    assert bad_ef["status"] == "error"

    server = create_mcp_server()
    assert server.name == "trailcraft-eco-standards"


def test_golden_offline_evaluation_gate_passes() -> None:
    report = asyncio.run(run_evaluation(live=False))
    assert report["total"] >= 7
    assert report["gate_passed"] is True, f"Eval failures: {report}"
