# Workflow Event System Guide

**Last updated:** November 2025  
**Owners:** Workflow Platform Team  

---

## 1. Purpose

The workflow event system provides durable, tenant-aware event ingestion and asynchronous handler execution for SynteraIQ workflows. This guide covers architecture, operational flows, CLI usage, and testing patterns so platform, product, and operations teams can emit, monitor, and replay workflow events confidently.

---

## 2. Architecture Overview

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Event Producers                                                          │
│ • API endpoints (proposal submission, approvals)                         │
│ • Internal services                                                      │
│ • CLI (`flow/events/cli.py emit`)                                        │
└──────────────┬───────────────────────────────────────────────────────────┘ 
               │ EventEnvelope (payload + context)
               ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ Ingestion Layer                                                          │
│ • `WorkflowEventIngestionService`                                        │
│ • `WorkflowEventRepository.create_event`                                 │
│ • `workflow_events` table (JSON payload/context + metadata snapshot)     │
└──────────────┬───────────────────────────────────────────────────────────┘
               │ Pending events
               ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ Event Dispatcher (`flow/events/dispatcher.py`)                           │
│ • Poller (pending queue), Worker tasks, Recovery loop                    │
│ • Handler registry (`flow/events/handlers.py`)                           │
│ • QoS metadata (priority, concurrency, timeout)                          │
│ • DLQ replay loop (`workflow_event_dlq` table)                           │
└──────────────┬───────────────────────────────────────────────────────────┘
               │ Success / Failure
               ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ Downstream                                                               │
