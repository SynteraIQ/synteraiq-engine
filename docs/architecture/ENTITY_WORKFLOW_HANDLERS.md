# Entity Workflow Lifecycle Handler Pattern

**Date:** 2025-11-04
**Status:** Design pattern for extending workflow support to new entity types

---

## Purpose

Provide a clean, extensible way for different entity types to handle workflow lifecycle events without polluting Temporal activities with entity-specific business logic.

---

## Current Implementation (Simple if/else)

**We have:** 1 entity type (CapExProposal)
**Pattern:** Direct handler class + dispatcher function

**Files:**
```
core_platform/services/finance/capex/proposal/
  capex_workflow_lifecycle_handler.py   ← Handler implementation

flow/temporal/activities/
  workflow_persistence.py
    _handle_entity_workflow_lifecycle_event()  ← Dispatcher
```

---

## Adding Entity #2 (e.g., PurchaseOrder)

### **Step 1: Create Handler Class** (Copy Pattern)

```python
# core_platform/services/procurement/purchase_order/po_workflow_lifecycle_handler.py

from typing import Optional
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.procurement import PurchaseOrderRepository
from core_platform.exceptions import BusinessException
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class PurchaseOrderWorkflowLifecycleHandler:
    """
    Handles workflow lifecycle events for Purchase Orders.

    Follows the same pattern as CapExProposalWorkflowLifecycleHandler.
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.po_repo = PurchaseOrderRepository(session)

    async def on_workflow_started(
        self,
        purchase_order_id: UUID,  # Entity-specific name
        workflow_run_id: UUID,
        step_name: str
    ) -> None:
        """Update PO when workflow starts."""
        po = await self.po_repo.get_by_id(purchase_order_id)

        if not po:
            raise BusinessException(f"PO {purchase_order_id} not found")

        # PO-specific business rules
        if po.status == 'draft':
            po.status = 'pending_approval'
            po.approval_started_at = datetime.now(timezone.utc)
            self.session.add(po)

    async def on_workflow_completed(
        self,
        purchase_order_id: UUID,
        workflow_run_id: UUID,
        final_status: str
    ) -> None:
        """Update PO when workflow completes."""
        po = await self.po_repo.get_by_id(purchase_order_id)

        if not po:
            return

        # PO-specific status mapping
        status_map = {
            'approved': 'approved',
            'rejected': 'rejected'
        }

        po.status = status_map.get(final_status, 'completed')
        self.session.add(po)

    async def on_workflow_failed(
        self,
        purchase_order_id: UUID,
        workflow_run_id: UUID,
        error: str
    ) -> None:
        """Handle PO workflow failure."""
        po = await self.po_repo.get_by_id(purchase_order_id)

        if not po:
            return

        po.status = 'draft'
        po.workflow_run_id = None
        self.session.add(po)
```

---

### **Step 2: Export Handler**

```python
# core_platform/services/procurement/purchase_order/__init__.py

from .purchase_order_service import PurchaseOrderService
from .po_workflow_lifecycle_handler import PurchaseOrderWorkflowLifecycleHandler

__all__ = [
    "PurchaseOrderService",
    "PurchaseOrderWorkflowLifecycleHandler",
]
```

---

### **Step 3: Add to Dispatcher** (4 lines!)

```python
# flow/temporal/activities/workflow_persistence.py

async def _handle_entity_workflow_lifecycle_event(...):
    """Route to entity-specific handlers."""

    if workflow_run.entity_type == 'CapExProposal':
        from core_platform.services.finance.capex.proposal import CapExProposalWorkflowLifecycleHandler
        handler = CapExProposalWorkflowLifecycleHandler(session)
        # ... existing code

    # NEW: Add these 4 lines ✅
    elif workflow_run.entity_type == 'PurchaseOrder':
        from core_platform.services.procurement import PurchaseOrderWorkflowLifecycleHandler
        handler = PurchaseOrderWorkflowLifecycleHandler(session)
        # Same event routing as CapEx (copy-paste 20 lines above)

    else:
        logger.debug(f"No handler for {workflow_run.entity_type}")
```

---

### **Step 4: Done!**

**That's it. No other files need changes.**

- ✅ Workflow submission works automatically
- ✅ Step creation works automatically
- ✅ Temporal activities work automatically
- ✅ All existing infrastructure reused

---

## Migration to Registry Pattern (3+ Entities)

When you have **3 entity types**, the if/elif chain gets long. Then extract to registry:

### **Create Interface:**

