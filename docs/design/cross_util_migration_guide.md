# Cross-Utilization Migration Guide

**From:** Current Implementation
**To:** Clean Architecture with Ports & Adapters, Events, Mixins

---

## Migration Phases

### Phase 1: Entity Layer (Day 1 Morning)
**Goal:** Update entities with mixins and clean structure

#### 1.1 Create Mixin Classes
```bash
# Create mixin files
touch core_platform/entities/mixins/__init__.py
touch core_platform/entities/mixins/base_mixins.py
touch core_platform/entities/mixins/workflow_mixins.py
touch core_platform/entities/mixins/event_mixins.py
touch core_platform/entities/mixins/state_machine_mixin.py
```

#### 1.2 Implement Mixins
Copy implementations from `cross_util_architecture_patterns.md` sections 2.1 and 4.

#### 1.3 Update CrossUtilizationRequest Entity
**File:** `core_platform/entities/finance/capex/cross_utilization_request.py`

**Before:**
```python
class CrossUtilizationRequest(BaseEntity):
    __tablename__ = "cross_utilization_requests"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(...)
    # ... many fields manually defined
```

**After:**
```python
from core_platform.entities.mixins.base_mixins import (
    IdentityMixin, TimestampMixin, TenantMixin, ...
)
from core_platform.entities.mixins.workflow_mixins import WorkflowTrackingMixin
from core_platform.entities.mixins.event_mixins import EventPublishingMixin
from core_platform.entities.mixins.state_machine_mixin import StateMachineMixin

class CrossUtilizationRequest(
    BaseEntity,
    IdentityMixin,        # Provides: id
    TimestampMixin,       # Provides: created_at, updated_at
    TenantMixin,          # Provides: account_id, workspace_id
    AuditMixin,           # Provides: created_by, updated_by
    VersionMixin,         # Provides: version, increment_version()
    WorkflowTrackingMixin,# Provides: workflow_id, workflow_run_id, etc.
    EventPublishingMixin, # Provides: domain event publishing
    StateMachineMixin     # Provides: state transition validation
):
    __tablename__ = "cross_utilization_requests"

    # Only domain-specific fields here
    playbook_id: Mapped[UUID] = mapped_column(...)
    triggering_entity_type: Mapped[str] = mapped_column(...)
    # ... etc
```

#### 1.4 Database Migration
```bash
# Generate migration
alembic revision --autogenerate -m "add_cross_util_entity_enhancements"

# Review migration file, add:
# - requesting_department_id
# - fiscal_year
# - workflow_id, workflow_run_id, workflow_status, etc.

# Run migration
alembic upgrade head
```

### Phase 2: Domain Events (Day 1 Afternoon)

#### 2.1 Create Event Definitions
```bash
mkdir -p core_platform/domain/events
touch core_platform/domain/events/__init__.py
touch core_platform/domain/events/cross_util_events.py
```

Copy event definitions from `cross_util_architecture_patterns.md` section 2.3.

#### 2.2 Integrate Events into Entities
Update entity methods to publish events:

```python
# In CrossUtilizationRequest

def mark_allocated(self) -> None:
    """Mark as allocated"""
    if not self.is_fully_allocated():
        raise ValueError("Not fully allocated")

    # Use state machine mixin
    self.transition_to(CrossUtilRequestStatus.ALLOCATED)

    # Event automatically published by state machine callback
    self.increment_version()
```

### Phase 3: Ports & Interfaces (Day 1 Afternoon)

#### 3.1 Create Port Definitions
```bash
mkdir -p core_platform/domain/ports
touch core_platform/domain/ports/__init__.py
touch core_platform/domain/ports/repositories.py
touch core_platform/domain/ports/services.py
```

Copy port interfaces from `cross_util_architecture_patterns.md` section 3.

#### 3.2 Update Existing Repositories to Implement Ports

**Before:**
```python
# core_platform/repositories/cross_util_request_repository.py

class CrossUtilRequestRepository:
    def __init__(self, db_session):
        self.db = db_session

    async def create(self, request):
        ...
```

