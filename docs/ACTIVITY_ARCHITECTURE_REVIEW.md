# Activity Architecture Review

**Date:** October 26, 2025
**Issue:** Activities contain business logic (architectural violation)

---

## 🚨 **The Problem**

### **Current (Wrong):**
```python
# capex_activities.py
@activity.defn
async def check_budget_availability(proposal_id: str):
    # ❌ Direct database access
    async with get_async_session_context() as session:
        proposal_repo = CapExProposalRepository(session)
        budget_repo = BudgetAllocationRepository(session)

        # ❌ Business logic in activity
        proposal = await proposal_repo.get_by_id(...)
        dept_budget = await budget_repo.get_department_available_budget(...)
        shortfall = required - available  # ❌ Calculation in activity

        return { ... }
```

**Problems:**
- ❌ Activities have business logic (budget calculation)
- ❌ Activities access repositories directly
- ❌ Violates clean architecture
- ❌ Hard to test business logic
- ❌ Duplication if logic needed elsewhere

---

## ✅ **Correct Architecture**

### **Layers:**
```
Workflows (Temporal)
    ↓ calls
Activities (Thin wrappers)
    ↓ calls
Services (Business logic)
    ↓ calls
Repositories (Data access)
    ↓ calls
Database
```

### **Activities Should Be:**
```python
@activity.defn
async def check_budget_availability(proposal_id: str):
    """
    Thin wrapper - just calls service.
    No business logic here!
    """
    async with get_async_session_context() as session:
        service = CapExProposalService(session)

        # ✅ Delegate to service
        result = await service.check_budget_availability(UUID(proposal_id))

        # ✅ Just return data
        return {
            "required": str(result.required),
            "available": str(result.available),
            "shortfall": str(result.shortfall),
            "has_sufficient": result.has_sufficient
        }
```

### **Service Has Business Logic:**
```python
# In CapExProposalService
async def check_budget_availability(self, proposal_id: UUID) -> BudgetStatus:
    """
    Check if proposal has sufficient budget.

    Business logic:
    - Get proposal
    - Get department budget
    - Calculate shortfall
    - Return structured result
    """
    proposal = await self.proposal_repo.get_by_id(proposal_id)

    if not proposal:
        raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

    required = proposal.amount
    available = Decimal(0)

    if proposal.department_id:
        available = await self.budget_repo.get_department_available_budget(
            department_id=proposal.department_id,
            fiscal_year=proposal.fiscal_year
        )

    shortfall = max(Decimal(0), required - available)

    return BudgetStatus(
        required=required,
        available=available,
        shortfall=shortfall,
        has_sufficient=(shortfall == 0)
    )
```

---

## 🎯 **Correct Placement**

### **Activities Location:**
```
core_platform/workflows/
├── capex/
│   ├── capex_proposal_workflow.py     ← Workflow
│   └── capex_proposal_activities.py   ← Thin wrappers (NO logic)
└── finance/
    ├── cross_utilization_workflow.py  ← Workflow
    └── cross_util_activities.py       ← Thin wrappers (NO logic)
```

### **Services Location:**
```
core_platform/services/
├── finance/
│   ├── capex_proposal_service.py      ← Business logic HERE
│   ├── cross_utilization_service.py   ← Business logic HERE
│   ├── approval_matrix_service.py     ← Already exists ✅
│   └── budget_service.py              ← Could extract budget logic here
```

---

## 🔧 **Required Changes**

### **1. Move Logic to Services**

Activities that need service extraction:

| Activity | Current (Wrong) | Should Be |
|----------|----------------|-----------|
| `check_budget_availability` | Direct repo + calculation | Call `CapExProposalService.check_budget()` |
| `match_approval_matrix` | Direct service call | ✅ Already correct! |
| `resolve_approvers` | Direct repo + logic | Call `ApproverResolutionService.resolve()` |
| `transfer_budgets` | Direct repo + logic | Call `CrossUtilService.transfer_budgets()` |
| `approve_proposal` | Direct repo | Call `CapExProposalService.approve()` |
| `reject_proposal` | Direct repo | Call `CapExProposalService.reject()` |

---

### **2. Create Missing Services**