```python
# core_platform/services/workflow/entity_workflow_lifecycle_handler.py

from abc import ABC, abstractmethod
from uuid import UUID

class EntityWorkflowLifecycleHandler(ABC):
    """Interface for entity workflow lifecycle handling."""

    @abstractmethod
    async def on_workflow_started(self, entity_id: UUID, workflow_run_id: UUID, step_name: str):
        pass

    @abstractmethod
    async def on_workflow_completed(self, entity_id: UUID, workflow_run_id: UUID, final_status: str):
        pass

    @abstractmethod
    async def on_workflow_failed(self, entity_id: UUID, workflow_run_id: UUID, error: str):
        pass
```

### **Create Registry:**

```python
# core_platform/services/workflow/entity_handler_registry.py

_HANDLERS = {}

def register_entity_handler(entity_type: str, handler_class):
    _HANDLERS[entity_type] = handler_class

def get_handler(entity_type: str, session):
    handler_class = _HANDLERS.get(entity_type)
    return handler_class(session) if handler_class else None
```

### **Update Handlers to Implement Interface:**

```python
# Just add: (EntityWorkflowLifecycleHandler)
class CapExProposalWorkflowLifecycleHandler(EntityWorkflowLifecycleHandler):
    # No other changes!
```

### **Register Handlers:**

```python
# core_platform/services/finance/capex/proposal/__init__.py
from core_platform.services.workflow import register_entity_handler

register_entity_handler('CapExProposal', CapExProposalWorkflowLifecycleHandler)
```

### **Update Dispatcher:**

```python
# flow/temporal/activities/workflow_persistence.py

async def _handle_entity_workflow_lifecycle_event(...):
    from core_platform.services.workflow import get_handler

    handler = get_handler(workflow_run.entity_type, session)

    if handler:
        if event_type == 'started':
            await handler.on_workflow_started(...)
    # All if/elif chains → one lookup!
```

**Estimated effort:** 1-2 hours to extract to registry (when needed)

---

## Key Design Decisions

### ✅ **Handler per Entity Type (Not per Playbook)**

```python
# ✅ Correct
CapExProposalWorkflowLifecycleHandler
PurchaseOrderWorkflowLifecycleHandler

# ❌ Wrong
CapExPlaybookHandler  # Too broad
ProposalHandler       # Which proposal?
```

**Why:** Entity knows its own state transitions, regardless of playbook.

---

### ✅ **Handler Uses Repository (Not Service)**

```python
# ✅ Correct
class CapExProposalWorkflowLifecycleHandler:
    def __init__(self, session):
        self.proposal_repo = CapExProposalRepository(session)  # ✅ Direct

    async def on_workflow_started(self, proposal_id, ...):
        proposal = await self.proposal_repo.get_by_id(proposal_id)
        proposal.status = 'pending_approval'
        self.session.add(proposal)
        # Activity commits

# ❌ Wrong
class CapExProposalWorkflowLifecycleHandler:
    def __init__(self, session):
        self.proposal_service = CapExProposalService(session)  # ❌ Too high-level

    async def on_workflow_started(self, proposal_id, ...):
        await self.proposal_service.update_status(...)  # ❌ Extra abstraction
```

**Why:**
- Repository = data access (simple, fast)
- Service = complex operations (validation, calculations, orchestration)
- Handler = simple state update (doesn't need service complexity)

---

### ✅ **Activity Commits (Not Handler)**

```python
# ✅ Correct (Activity owns transaction)
async def record_step_started(params):
    await _handle_entity_workflow_lifecycle_event(...)
    await session.commit()  # Activity commits

# Handler
async def on_workflow_started(self, ...):
    proposal.status = 'pending_approval'
    self.session.add(proposal)
    # NO commit here!

# ❌ Wrong (Handler owns transaction)
async def on_workflow_started(self, ...):
    proposal.status = 'pending_approval'
    self.session.add(proposal)
    await self.session.commit()  # ❌ Handler commits
```

**Why:** Activity needs to control transaction boundary for idempotency.

---

## Summary

**Current State:**
- ✅ 1 entity type
- ✅ Clean handler class
- ✅ Generic dispatcher
- ✅ Repository pattern
- ✅ Easy to test

**Adding Entity #2:**
1. Copy handler pattern → 15 minutes
2. Add elif to dispatcher → 1 minute
3. Export handler → 1 minute
4. Test → 30 minutes
**Total: ~1 hour**

**Adding Entity #3+:**
- Extract to registry pattern → 2 hours (one-time)
- Then adding #4, #5, #6 → 15 minutes each

**No massive migration needed! ✅**

