# TrailCraft — Sustainable Weekend Trip Concierge Agent

> **Synthetic Example Notice:** This repository is a strictly synthetic sample application built for public demonstration and learning. Every destination, fare, carbon emission factor, eco-certification, lodging rate, activity, and seasonal weather forecast in `trailcraft/data/catalog.py` is fictitious. No private systems, production services, customer data, or credentials are included.

**Track:** Concierge Agents / Agents for Good (Low-Carbon Travel)  
**Framework:** Google Agent Development Kit (ADK) for Python + Gemini + FastAPI + OpenTelemetry + MCP + A2A

---

## Problem & Solution

### Problem
Planning a weekend trip that stays **within a hard budget**, keeps **carbon emissions low**, matches **seasonal weather**, and honors **dietary and step-free accessibility needs** requires juggling transit timetables, emissions estimators, lodging sites, and activity pages. A single naive LLM prompt frequently hallucinates arithmetic totals, ignores accessibility constraints, bloats context across turns, or executes mutations without user approval.

### Solution
**TrailCraft** solves this with a production-structured multi-agent system built on **Google ADK**:
- **Deterministic tool contracts** calculate all costs, room counts, round-trip `kg CO2e`, and eco-scores against a versioned synthetic catalog (zero LLM mental math).
- **Hybrid orchestration** pairs an LLM routing orchestrator with a 4-stage `SequentialAgent` containing structured intake (`output_schema=TripBrief`), concurrent fan-out research (`ParallelAgent`), a bounded planner-critic self-correction cycle (`LoopAgent`, `max_iterations=3`) with a deterministic over-budget approval override, and an artifact publisher.
- **Scoped memory & context engineering** separates cross-session defaults (`user:*`), workflow state, and ephemeral per-turn keys (`temp:*`), backed by persistent SQLite sessions, a custom persistent `SqliteMemoryService` (deduplication, PII redaction, tenant isolation, TTL expiry, IDF scoring), versioned ADK artifacts (`FileArtifactService` / GCS), worker context isolation (`include_contents="none"`), and ADK `EventsCompactionConfig`.
- **Unified Day-2 observability & guardrails** are applied across every root and nested sub-agent via a single ADK `BasePlugin` (`ObservabilityAndGuardrailPlugin`) delivering OpenTelemetry spans (`json_file`, `console`, OTLP/Jaeger, or Google Cloud Trace), structured PII-scrubbing JSON logs with trace/session correlation, Prometheus/JSON metrics, prompt-injection blocking, per-turn LLM call budgets, and human-in-the-loop (HITL) confirmation gates on write/delete operations.
- **Interoperability & deployment readiness** include an optional stdio **MCP server** (`trailcraft/mcp_server.py`) wired via ADK `McpToolset`, an **A2A** Agent Card + JSON-RPC endpoint (`/.well-known/agent-card.json`, `POST /a2a`), a FastAPI HTTP + SSE server, a hardened multi-stage non-root `Dockerfile`, Docker Compose with OpenTelemetry Collector + Jaeger, least-privilege **Terraform** IaC for Cloud Run, and **GitHub Actions CI/CD** with keyless Workload Identity Federation (OIDC).

---

## Architecture

```mermaid
flowchart TB
    Client["CLI / adk web / FastAPI SSE / A2A JSON-RPC"]
    Plugin["ObservabilityAndGuardrailPlugin (ADK BasePlugin)<br/>OTel Spans · Metrics · PII Redaction · Injection Guard · Call Cap · HITL Gate"]
    Root["trailcraft_concierge (LlmAgent Router)<br/>Dynamic InstructionProvider · load_memory · load_artifacts"]

    Prefs["preference_agent<br/>user:* profile defaults"]
    Saved["saved_trips_agent<br/>SQLite CRUD (HITL-gated) · Artifacts · Memory"]

    subgraph Seq["trip_planning_pipeline (SequentialAgent)"]
        direction TB
        Intake["1. intake_validator_agent<br/>output_schema = TripBrief"]
        subgraph Par["2. parallel_research_agent (ParallelAgent)"]
            direction LR
            T["transit_carbon_agent<br/>include_contents='none'"]
            L["lodging_activity_agent<br/>include_contents='none'"]
            W["weather_advisory_agent<br/>include_contents='none'"]
        end
        subgraph Loop["3. refinement_loop_agent (LoopAgent, max=3)"]
            direction LR
            P["itinerary_planner_agent<br/>calculate_trip_budget_and_carbon"]
            C["plan_critic_agent<br/>submit_review_decision (escalate=True)"]
            P --> C
            C -. "blocking_issues" .-> P
        end
        Pub["4. booking_brief_publisher_agent<br/>generate_packing_list · publish_itinerary_artifact"]
        Intake --> Par --> Loop --> Pub
    end

    MCP["Optional Eco Standards MCP Server<br/>(stdio FastMCP via McpToolset)"]
    Store[("Persistence Layer<br/>Sessions (SQLite/DB/Vertex)<br/>Memory (SQLite/Vertex)<br/>Artifacts (File/GCS)<br/>Saved Trips (SQLite)")]
    Obs["Telemetry Exporters<br/>JSONL / Console / OTLP->Jaeger / Cloud Trace<br/>+ Prometheus /metrics"]

    Client --> Plugin --> Root
    Root --> Prefs
    Root --> Seq
    Root --> Saved
    T -. "optional" .-> MCP
    L -. "optional" .-> MCP
    Prefs --> Store
    Pub --> Store
    Saved --> Store
    Root --> Store
    Plugin --> Obs
```

