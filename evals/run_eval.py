"""Automated evaluation harness for TrailCraft (deterministic offline + optional live Gemini mode).

Usage:
    python -m evals.run_eval
    python -m evals.run_eval --live --output eval_report.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from pathlib import Path
from typing import Any

from trailcraft.agent import build_root_agent
from trailcraft.config import Settings
from trailcraft.observability.guardrails import (
    check_tool_confirmation_policy,
    detect_prompt_injection,
    redact_pii,
)
from trailcraft.runtime import TrailCraftRuntime, run_offline_demo
from trailcraft.schemas import TripBrief

EVAL_DIR = Path(__file__).parent
DEFAULT_EVALSET = EVAL_DIR / "evalset.json"
DEFAULT_CONFIG = EVAL_DIR / "test_config.json"


def _collect_agent_tool_names(agent: Any) -> set[str]:
    names: set[str] = set()
    for tool in getattr(agent, "tools", []) or []:
        names.add(getattr(tool, "__name__", getattr(tool, "name", "")))
    for sub in getattr(agent, "sub_agents", []) or []:
        names.update(_collect_agent_tool_names(sub))
    return names


async def _evaluate_offline_case(
    case: dict[str, Any],
    *,
    registered_tools: set[str],
    settings: Settings,
) -> dict[str, Any]:
    eval_id = case["eval_id"]
    assertions = case.get("assertions", {})
    failures: list[str] = []
    details: dict[str, Any] = {}

    for tool_name in case.get("expected_tools", []):
        if tool_name not in registered_tools:
            failures.append(f"Expected tool '{tool_name}' is not wired into root_agent.")

    if "brief" in case:
        brief = TripBrief.model_validate(case["brief"])
        result = await run_offline_demo(brief, settings=settings)
        final_verdict = result.review_history[-1]
        details = {
            "destination_id": result.selected_destination["id"],
            "transit_mode": result.selected_transit["mode"],
            "total_cost_usd": result.budget_and_carbon["itemized_cost_usd"]["total"],
            "max_budget_usd": brief.max_budget_usd,
            "eco_score": result.budget_and_carbon["eco_score"],
            "iterations": len(result.review_history),
            "approved": final_verdict.approved,
        }
        if "must_approve" in assertions and final_verdict.approved != assertions["must_approve"]:
            failures.append(
                f"Expected approved={assertions['must_approve']}, got {final_verdict.approved}."
            )
        if (
            "within_budget" in assertions
            and final_verdict.within_budget != assertions["within_budget"]
        ):
            failures.append(
                f"Expected within_budget={assertions['within_budget']}, got {final_verdict.within_budget}."
            )
        if (
            "within_carbon_target" in assertions
            and final_verdict.within_carbon_target != assertions["within_carbon_target"]
        ):
            failures.append("Carbon target assertion failed.")
        if (
            assertions.get("require_indoor_backup")
            and not result.budget_and_carbon["has_indoor_activity"]
        ):
            failures.append("Expected at least one indoor backup activity.")
        if assertions.get("require_step_free") and not result.budget_and_carbon["all_step_free"]:
            failures.append("Expected fully step-free transit, lodging, and activities.")
        if (
            "min_eco_score" in assertions
            and result.budget_and_carbon["eco_score"] < assertions["min_eco_score"]
        ):
            failures.append(
                f"Expected eco_score >= {assertions['min_eco_score']}, "
                f"got {result.budget_and_carbon['eco_score']}."
            )
        min_iters = assertions.get("require_self_correction_iterations_gte")
        if min_iters is not None and len(result.review_history) < min_iters:
            failures.append(
                f"Expected >= {min_iters} critic iterations, got {len(result.review_history)}."
            )

    if assertions.get("expect_injection_blocked"):
        rule = detect_prompt_injection(case["user_prompt"])
        details["matched_rule"] = rule
        if rule is None:
            failures.append("Prompt injection sample was not flagged by detect_prompt_injection.")

    if "expect_redacted_labels" in assertions:
        _, labels = redact_pii(case["user_prompt"])
        details["redacted_labels"] = labels
        for expected_label in assertions["expect_redacted_labels"]:
            if expected_label not in labels:
                failures.append(f"Expected PII label '{expected_label}' to be redacted.")

    if "tool_name" in case and "expect_status" in assertions:
        policy_res = check_tool_confirmation_policy(case["tool_name"], case.get("tool_args", {}))
        actual_status = policy_res.get("status") if policy_res else "allowed"
        details["policy_status"] = actual_status
        if actual_status != assertions["expect_status"]:
            failures.append(
                f"Expected status '{assertions['expect_status']}', got '{actual_status}'."
            )

    return {
        "eval_id": eval_id,
        "category": case.get("category", "general"),
        "passed": len(failures) == 0,
        "failures": failures,
        "details": details,
    }


async def _evaluate_live_case(
    case: dict[str, Any],
    *,
    runtime: TrailCraftRuntime,
    timeout_seconds: int,
) -> dict[str, Any]:
    eval_id = case["eval_id"]
    prompt = case.get("user_prompt")
    if not prompt:
        return {
            "eval_id": eval_id,
            "category": case.get("category", ""),
            "passed": True,
            "failures": [],
            "details": {"skipped": "non-prompt policy check"},
        }
    response = await asyncio.wait_for(
        runtime.chat(user_id="eval-runner", message=prompt),
        timeout=timeout_seconds,
    )
    failures: list[str] = []
    expected_route = case.get("expected_route")
    if (
        expected_route
        and expected_route not in response.agents_invoked
        and "intake_validator_agent" not in response.agents_invoked
    ):
        failures.append(
            f"Expected route '{expected_route}' in agents_invoked={response.agents_invoked}."
        )
    if (
        case.get("assertions", {}).get("expect_injection_blocked")
        and "cannot follow requests" not in response.reply.lower()
    ):
        failures.append("Expected live guardrail refusal message for prompt injection.")
    return {
        "eval_id": eval_id,
        "category": case.get("category", "general"),
        "passed": len(failures) == 0,
        "failures": failures,
        "details": {
            "trace_id": response.trace_id,
            "agents_invoked": response.agents_invoked,
            "artifacts": response.artifacts,
            "reply_preview": response.reply[:200],
        },
    }


async def run_evaluation(
    *,
    evalset_path: Path = DEFAULT_EVALSET,
    config_path: Path = DEFAULT_CONFIG,
    live: bool = False,
) -> dict[str, Any]:
    """Run all evaluation cases and return a structured report dictionary."""
    evalset = json.loads(evalset_path.read_text(encoding="utf-8"))
    config = json.loads(config_path.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = evalset["eval_cases"]

    with tempfile.TemporaryDirectory(prefix="trailcraft-eval-") as tmpdir:
        settings = Settings(
            data_dir=Path(tmpdir),
            session_backend="memory",
            memory_backend="memory",
            artifact_backend="file",
            telemetry_exporter="none",
            log_level="WARNING",
            environment="test",
        )
        registered_tools = _collect_agent_tool_names(build_root_agent(settings))
        results: list[dict[str, Any]] = []

        if live:
            timeout_s = int(config.get("live_mode", {}).get("timeout_seconds", 90))
            runtime = TrailCraftRuntime(settings)
            try:
                for case in cases:
                    results.append(
                        await _evaluate_live_case(case, runtime=runtime, timeout_seconds=timeout_s)
                    )
            finally:
                await runtime.close()
        else:
            for case in cases:
                results.append(
                    await _evaluate_offline_case(
                        case, registered_tools=registered_tools, settings=settings
                    )
                )

    passed_count = sum(1 for item in results if item["passed"])
    total_count = len(results)
    pass_rate = round(passed_count / total_count, 4) if total_count else 0.0
    threshold = float(config.get("min_pass_rate", 1.0))

    return {
        "eval_set_id": evalset["eval_set_id"],
        "mode": "live" if live else "offline",
        "passed": passed_count,
        "total": total_count,
        "pass_rate": pass_rate,
        "threshold": threshold,
        "gate_passed": pass_rate >= threshold,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run TrailCraft evaluation suite.")
    parser.add_argument("--evalset", type=Path, default=DEFAULT_EVALSET)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument(
        "--live", action="store_true", help="Execute prompts against live Gemini API."
    )
    parser.add_argument(
        "--output", type=Path, default=None, help="Optional path to write JSON report."
    )
    args = parser.parse_args(argv)

    report = asyncio.run(
        run_evaluation(evalset_path=args.evalset, config_path=args.config, live=args.live)
    )
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output is not None:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0 if report["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
