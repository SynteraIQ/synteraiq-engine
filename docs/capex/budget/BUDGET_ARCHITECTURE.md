# CapEx Budget Architecture

## Goals

- Treat **AOP projects** as the source of truth for CapEx budgets.
- Funnel every mutation (reserve, release, allocate, transfer) through a **single mutation service** so allocations, reservations, and audit logs stay consistent.
- Keep workflow execution read-only; Temporal activities call back into `CapExProposalService` / `AOPProjectService` which, in turn, use the mutation service.
- Offer a clean **query surface** for allocations and movements without touching write logic.

## Domain Relationships

```
AOP Project (per fiscal year)
        │
        ├─> AOPProjectYear  ←─ updated by imports/admin edits
        │
        └─> BudgetAllocation (per department/project)
                  │
                  ├─> BudgetReservation (draft/pending proposals)
                  └─> CapExBudgetMovement (immutable audit trail)
```

## Event Sources

| Event                                | Triggered by                          | Action                                                    |
|-------------------------------------|---------------------------------------|-----------------------------------------------------------|
| AOP Project import / admin edit     | AOP admin or integration              | Sync project year → allocation totals, log adjustment     |
| Proposal lifecycle (draft → approve)| `CapExProposalService`, workflow      | Reserve/adjust/release/allocate via mutation service      |
| Cross-util decisions (HOD/SPG)      | Cross-util orchestration              | Transfer allocations between budgets with audit entries   |

All mutations go through `BudgetMutationService`; it updates allocations, project-year totals, and ledger entries in one place.

## Service Architecture

```
capex/budget/
├── interfaces.py            # abstract ports (mutation/query/project)
├── mixins.py                # shared helpers (currency, movement builders)
├── mutation_service.py      # BudgetMutationService implementation
├── query_service.py         # BudgetQueryService implementation
├── aop_project_service.py   # encapsulates AOPProjectYear updates
└── cross_utilization_service.py (rewritten later to consume ports)
```

### Ports

```python
class BudgetMutationPort(ABC):
    async def reserve_proposal_budget(...): ...
    async def adjust_reserved_proposal_budget(...): ...
    async def release_proposal_budget(...): ...
    async def allocate_proposal_budget(...): ...
    async def record_transfer(...): ...

class BudgetQueryPort(ABC):
    async def list_allocations(...): ...
    async def get_allocation(...): ...
    async def list_movements(...): ...

class AOPProjectPort(ABC):
    async def adjust_reserved_amount(...): ...
    async def adjust_allocated_amount(...): ...
```

### Mixins

Reusable helpers for services:
- `RupeeConversionMixin`
- `BudgetMovementMixin`
- Optional logging mixin

### BudgetMutationService (write path)

- Implements `BudgetMutationPort`.
- Updates `BudgetAllocation`, `BudgetReservation`, creates `CapExBudgetMovement`.
- Delegates project-year adjustments to `AOPProjectPort`.
- Raises domain exceptions; controllers wrap responses.

### BudgetQueryService (read path)

- Implements `BudgetQueryPort`.
- Provides allocation/movement views, availability checks, summaries.
- No writes; uses repositories + mappers only.

### AOPProjectService

- Implements `AOPProjectPort`.
- Owns `AOPProjectYear` updates (imports, manual edits, mutation callbacks).
- Exposes `adjust_reserved_amount()` and `adjust_allocated_amount()` helpers.

### CrossUtilizationService (follow-up)

- Manages `CrossUtilizationRequest` lifecycle.
- Uses `BudgetMutationPort` for transfers/reservations.
- Uses `BudgetQueryPort` for donor availability and reporting.

## Workflow Integration

```
Temporal activity → CapExProposalWorkflowLifecycleHandler
    └─ invokes BudgetMutationPort.allocate/release(...)
          ├─ updates allocations/reservations
          ├─ calls AOPProjectPort for project-year deltas
          └─ records CapExBudgetMovement
```