See [docs/architecture.md](docs/architecture.md) for the session state contract table, telemetry attribute spec, and Architecture Decision Records (ADR-001 through ADR-005).

---

## Evaluation Criteria Mapping

| Criterion | Implemented Capabilities | Key Files |
| --- | --- | --- |
| **Tool & Interface Design** | 14 typed ADK function tools returning a strict `ToolEnvelope` (`status`, `data`, `message`, `error_code`, `recoverable`, `source_ids`), schema-validated inputs with recoverable errors, idempotent upserts, standalone FastMCP server + `McpToolset` connector, FastAPI REST/SSE API, CLI, and A2A Agent Card + JSON-RPC endpoint. | `trailcraft/tools/`, `trailcraft/schemas.py`, `trailcraft/mcp_server.py`, `trailcraft/a2a_card.py`, `trailcraft/api.py`, `trailcraft/__main__.py` |
| **Context & Memory** | Explicit ADK state namespaces (`user:*`, session workflow keys, `temp:*`), persistent `SqliteSessionService`, custom `SqliteMemoryService` (`BaseMemoryService`) with tenant scoping, SHA-256 deduplication, PII redaction, TTL expiry, and IDF scoring, `FileArtifactService`/`GcsArtifactService` versioning, pluggable backend factories (`memory`/`sqlite`/`database`/`vertex`), dynamic `InstructionProvider`s with bounded JSON serialization, worker isolation (`include_contents="none"`), and ADK `EventsCompactionConfig` (`LlmEventSummarizer`). | `trailcraft/storage/`, `trailcraft/prompts.py`, `trailcraft/tools/preferences.py`, `trailcraft/agent.py` |
| **Orchestration & Logic** | Dynamic LLM routing combined with deterministic `SequentialAgent`, `ParallelAgent` 3-way fan-out, and bounded `LoopAgent` producer-critic loop (`actions.escalate = True`), structured Pydantic `output_schema=TripBrief`, pre-run pipeline state reset callback, deterministic critic override rejecting over-budget approvals, HTTP exponential backoff (`HttpRetryOptions`), PII redaction, prompt-injection defense, per-turn LLM call cap, and dual-enforced HITL confirmation gates on write/delete tools. | `trailcraft/agent.py`, `trailcraft/sub_agents/`, `trailcraft/tools/planning_tools.py`, `trailcraft/plugins/lifecycle_plugin.py`, `trailcraft/observability/guardrails.py` |
| **Observability & Tracing** | Global ADK `BasePlugin` emitting OpenTelemetry spans with GenAI attributes across runs, agents, model calls (parallel-safe span keys), and tools; selectable exporters (`json_file`, `console`, `otlp`, `cloud_trace`, `none`); structured JSON logging with `contextvars` trace/session correlation and PII scrubbing; thread-safe `MetricsRegistry` bridged to OpenTelemetry with Prometheus (`/metrics`) and JSON output; local Collector + Jaeger Compose stack; CLI `--trace` output; golden regression & safety eval suite (`evalset.json` + `run_eval.py`). | `trailcraft/observability/`, `trailcraft/plugins/lifecycle_plugin.py`, `deploy/otel-collector-config.yaml`, `evals/` |
| **Infrastructure & CI/CD** | Root PEP 621 `pyproject.toml`, `Makefile`, `.env.example`, `.pre-commit-config.yaml`, hardened multi-stage non-root `Dockerfile` with `HEALTHCHECK` and `PORT` handling, `docker-compose.yml`, parameterized least-privilege Terraform stack (Cloud Run v2, Artifact Registry, private versioned GCS bucket, Secret Manager shell, Vertex AI IAM toggle), GitHub Actions CI (Ruff, Mypy, Bandit, secret scan, Pytest coverage, offline eval gate, Terraform validate, Docker build), and keyless OIDC CD with smoke test and rollback. | `pyproject.toml`, `Makefile`, `Dockerfile`, `docker-compose.yml`, `terraform/`, `.github/workflows/` |

