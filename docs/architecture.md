# TrailCraft Architecture & Design Decisions

## 1. Execution Flow

1. **Ingress**: Users interact through Google ADK Web/CLI (`trailcraft.agent.app` / `root_agent`), the standalone CLI (`python -m trailcraft`), the FastAPI HTTP/SSE server (`trailcraft/api.py`), or the A2A JSON-RPC endpoint (`POST /a2a`).
2. **Global Lifecycle Plugin**: `ObservabilityAndGuardrailPlugin` (`trailcraft/plugins/lifecycle_plugin.py`) hooks every lifecycle transition (`before/after_run`, `before/after_agent`, `before/after_model`, `on_model_error`, `before/after_tool`, `on_tool_error`).
3. **Orchestration**:
   - `trailcraft_concierge` routes user requests dynamically based on intent and summarized `user:*` state.
   - `preference_agent` handles persistent user defaults.
   - `trip_planning_pipeline` (`SequentialAgent`) clears stale per-plan state via `_reset_planning_cycle_state`, then runs:
     1. `intake_validator_agent` (`output_schema=TripBrief`, no tools for strict structured emission).
     2. `parallel_research_agent` (`ParallelAgent`) concurrently executing `transit_carbon_agent`, `lodging_activity_agent`, and `weather_advisory_agent`.
     3. `refinement_loop_agent` (`LoopAgent`, bounded by `max_critic_iterations`) cycling between `itinerary_planner_agent` and `plan_critic_agent`. Approval sets `tool_context.actions.escalate = True`.
     4. `booking_brief_publisher_agent` assembling the packing list and saving a versioned Markdown report via `ArtifactService`.
   - `saved_trips_agent` retrieves/saves/deletes confirmed SQLite trip records and searches saved artifacts and long-term memory.

## 2. Session State Contract

| Key / Namespace | Scope | Producer | Consumer |
| --- | --- | --- | --- |
| `user:home_city`, `user:default_budget_usd`, `user:budget_tier`, `user:max_transit_hours`, `user:prefer_low_carbon`, `user:pace`, `user:dietary_notes`, `user:accessibility_needs`, `user:interests` | Cross-session user state | `update_user_preferences` | `root_orchestrator_instruction`, `intake_validator_instruction`, `get_user_preferences` |
| `trip_brief` | Session | `intake_validator_agent` (`output_key`) | Parallel research agents, planner, critic, publisher |
| `transit_options`, `local_options`, `weather_brief` | Session | `parallel_research_agent` workers (`output_key`) | `itinerary_planner_agent` |
| `last_budget_check` | Session | `calculate_trip_budget_and_carbon` | `plan_critic_agent`, `submit_review_decision` override guard, `booking_brief_publisher_agent` |
| `draft_itinerary` | Session | `itinerary_planner_agent` (`output_key`) | `plan_critic_agent`, `booking_brief_publisher_agent` |
| `review_iteration`, `critic_verdict`, `critic_feedback`, `plan_approved` | Session (reset per new trip) | `submit_review_decision` / `_reset_planning_cycle_state` | `itinerary_planner_agent`, `plan_critic_agent`, `booking_brief_publisher_agent` |
| `last_artifact_filename`, `last_artifact_version` | Session | `publish_itinerary_artifact` | `root_orchestrator_instruction`, `save_trip_record` |
| `temp:llm_call_count`, `temp:last_llm_key:*`, `temp:tool_span:*:*:*` | Ephemeral per-invocation | `ObservabilityAndGuardrailPlugin` | Excluded from public `/v1/sessions/{id}` responses |

## 3. Telemetry Specification

- **Spans**: `trailcraft.invocation`, `gen_ai.agent.<name>`, `gen_ai.chat`, `gen_ai.tool.<name>`.
- **Parallel safety**: Active tool span lookup keys incorporate `invocation_id`, `agent_name`, `tool.name`, and `function_call_id` so concurrent `ParallelAgent` tool invocations never collide.
- **Attributes**: `gen_ai.system`, `gen_ai.request.model`, `gen_ai.agent.name`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reason`, `app.session_id`, `app.user_id`, `app.invocation_id`, `app.tool.name`, `app.tool.status`.
- **Metrics**: `run.invocations.total`, `run.latency.ms`, `agent.invocations.total`, `agent.latency.ms`, `llm.calls.total`, `llm.errors.total`, `llm.tokens.input`, `llm.tokens.output`, `llm.latency.ms`, `tool.calls.total`, `tool.errors.total`, `tool.latency.ms`, `critic.review.decisions`, `memory.ingest.total`, `guardrail.*`.
- **Log Correlation**: `contextvars` bind `trace_id`, `session_id`, and `user_id` into single-line JSON log output scrubbed via `redact_pii` and `sanitize_mapping`.

## 4. Architecture Decision Records (ADRs)

- **ADR-001 — Hybrid Workflow + Router Graph**: Deterministic `SequentialAgent`/`ParallelAgent`/`LoopAgent` primitives govern multi-step trip planning for predictable latency and termination guarantees, while an `LlmAgent` handles open-ended top-level intent routing.
- **ADR-002 — Context Isolation for Worker Agents (`include_contents="none"`)**: Research, planner, and critic workers receive only compact, bounded JSON slices injected via callable `InstructionProvider`s instead of raw chat history, curbing token growth across parallel fan-out and critic loops.
- **ADR-003 — Deterministic Arithmetic & Critic Override**: All budget and emissions totals run in pure Python (`calculate_trip_budget_and_carbon`). `submit_review_decision` cross-checks `last_budget_check` in session state and blocks erroneous LLM approval when `within_budget` is `False`.
- **ADR-004 — Dual-Enforced HITL Confirmation Gates**: Both `ObservabilityAndGuardrailPlugin.before_tool_callback` and the tool functions themselves enforce `confirmed=True` before saving or deleting records in `SqliteTripStore` (defense-in-depth).
- **ADR-005 — Single-Dependency Local Persistence with Cloud Swappability**: Default SQLite/filesystem backends (`SqliteSessionService`, `SqliteMemoryService`, `FileArtifactService`) provide real cross-turn durability zero-config, while `trailcraft/storage/factories.py` swaps to async SQL, GCS, or Vertex AI backends solely via environment variables.