**After:**
```python
# core_platform/infrastructure/repositories/cross_util_request_repository.py

from core_platform.domain.ports.repositories import ICrossUtilRequestRepository

class CrossUtilRequestRepository(ICrossUtilRequestRepository):
    """Adapter implementing repository port"""

    def __init__(self, db_session):
        self.db = db_session

    async def create(
        self,
        request: CrossUtilizationRequest
    ) -> CrossUtilizationRequest:
        ...
```

### Phase 4: Event Infrastructure (Day 2 Morning)

#### 4.1 Create Event Bus
```bash
mkdir -p core_platform/infrastructure/events
touch core_platform/infrastructure/events/__init__.py
touch core_platform/infrastructure/events/event_bus.py
```

Copy InMemoryEventBus from section 5.1.

#### 4.2 Create Event Handlers
```bash
mkdir -p core_platform/application/event_handlers
touch core_platform/application/event_handlers/__init__.py
touch core_platform/application/event_handlers/cross_util_handlers.py
```

Copy event handlers from section 5.2.

#### 4.3 Wire Up Events in Application Startup
```python
# In FastAPI startup

from core_platform.infrastructure.events.event_bus import InMemoryEventBus
from core_platform.application.event_handlers.cross_util_handlers import (
    CrossUtilEventHandlers
)
from core_platform.domain.events.cross_util_events import EventType

@app.on_event("startup")
async def setup_events():
    event_bus = InMemoryEventBus()

    # Create handlers
    handlers = CrossUtilEventHandlers(
        notification_service=notification_service,
        audit_service=audit_service,
        analytics_service=analytics_service
    )

    # Subscribe to events
    event_bus.subscribe(
        EventType.CROSS_UTIL_REQUEST_CREATED,
        handlers.handle_request_created
    )
    event_bus.subscribe(
        EventType.CROSS_UTIL_REQUEST_ALLOCATED,
        handlers.handle_request_allocated
    )
    # ... etc

    # Store in app state
    app.state.event_bus = event_bus
```

### Phase 5: Application Layer (Day 2 Afternoon)

#### 5.1 Create DTOs
```bash
mkdir -p core_platform/application/dtos
touch core_platform/application/dtos/__init__.py
touch core_platform/application/dtos/cross_util_dtos.py
```

#### 5.2 Create Use Case Ports
```bash
mkdir -p core_platform/application/ports
touch core_platform/application/ports/__init__.py
touch core_platform/application/ports/use_cases.py
```

#### 5.3 Refactor Service to Use Case

**Before:**
```python
# core_platform/services/finance/capex/budget/cross_utilization_service.py

class CrossUtilizationService:
    def __init__(self, db_session, budget_tracking):
        self.db = db_session
        self.budget_tracking = budget_tracking

    async def allocate_from_projects(self, request_id, allocations, allocated_by, ...):
        # Complex logic mixed with infrastructure
        ...
```

**After:**
```python
# core_platform/application/use_cases/allocate_budget_sources.py

from core_platform.application.ports.use_cases import IAllocateBudgetSourcesUseCase
from core_platform.domain.ports.repositories import ICrossUtilRequestRepository
from core_platform.domain.ports.services import IEventPublisher, IBudgetService

class AllocateBudgetSourcesUseCase(IAllocateBudgetSourcesUseCase):
    """Pure application logic - no infrastructure dependencies"""

    def __init__(
        self,
        request_repo: ICrossUtilRequestRepository,  # Port
        allocation_repo: ICrossUtilAllocationRepository,  # Port
        budget_service: IBudgetService,  # Port
        workflow_orchestrator: IWorkflowOrchestrator,  # Port
        event_publisher: IEventPublisher  # Port
    ):
        self.request_repo = request_repo
        self.allocation_repo = allocation_repo
        self.budget_service = budget_service
        self.workflow_orchestrator = workflow_orchestrator
        self.event_publisher = event_publisher

    async def execute(self, request_id: UUID, dto: AllocateBudgetSourcesDTO):
        # Clean business logic
        ...
```

### Phase 6: Dependency Injection (Day 2 Afternoon)