---

## Quickstart

### 1. Clone and Install (Python 3.11+)
```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>

python3 -m venv .venv
source .venv/bin/activate
make install
```

### 2. Inspect the Agent Graph (No API Key Required)
```bash
python -m trailcraft inspect
```

### 3. Run the Offline End-to-End Demo (No API Key Required)
Runs the same synthetic catalog tools, concurrent `asyncio.gather` research, iterative budget/carbon critic self-correction, OpenTelemetry JSONL span export, metrics summary, and Markdown artifact export locally:
```bash
make demo
```
Try a custom tight-budget accessible scenario:
```bash
python -m trailcraft demo \
  --origin "Seattle" \
  --season summer \
  --budget 800 \
  --interests "cycling,bookstores" \
  --accessibility "step_free" \
  --trace
```
Traces are appended to `.runtime/traces.jsonl` and the generated Markdown brief is written under `.runtime/artifacts/`.

### 4. Run with Live Gemini Calls
Copy `.env.example` to `.env` and choose **one** credential mode:
- **Gemini Developer API:** set `GOOGLE_GENAI_USE_VERTEXAI=FALSE` and `GOOGLE_API_KEY=<your-key>`
- **Vertex AI:** set `GOOGLE_GENAI_USE_VERTEXAI=TRUE`, `GOOGLE_CLOUD_PROJECT=<your-project>`, and `GOOGLE_CLOUD_LOCATION=us-central1`

Then launch any interface:
```bash
# Interactive Google ADK Web UI (http://localhost:8000)
make web

# Interactive persistent CLI session with trace summaries
python -m trailcraft chat --user alex --trace

# One-shot CLI turn
python -m trailcraft ask "Plan a 2-night autumn eco weekend from Portland for 2 under $650 with hiking and coffee." --trace

# FastAPI HTTP/SSE + A2A service (http://localhost:8080/docs)
make api
```

### 5. Optional: Run the Local Synthetic MCP Server
```bash
# Standalone check over stdio
make mcp

# Or attach it to transit_carbon_agent & lodging_activity_agent automatically
TRAILCRAFT_ENABLE_MCP=true make web
```

### 6. Optional: Docker Compose with Jaeger Distributed Tracing
```bash
cp .env.example .env
docker compose up --build
```
- API & OpenAPI docs: `http://localhost:8080/docs`
- A2A Agent Card: `http://localhost:8080/.well-known/agent-card.json`
- Prometheus metrics: `http://localhost:8080/metrics`
- Jaeger trace explorer: `http://localhost:16686`

---

## Sample HTTP & A2A Requests

```bash
# Health and readiness probes
curl http://localhost:8080/healthz
curl http://localhost:8080/readyz

# Offline deterministic demo plan (no API key needed)
curl -X POST http://localhost:8080/v1/demo/plan \
  -H "Content-Type: application/json" \
  -d '{"origin_city":"Portland","season":"autumn","nights":2,"travelers":2,"max_budget_usd":650,"interests":["hiking","coffee","kayaking"]}'

# Live chat turn (requires Gemini or Vertex AI credentials)
curl -X POST http://localhost:8080/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"user_id":"alex","message":"Save my default home city as Seattle and pace as relaxed."}'

# Live SSE streaming turn
curl -N -X POST http://localhost:8080/v1/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"user_id":"alex","message":"Plan a 2-night low-carbon weekend under $700."}'

# A2A JSON-RPC message/send
curl -X POST http://localhost:8080/a2a \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":"1","method":"message/send","params":{"message":{"role":"user","parts":[{"kind":"text","text":"What can TrailCraft help me plan?"}]}}}'
```

---

## Testing & Evaluation

```bash
make lint        # Ruff lint & format check
make typecheck   # Mypy strict typing checks
make security    # Bandit static scan
make test        # Pytest suite with coverage threshold (>= 75%)
make eval        # Deterministic offline golden evaluation suite (7 cases)
make eval-live   # Optional live Gemini eval run (requires API credentials)
make tf-validate # Terraform fmt check & validate (no cloud credentials required)
```

---

## Project Layout

