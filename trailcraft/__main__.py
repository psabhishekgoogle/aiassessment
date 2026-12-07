"""Command-line entrypoint for interactive chat, one-shot queries, graph inspection, and offline demo."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from typing import Any

from trailcraft.agent import build_root_agent
from trailcraft.config import get_settings
from trailcraft.observability.metrics import get_metrics_registry
from trailcraft.runtime import TrailCraftRuntime, run_offline_demo
from trailcraft.schemas import TripBrief


def _has_live_credentials() -> bool:
    use_vertex = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "FALSE").strip().upper() == "TRUE"
    if use_vertex:
        return bool(os.getenv("GOOGLE_CLOUD_PROJECT"))
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    return bool(api_key and not api_key.startswith("your-"))


def _describe_tree(agent: Any, depth: int = 0) -> list[str]:
    indent = "  " * depth
    kind = type(agent).__name__
    tools = [
        getattr(t, "__name__", getattr(t, "name", type(t).__name__))
        for t in getattr(agent, "tools", [])
    ]
    tool_str = f" tools={tools}" if tools else ""
    lines = [f"{indent}- {agent.name} ({kind}){tool_str}"]
    for child in getattr(agent, "sub_agents", []) or []:
        lines.extend(_describe_tree(child, depth + 1))
    return lines


async def _cmd_demo(args: argparse.Namespace) -> int:
    interests = [item.strip() for item in args.interests.split(",") if item.strip()]
    accessibility = [item.strip() for item in args.accessibility.split(",") if item.strip()]
    brief = TripBrief(
        origin_city=args.origin,
        destination_query=args.destination,
        season=args.season,
        nights=args.nights,
        travelers=args.travelers,
        max_budget_usd=args.budget,
        interests=interests or ["hiking", "coffee"],
        accessibility_needs=accessibility,
    )
    settings = get_settings()
    result = await run_offline_demo(brief, settings=settings)
    print(result.summary_markdown)
    print(f"Artifact saved to: {result.artifact_path}")
    if args.trace:
        trace_summary = {
            "trace_id": result.trace_id,
            "trace_file": str(settings.trace_file_path)
            if settings.telemetry_exporter == "json_file"
            else None,
            "critic_history": [v.model_dump() for v in result.review_history],
            "metrics": get_metrics_registry().snapshot(),
        }
        print("\n--- Execution Trace Summary ---")
        print(json.dumps(trace_summary, indent=2))
    return 0


async def _cmd_ask(args: argparse.Namespace) -> int:
    if not _has_live_credentials():
        print(
            "Error: Set GOOGLE_API_KEY (or GOOGLE_GENAI_USE_VERTEXAI=TRUE + GOOGLE_CLOUD_PROJECT) "
            "before running live chat. Try `python -m trailcraft demo` for the offline walkthrough.",
            file=sys.stderr,
        )
        return 2
    runtime = TrailCraftRuntime()
    try:
        response = await runtime.chat(
            user_id=args.user,
            session_id=args.session,
            message=args.prompt,
        )
        print(response.reply)
        if args.trace:
            print("\n--- Execution Trace Summary ---")
            print(
                json.dumps(
                    {
                        "session_id": response.session_id,
                        "trace_id": response.trace_id,
                        "agents_invoked": response.agents_invoked,
                        "events_count": response.events_count,
                        "artifacts": response.artifacts,
                        "metrics": response.metrics_snapshot,
                    },
                    indent=2,
                )
            )
    finally:
        await runtime.close()
    return 0


async def _cmd_chat(args: argparse.Namespace) -> int:
    if not _has_live_credentials():
        print(
            "Error: Missing Gemini/Vertex credentials. Copy `.env.example` to `.env` or run "
            "`python -m trailcraft demo` without credentials.",
            file=sys.stderr,
        )
        return 2
    runtime = TrailCraftRuntime()
    session_id = await runtime.ensure_session(user_id=args.user, session_id=args.session)
    print(f"TrailCraft CLI | user={args.user} | session={session_id} (type 'exit' to quit)")
    try:
        while True:
            try:
                user_text = input("\nyou> ").strip()
            except EOFError:
                break
            if not user_text:
                continue
            if user_text.lower() in {"exit", "quit", ":q"}:
                break
            response = await runtime.chat(
                user_id=args.user, session_id=session_id, message=user_text
            )
            print(f"\ntrailcraft> {response.reply}")
            if args.trace:
                print(
                    f"[trace={response.trace_id[:12]} agents={response.agents_invoked} "
                    f"artifacts={response.artifacts}]"
                )
    finally:
        await runtime.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trailcraft",
        description="TrailCraft Sustainable Weekend Trip Concierge CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    demo_p = sub.add_parser(
        "demo", help="Run deterministic offline multi-stage walkthrough (no API key)."
    )
    demo_p.add_argument("--origin", default="Portland")
    demo_p.add_argument("--destination", default="")
    demo_p.add_argument(
        "--season", default="autumn", choices=["spring", "summer", "autumn", "winter"]
    )
    demo_p.add_argument("--nights", type=int, default=2)
    demo_p.add_argument("--travelers", type=int, default=2)
    demo_p.add_argument("--budget", type=float, default=650.0)
    demo_p.add_argument("--interests", default="hiking,coffee,kayaking")
    demo_p.add_argument("--accessibility", default="")
    demo_p.add_argument(
        "--trace", action="store_true", help="Print critic history and metrics summary."
    )

    ask_p = sub.add_parser("ask", help="Send a single message to the live Gemini ADK runtime.")
    ask_p.add_argument("prompt", help="User request text.")
    ask_p.add_argument("--user", default="demo-user")
    ask_p.add_argument("--session", default=None)
    ask_p.add_argument("--trace", action="store_true")

    chat_p = sub.add_parser("chat", help="Start an interactive multi-turn CLI session.")
    chat_p.add_argument("--user", default="demo-user")
    chat_p.add_argument("--session", default=None)
    chat_p.add_argument("--trace", action="store_true")

    sub.add_parser("inspect", help="Print the assembled ADK multi-agent hierarchy.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "inspect":
        root = build_root_agent()
        print("\n".join(_describe_tree(root)))
        return 0
    if args.command == "demo":
        return asyncio.run(_cmd_demo(args))
    if args.command == "ask":
        return asyncio.run(_cmd_ask(args))
    return asyncio.run(_cmd_chat(args))


if __name__ == "__main__":
    raise SystemExit(main())
