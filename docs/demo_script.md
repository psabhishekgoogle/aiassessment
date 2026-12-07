# Optional 3-Minute Demo Walkthrough Outline

Use this optional script if you choose to record a short English YouTube walkthrough when submitting the repository.

1. **0:00–0:30 — Problem & Synthetic Scope**
   - Explain the goal: planning budget-capped, low-carbon, accessible weekend trips without spreadsheet juggling or LLM math mistakes.
   - Note upfront that all catalog destinations, prices, emissions, and weather data in `trailcraft/data/catalog.py` are 100% synthetic.

2. **0:30–1:15 — Architecture & Code Walkthrough**
   - Show the Mermaid diagram in `README.md` or run `python -m trailcraft inspect`.
   - Highlight `trailcraft/agent.py` (LlmAgent router + `SequentialAgent` + `ParallelAgent` + `LoopAgent`, `HttpRetryOptions`, `EventsCompactionConfig`).
   - Highlight `trailcraft/tools/planning_tools.py` (deterministic budget/CO2 calculator + critic override guard) and `trailcraft/storage/memory_service.py` (`SqliteMemoryService` with PII masking, dedup, tenant scoping, TTL).
   - Highlight `trailcraft/plugins/lifecycle_plugin.py` (single ADK `BasePlugin` handling OTel spans, token/latency metrics, PII redaction, injection blocking, LLM call cap, and HITL confirmation gating).

3. **1:15–2:20 — Working Demo**
   - Run `make demo` (or walk through a live turn in `make web` with `GOOGLE_API_KEY` set).
   - Point out the multi-iteration critic verdict in `--trace` output, the eco-score, itemized cost headroom, generated Markdown artifact in `.runtime/artifacts/`, and span records in `.runtime/traces.jsonl` (or Jaeger at `http://localhost:16686`).
   - Optionally show a safety guardrail check (e.g., saving a trip pauses for confirmation, prompt-injection text is refused).

4. **2:20–3:00 — Tests, Evals & Cloud Readiness**
   - Run `pytest` and `python -m evals.run_eval`.
   - Briefly show `Dockerfile`, `terraform/main.tf` (least-privilege Cloud Run v2 + private GCS artifacts), and `.github/workflows/ci.yml` + `cd.yml` (keyless OIDC + smoke-test rollback).