```text
.
├── .github/workflows/       # CI quality/eval/IaC/docker gate & keyless OIDC Cloud Run CD
├── deploy/                  # OpenTelemetry Collector pipeline config for local Jaeger tracing
├── docs/                    # Architecture deep dive (ADRs) & optional walkthrough demo script
├── evals/                   # Golden eval dataset (evalset.json), thresholds, and evaluator runner
├── terraform/               # Parameterized least-privilege Cloud Run v2 & GCS Terraform stack
├── tests/                   # Unit & integration tests (tools, storage, plugin, ADK Runner, API/A2A, MCP)
├── trailcraft/
│   ├── __init__.py          # ADK module discovery export (`from . import agent`)
│   ├── __main__.py          # CLI (`demo`, `ask`, `chat`, `inspect`)
│   ├── a2a_card.py          # A2A Agent Card builder
│   ├── agent.py             # Root multi-agent assembly & ADK App (retries, compaction, plugin)
│   ├── api.py               # FastAPI server (chat, SSE stream, sessions, trips, ops, A2A)
│   ├── config.py            # Pydantic Settings environment configuration
│   ├── mcp_server.py        # Standalone synthetic FastMCP eco-standards server
│   ├── prompts.py           # Dynamic ADK InstructionProviders with bounded state serialization
│   ├── runtime.py           # ADK Runner facade + deterministic offline demo workflow
│   ├── schemas.py           # Strict Pydantic v2 I/O and state contracts
│   ├── data/catalog.py      # 100% synthetic destination, transit, stay, activity & weather dataset
│   ├── observability/       # OTel telemetry, JSON logging, metrics registry, guardrails
│   ├── plugins/             # Global ADK BasePlugin (tracing, metrics, safety, memory ingestion)
│   ├── storage/             # SqliteMemoryService, SqliteTripStore, and ADK backend factories
│   ├── sub_agents/          # preference, intake/parallel research, planner-critic loop, publisher, saved_trips
│   └── tools/               # Typed function tools + uniform ToolEnvelope helpers + MCP connector
├── Dockerfile               # Multi-stage non-root container image
├── docker-compose.yml       # Local API + OTel Collector + Jaeger stack
├── Makefile                 # Common developer workflows
├── pyproject.toml           # Dependencies & Ruff/Mypy/Pytest configuration
└── .env.example             # Placeholder environment variables
```

---

## Configuration Reference

| Variable | Default | Purpose |
| --- | --- | --- |
| `GOOGLE_GENAI_USE_VERTEXAI` | `FALSE` | Set `TRUE` to call Gemini through Vertex AI IAM instead of `GOOGLE_API_KEY`. |
| `GOOGLE_API_KEY` | — | Gemini Developer API key (never commit; use Secret Manager in Cloud Run). |
| `TRAILCRAFT_PRIMARY_MODEL` | `gemini-2.5-flash` | Primary reasoning model (wrapped in `HttpRetryOptions` backoff). |
| `TRAILCRAFT_SUMMARY_MODEL` | `gemini-2.5-flash-lite` | Lightweight summarizer model for ADK `EventsCompactionConfig`. |
| `TRAILCRAFT_MAX_LLM_CALLS_PER_TURN` | `16` | Hard ceiling preventing runaway model loops per turn. |
| `TRAILCRAFT_MAX_CRITIC_ITERATIONS` | `3` | Maximum `LoopAgent` planner-critic revision rounds. |
| `TRAILCRAFT_SESSION_BACKEND` | `sqlite` | `sqlite`, `memory`, `database`, or `vertex`. |
| `TRAILCRAFT_MEMORY_BACKEND` | `sqlite` | `sqlite`, `memory`, or `vertex`. |
| `TRAILCRAFT_ARTIFACT_BACKEND` | `file` | `file`, `memory`, or `gcs`. |
| `TRAILCRAFT_ENABLE_COMPACTION` | `true` | Toggle ADK sliding-window & token-threshold event compaction. |
| `TRAILCRAFT_ENABLE_MCP` | `false` | Attach the local synthetic stdio MCP toolset to research workers. |
| `TRAILCRAFT_TELEMETRY_EXPORTER` | `json_file` | `json_file`, `console`, `otlp`, `cloud_trace`, or `none`. |
| `TRAILCRAFT_LOG_FORMAT` | `json` | `json` (structured PII-scrubbed) or `text`. |

---

## Deploying to Google Cloud Run (Optional)

1. Copy `terraform/terraform.tfvars.example` to `terraform/terraform.tfvars` and set your sandbox `project_id` and `image_uri`.
2. Provision infrastructure:
   ```bash
   terraform -chdir=terraform init
   terraform -chdir=terraform plan
   terraform -chdir=terraform apply
   ```
3. To enable automated deploys from `.github/workflows/cd.yml`, configure GitHub Environment variables (`GCP_PROJECT_ID`, `GCP_REGION`, `CLOUD_RUN_SERVICE`) and keyless Workload Identity Federation secrets (`WIF_PROVIDER`, `WIF_SERVICE_ACCOUNT`).

---

## Optional Video Walkthrough

If you record a walkthrough video later, replace the link below and use [docs/demo_script.md](docs/demo_script.md) as a 3-minute outline:
- Walkthrough video: _[Add public YouTube URL here]_

## License

Licensed under the [Apache License 2.0](LICENSE).