Temporal never touches repositories directly; it calls into domain services, which use the mutation/query ports.

## Implementation Plan

1. Define ports (`interfaces.py`) and mixins (`mixins.py`).
2. Implement `BudgetMutationService` (migrating logic from existing tracking/movement services).
3. Implement `BudgetQueryService` (replacing read logic in `CapExBudgetService`).
4. Implement `AOPProjectService` for project-year updates.
5. Refactor consumers (proposal service, workflow handler, cross-util, routers) to depend on ports.
6. Retire old services (`budget_tracking_service.py`, write parts of `CapExBudgetService`).
   - ✅ Done: superseded by `BudgetMutationService` + `BudgetQueryService`.
7. Add targeted unit/integration tests covering reservation → allocation → transfer flows.
8. Keep this document updated as new flows are introduced.

This approach keeps the backend modular, testable, and aligned with the “single mutation service + single query service” goal while keeping workflow execution clean and the audit trail consistent.

## Implementation Notes (Python Patterns)

This design follows common Python clean-architecture practices:

- **Ports & Adapters** – interfaces live in `interfaces.py` using `abc.ABC`. Concrete services implement these ports so callers depend on behaviour, not implementations.
- **Explicit dependency injection** – services receive repositories/other ports via their constructors. Routers or orchestrators wire them together, making dependencies easy to mock in tests.
- **Mixins for reuse** – shared behaviour (currency conversion, movement construction, logging helpers) sits in mixins/utility modules so the main services stay small.
- **Domain models** – services return dataclasses/Pydantic models (or raw entities) rather than controller-specific `ServiceResult` wrappers; controllers format HTTP responses.
- **Unit of work** – SQLAlchemy sessions are passed into services; outer layers manage transactions (FastAPI dependencies, context managers) just like @Transactional in Java.
- **Testing** – because dependencies are constructor-injected and ports are abstract, tests can plug in fakes/stubs without touching real repositories.

This keeps the codebase modular, testable, and consistent with how larger Python teams structure business logic-heavy services.

## Entity Design

### BudgetAllocation
- Tracks budget state per department/project/fiscal year (total, allocated, reserved, committed, spent).
- `available_budget` property derives free amount (total – allocated – reserved).
- Links to `AOPProject` via `aop_project_id` so the project/year remains the source of truth.

### BudgetReservation
- Locks part of an allocation for pending proposals or cross-util requests.
- Fields include `entity_type`, `entity_id`, `amount`, `status`, `expires_at`, `reserved_by`.
- Status lifecycle: `active`, `converted`, `released`.

### CapExBudgetMovement
- Immutable audit log recording every mutation.
- Stores before/after allocation/reserved/available amounts plus actor, reason, and optional donor/recipient context.

### AOPProject / AOPProjectYear
- `AOPProject` holds metadata (department, playbook, priority).
- `AOPProjectYear` contains fiscal-year budgets (`planned`, `actuals_till_date`, `allocated_amount`, `reserved_amount`).
- Provides `available_amount` and variance helpers used by the mutation service.

## Repository Usage

- Services depend on repositories via constructor injection.
- `BudgetAllocationRepository`, `BudgetReservationRepository`, `CapExBudgetMovementRepository`, `AOPProjectYearRepository` are used by the mutation/query services.
- No other service reaches into these repositories directly once the new architecture is in place.

## Mappers, Routers, Contracts

- API responses continue to use the existing mappers under `api_gateway/mappers/finance/capex/...`.
- Routers delegate to services through the new ports (mutation/query) instead of direct repository calls.
- Contracts in `api_gateway/contracts/v1/finance/...` remain the single source for request/response schemas.
- As services stop returning `ServiceResult`, routers/mappers handle formatting success/error responses.

## Frontend and AI Follow-up

- Once backend services are stable, update frontend hooks/components to consume the new query endpoints (allocations, movements, cross-util summaries).
- AI integrations (budget insights, anomaly detection) will build on the ledger and query services; design notes will be added to an AI section after backend stabilization.