#### **ApproverResolutionService**
```python
class ApproverResolutionService:
    """
    Resolve business roles to actual users based on scope.

    This is CORE business logic for approval routing!
    """

    async def resolve_approvers(
        self,
        business_role_id: UUID,
        department_id: Optional[UUID],
        workspace_id: Optional[UUID],
        account_id: UUID
    ) -> List[User]:
        """
        Resolve users for a business role in given context.

        Business Logic:
        1. Get business role (to check scope)
        2. Find role mappings based on scope
        3. Filter to active users
        4. Return list of approvers
        """
```

#### **Update CapExProposalService**
```python
class CapExProposalService:
    """Add workflow-related methods."""

    async def check_budget_availability(self, proposal_id: UUID) -> BudgetStatus:
        """Check budget availability (business logic)."""

    async def submit_for_approval(self, proposal_id: UUID, user_id: UUID) -> WorkflowResult:
        """Start approval workflow."""

    async def approve_at_level(self, proposal_id: UUID, approver_id: UUID, level: int):
        """Record approval decision."""

    async def reject(self, proposal_id: UUID, approver_id: UUID, reason: str):
        """Record rejection."""
```

#### **Update CrossUtilizationService**
```python
class CrossUtilizationService:
    """Add workflow-related methods."""

    async def create_internal_request(...):
        """Create internal cross-util request."""

    async def create_external_request(...):
        """Create external cross-util request."""

    async def hod_approve(...):
        """HOD approval with edits."""

    async def spg_allocate_sources(...):
        """SPG allocate sources."""

    async def source_hod_respond(...):
        """Source HOD response."""

    async def spg_final_approve(...):
        """SPG final approval."""

    async def transfer_budgets(self, request_id: UUID):
        """Execute budget transfers (business logic)."""
```

---

## 📋 **Refactoring Checklist**

### **Step 1: Extract Service Methods** (2h)
- [ ] Create `ApproverResolutionService`
- [ ] Add `check_budget_availability()` to `CapExProposalService`
- [ ] Add `submit_for_approval()` to `CapExProposalService`
- [ ] Add `approve_at_level()` to `CapExProposalService`
- [ ] Add cross-util methods to `CrossUtilizationService`

### **Step 2: Simplify Activities** (1h)
- [ ] Update `capex_activities.py` to call services
- [ ] Update `cross_util_activities.py` to call services
- [ ] Remove direct repository access
- [ ] Remove business logic

### **Step 3: Test Services** (1h)
- [ ] Unit test service methods
- [ ] Verify logic is correct
- [ ] Test edge cases

### **Step 4: Test Activities** (1h)
- [ ] Test activities call services correctly
- [ ] Verify data transformation
- [ ] Integration test

---

## ✅ **Correct Pattern Examples**

### **Good Activity (Thin Wrapper):**
```python
@activity.defn
async def check_budget_availability(proposal_id: str):
    """Check budget - delegates to service."""
    async with get_async_session_context() as session:
        service = CapExProposalService(session)
        result = await service.check_budget_availability(UUID(proposal_id))

        # Just transform for Temporal (Decimal → str)
        return {
            "required": str(result.required),
            "available": str(result.available),
            "shortfall": str(result.shortfall),
            "has_sufficient": result.has_sufficient
        }
```

### **Good Service (Has Logic):**
```python
class CapExProposalService:
    async def check_budget_availability(self, proposal_id: UUID) -> BudgetStatus:
        """
        Business logic for budget check.
        All calculations and decisions here!
        """
        proposal = await self.proposal_repo.get_by_id(proposal_id)

        # Business logic
        required = proposal.amount
        available = await self._get_available_budget(proposal)
        shortfall = max(Decimal(0), required - available)

        # Business rule
        has_sufficient = (shortfall == 0)

        return BudgetStatus(
            required=required,
            available=available,
            shortfall=shortfall,
            has_sufficient=has_sufficient
        )
```

---

## 🎯 **Decision**

**Should we:**

**A) Refactor now** (add 4h, but correct architecture)
- Extract services first
- Then simplify activities
- Clean architecture ✅

**B) Continue as-is** (faster, but tech debt)
- Activities have logic
- Refactor later
- Ship faster ⚡

**C) Hybrid** (extract critical logic only)
- Move budget check to service
- Move approver resolution to service
- Keep simple ones in activities

**My strong recommendation: Option A**

Reason: We're building foundation. Get it right now, or we'll have problems later when logic needs to be reused/tested.

**Your preference?** 🎯