#### 6.1 Install Dependency Injector
```bash
pip install dependency-injector
```

#### 6.2 Create Container
```bash
mkdir -p core_platform/infrastructure/di
touch core_platform/infrastructure/di/__init__.py
touch core_platform/infrastructure/di/container.py
```

Copy container from section 8.1.

#### 6.3 Update API Routes
**Before:**
```python
@router.post("/{request_id}/allocate-from-projects")
async def allocate_from_projects(request_id: UUID, request: AllocateRequest):
    service = CrossUtilizationService(db, budget_tracking)
    result = await service.allocate_from_projects(...)
    return result
```

**After:**
```python
from core_platform.infrastructure.di.container import Container

container = Container()

@router.post("/{request_id}/allocate-from-projects")
async def allocate_from_projects(
    request_id: UUID,
    request: AllocateRequest,
    use_case: IAllocateBudgetSourcesUseCase = Depends(
        container.allocate_budget_sources_use_case
    )
):
    dto = map_request_to_dto(request)
    result = await use_case.execute(request_id, dto)
    return map_result_to_response(result)
```

---

## Testing Strategy

### Unit Tests (No Database)

```python
# tests/unit/application/use_cases/test_allocate_budget_sources.py

import pytest
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
from decimal import Decimal

from core_platform.application.use_cases.allocate_budget_sources import (
    AllocateBudgetSourcesUseCase
)
from core_platform.application.dtos.cross_util_dtos import (
    AllocateBudgetSourcesDTO,
    AllocationSourceDTO
)


@pytest.fixture
def mock_request_repo():
    """Mock request repository"""
    repo = AsyncMock()
    return repo


@pytest.fixture
def mock_allocation_repo():
    """Mock allocation repository"""
    repo = AsyncMock()
    repo.create_batch = AsyncMock(return_value=[])
    return repo


@pytest.fixture
def mock_budget_service():
    """Mock budget service"""
    service = AsyncMock()
    service.reserve_budget = AsyncMock(return_value={"success": True})
    return service


@pytest.fixture
def use_case(
    mock_request_repo,
    mock_allocation_repo,
    mock_budget_service,
    mock_workflow_orchestrator,
    mock_event_publisher
):
    """Create use case with mocked dependencies"""
    return AllocateBudgetSourcesUseCase(
        request_repo=mock_request_repo,
        allocation_repo=mock_allocation_repo,
        budget_service=mock_budget_service,
        workflow_orchestrator=mock_workflow_orchestrator,
        event_publisher=mock_event_publisher
    )


@pytest.mark.asyncio
async def test_allocate_budget_sources_success(use_case, mock_request_repo):
    """Test successful allocation"""
    # Arrange
    request_id = uuid4()
    request = Mock()
    request.id = request_id
    request.requested_amount = Decimal("100000")
    request.can_allocate = Mock(return_value=True)
    request.is_fully_allocated = Mock(return_value=True)

    mock_request_repo.get = AsyncMock(return_value=request)

    dto = AllocateBudgetSourcesDTO(
        allocations=[
            AllocationSourceDTO(
                donor_project_id=uuid4(),
                allocated_amount=Decimal("100000")
            )
        ],
        allocated_by=uuid4(),
        allocated_by_role="HOD"
    )

    # Act
    result = await use_case.execute(request_id, dto)

    # Assert
    assert result["request_id"] == str(request_id)
    assert result["request_status"] == "allocated"
    mock_request_repo.update.assert_called_once()
```

### Integration Tests (With Database)

```python
# tests/integration/test_cross_util_flow.py

import pytest
from uuid import uuid4
from decimal import Decimal

from core_platform.entities.finance.capex.cross_utilization_request import (
    CrossUtilizationRequest,
    CrossUtilRequestType
)


@pytest.mark.asyncio
async def test_full_cross_util_flow(db_session, container):
    """Test complete cross-util flow end-to-end"""

    # 1. Create request
    create_use_case = container.create_cross_util_request_use_case()
    request = await create_use_case.execute(...)

    # 2. Allocate sources
    allocate_use_case = container.allocate_budget_sources_use_case()
    result = await allocate_use_case.execute(request.id, ...)

    # 3. Verify preview generated
    assert "workflow_preview" in result
    assert result["workflow_preview"]["total_steps"] > 0

    # 4. Approve donor HOD
    approve_use_case = container.approve_donor_hod_use_case()
    await approve_use_case.execute(allocation_id, ...)

    # 5. Verify status updated
    updated_request = await db_session.get(CrossUtilizationRequest, request.id)
    assert updated_request.status == "approved_by_donors"
```