│ • Handler business logic (activities, notifications, Temporal signals)   │
│ • Observability (structured logs, DLQ CLI, recovery alerts)              │
└──────────────────────────────────────────────────────────────────────────┘
```

### Core Modules

| Layer | Module(s) | Responsibility |
| ----- | --------- | -------------- |
| Contracts | `flow/events/base.py`, `flow/events/registry.py` | Event metadata, envelope building, registry management |
| CLI | `flow/events/cli.py` | Typer CLI for listing, emitting, inspecting DLQ |
| Persistence | `core_platform/entities/workflow/workflow_event.py`, `core_platform/repositories/workflow/event.py` | Durable storage for events |
| DLQ | `core_platform/entities/workflow/workflow_event_dlq.py`, `core_platform/repositories/workflow/dlq.py` | Failed handler persistence and replay |
| Runtime | `flow/events/dispatcher.py`, `flow/events/handlers.py` | Asynchronous processing, QoS, recovery |
| Services | `core_platform/services/workflow/execution/event_ingestion_service.py` | Ingestion API for other services |
| Tests | `tests/unit/events`, `tests/e2e/scenarios/test_capex_event_flow.py` | Unit and end-to-end coverage |

---

## 3. Data Model

### `workflow_events`

- `event_name`, `event_version`, `category`, `signal_name`
- `status` (`pending`, `processing`, `completed`, `failed`)
- `priority`, `source`
- Context snapshots: `tenant_id`, `workspace_id`, `correlation_id`, `causation_id`, `trace_id`, `triggered_by`
- Payload (`JSONB`), Context (`JSONB`)
- Metadata snapshot (description, tags, requirements)
- Lifecycle fields: `available_at`, `processing_started_at`, `completed_at`, retries and errors

### `workflow_event_dlq`

- FK to `workflow_events.id`
- Handler name, retry count, maximum retries
- `next_attempt_at`, `last_attempt_at`, exponential backoff state
- `metadata_snapshot` for operator diagnostics

---

## 4. Event Definition Workflow

1. **Define Event Contract**
   - Create a `BaseEvent` subclass in `flow/events/<module>.py`. Define a nested `Payload` model describing required fields and add human-readable metadata (`event_name`, `description`, `tags`, `category`, optional `signal_name` for Temporal integrations).
   - Register via `@register_event()` decorator. Loading the module automatically inserts the event into the global registry, enabling CLI discovery and runtime validation.
   - Validate payloads by calling `EventClass.validate_payload(payload)` when integrating from external emitters.

2. **Register Handlers**
   - Use `@event_handler("event.name", priority=N, max_concurrency=M, timeout_seconds=T)` on async functions. Priorities sort handlers, concurrency caps simultaneous executions, and timeouts feed into the dispatcher for cancellation.
   - Handlers receive `(WorkflowEvent, EventEnvelope)` and run inside dispatcher worker tasks. Use `WorkflowEvent` for persistence metadata (IDs, retries) and `EventEnvelope` for raw payload/context access.
   - Set QoS metadata deliberately; upcoming Handler QoS Admin milestone will surface these knobs via admin APIs and scheduler enforcement.
   - Register additional handlers in separate modules to implement fan-out or enrichment patterns (e.g., audit logging + notification).

3. **Emit Event**
   - Build envelopes with `EventClass.build_envelope(payload, EventContext(...))`. Context must include required keys (`tenant_id`, `correlation_id`, etc.) defined in metadata.
   - Call `WorkflowEventIngestionService.enqueue_event(...)` from services to persist. The service snapshots metadata/context, assigns default priority, and returns the stored `WorkflowEvent`.
   - Alternative paths:
     - CLI: `python -m flow.events.cli emit proposal.submitted --payload payload.json --context context.json --source portal`.
     - Programmatic emitter: `flow/events/emitter.emit_event()` helper (if available) for synchronous emission outside service layers.
   - Configure source-specific priorities (e.g., UI submissions vs. system backfill) via the `priority` argument.

4. **Process and Observe**
   - Dispatcher poller selects pending events ordered by `available_at` and priority, locks them, then enqueues tasks for worker coroutines.
   - Each worker loads registered handlers for the event name, enforces QoS (priority, concurrency, timeout), and invokes handlers sequentially. Success updates status to `completed`; failures increment `retry_count`.
   - When max retries or backoff thresholds trigger, the dispatcher records DLQ entries. The DLQ replay loop periodically reschedules eligible entries, while manual operators can force replay via CLI.
   - Recovery loop scans for events stuck in `processing` beyond `recovery_stuck_threshold_seconds`, resets them to `pending`, and logs warnings. Structured logs include `event_id`, `tenant_id`, `correlation_id`, and handler names to aid tracing.

---

## 5. Dispatcher Configuration

`DispatcherConfig` (instantiate in service startup):

```python
DispatcherConfig(
    worker_count=4,
    queue_size=256,
    enable_poller=True,
    poll_interval_seconds=0.25,
    heartbeat_interval_seconds=5.0,
    recovery_poll_interval_seconds=30.0,
    recovery_stuck_threshold_seconds=300,
    dlq_poll_interval_seconds=5.0,
    dlq_replay_batch_size=50,
    dlq_base_delay_seconds=60,
    dlq_backoff_multiplier=2.0,
    dlq_max_delay_seconds=3600,
)
```

- **worker_count**: Concurrent handler workers.
- **queue_size**: In-memory queue depth.
- **poll_interval_seconds**: Fetch cadence for pending events.
- **recovery***: Polling cadence for stuck events and threshold to reset to pending.
- **dlq***: Replay cadence and backoff parameters used by `WorkflowEventDLQRepository`.

**Repository Provider**: Pass an async context manager returning `WorkflowEventRepository`. In production, use pooled async sessions; tests in `tests/unit/events/test_dispatcher.py` provide a stub.

---

## 6. CLI Reference

All commands run from repository root:

```bash
python -m flow.events.cli --help
```

### Event Introspection

- `python -m flow.events.cli list` – show registered events with summary metadata
- `python -m flow.events.cli show proposal.submitted` – detailed metadata, payload schema

### Emission (manual/testing)

- `python -m flow.events.cli emit proposal.submitted --payload payload.json --context context.json --source portal`
- Flags: `--priority`, `--dry-run` (validate without storing), `--json` for machine output

### Dead-Letter Queue

- `python -m flow.events.cli dlq list --json` – list DLQ entries
- Filters: `--event-name`, `--handler`, `--tenant-id`, `--ready-only`
- `python -m flow.events.cli dlq replay --id <uuid> --id <uuid>` – schedule specific entries
- `python -m flow.events.cli dlq replay --event-id <workflow_event_uuid>` – replay all entries tied to a workflow event

Exit codes follow Typer conventions; errors print to stderr and non-zero exit.

---

## 7. Handler Implementation Guidelines

1. **Async-only**: Handler must be `async def`.
2. **Idempotency**: Handlers may run multiple times due to retries or replays; guard side effects accordingly.
3. **Context Usage**: Access tenant/workspace/correlation IDs from `envelope.context`.
4. **Error Handling**: Let exceptions bubble so dispatcher records DLQ entries; catch and rethrow with meaningful message if needed.
5. **Timeouts & Concurrency**: Set realistic `max_concurrency` and `timeout_seconds`. Future scheduler will enforce these across tenants.
6. **Heartbeats**: For long-running work, periodically call repository `heartbeat()` (already supported in dispatcher) to avoid recovery loop resets.

---

## 8. Dead-Letter Queue Operations

- **Automatic backoff**: After each failure, `WorkflowEventDLQRepository.record_dlq_failure` increases `retry_count` and schedules `next_attempt_at` using exponential backoff (bounded by `dlq_max_delay_seconds`).
- **Replay loop**: Dispatcher claims ready entries using locking (`locked_at`, `locked_by`), resets associated `workflow_events` back to `pending`, enqueues, and clears `next_attempt_at`.
- **Manual intervention**: Use CLI replay or build operator dashboards with `workflow_event_dlq` view. Deleting an entry (via repository) hides it from replay loops.
- **Idempotency guard**: Replay only resets events still present; missing events cause DLQ entry deletion to avoid orphan records.

---

## 9. Testing Strategy

### Unit Tests

- `tests/unit/events/test_dispatcher.py`: Worker execution, DLQ recording, replay loops.
- `tests/unit/events/test_cli.py`: CLI commands (emit, list, DLQ operations).
- `tests/unit/events/test_registry.py` (if present) ensures registry behavior.

Run:

```bash
pytest tests/unit/events
```

### End-to-End Scenario

- `tests/e2e/scenarios/test_capex_event_flow.py`: Emits `proposal.submitted`, spins up dispatcher, asserts completion without DLQ residue.
- Automatically skips when PostgreSQL test instance (`TEST_DATABASE_URL`) is unavailable; configure credentials to execute locally.

Run:

```bash
pytest tests/e2e/scenarios/test_capex_event_flow.py
```

### Local Database Setup

1. Start PostgreSQL locally with user/password matching `tests/conftest.py` (`postgres/postgres` by default) or override `TEST_DATABASE_URL`.
2. Apply migrations manually if running outside pytest:

```bash
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/synteraiq_test alembic upgrade head
```

---

## 10. CapEx Workflow Event Flow

Detailed walkthrough of the CapEx proposal submission event pipeline.

1. **Submission**
   - Finance user submits a CapEx proposal through the portal.
   - API gateway validates input, persists domain entities, and constructs a payload:
     ```json
     {
       "proposal_id": "prop-e2e-001",
       "account_id": "tenant-alpha",
       "submitted_by": "user-42",
       "amount": "2500000",
       "currency": "USD",
       "workflow_id": "wf-approval-123"
     }
     ```
   - Context captures tenant, correlation/trace IDs, causation (if chained events), and actor (`triggered_by`).

2. **Emission & Persistence**
   - Service builds envelope: `ProposalSubmittedEvent.build_envelope(payload, context)`.
   - Calls `WorkflowEventIngestionService.enqueue_event(..., source="capex.portal", priority=10)`.
   - Resulting `WorkflowEvent` row includes metadata snapshot (tags `["capex", "finance"]`, signal name, version) and marks status `pending`.

3. **Dispatcher Execution**
   - Dispatcher poller locks the event and enqueues to worker queue.
   - Registered handlers (examples):
     - `capex_temporal_handler`: emits Temporal signal to kick off approval workflow.
     - `capex_budget_sync_handler`: updates budget aggregates.
     - `capex_audit_log_handler`: records compliance entry.
   - Handlers execute in priority order. Failures trigger retries and, after backoff thresholds, DLQ entries (`workflow_event_dlq`).

4. **Downstream Effects**
   - Temporal handler notifies the approval workflow (`metadata.signal_name`).
   - Budget handler writes to financial ledgers or emits follow-up notifications when thresholds exceeded.
   - Audit handler appends immutable audit trail for governance.

5. **Monitoring & Replay**
   - Structured logs include `event_id`, `handler_name`, `tenant_id`, `correlation_id`.
   - Operations can inspect failures:
     ```bash
     python -m flow.events.cli dlq list --event-name proposal.submitted --json
     ```
   - After resolving root cause, replay via:
     ```bash
     python -m flow.events.cli dlq replay --event-id <workflow_event_uuid>
     ```

6. **Validation**
   - `tests/e2e/scenarios/test_capex_event_flow.py` covers enqueue → dispatch → completion, asserting DLQ remains empty.
   - Extend integration coverage to assert Temporal signal delivery or downstream DB effects as needed.

This flow demonstrates durable ingestion, multi-handler fan-out, and operational tooling tailored to the CapEx domain.

---

## 11. Operational Checklist

- [ ] Dispatcher service deployed with appropriate `DispatcherConfig` and background task management (e.g., FastAPI startup event).
- [ ] Alembic migrations applied (`workflow_events`, `workflow_event_dlq` tables present).
- [ ] Observability: logging sink consumes dispatcher logs; DLQ metrics (future work) can feed dashboards.
- [ ] CLI access restricted to operators (requires project venv).
- [ ] Backup/retention: `workflow_events` can grow quickly; schedule archival or pruning once events complete.

---

## 12. Roadmap Links

- **Completed milestones**: Foundations-Contract, Persistence-Ingestion, Dispatcher-Runtime, Recovery-Observability, DLQ-Replay.
- **Upcoming**: Handler QoS Admin (tenant throttles + admin APIs), Observability Runbooks (health endpoints, dashboards), End-to-End validation enhancements (Temporal signal verification).

Keep this document in sync with future milestones. File issues for missing sections or outdated content.  

---

**Questions or updates?** Contact the Workflow Platform Team on Slack (`#workflow-platform`) or open an architecture doc PR referencing this guide.


