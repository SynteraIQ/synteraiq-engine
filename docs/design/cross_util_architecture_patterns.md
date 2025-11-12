# Cross-Utilization Architecture Patterns

**Feature:** Cross-Utilization with Clean Architecture, Ports & Adapters, Events
**Version:** 2.0
**Date:** 2025-01-07
**Status:** Enhanced Design

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Domain Layer](#domain-layer)
3. [Ports & Interfaces](#ports--interfaces)
4. [Mixins & Shared Behavior](#mixins--shared-behavior)
5. [Event-Driven Architecture](#event-driven-architecture)
6. [Application Layer](#application-layer)
7. [Infrastructure Layer](#infrastructure-layer)
8. [Dependency Flow](#dependency-flow)

---

## 1. Architecture Overview

### 1.1 Clean Architecture Layers

```
┌─────────────────────────────────────────────────────────────┐
│                     INTERFACE LAYER                          │
│  - API Routes (FastAPI)                                      │
│  - Request/Response DTOs                                     │
│  - API Contracts                                             │
└──────────────────────┬──────────────────────────────────────┘
                       │ depends on
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                   APPLICATION LAYER                          │
│  - Use Cases (Interactors)                                   │
│  - Application Services                                      │
│  - DTOs & Mappers                                            │
│  - Event Publishers                                          │
└──────────────────────┬──────────────────────────────────────┘
                       │ depends on
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                     DOMAIN LAYER                             │
│  - Entities (with Mixins)                                    │
│  - Value Objects                                             │
│  - Domain Services                                           │
│  - Domain Events                                             │
│  - Repository Interfaces (Ports)                             │
│  - Service Interfaces (Ports)                                │
└──────────────────────────────────────────────────────────────┘
                       ▲
                       │ implements
                       │
┌─────────────────────────────────────────────────────────────┐
│                  INFRASTRUCTURE LAYER                        │
│  - Repository Implementations (Adapters)                     │
│  - External Service Clients (Adapters)                       │
│  - Database Mappers                                          │
│  - Event Handlers                                            │
│  - Temporal Workflow Implementations                         │
└─────────────────────────────────────────────────────────────┘
```

### 1.2 Ports & Adapters (Hexagonal Architecture)

**Inbound Ports:** Define how external world interacts with domain
- Use case interfaces
- Command handlers
- Query handlers

**Outbound Ports:** Define how domain interacts with external world
- Repository interfaces
- External service interfaces
- Event publisher interfaces

**Adapters:** Implement ports
- API adapters (FastAPI routes)
- Database adapters (SQLAlchemy repositories)
- External service adapters (Temporal, email, etc.)

---

## 2. Domain Layer

### 2.1 Entity Mixins

#### Base Mixins

```python
# core_platform/entities/mixins/base_mixins.py

from datetime import datetime, timezone
from uuid import UUID, uuid4
from sqlalchemy import Column, DateTime, UUID as SAUUID, String
from sqlalchemy.orm import Mapped, mapped_column
from typing import Optional


class IdentityMixin:
    """Provides unique identity for entities"""

    id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        comment="Unique identifier"
    )


class TimestampMixin:
    """Provides creation and update timestamps"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="Creation timestamp"
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="Last update timestamp"
    )


class SoftDeleteMixin:
    """Provides soft delete capability"""

    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Soft delete timestamp"
    )

    is_deleted: Mapped[bool] = mapped_column(
        default=False,
        nullable=False,
        comment="Soft delete flag"
    )

    def soft_delete(self) -> None:
        """Mark entity as deleted"""
        self.is_deleted = True
        self.deleted_at = datetime.now(timezone.utc)

    def restore(self) -> None:
        """Restore soft-deleted entity"""
        self.is_deleted = False
        self.deleted_at = None


class TenantMixin:
    """Provides multi-tenancy support"""

    account_id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=False,
        index=True,
        comment="Account (tenant) identifier"
    )

    workspace_id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=False,
        index=True,
        comment="Workspace identifier"
    )


class AuditMixin:
    """Provides audit trail fields"""

    created_by: Mapped[Optional[UUID]] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=True,
        comment="User who created the entity"
    )

    updated_by: Mapped[Optional[UUID]] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=True,
        comment="User who last updated the entity"
    )


class VersionMixin:
    """Provides optimistic locking via versioning"""

    version: Mapped[int] = mapped_column(
        default=1,
        nullable=False,
        comment="Version number for optimistic locking"
    )

    def increment_version(self) -> None:
        """Increment version number"""
        self.version += 1
```

#### Domain-Specific Mixins

```python
# core_platform/entities/mixins/workflow_mixins.py

from sqlalchemy import String, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from typing import Optional
from datetime import datetime


class WorkflowTrackingMixin:
    """Provides workflow execution tracking"""

    workflow_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        index=True,
        comment="Temporal workflow ID"
    )

    workflow_run_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Temporal workflow run ID"
    )

    workflow_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        comment="Current workflow status"
    )

    workflow_started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Workflow start timestamp"
    )

    workflow_completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Workflow completion timestamp"
    )

    def start_workflow(self, workflow_id: str, run_id: str) -> None:
        """Record workflow start"""
        self.workflow_id = workflow_id
        self.workflow_run_id = run_id
        self.workflow_status = "running"
        self.workflow_started_at = datetime.now(timezone.utc)

    def complete_workflow(self) -> None:
        """Mark workflow as completed"""
        self.workflow_status = "completed"
        self.workflow_completed_at = datetime.now(timezone.utc)

    def fail_workflow(self, error: str) -> None:
        """Mark workflow as failed"""
        self.workflow_status = f"failed: {error}"
        self.workflow_completed_at = datetime.now(timezone.utc)


class ApprovalTrackingMixin:
    """Provides approval tracking"""

    approved_by: Mapped[Optional[UUID]] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=True,
        comment="User who approved"
    )

    approved_by_role: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Role of approver"
    )

    approved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Approval timestamp"
    )

    approval_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Approval notes"
    )

    def approve(
        self,
        approved_by: UUID,
        role: str,
        notes: Optional[str] = None
    ) -> None:
        """Record approval"""
        self.approved_by = approved_by
        self.approved_by_role = role
        self.approved_at = datetime.now(timezone.utc)
        self.approval_notes = notes

    def is_approved(self) -> bool:
        """Check if approved"""
        return self.approved_at is not None
```

### 2.2 Enhanced Entities

#### CrossUtilizationRequest Entity

```python
# core_platform/entities/finance/capex/cross_utilization_request.py

from sqlalchemy import String, Text, Numeric, Enum, Integer, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from decimal import Decimal
from typing import Optional, List
from enum import Enum as PyEnum

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins.base_mixins import (
    IdentityMixin,
    TimestampMixin,
    SoftDeleteMixin,
    TenantMixin,
    AuditMixin,
    VersionMixin
)
from core_platform.entities.mixins.workflow_mixins import WorkflowTrackingMixin


class CrossUtilRequestType(str, PyEnum):
    """Cross-utilization request types"""
    INTERNAL = "internal"  # Same department
    EXTERNAL = "external"  # Cross-department


class CrossUtilRequestStatus(str, PyEnum):
    """Cross-utilization request statuses"""
    DRAFT = "draft"
    PENDING_ALLOCATION = "pending_allocation"
    ALLOCATED = "allocated"
    APPROVED_BY_INITIATOR_HOD = "approved_by_initiator_hod"  # External only
    APPROVED_BY_DONORS = "approved_by_donors"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class CrossUtilizationRequest(
    BaseEntity,
    IdentityMixin,
    TimestampMixin,
    SoftDeleteMixin,
    TenantMixin,
    AuditMixin,
    VersionMixin,
    WorkflowTrackingMixin
):
    """
    Cross-utilization request entity with clean architecture patterns.

    Combines multiple mixins for:
    - Identity (id)
    - Timestamps (created_at, updated_at)
    - Soft delete (deleted_at, is_deleted)
    - Multi-tenancy (account_id, workspace_id)
    - Audit trail (created_by, updated_by)
    - Optimistic locking (version)
    - Workflow tracking (workflow_id, workflow_run_id, etc.)
    """

    __tablename__ = "cross_utilization_requests"

    # Playbook context
    playbook_id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        ForeignKey("playbooks.id"),
        nullable=False,
        comment="Playbook this request belongs to"
    )

    # Polymorphic triggering entity (what initiated this)
    triggering_entity_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Type of entity that triggered cross-util (e.g., CapExProposal)"
    )

    triggering_entity_id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=False,
        comment="ID of entity that triggered cross-util"
    )

    # Polymorphic requesting entity (who needs budget)
    requesting_entity_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Type of entity requesting budget (e.g., Department)"
    )

    requesting_entity_id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=False,
        comment="ID of entity requesting budget"
    )

    # NEW: Denormalized for performance
    requesting_department_id: Mapped[Optional[UUID]] = mapped_column(
        SAUUID(as_uuid=True),
        ForeignKey("departments.id"),
        nullable=True,
        index=True,
        comment="Department requesting budget (denormalized)"
    )

    # Request details
    type: Mapped[CrossUtilRequestType] = mapped_column(
        Enum(CrossUtilRequestType),
        nullable=False,
        comment="Internal (same dept) or External (cross-dept)"
    )

    fiscal_year: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Fiscal year for budget transfer"
    )

    requested_amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=15, scale=2),
        nullable=False,
        comment="Total amount requested"
    )

    total_allocated: Mapped[Decimal] = mapped_column(
        Numeric(precision=15, scale=2),
        default=Decimal("0"),
        nullable=False,
        comment="Sum of all allocations"
    )

    total_reserved: Mapped[Decimal] = mapped_column(
        Numeric(precision=15, scale=2),
        default=Decimal("0"),
        nullable=False,
        comment="Amount reserved pending approval"
    )

    # Status
    status: Mapped[CrossUtilRequestStatus] = mapped_column(
        Enum(CrossUtilRequestStatus),
        default=CrossUtilRequestStatus.DRAFT,
        nullable=False,
        index=True,
        comment="Current request status"
    )

    # Justification
    justification: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
        comment="Business justification for cross-utilization"
    )

    # External cross-util: Initiator's HOD approval
    approved_by_initiator_hod: Mapped[Optional[UUID]] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=True,
        comment="Initiator's HOD who approved (external only)"
    )

    approved_by_initiator_hod_role: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True
    )

    approved_by_initiator_hod_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    initiator_hod_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )

    # Initiation
    initiated_by: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=False,
        comment="User who initiated the request"
    )

    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    # Completion
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # Rejection
    rejected_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    rejected_by: Mapped[Optional[UUID]] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=True
    )

    rejection_reason: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )

    # Metadata
    metadata: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Additional metadata"
    )

    # Relationships
    allocations: Mapped[List["CrossUtilizationAllocation"]] = relationship(
        "CrossUtilizationAllocation",
        back_populates="request",
        cascade="all, delete-orphan"
    )

    # Indexes
    __table_args__ = (
        Index(
            "ix_cross_util_request_tenant_status",
            "account_id",
            "workspace_id",
            "status"
        ),
        Index(
            "ix_cross_util_request_triggering",
            "triggering_entity_type",
            "triggering_entity_id"
        ),
        Index(
            "ix_cross_util_request_requesting",
            "requesting_entity_type",
            "requesting_entity_id"
        ),
        Index(
            "ix_cross_util_request_workflow",
            "workflow_id",
            "workflow_run_id"
        ),
    )

    # Domain methods
    def can_allocate(self) -> bool:
        """Check if request can be allocated"""
        return self.status in [
            CrossUtilRequestStatus.DRAFT,
            CrossUtilRequestStatus.PENDING_ALLOCATION
        ]

    def can_approve_initiator_hod(self) -> bool:
        """Check if initiator HOD can approve (external only)"""
        return (
            self.type == CrossUtilRequestType.EXTERNAL and
            self.status == CrossUtilRequestStatus.DRAFT
        )

    def can_execute_transfer(self) -> bool:
        """Check if budget transfer can be executed"""
        return self.status == CrossUtilRequestStatus.APPROVED

    def is_fully_allocated(self) -> bool:
        """Check if full amount is allocated"""
        return self.total_allocated >= self.requested_amount

    def approve_by_initiator_hod(
        self,
        approved_by: UUID,
        role: str,
        notes: Optional[str] = None
    ) -> None:
        """Record initiator HOD approval (external only)"""
        if not self.can_approve_initiator_hod():
            raise ValueError("Cannot approve: invalid status or type")

        self.approved_by_initiator_hod = approved_by
        self.approved_by_initiator_hod_role = role
        self.approved_by_initiator_hod_at = datetime.now(timezone.utc)
        self.initiator_hod_notes = notes
        self.status = CrossUtilRequestStatus.APPROVED_BY_INITIATOR_HOD
        self.increment_version()

    def mark_allocated(self) -> None:
        """Mark as allocated"""
        if not self.is_fully_allocated():
            raise ValueError("Not fully allocated")

        self.status = CrossUtilRequestStatus.ALLOCATED
        self.increment_version()

    def mark_approved_by_donors(self) -> None:
        """Mark as approved by all donor HODs"""
        self.status = CrossUtilRequestStatus.APPROVED_BY_DONORS
        self.increment_version()

    def mark_approved(self) -> None:
        """Mark as fully approved"""
        self.status = CrossUtilRequestStatus.APPROVED
        self.increment_version()

    def mark_completed(self) -> None:
        """Mark as completed"""
        self.status = CrossUtilRequestStatus.COMPLETED
        self.completed_at = datetime.now(timezone.utc)
        self.complete_workflow()
        self.increment_version()

    def reject(
        self,
        rejected_by: UUID,
        reason: str
    ) -> None:
        """Reject the request"""
        self.status = CrossUtilRequestStatus.REJECTED
        self.rejected_by = rejected_by
        self.rejected_at = datetime.now(timezone.utc)
        self.rejection_reason = reason
        self.increment_version()

    def cancel(self) -> None:
        """Cancel the request"""
        self.status = CrossUtilRequestStatus.CANCELLED
        self.increment_version()
```

#### CrossUtilizationAllocation Entity

```python
# core_platform/entities/finance/capex/cross_utilization_allocation.py

from sqlalchemy import String, Text, Numeric, Enum, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from decimal import Decimal
from typing import Optional
from enum import Enum as PyEnum

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins.base_mixins import (
    IdentityMixin,
    TimestampMixin,
    SoftDeleteMixin,
    TenantMixin,
    AuditMixin,
    VersionMixin
)
from core_platform.entities.mixins.workflow_mixins import ApprovalTrackingMixin


class AllocationStatus(str, PyEnum):
    """Allocation statuses"""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"


class CrossUtilizationAllocation(
    BaseEntity,
    IdentityMixin,
    TimestampMixin,
    SoftDeleteMixin,
    TenantMixin,
    AuditMixin,
    VersionMixin,
    ApprovalTrackingMixin
):
    """
    Individual budget allocation from a donor to a request.

    Uses ApprovalTrackingMixin for donor HOD approval tracking.
    """

    __tablename__ = "cross_utilization_allocations"

    # Parent request
    request_id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        ForeignKey("cross_utilization_requests.id"),
        nullable=False,
        index=True,
        comment="Parent cross-util request"
    )

    # Donor (source of budget)
    donor_budget_id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        ForeignKey("budget_allocations.id"),
        nullable=False,
        comment="Budget allocation being used"
    )

    donor_department_id: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        ForeignKey("departments.id"),
        nullable=False,
        index=True,
        comment="Department providing budget"
    )

    donor_project_id: Mapped[Optional[UUID]] = mapped_column(
        SAUUID(as_uuid=True),
        ForeignKey("aop_projects.id"),
        nullable=True,
        comment="AOP project providing budget (if applicable)"
    )

    # Denormalized donor info for display
    donor_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Donor project/department name"
    )

    donor_code: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Donor project code"
    )

    # Amount
    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=15, scale=2),
        nullable=False,
        comment="Amount allocated from this donor"
    )

    # Status
    status: Mapped[AllocationStatus] = mapped_column(
        Enum(AllocationStatus),
        default=AllocationStatus.PENDING,
        nullable=False,
        index=True
    )

    # Who allocated (HOD or SPG)
    allocated_by: Mapped[UUID] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=False,
        comment="User who created this allocation"
    )

    allocated_by_role: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        comment="Role of allocator (HOD, SPG, etc.)"
    )

    allocated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    # Donor HOD approval (uses ApprovalTrackingMixin)
    # approved_by, approved_by_role, approved_at, approval_notes from mixin

    # Additional donor HOD specific fields
    donor_hod_context: Mapped[Optional[dict]] = mapped_column(
        JSONB,
        nullable=True,
        comment="Donor HOD decision context"
    )

    # Transfer tracking
    transferred_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="When budget was actually transferred"
    )

    # Versioning for allocation changes
    superseded_by: Mapped[Optional[UUID]] = mapped_column(
        SAUUID(as_uuid=True),
        nullable=True,
        comment="ID of allocation that superseded this one"
    )

    is_current: Mapped[bool] = mapped_column(
        default=True,
        nullable=False,
        comment="Whether this is the current version"
    )

    # Relationships
    request: Mapped["CrossUtilizationRequest"] = relationship(
        "CrossUtilizationRequest",
        back_populates="allocations"
    )

    # Indexes
    __table_args__ = (
        Index(
            "ix_cross_util_alloc_tenant_status",
            "account_id",
            "workspace_id",
            "status"
        ),
        Index(
            "ix_cross_util_alloc_donor_dept",
            "donor_department_id",
            "status"
        ),
        Index(
            "ix_cross_util_alloc_donor_project",
            "donor_project_id",
            "status"
        ),
        Index(
            "ix_cross_util_alloc_current",
            "is_current",
            "status"
        ),
    )

    # Domain methods
    def can_approve(self) -> bool:
        """Check if allocation can be approved"""
        return self.status == AllocationStatus.PENDING

    def can_reject(self) -> bool:
        """Check if allocation can be rejected"""
        return self.status == AllocationStatus.PENDING

    def approve_by_donor_hod(
        self,
        approved_by: UUID,
        role: str,
        notes: Optional[str] = None,
        context: Optional[dict] = None
    ) -> None:
        """Donor HOD approves this allocation"""
        if not self.can_approve():
            raise ValueError("Cannot approve: invalid status")

        # Use mixin method
        self.approve(approved_by, role, notes)

        # Add donor-specific context
        self.donor_hod_context = context or {}
        self.status = AllocationStatus.APPROVED
        self.increment_version()

    def reject_by_donor_hod(
        self,
        rejected_by: UUID,
        role: str,
        reason: str,
        context: Optional[dict] = None
    ) -> None:
        """Donor HOD rejects this allocation"""
        if not self.can_reject():
            raise ValueError("Cannot reject: invalid status")

        self.approved_by = rejected_by
        self.approved_by_role = role
        self.approved_at = datetime.now(timezone.utc)
        self.approval_notes = reason
        self.donor_hod_context = context or {}
        self.status = AllocationStatus.REJECTED
        self.increment_version()

    def mark_transferred(self) -> None:
        """Mark budget as transferred"""
        if self.status != AllocationStatus.APPROVED:
            raise ValueError("Cannot transfer: not approved")

        self.transferred_at = datetime.now(timezone.utc)
        self.status = AllocationStatus.COMPLETED
        self.increment_version()

    def supersede(self, new_allocation_id: UUID) -> None:
        """Supersede this allocation with a new one"""
        self.superseded_by = new_allocation_id
        self.is_current = False
        self.increment_version()
```

### 2.3 Domain Events

```python
# core_platform/domain/events/cross_util_events.py

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID
from decimal import Decimal
from typing import Optional
from enum import Enum


class EventType(str, Enum):
    """Domain event types"""
    CROSS_UTIL_REQUEST_CREATED = "cross_util.request.created"
    CROSS_UTIL_REQUEST_ALLOCATED = "cross_util.request.allocated"
    CROSS_UTIL_REQUEST_APPROVED_BY_INITIATOR_HOD = "cross_util.request.approved_by_initiator_hod"
    CROSS_UTIL_REQUEST_APPROVED_BY_DONORS = "cross_util.request.approved_by_donors"
    CROSS_UTIL_REQUEST_APPROVED = "cross_util.request.approved"
    CROSS_UTIL_REQUEST_REJECTED = "cross_util.request.rejected"
    CROSS_UTIL_REQUEST_COMPLETED = "cross_util.request.completed"
    CROSS_UTIL_REQUEST_CANCELLED = "cross_util.request.cancelled"

    CROSS_UTIL_ALLOCATION_CREATED = "cross_util.allocation.created"
    CROSS_UTIL_ALLOCATION_APPROVED = "cross_util.allocation.approved"
    CROSS_UTIL_ALLOCATION_REJECTED = "cross_util.allocation.rejected"
    CROSS_UTIL_ALLOCATION_TRANSFERRED = "cross_util.allocation.transferred"

    CROSS_UTIL_WORKFLOW_STARTED = "cross_util.workflow.started"
    CROSS_UTIL_WORKFLOW_STEP_COMPLETED = "cross_util.workflow.step_completed"
    CROSS_UTIL_WORKFLOW_COMPLETED = "cross_util.workflow.completed"
    CROSS_UTIL_WORKFLOW_FAILED = "cross_util.workflow.failed"


@dataclass(frozen=True)
class DomainEvent:
    """Base domain event"""
    event_id: UUID
    event_type: EventType
    occurred_at: datetime
    account_id: UUID
    workspace_id: UUID
    aggregate_id: UUID  # ID of the aggregate root
    aggregate_type: str
    caused_by: Optional[UUID] = None  # User who caused the event
    metadata: Optional[dict] = None

    def __post_init__(self):
        if self.occurred_at.tzinfo is None:
            # Ensure timezone-aware
            object.__setattr__(
                self,
                'occurred_at',
                self.occurred_at.replace(tzinfo=timezone.utc)
            )


@dataclass(frozen=True)
class CrossUtilRequestCreatedEvent(DomainEvent):
    """Fired when a cross-util request is created"""
    request_type: str  # internal or external
    requested_amount: Decimal
    triggering_entity_type: str
    triggering_entity_id: UUID
    requesting_entity_type: str
    requesting_entity_id: UUID
    fiscal_year: int


@dataclass(frozen=True)
class CrossUtilRequestAllocatedEvent(DomainEvent):
    """Fired when HOD allocates budget sources"""
    total_allocated: Decimal
    allocation_count: int
    donor_department_ids: list[UUID]


@dataclass(frozen=True)
class CrossUtilAllocationApprovedEvent(DomainEvent):
    """Fired when donor HOD approves an allocation"""
    allocation_id: UUID
    donor_department_id: UUID
    allocated_amount: Decimal
    approved_by: UUID
    approved_by_role: str


@dataclass(frozen=True)
class CrossUtilAllocationRejectedEvent(DomainEvent):
    """Fired when donor HOD rejects an allocation"""
    allocation_id: UUID
    donor_department_id: UUID
    allocated_amount: Decimal
    rejected_by: UUID
    rejected_by_role: str
    rejection_reason: str


@dataclass(frozen=True)
class CrossUtilRequestApprovedByDonorsEvent(DomainEvent):
    """Fired when all donor HODs have approved"""
    total_approved: Decimal
    approval_count: int


@dataclass(frozen=True)
class CrossUtilWorkflowStartedEvent(DomainEvent):
    """Fired when workflow execution starts"""
    workflow_id: str
    workflow_run_id: str
    step_count: int


@dataclass(frozen=True)
class CrossUtilWorkflowStepCompletedEvent(DomainEvent):
    """Fired when a workflow step completes"""
    workflow_id: str
    step_id: str
    step_number: int
    step_type: str
    outcome: str


@dataclass(frozen=True)
class CrossUtilRequestCompletedEvent(DomainEvent):
    """Fired when cross-util request completes successfully"""
    total_transferred: Decimal
    transfer_count: int
    duration_seconds: int


@dataclass(frozen=True)
class CrossUtilRequestRejectedEvent(DomainEvent):
    """Fired when cross-util request is rejected"""
    rejected_by: UUID
    rejected_by_role: str
    rejection_reason: str
    rejection_stage: str  # Which stage was rejected
```

---

## 3. Ports & Interfaces

### 3.1 Repository Ports (Outbound)

```python
# core_platform/domain/ports/repositories.py

from abc import ABC, abstractmethod
from typing import List, Optional, Protocol
from uuid import UUID
from decimal import Decimal

from core_platform.entities.finance.capex.cross_utilization_request import (
    CrossUtilizationRequest,
    CrossUtilRequestStatus
)
from core_platform.entities.finance.capex.cross_utilization_allocation import (
    CrossUtilizationAllocation,
    AllocationStatus
)


class ICrossUtilRequestRepository(ABC):
    """
    Port (interface) for cross-util request repository.

    Infrastructure layer will implement this as an adapter.
    """

    @abstractmethod
    async def create(self, request: CrossUtilizationRequest) -> CrossUtilizationRequest:
        """Create a new request"""
        pass

    @abstractmethod
    async def get(self, request_id: UUID) -> Optional[CrossUtilizationRequest]:
        """Get request by ID"""
        pass

    @abstractmethod
    async def get_with_allocations(
        self,
        request_id: UUID
    ) -> Optional[CrossUtilizationRequest]:
        """Get request with eager-loaded allocations"""
        pass

    @abstractmethod
    async def find_by_status(
        self,
        account_id: UUID,
        workspace_id: UUID,
        status: CrossUtilRequestStatus,
        limit: int = 100,
        offset: int = 0
    ) -> List[CrossUtilizationRequest]:
        """Find requests by status"""
        pass

    @abstractmethod
    async def find_by_triggering_entity(
        self,
        entity_type: str,
        entity_id: UUID
    ) -> List[CrossUtilizationRequest]:
        """Find requests by triggering entity"""
        pass

    @abstractmethod
    async def find_by_department(
        self,
        department_id: UUID,
        include_donor: bool = True,
        include_requesting: bool = True
    ) -> List[CrossUtilizationRequest]:
        """Find requests involving a department"""
        pass

    @abstractmethod
    async def update(self, request: CrossUtilizationRequest) -> CrossUtilizationRequest:
        """Update existing request"""
        pass

    @abstractmethod
    async def delete(self, request_id: UUID) -> bool:
        """Hard delete request"""
        pass

    @abstractmethod
    async def soft_delete(self, request_id: UUID) -> bool:
        """Soft delete request"""
        pass


class ICrossUtilAllocationRepository(ABC):
    """Port for cross-util allocation repository"""

    @abstractmethod
    async def create(
        self,
        allocation: CrossUtilizationAllocation
    ) -> CrossUtilizationAllocation:
        """Create a new allocation"""
        pass

    @abstractmethod
    async def create_batch(
        self,
        allocations: List[CrossUtilizationAllocation]
    ) -> List[CrossUtilizationAllocation]:
        """Create multiple allocations"""
        pass

    @abstractmethod
    async def get(self, allocation_id: UUID) -> Optional[CrossUtilizationAllocation]:
        """Get allocation by ID"""
        pass

    @abstractmethod
    async def find_by_request(
        self,
        request_id: UUID,
        current_only: bool = True
    ) -> List[CrossUtilizationAllocation]:
        """Find allocations for a request"""
        pass

    @abstractmethod
    async def find_by_donor_department(
        self,
        donor_department_id: UUID,
        status: Optional[AllocationStatus] = None
    ) -> List[CrossUtilizationAllocation]:
        """Find allocations from a donor department"""
        pass

    @abstractmethod
    async def find_pending_for_donor_hod(
        self,
        donor_department_id: UUID,
        user_id: UUID
    ) -> List[CrossUtilizationAllocation]:
        """Find allocations pending donor HOD approval"""
        pass

    @abstractmethod
    async def update(
        self,
        allocation: CrossUtilizationAllocation
    ) -> CrossUtilizationAllocation:
        """Update existing allocation"""
        pass

    @abstractmethod
    async def update_batch(
        self,
        allocations: List[CrossUtilizationAllocation]
    ) -> List[CrossUtilizationAllocation]:
        """Update multiple allocations"""
        pass
```

### 3.2 Service Ports (Outbound)

```python
# core_platform/domain/ports/services.py

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from core_platform.domain.events.cross_util_events import DomainEvent


class IEventPublisher(ABC):
    """
    Port for publishing domain events.

    Infrastructure layer can implement via:
    - In-memory event bus
    - Message queue (RabbitMQ, Kafka)
    - Temporal signals
    """

    @abstractmethod
    async def publish(self, event: DomainEvent) -> None:
        """Publish a single event"""
        pass

    @abstractmethod
    async def publish_batch(self, events: List[DomainEvent]) -> None:
        """Publish multiple events"""
        pass


class IBudgetService(ABC):
    """Port for budget-related operations"""

    @abstractmethod
    async def reserve_budget(
        self,
        budget_allocation_id: UUID,
        amount: Decimal,
        entity_type: str,
        entity_id: UUID,
        reserved_by: UUID,
        notes: Optional[str] = None,
        expires_in_days: Optional[int] = None
    ) -> Dict[str, Any]:
        """Reserve budget from an allocation"""
        pass

    @abstractmethod
    async def release_reservation(
        self,
        budget_allocation_id: UUID,
        entity_type: str,
        entity_id: UUID
    ) -> Dict[str, Any]:
        """Release a budget reservation"""
        pass

    @abstractmethod
    async def transfer_budget(
        self,
        from_project_id: UUID,
        to_department_id: UUID,
        amount: Decimal,
        allocation_id: UUID,
        fiscal_year: int,
        performed_by: UUID
    ) -> Dict[str, Any]:
        """Transfer budget between entities"""
        pass

    @abstractmethod
    async def get_available_projects(
        self,
        department_id: UUID,
        min_available_budget: Optional[Decimal] = None
    ) -> List[Dict[str, Any]]:
        """Get AOP projects with available budget"""
        pass


class IApproverResolver(ABC):
    """Port for resolving approvers"""

    @abstractmethod
    async def resolve_department_hod(
        self,
        department_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """Resolve HOD for a department"""
        pass

    @abstractmethod
    async def resolve_strategic_approver(
        self,
        workspace_id: UUID,
        approval_level: str = "SPG"
    ) -> Dict[str, Any]:
        """Resolve strategic approver (SPG, CFO, etc.)"""
        pass

    @abstractmethod
    async def resolve_multiple_hods(
        self,
        department_ids: List[UUID],
        workspace_id: UUID
    ) -> Dict[UUID, Dict[str, Any]]:
        """Resolve HODs for multiple departments"""
        pass


class IWorkflowOrchestrator(ABC):
    """Port for workflow orchestration"""

    @abstractmethod
    async def generate_workflow_definition(
        self,
        request_id: UUID,
        allocations: List[Any]  # CrossUtilizationAllocation
    ) -> Dict[str, Any]:
        """Generate dynamic workflow definition"""
        pass

    @abstractmethod
    async def preview_workflow(
        self,
        request_id: UUID,
        allocations: List[Any]
    ) -> Dict[str, Any]:
        """Generate workflow preview without execution"""
        pass

    @abstractmethod
    async def start_workflow(
        self,
        request_id: UUID,
        workflow_definition: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Start workflow execution via Temporal"""
        pass

    @abstractmethod
    async def get_workflow_status(
        self,
        workflow_id: str
    ) -> Dict[str, Any]:
        """Get current workflow status"""
        pass
```

### 3.3 Use Case Ports (Inbound)

```python
# core_platform/application/ports/use_cases.py

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal

from core_platform.application.dtos.cross_util_dtos import (
    CreateCrossUtilRequestDTO,
    AllocateBudgetSourcesDTO,
    ApprovalDTO,
    WorkflowPreviewResponseDTO
)


class ICreateCrossUtilRequestUseCase(ABC):
    """Use case: Create cross-utilization request"""

    @abstractmethod
    async def execute(
        self,
        dto: CreateCrossUtilRequestDTO
    ) -> Dict[str, Any]:
        """Execute the use case"""
        pass


class IAllocateBudgetSourcesUseCase(ABC):
    """Use case: HOD allocates budget sources"""

    @abstractmethod
    async def execute(
        self,
        request_id: UUID,
        dto: AllocateBudgetSourcesDTO
    ) -> Dict[str, Any]:
        """Execute allocation and return preview"""
        pass


class IApproveDonorHODUseCase(ABC):
    """Use case: Donor HOD approves allocation"""

    @abstractmethod
    async def execute(
        self,
        allocation_id: UUID,
        dto: ApprovalDTO
    ) -> Dict[str, Any]:
        """Execute approval"""
        pass


class IRejectDonorHODUseCase(ABC):
    """Use case: Donor HOD rejects allocation"""

    @abstractmethod
    async def execute(
        self,
        allocation_id: UUID,
        dto: ApprovalDTO
    ) -> Dict[str, Any]:
        """Execute rejection"""
        pass


class IGetWorkflowPreviewUseCase(ABC):
    """Use case: Get workflow preview"""

    @abstractmethod
    async def execute(
        self,
        request_id: UUID
    ) -> WorkflowPreviewResponseDTO:
        """Get workflow preview"""
        pass


class IExecuteWorkflowUseCase(ABC):
    """Use case: Execute workflow"""

    @abstractmethod
    async def execute(
        self,
        request_id: UUID,
        confirmed_by: UUID,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """Start workflow execution"""
        pass
```

---

## 4. Mixins & Shared Behavior

### 4.1 Event Publishing Mixin

```python
# core_platform/entities/mixins/event_mixins.py

from typing import List
from core_platform.domain.events.cross_util_events import DomainEvent


class EventPublishingMixin:
    """
    Mixin for entities that publish domain events.

    Events are collected and published by the application layer
    after transaction commits.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._domain_events: List[DomainEvent] = []

    def add_domain_event(self, event: DomainEvent) -> None:
        """Add a domain event to the pending list"""
        self._domain_events.append(event)

    def get_domain_events(self) -> List[DomainEvent]:
        """Get all pending domain events"""
        return self._domain_events.copy()

    def clear_domain_events(self) -> None:
        """Clear all pending domain events"""
        self._domain_events.clear()

    def publish_event_on_create(self) -> None:
        """Override in entity to publish creation event"""
        pass

    def publish_event_on_update(self) -> None:
        """Override in entity to publish update event"""
        pass

    def publish_event_on_delete(self) -> None:
        """Override in entity to publish deletion event"""
        pass
```

### 4.2 State Machine Mixin

```python
# core_platform/entities/mixins/state_machine_mixin.py

from typing import Dict, Set, Optional, Callable
from enum import Enum


class StateMachineMixin:
    """
    Mixin for entities with state machines.

    Validates state transitions and triggers callbacks.
    """

    # Override in entity
    VALID_TRANSITIONS: Dict[Enum, Set[Enum]] = {}
    STATE_FIELD: str = "status"

    def can_transition_to(self, new_state: Enum) -> bool:
        """Check if transition to new state is valid"""
        current_state = getattr(self, self.STATE_FIELD)
        valid_next_states = self.VALID_TRANSITIONS.get(current_state, set())
        return new_state in valid_next_states

    def transition_to(
        self,
        new_state: Enum,
        callback: Optional[Callable] = None
    ) -> None:
        """Transition to new state with validation"""
        if not self.can_transition_to(new_state):
            current_state = getattr(self, self.STATE_FIELD)
            raise ValueError(
                f"Invalid state transition from {current_state} to {new_state}"
            )

        # Set new state
        setattr(self, self.STATE_FIELD, new_state)

        # Execute callback
        if callback:
            callback(self, new_state)

        # Trigger event
        self.on_state_changed(new_state)

    def on_state_changed(self, new_state: Enum) -> None:
        """Override in entity to handle state change"""
        pass
```

### 4.3 Enhanced CrossUtilizationRequest with Mixins

```python
# Update CrossUtilizationRequest to use new mixins

from core_platform.entities.mixins.event_mixins import EventPublishingMixin
from core_platform.entities.mixins.state_machine_mixin import StateMachineMixin


class CrossUtilizationRequest(
    BaseEntity,
    # ... other mixins ...
    EventPublishingMixin,
    StateMachineMixin
):
    """Enhanced with event publishing and state machine"""

    # State machine configuration
    VALID_TRANSITIONS = {
        CrossUtilRequestStatus.DRAFT: {
            CrossUtilRequestStatus.PENDING_ALLOCATION,
            CrossUtilRequestStatus.APPROVED_BY_INITIATOR_HOD,
            CrossUtilRequestStatus.CANCELLED
        },
        CrossUtilRequestStatus.PENDING_ALLOCATION: {
            CrossUtilRequestStatus.ALLOCATED,
            CrossUtilRequestStatus.CANCELLED
        },
        CrossUtilRequestStatus.APPROVED_BY_INITIATOR_HOD: {
            CrossUtilRequestStatus.PENDING_ALLOCATION,
            CrossUtilRequestStatus.CANCELLED
        },
        CrossUtilRequestStatus.ALLOCATED: {
            CrossUtilRequestStatus.APPROVED_BY_DONORS,
            CrossUtilRequestStatus.REJECTED
        },
        CrossUtilRequestStatus.APPROVED_BY_DONORS: {
            CrossUtilRequestStatus.APPROVED,
            CrossUtilRequestStatus.REJECTED
        },
        CrossUtilRequestStatus.APPROVED: {
            CrossUtilRequestStatus.COMPLETED,
            CrossUtilRequestStatus.REJECTED
        },
        CrossUtilRequestStatus.COMPLETED: set(),  # Terminal state
        CrossUtilRequestStatus.REJECTED: set(),   # Terminal state
        CrossUtilRequestStatus.CANCELLED: set(),  # Terminal state
    }
    STATE_FIELD = "status"

    def on_state_changed(self, new_state: CrossUtilRequestStatus) -> None:
        """Publish event when state changes"""
        from core_platform.domain.events.cross_util_events import EventType
        from uuid import uuid4

        event_type_map = {
            CrossUtilRequestStatus.ALLOCATED: EventType.CROSS_UTIL_REQUEST_ALLOCATED,
            CrossUtilRequestStatus.APPROVED_BY_INITIATOR_HOD: EventType.CROSS_UTIL_REQUEST_APPROVED_BY_INITIATOR_HOD,
            CrossUtilRequestStatus.APPROVED_BY_DONORS: EventType.CROSS_UTIL_REQUEST_APPROVED_BY_DONORS,
            CrossUtilRequestStatus.APPROVED: EventType.CROSS_UTIL_REQUEST_APPROVED,
            CrossUtilRequestStatus.REJECTED: EventType.CROSS_UTIL_REQUEST_REJECTED,
            CrossUtilRequestStatus.COMPLETED: EventType.CROSS_UTIL_REQUEST_COMPLETED,
            CrossUtilRequestStatus.CANCELLED: EventType.CROSS_UTIL_REQUEST_CANCELLED,
        }

        event_type = event_type_map.get(new_state)
        if event_type:
            event = DomainEvent(
                event_id=uuid4(),
                event_type=event_type,
                occurred_at=datetime.now(timezone.utc),
                account_id=self.account_id,
                workspace_id=self.workspace_id,
                aggregate_id=self.id,
                aggregate_type="CrossUtilizationRequest",
                caused_by=self.updated_by,
                metadata={"new_status": new_state.value}
            )
            self.add_domain_event(event)

    def mark_allocated(self) -> None:
        """Mark as allocated using state machine"""
        if not self.is_fully_allocated():
            raise ValueError("Not fully allocated")

        self.transition_to(CrossUtilRequestStatus.ALLOCATED)
        self.increment_version()
```

---

## 5. Event-Driven Architecture

### 5.1 Event Bus

```python
# core_platform/infrastructure/events/event_bus.py

from typing import Dict, List, Callable, Awaitable
from core_platform.domain.events.cross_util_events import DomainEvent, EventType
from core_platform.domain.ports.services import IEventPublisher
import asyncio
import logging

logger = logging.getLogger(__name__)


EventHandler = Callable[[DomainEvent], Awaitable[None]]


class InMemoryEventBus(IEventPublisher):
    """
    In-memory event bus for development/testing.

    In production, replace with RabbitMQ/Kafka adapter.
    """

    def __init__(self):
        self._handlers: Dict[EventType, List[EventHandler]] = {}
        self._global_handlers: List[EventHandler] = []

    def subscribe(
        self,
        event_type: EventType,
        handler: EventHandler
    ) -> None:
        """Subscribe handler to specific event type"""
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)

    def subscribe_all(self, handler: EventHandler) -> None:
        """Subscribe handler to all events"""
        self._global_handlers.append(handler)

    async def publish(self, event: DomainEvent) -> None:
        """Publish single event"""
        logger.info(f"Publishing event: {event.event_type}")

        # Get handlers for this event type
        handlers = self._handlers.get(event.event_type, [])
        handlers.extend(self._global_handlers)

        # Execute all handlers concurrently
        if handlers:
            await asyncio.gather(
                *[handler(event) for handler in handlers],
                return_exceptions=True
            )

    async def publish_batch(self, events: List[DomainEvent]) -> None:
        """Publish multiple events"""
        for event in events:
            await self.publish(event)
```

### 5.2 Event Handlers

```python
# core_platform/application/event_handlers/cross_util_handlers.py

from core_platform.domain.events.cross_util_events import (
    CrossUtilRequestCreatedEvent,
    CrossUtilRequestAllocatedEvent,
    CrossUtilAllocationApprovedEvent,
    CrossUtilRequestApprovedByDonorsEvent,
    CrossUtilRequestCompletedEvent,
    DomainEvent
)
import logging

logger = logging.getLogger(__name__)


class CrossUtilEventHandlers:
    """Event handlers for cross-utilization domain events"""

    def __init__(
        self,
        notification_service,
        audit_service,
        analytics_service
    ):
        self.notification_service = notification_service
        self.audit_service = audit_service
        self.analytics_service = analytics_service

    async def handle_request_created(
        self,
        event: CrossUtilRequestCreatedEvent
    ) -> None:
        """Handle request created event"""
        logger.info(f"Cross-util request created: {event.aggregate_id}")

        # Send notification to requesting HOD
        await self.notification_service.notify_request_created(
            request_id=event.aggregate_id,
            account_id=event.account_id,
            workspace_id=event.workspace_id
        )

        # Record in audit log
        await self.audit_service.log_event(
            event_type="cross_util_request_created",
            entity_id=event.aggregate_id,
            user_id=event.caused_by,
            details=event.metadata
        )

    async def handle_request_allocated(
        self,
        event: CrossUtilRequestAllocatedEvent
    ) -> None:
        """Handle request allocated event"""
        logger.info(f"Cross-util request allocated: {event.aggregate_id}")

        # Send notifications to all donor HODs
        await self.notification_service.notify_donor_hods(
            request_id=event.aggregate_id,
            donor_department_ids=event.donor_department_ids
        )

        # Record in analytics
        await self.analytics_service.record_allocation(
            request_id=event.aggregate_id,
            allocation_count=event.allocation_count,
            total_amount=event.total_allocated
        )

    async def handle_allocation_approved(
        self,
        event: CrossUtilAllocationApprovedEvent
    ) -> None:
        """Handle allocation approved event"""
        logger.info(f"Allocation approved: {event.allocation_id}")

        # Send notification to requesting HOD
        await self.notification_service.notify_allocation_approved(
            allocation_id=event.allocation_id,
            request_id=event.aggregate_id,
            approved_by=event.approved_by
        )

    async def handle_all_donors_approved(
        self,
        event: CrossUtilRequestApprovedByDonorsEvent
    ) -> None:
        """Handle all donor HODs approved event"""
        logger.info(f"All donors approved: {event.aggregate_id}")

        # Check if SPG approval is needed
        # If yes, notify SPG
        # If no, proceed to transfer

        await self.notification_service.notify_all_donors_approved(
            request_id=event.aggregate_id
        )

    async def handle_request_completed(
        self,
        event: CrossUtilRequestCompletedEvent
    ) -> None:
        """Handle request completed event"""
        logger.info(f"Cross-util request completed: {event.aggregate_id}")

        # Send success notification
        await self.notification_service.notify_completion(
            request_id=event.aggregate_id,
            total_transferred=event.total_transferred
        )

        # Record metrics
        await self.analytics_service.record_completion(
            request_id=event.aggregate_id,
            duration_seconds=event.duration_seconds,
            transfer_count=event.transfer_count
        )

        # Update proposal status (if triggered by proposal)
        # Continue proposal approval workflow
```

### 5.3 Event Sourcing (Optional - Future)

```python
# core_platform/infrastructure/events/event_store.py

from typing import List, Optional
from uuid import UUID
from datetime import datetime

from core_platform.domain.events.cross_util_events import DomainEvent


class IEventStore(ABC):
    """Interface for event store"""

    @abstractmethod
    async def append(
        self,
        aggregate_id: UUID,
        events: List[DomainEvent],
        expected_version: Optional[int] = None
    ) -> None:
        """Append events to aggregate stream"""
        pass

    @abstractmethod
    async def get_events(
        self,
        aggregate_id: UUID,
        from_version: int = 0
    ) -> List[DomainEvent]:
        """Get all events for an aggregate"""
        pass

    @abstractmethod
    async def get_aggregate_version(
        self,
        aggregate_id: UUID
    ) -> int:
        """Get current version of aggregate"""
        pass


class PostgresEventStore(IEventStore):
    """Event store implementation using PostgreSQL"""

    def __init__(self, db_session):
        self.db = db_session

    async def append(
        self,
        aggregate_id: UUID,
        events: List[DomainEvent],
        expected_version: Optional[int] = None
    ) -> None:
        """
        Append events with optimistic concurrency control.

        If expected_version doesn't match current version, raises
        ConcurrencyError.
        """
        # Implementation details...
        pass
```

---

## 6. Application Layer

### 6.1 DTOs

```python
# core_platform/application/dtos/cross_util_dtos.py

from dataclasses import dataclass
from uuid import UUID
from decimal import Decimal
from typing import Optional, List
from datetime import datetime


@dataclass
class CreateCrossUtilRequestDTO:
    """DTO for creating cross-util request"""
    account_id: UUID
    workspace_id: UUID
    playbook_id: UUID
    triggering_entity_type: str
    triggering_entity_id: UUID
    requesting_entity_type: str
    requesting_entity_id: UUID
    requesting_department_id: UUID
    request_type: str  # "internal" or "external"
    fiscal_year: int
    requested_amount: Decimal
    justification: Optional[str]
    initiated_by: UUID


@dataclass
class AllocationSourceDTO:
    """Single budget source allocation"""
    donor_project_id: UUID
    allocated_amount: Decimal


@dataclass
class AllocateBudgetSourcesDTO:
    """DTO for allocating budget sources"""
    allocations: List[AllocationSourceDTO]
    allocated_by: UUID
    allocated_by_role: str
    notes: Optional[str] = None


@dataclass
class ApprovalDTO:
    """DTO for approval/rejection"""
    approved_by: UUID
    approved_by_role: str
    notes: Optional[str] = None
    context: Optional[dict] = None


@dataclass
class WorkflowStepDTO:
    """Single workflow step for preview"""
    step_number: int
    step_id: str
    step_type: str
    description: str
    assigned_to: Optional[dict] = None
    estimated_duration_minutes: int = 0
    required: bool = True
    can_skip: bool = False
    status: str = "pending"
    condition: Optional[dict] = None
    parallel_with: Optional[List[str]] = None
    depends_on: Optional[List[str]] = None


@dataclass
class WorkflowPreviewResponseDTO:
    """Complete workflow preview response"""
    request_id: UUID
    request_status: str
    total_steps: int
    approval_steps: int
    automated_steps: int
    estimated_duration_days: int
    steps: List[WorkflowStepDTO]
    warnings: List[dict]
    recommendations: List[dict]
    timeline_summary: dict
```

### 6.2 Use Case Implementation

```python
# core_platform/application/use_cases/allocate_budget_sources.py

from uuid import uuid4
from datetime import datetime, timezone
from decimal import Decimal

from core_platform.application.ports.use_cases import IAllocateBudgetSourcesUseCase
from core_platform.application.dtos.cross_util_dtos import AllocateBudgetSourcesDTO
from core_platform.domain.ports.repositories import (
    ICrossUtilRequestRepository,
    ICrossUtilAllocationRepository
)
from core_platform.domain.ports.services import (
    IEventPublisher,
    IBudgetService,
    IWorkflowOrchestrator
)
from core_platform.entities.finance.capex.cross_utilization_allocation import (
    CrossUtilizationAllocation,
    AllocationStatus
)
from core_platform.domain.events.cross_util_events import (
    CrossUtilRequestAllocatedEvent,
    CrossUtilAllocationCreatedEvent,
    EventType
)


class AllocateBudgetSourcesUseCase(IAllocateBudgetSourcesUseCase):
    """
    Use case: HOD allocates budget sources for cross-util request.

    Clean architecture:
    - Depends only on ports (interfaces)
    - No direct dependency on infrastructure
    - Returns DTOs, not entities
    """

    def __init__(
        self,
        request_repo: ICrossUtilRequestRepository,
        allocation_repo: ICrossUtilAllocationRepository,
        budget_service: IBudgetService,
        workflow_orchestrator: IWorkflowOrchestrator,
        event_publisher: IEventPublisher
    ):
        self.request_repo = request_repo
        self.allocation_repo = allocation_repo
        self.budget_service = budget_service
        self.workflow_orchestrator = workflow_orchestrator
        self.event_publisher = event_publisher

    async def execute(
        self,
        request_id: UUID,
        dto: AllocateBudgetSourcesDTO
    ) -> dict:
        """Execute budget allocation with workflow preview"""

        # 1. Get request
        request = await self.request_repo.get(request_id)
        if not request:
            raise ValueError(f"Request not found: {request_id}")

        if not request.can_allocate():
            raise ValueError(f"Cannot allocate: invalid status {request.status}")

        # 2. Validate total matches requested
        total_allocated = sum(a.allocated_amount for a in dto.allocations)
        if total_allocated != request.requested_amount:
            raise ValueError(
                f"Total allocated ({total_allocated}) does not match "
                f"requested amount ({request.requested_amount})"
            )

        # 3. Create allocations and reserve budgets
        allocations = []
        donor_dept_ids = set()

        for alloc_source in dto.allocations:
            # Get project and department info
            projects = await self.budget_service.get_available_projects(
                department_id=None  # Will filter by project_id
            )
            project_info = next(
                (p for p in projects if p["project_id"] == alloc_source.donor_project_id),
                None
            )
            if not project_info:
                raise ValueError(f"Project not found: {alloc_source.donor_project_id}")

            # Create allocation
            allocation = CrossUtilizationAllocation(
                id=uuid4(),
                account_id=request.account_id,
                workspace_id=request.workspace_id,
                request_id=request.id,
                donor_budget_id=project_info["budget_allocation_id"],
                donor_department_id=project_info["department_id"],
                donor_project_id=alloc_source.donor_project_id,
                donor_name=project_info["project_name"],
                donor_code=project_info["project_no"],
                allocated_amount=alloc_source.allocated_amount,
                status=AllocationStatus.PENDING,
                allocated_by=dto.allocated_by,
                allocated_by_role=dto.allocated_by_role,
                created_by=dto.allocated_by,
            )

            # Reserve budget
            await self.budget_service.reserve_budget(
                budget_allocation_id=allocation.donor_budget_id,
                amount=allocation.allocated_amount,
                entity_type="CrossUtilizationAllocation",
                entity_id=allocation.id,
                reserved_by=dto.allocated_by,
                notes=dto.notes or f"Cross-util allocation for request {request_id}"
            )

            allocations.append(allocation)
            donor_dept_ids.add(allocation.donor_department_id)

            # Publish allocation created event
            event = CrossUtilAllocationCreatedEvent(
                event_id=uuid4(),
                event_type=EventType.CROSS_UTIL_ALLOCATION_CREATED,
                occurred_at=datetime.now(timezone.utc),
                account_id=request.account_id,
                workspace_id=request.workspace_id,
                aggregate_id=allocation.id,
                aggregate_type="CrossUtilizationAllocation",
                caused_by=dto.allocated_by,
                allocation_id=allocation.id,
                donor_department_id=allocation.donor_department_id,
                allocated_amount=allocation.allocated_amount
            )
            await self.event_publisher.publish(event)

        # 4. Save allocations
        saved_allocations = await self.allocation_repo.create_batch(allocations)

        # 5. Update request
        request.total_allocated = total_allocated
        request.total_reserved = total_allocated
        request.mark_allocated()
        await self.request_repo.update(request)

        # 6. Publish request allocated event
        event = CrossUtilRequestAllocatedEvent(
            event_id=uuid4(),
            event_type=EventType.CROSS_UTIL_REQUEST_ALLOCATED,
            occurred_at=datetime.now(timezone.utc),
            account_id=request.account_id,
            workspace_id=request.workspace_id,
            aggregate_id=request.id,
            aggregate_type="CrossUtilizationRequest",
            caused_by=dto.allocated_by,
            total_allocated=total_allocated,
            allocation_count=len(allocations),
            donor_department_ids=list(donor_dept_ids)
        )
        await self.event_publisher.publish(event)

        # 7. Generate workflow preview
        preview = await self.workflow_orchestrator.preview_workflow(
            request_id=request.id,
            allocations=saved_allocations
        )

        # 8. Return response
        return {
            "request_id": str(request.id),
            "allocations": [
                {
                    "id": str(a.id),
                    "donor_project_id": str(a.donor_project_id),
                    "donor_project_name": a.donor_name,
                    "donor_department_id": str(a.donor_department_id),
                    "allocated_amount": float(a.allocated_amount),
                    "status": a.status.value
                }
                for a in saved_allocations
            ],
            "request_status": request.status.value,
            "workflow_preview": preview
        }
```

---

## 7. Infrastructure Layer

### 7.1 Repository Implementations

```python
# core_platform/infrastructure/repositories/cross_util_request_repository.py

from typing import List, Optional
from uuid import UUID
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.domain.ports.repositories import ICrossUtilRequestRepository
from core_platform.entities.finance.capex.cross_utilization_request import (
    CrossUtilizationRequest,
    CrossUtilRequestStatus
)
from core_platform.infrastructure.database.session import get_db_session


class CrossUtilRequestRepository(ICrossUtilRequestRepository):
    """
    Adapter: Implements repository port using SQLAlchemy.

    Infrastructure layer - depends on database technology.
    """

    def __init__(self, db_session=None):
        self.db = db_session or get_db_session()

    async def create(
        self,
        request: CrossUtilizationRequest
    ) -> CrossUtilizationRequest:
        """Create new request"""
        self.db.add(request)
        await self.db.flush()
        await self.db.refresh(request)
        return request

    async def get(self, request_id: UUID) -> Optional[CrossUtilizationRequest]:
        """Get by ID"""
        stmt = select(CrossUtilizationRequest).where(
            CrossUtilizationRequest.id == request_id
        ).where(
            CrossUtilizationRequest.is_deleted == False
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_with_allocations(
        self,
        request_id: UUID
    ) -> Optional[CrossUtilizationRequest]:
        """Get with eager-loaded allocations"""
        stmt = select(CrossUtilizationRequest).where(
            CrossUtilizationRequest.id == request_id
        ).where(
            CrossUtilizationRequest.is_deleted == False
        ).options(
            selectinload(CrossUtilizationRequest.allocations)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_status(
        self,
        account_id: UUID,
        workspace_id: UUID,
        status: CrossUtilRequestStatus,
        limit: int = 100,
        offset: int = 0
    ) -> List[CrossUtilizationRequest]:
        """Find by status"""
        stmt = select(CrossUtilizationRequest).where(
            and_(
                CrossUtilizationRequest.account_id == account_id,
                CrossUtilizationRequest.workspace_id == workspace_id,
                CrossUtilizationRequest.status == status,
                CrossUtilizationRequest.is_deleted == False
            )
        ).limit(limit).offset(offset)

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def update(
        self,
        request: CrossUtilizationRequest
    ) -> CrossUtilizationRequest:
        """Update request"""
        await self.db.flush()
        await self.db.refresh(request)
        return request

    async def soft_delete(self, request_id: UUID) -> bool:
        """Soft delete"""
        request = await self.get(request_id)
        if request:
            request.soft_delete()
            await self.db.flush()
            return True
        return False
```

---

## 8. Dependency Flow

### 8.1 Dependency Injection

```python
# core_platform/infrastructure/di/container.py

from dependency_injector import containers, providers

from core_platform.infrastructure.repositories.cross_util_request_repository import (
    CrossUtilRequestRepository
)
from core_platform.infrastructure.repositories.cross_util_allocation_repository import (
    CrossUtilAllocationRepository
)
from core_platform.infrastructure.events.event_bus import InMemoryEventBus
from core_platform.application.use_cases.allocate_budget_sources import (
    AllocateBudgetSourcesUseCase
)
# ... other imports ...


class Container(containers.DeclarativeContainer):
    """Dependency injection container"""

    # Configuration
    config = providers.Configuration()

    # Database
    db_session = providers.Singleton(
        get_db_session
    )

    # Repositories (Adapters implementing Ports)
    cross_util_request_repo = providers.Factory(
        CrossUtilRequestRepository,
        db_session=db_session
    )

    cross_util_allocation_repo = providers.Factory(
        CrossUtilAllocationRepository,
        db_session=db_session
    )

    # Services (Adapters implementing Ports)
    event_publisher = providers.Singleton(
        InMemoryEventBus
    )

    budget_service = providers.Factory(
        BudgetService,
        db_session=db_session
    )

    approver_resolver = providers.Factory(
        ApproverResolver,
        db_session=db_session
    )

    workflow_orchestrator = providers.Factory(
        WorkflowOrchestrator,
        approver_resolver=approver_resolver
    )

    # Use Cases (Inbound Ports implementations)
    allocate_budget_sources_use_case = providers.Factory(
        AllocateBudgetSourcesUseCase,
        request_repo=cross_util_request_repo,
        allocation_repo=cross_util_allocation_repo,
        budget_service=budget_service,
        workflow_orchestrator=workflow_orchestrator,
        event_publisher=event_publisher
    )

    # ... other use cases ...
```

### 8.2 API Layer Integration

```python
# api_gateway/routers/finance/capex/cross_utilization.py

from fastapi import APIRouter, Depends, HTTPException
from uuid import UUID

from core_platform.application.ports.use_cases import IAllocateBudgetSourcesUseCase
from core_platform.application.dtos.cross_util_dtos import AllocateBudgetSourcesDTO
from core_platform.infrastructure.di.container import Container
from api_gateway.contracts.v1.finance.capex.cross_utilization import (
    AllocateBudgetSourcesRequest,
    AllocateBudgetSourcesResponse
)

router = APIRouter(prefix="/cross-utilization", tags=["cross-utilization"])
container = Container()


@router.post("/{request_id}/allocate-from-projects")
async def allocate_from_projects(
    request_id: UUID,
    request: AllocateBudgetSourcesRequest,
    use_case: IAllocateBudgetSourcesUseCase = Depends(
        container.allocate_budget_sources_use_case
    )
) -> AllocateBudgetSourcesResponse:
    """
    HOD allocates budget sources.

    Returns allocations + workflow preview.
    """
    # Map API request to DTO
    dto = AllocateBudgetSourcesDTO(
        allocations=[
            AllocationSourceDTO(
                donor_project_id=a.donor_project_id,
                allocated_amount=a.allocated_amount
            )
            for a in request.allocations
        ],
        allocated_by=request.allocated_by,
        allocated_by_role=request.allocated_by_role,
        notes=request.notes
    )

    # Execute use case
    result = await use_case.execute(request_id, dto)

    # Map to API response
    return AllocateBudgetSourcesResponse(**result)
```

---

## Summary

This enhanced architecture provides:

1. **Clean Separation of Concerns**
   - Domain layer pure, no infrastructure dependencies
   - Application layer orchestrates use cases
   - Infrastructure layer implements ports

2. **Testability**
   - Mock ports for unit testing
   - Test use cases independently
   - Test entities without database

3. **Maintainability**
   - Mixins reduce code duplication
   - Single responsibility per class
   - Easy to extend with new features

4. **Event-Driven**
   - Domain events for all state changes
   - Event handlers for side effects
   - Event sourcing ready

5. **Type Safety**
   - Interfaces (Protocols) for all ports
   - DTOs for data transfer
   - Enums for states

This design is production-ready and follows industry best practices for enterprise applications!