---

## Backward Compatibility

### Keep Old Service Temporarily

```python
# core_platform/services/finance/capex/budget/cross_utilization_service.py

class CrossUtilizationService:
    """
    DEPRECATED: Use use cases instead.

    This service is kept for backward compatibility.
    Will be removed in v2.0.
    """

    def __init__(self, db_session, budget_tracking):
        self.db = db_session
        self.budget_tracking = budget_tracking

        # Delegate to new use cases
        from core_platform.infrastructure.di.container import Container
        self.container = Container()

    async def allocate_from_projects(self, request_id, allocations, allocated_by, ...):
        """DEPRECATED: Use AllocateBudgetSourcesUseCase"""
        import warnings
        warnings.warn(
            "CrossUtilizationService.allocate_from_projects is deprecated. "
            "Use AllocateBudgetSourcesUseCase instead.",
            DeprecationWarning,
            stacklevel=2
        )

        # Delegate to new use case
        use_case = self.container.allocate_budget_sources_use_case()
        dto = AllocateBudgetSourcesDTO(...)
        return await use_case.execute(request_id, dto)
```

### Gradual Migration of API Routes

**Week 1:** Internal cross-util uses new architecture
**Week 2:** External cross-util uses new architecture
**Week 3:** Deprecate old service
**Week 4:** Remove old service

---

## Checklist

### Entity Layer
- [ ] Create mixin files
- [ ] Implement all mixins
- [ ] Update CrossUtilizationRequest entity
- [ ] Update CrossUtilizationAllocation entity
- [ ] Create and run database migration
- [ ] Test entity methods

### Domain Events
- [ ] Create event definitions
- [ ] Integrate events into entities
- [ ] Test event publishing

### Ports & Interfaces
- [ ] Create repository ports
- [ ] Create service ports
- [ ] Create use case ports
- [ ] Update repositories to implement ports
- [ ] Update services to implement ports

### Event Infrastructure
- [ ] Create event bus
- [ ] Create event handlers
- [ ] Wire up events in startup
- [ ] Test event flow

### Application Layer
- [ ] Create DTOs
- [ ] Create use case implementations
- [ ] Test use cases with mocks

### Dependency Injection
- [ ] Install dependency-injector
- [ ] Create DI container
- [ ] Update API routes
- [ ] Test DI configuration

### Testing
- [ ] Write unit tests for entities
- [ ] Write unit tests for use cases
- [ ] Write integration tests
- [ ] Write API tests

### Documentation
- [ ] Update API documentation
- [ ] Update architecture diagrams
- [ ] Document event flows
- [ ] Create runbook for production

---

## Rollout Plan

### Phase 1: Development (Week 1)
- Implement all layers
- Unit tests pass
- Integration tests pass

### Phase 2: Staging (Week 2)
- Deploy to staging
- E2E testing
- Performance testing
- Security testing

### Phase 3: Production Rollout (Week 3)
- Deploy behind feature flag
- Enable for 10% of requests
- Monitor metrics
- Gradual rollout to 100%

### Phase 4: Cleanup (Week 4)
- Remove old service
- Remove feature flags
- Archive deprecated code
- Final documentation update

---

## Success Metrics

- [ ] All tests pass (100% coverage for new code)
- [ ] API response time < 500ms (95th percentile)
- [ ] Zero production errors related to migration
- [ ] Code maintainability score > 8/10 (SonarQube)
- [ ] Developer satisfaction with new architecture

---

This migration guide ensures a smooth transition to clean architecture while maintaining system stability!
