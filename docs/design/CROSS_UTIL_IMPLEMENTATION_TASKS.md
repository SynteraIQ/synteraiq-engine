# Cross-Utilization Implementation Tasks & PRs

**Date**: 2025-11-08
**Status**: Task Breakdown for Full Implementation
**Based On**: CROSS_UTIL_TECHNICAL_DESIGN.md

---

## Current Status Assessment

### ✅ Already Implemented (by Cursor)

**Phase 1-6: Same-Department Cross-Util (INTERNAL)** - COMPLETE
1. ✅ All entities (CrossUtilizationRequest, CrossUtilizationAllocation)
2. ✅ Budget services (reserve, transfer, release)
3. ✅ CrossUtilizationService with allocate_from_projects
4. ✅ BudgetMutationService (reserve/release/transfer)
5. ✅ CrossUtilWorkflowGenerator (basic version)
6. ✅ Temporal activities (cross_util_activities.py)
7. ✅ HOD assignment UI
8. ✅ Database migrations
9. ✅ API endpoints

**What Works**:
- INTERNAL cross-utilization (same department)
- HOD can select projects and allocate budget
- Budget reservation and transfer
- Donor HOD approval tracking
- Dynamic workflow generation

---

### 🔧 Needs Extension (Based on Technical Design)

**Missing Features for Complete Implementation**:

1. **Approval Matrix Extensions** (Section 3)
   - Missing `resolver` field
   - Missing `when` field
   - Missing `strategy` field
   - Missing `approval_requirement` field
   - Missing `name` field (for step names)

2. **EXTERNAL Cross-Utilization** (Section 15-17)
   - SPG allocation for external requests
   - SPG can select projects from other departments
   - Different approval flow

3. **Resolver Registry** (Section 4)
   - Registry for resolver types
   - Metadata for Admin UI
   - Resolver implementations

4. **Condition Evaluation** (Section 6)
   - `shortfall_exists` condition
   - `request.type == 'external'` condition
   - Simple expression evaluator

5. **Preview vs Actual Workflow** (Section 14)
   - Preview shows all possible steps
   - Actual workflow generated after allocations
   - Dynamic step injection

6. **Senior Approvals** (Section 8)
   - VP/EVP/Dy.CEO/CEO approval based on amount
   - Amount-based matrix matching
   - Account-level resolver

---

## Implementation Plan: Small PRs

### PR 0: Code Cleanup and Refactoring 🧹 (2-3 hours)

**Goal**: Clean up existing code before adding new features

**Priority**: P0 (Must do FIRST)

**Issues Found**:

1. **Hardcoded Step Names** (8 places):
   - `cross_util_workflow_generator.py:260` - "Initiator HOD Approval"
   - `cross_util_workflow_generator.py:287` - "SPG Budget Allocation"
   - `cross_util_workflow_generator.py:313` - "Donor HOD Approvals"
   - Similar in `capex_workflow_resolution_service.py`

2. **Hardcoded Workflow Structure**:
   - `capex_workflow_resolution_service.py:508-560` - 100+ lines of hardcoded workflow
   - Should use `CrossUtilWorkflowGenerator` instead

3. **TODOs Being Implemented**:
   - Line 504: "Make cross-util roles configurable via ApprovalMatrix" - We're doing this!
   - Line 1103: "Cross-util allocations (as donor)" - Already implemented

4. **Duplicate Strings**: Same step names in 4 different files

**Changes**:

**File 1**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`
```python
# BEFORE - Hardcoded
"step_name": "Initiator HOD Approval",

# AFTER - From matrix
"step_name": level_config.get("name", "Approval Step"),
```

**File 2**: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`
```python
# BEFORE - 100+ lines of hardcoded workflow
if proposal.cross_util_type == 'internal':
    steps.append({"id": "cross_util_hod_review", ...})  # Hardcoded

# AFTER - Use generator
workflow_generator = CrossUtilWorkflowGenerator(self.session)
cross_util_steps = await workflow_generator.generate_workflow(...)
steps.extend(cross_util_steps["steps"])
```

**Impact**:
- Remove ~150 lines of hardcoded logic
- Remove ~20 duplicate strings
- Clean foundation for new features

**Testing**:
- All existing tests should pass
- Manual test cross-util flow
- Verify step names come from matrix

**Detailed Document**: `docs/design/CROSS_UTIL_CLEANUP_PR.md`

**Risk**: Low (internal refactoring only)

---

### PR 1: Extend ApprovalLevel TypedDict ⚡ (30 min)

**Goal**: Add new fields to ApprovalLevel type definition

**File**: `core_platform/entities/finance/capex/approval_matrix.py`

**Changes**:
```python
class ApprovalLevel(TypedDict, total=False):
    # Existing fields
    level: int
    business_role_code: str
    sla_hours: int
    can_delegate: bool
    applies_to: Literal["both", "proposal_only", "cross_util_only"]

    # NEW FIELDS (from technical design)
    name: str  # Step name (e.g., "Source HOD Review")
    resolver: str  # "requesting_department", "donor_departments", "account"
    when: str  # "always", "shortfall_exists", "request.type == 'external'"
    approval_requirement: Literal["any", "all"]  # For multiple users with same role

    # Strategy for parallel execution
    strategy: Dict[str, Any]  # {"mode": "parallel", "for_each": "...", "require": "all"}
```

**Testing**: Type checking only, no runtime changes

**Risk**: Low
**Priority**: High (foundation for other PRs)

---

### PR 2: Extend ApprovalConditions TypedDict ⚡ (20 min)

**Goal**: Add workflow_type to conditions for cross-util matrix matching

**File**: `core_platform/entities/finance/capex/approval_matrix.py`

**Changes**:
```python
class ApprovalConditions(TypedDict, total=False):
    # Existing
    amount_min: float
    amount_max: Optional[float]
    is_budgeted: bool
    category: str
    department_id: str
    priority: str

    # NEW
    workflow_type: str  # "cross_utilization" or "proposal"
```

**Testing**: Type checking only

**Risk**: Low
**Priority**: High

---

### PR 3: Create Resolver Registry ⚙️ (2 hours)

**Goal**: Implement resolver registry with metadata for Admin UI

**New File**: `core_platform/services/finance/capex/workflow/resolver_registry.py`

**Implementation**:
```python
from typing import Dict, List, Any, Protocol
from uuid import UUID

class ResolverProtocol(Protocol):
    """Protocol for resolver implementations"""

    async def resolve(
        self,
        context: Dict[str, Any],
        business_role_code: str
    ) -> List[UUID]:
        """Resolve user IDs for this context"""
        ...

class ResolverMetadata:
    """Metadata for resolver (for Admin UI)"""
    code: str
    name: str
    description: str
    context_fields: List[str]  # Required context fields
    example: str

class ResolverRegistry:
    """Registry of all resolvers with metadata"""

    _resolvers: Dict[str, ResolverProtocol] = {}
    _metadata: Dict[str, ResolverMetadata] = {}

    @classmethod
    def register(cls, code: str, resolver: ResolverProtocol, metadata: ResolverMetadata):
        """Register a resolver"""
        cls._resolvers[code] = resolver
        cls._metadata[code] = metadata

    @classmethod
    def get_resolver(cls, code: str) -> ResolverProtocol:
        """Get resolver by code"""
        return cls._resolvers.get(code)

    @classmethod
    def get_metadata(cls, code: str) -> ResolverMetadata:
        """Get resolver metadata"""
        return cls._metadata.get(code)

    @classmethod
    def list_all(cls) -> List[ResolverMetadata]:
        """List all resolver metadata (for Admin UI)"""
        return list(cls._metadata.values())

# Register built-in resolvers
ResolverRegistry.register(
    "requesting_department",
    RequestingDepartmentResolver(),
    ResolverMetadata(
        code="requesting_department",
        name="Requesting Department",
        description="Resolves HOD of the requesting department",
        context_fields=["requesting_department_id"],
        example="Resolves Engineering HOD for Engineering dept request"
    )
)

ResolverRegistry.register(
    "donor_departments",
    DonorDepartmentsResolver(),
    ResolverMetadata(
        code="donor_departments",
        name="Donor Departments",
        description="Resolves HODs of all donor departments",
        context_fields=["allocations"],
        example="Resolves Marketing HOD and Sales HOD for allocations from those depts"
    )
)

ResolverRegistry.register(
    "account",
    AccountResolver(),
    ResolverMetadata(
        code="account",
        name="Account Level",
        description="Resolves account-level role (VP, CEO, etc.)",
        context_fields=["account_id"],
        example="Resolves VP for entire account"
    )
)
```

**New File**: `core_platform/services/finance/capex/workflow/resolvers/__init__.py`

**New Files** (resolver implementations):
- `resolvers/requesting_department_resolver.py`
- `resolvers/donor_departments_resolver.py`
- `resolvers/account_resolver.py`

**API Endpoint**: GET `/api/v1/workflow/resolvers` - List all resolvers for Admin UI

**Testing**:
- Unit tests for each resolver
- Integration test for registry

**Risk**: Low (new code, doesn't affect existing)
**Priority**: High (needed for workflow generation)

---

### PR 4: Implement Condition Evaluator ⚙️ (1.5 hours)

**Goal**: Simple expression evaluator for `when` conditions

**New File**: `core_platform/services/finance/capex/workflow/condition_evaluator.py`

**Implementation**:
```python
from typing import Dict, Any

class ConditionEvaluator:
    """
    Simple condition evaluator for approval matrix.

    Supported expressions:
    - "always" → True
    - "shortfall_exists" → Check if request has shortfall
    - "request.type == 'external'" → Check request type
    - "request.type == 'internal'" → Check request type
    """

    @staticmethod
    def evaluate(condition: str, context: Dict[str, Any]) -> bool:
        """
        Evaluate condition against context.

        Args:
            condition: Condition string (e.g., "shortfall_exists")
            context: Context dict with request data

        Returns:
            True if condition matches
        """
        if condition == "always":
            return True

        if condition == "shortfall_exists":
            request = context.get("request")
            if not request:
                return False
            return request.has_shortfall()

        if condition.startswith("request.type"):
            request = context.get("request")
            if not request:
                return False

            # Parse "request.type == 'external'"
            if "==" in condition:
                _, expected = condition.split("==")
                expected = expected.strip().strip("'\"")
                return request.type == expected

        # Unknown condition → default to False
        return False
```

**Testing**:
- Unit tests for all condition types
- Edge cases (missing context, invalid expressions)

**Risk**: Low
**Priority**: Medium

---

### PR 5: Update CrossUtilWorkflowGenerator for New Fields 🔧 (2 hours)

**Goal**: Use new approval matrix fields in workflow generation

**File**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`

**Changes**:

1. **Use `name` field for step names** (instead of hardcoding):
```python
step = {
    "step_name": level_config.get("name", "Approval Step"),  # Use name from matrix
    "business_role_code": level_config.get("business_role_code"),
    # ...
}
```

2. **Evaluate `when` conditions**:
```python
from .condition_evaluator import ConditionEvaluator

# Check if step should be included
when_condition = level_config.get("when", "always")
if not ConditionEvaluator.evaluate(when_condition, context):
    continue  # Skip this step
```

3. **Use `resolver` field**:
```python
from .resolver_registry import ResolverRegistry

resolver_code = level_config.get("resolver")
if resolver_code:
    resolver = ResolverRegistry.get_resolver(resolver_code)
    approvers = await resolver.resolve(context, business_role_code)
```

4. **Use `approval_requirement` field**:
```python
step = {
    # ...
    "approval_requirement": level_config.get("approval_requirement", "all"),
    # ...
}
```

5. **Use `strategy` field for parallel execution**:
```python
strategy = level_config.get("strategy")
if strategy:
    step["parallel"] = strategy.get("mode") == "parallel"
    step["for_each"] = strategy.get("for_each")
    step["require"] = strategy.get("require", "all")
```

**Testing**:
- Unit tests with various matrix configurations
- Integration test for complete workflow generation

**Risk**: Medium (modifies existing code)
**Priority**: High

---

### PR 6: Add SPG Allocation Support 🚀 (3 hours)

**Goal**: Allow SPG to allocate from any department (EXTERNAL cross-util)

**File**: `core_platform/services/finance/capex/budget/cross_utilization_service.py`

**New Method**:
```python
async def allocate_from_any_department(
    self,
    request_id: UUID,
    account_id: UUID,
    project_allocations: List[Dict[str, Any]],  # Can be from any dept
    allocated_by: UUID,
    allocated_by_role: str = 'spg'  # SPG or initiator HOD
) -> Dict[str, Any]:
    """
    Allocate budget from projects in any department.

    This is used by:
    1. SPG for EXTERNAL cross-utilization
    2. SPG for INTERNAL cross-utilization (shortfall)

    Unlike allocate_from_projects (HOD), this can select from ANY department.
    """
    # Similar to allocate_from_projects but:
    # - No department restriction
    # - Can select from multiple departments
    # - Creates allocations with allocated_by_role = 'spg'

    # Implementation similar to allocate_from_projects
    # But checks projects from all departments
    pass
```

**Changes to Existing**:
- `allocate_from_projects` - Keep for INTERNAL (HOD selects from own dept)
- Add new method for SPG (any department)

**Testing**:
- Unit tests for SPG allocation
- Integration test for EXTERNAL flow

**Risk**: Medium
**Priority**: High (needed for EXTERNAL)

---

### PR 7: Workflow Preview Generation 📋 (2.5 hours)

**Goal**: Generate preview workflow showing all possible steps

**File**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`

**New Method**:
```python
async def generate_preview_workflow(
    self,
    request_id: UUID,
    account_id: UUID
) -> Dict[str, Any]:
    """
    Generate preview workflow showing ALL possible steps.

    Marks steps as:
    - "Always" - Always executes
    - "Conditional" - Executes if condition met (e.g., shortfall exists)
    - "Dynamic" - Steps generated later (donor HODs)

    This is shown to user BEFORE workflow starts.
    """
    request = await self.request_repo.get_by_id(request_id)
    matrix = await self._match_approval_matrix(...)

    preview_steps = []

    for level_config in matrix.approval_levels:
        when_condition = level_config.get("when", "always")

        step = {
            "step_number": level_config.get("level"),
            "step_name": level_config.get("name"),
            "business_role_code": level_config.get("business_role_code"),
            "condition": when_condition,
            "is_conditional": when_condition != "always",
            "is_dynamic": level_config.get("step_type") == "donor_hod",
            # ...
        }

        preview_steps.append(step)

    return {
        "workflow_type": "cross_utilization",
        "request_id": str(request_id),
        "total_steps": len(preview_steps),
        "steps": preview_steps,
        "is_preview": True
    }
```

**API Endpoint**: GET `/api/v1/cross-util/requests/{id}/workflow/preview`

**Testing**:
- Unit tests for preview generation
- Test conditional vs always steps
- Test dynamic step marking

**Risk**: Low (new feature, doesn't affect existing)
**Priority**: Medium

---

### PR 8: Senior Approval Integration 🎯 (2 hours)

**Goal**: Add VP/EVP/Dy.CEO/CEO approval based on amount

**File**: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`

**Enhancement to `_match_approval_matrix`**:
```python
# Already implemented - just need to create matrices with senior approval levels

# Example matrix configuration (in database):
{
  "name": "Cross-Util ₹50L-₹1Cr",
  "conditions": {
    "workflow_type": "cross_utilization",
    "amount_min": 5000000,
    "amount_max": 10000000
  },
  "approval_levels": [
    {"level": 1, "name": "Source HOD", "business_role_code": "HOD", ...},
    {"level": 2, "name": "SPG Allocation", "business_role_code": "SPG", ...},
    {"level": 3, "name": "Donor HODs", "business_role_code": "HOD", ...},
    {"level": 4, "name": "EVP Approval", "business_role_code": "EVP", ...}  # Senior
  ]
}
```

**New Matrices to Create** (via seed script or admin UI):
1. ₹0-₹50L → VP approval
2. ₹50L-₹1Cr → EVP approval
3. ₹1Cr-₹2Cr → Dy.CEO approval
4. >₹2Cr → CEO approval

**Seed Script**: `scripts/seed_cross_util_approval_matrices.py`

**Testing**:
- Test matrix matching by amount
- Test senior approval step generation
- Test account-level resolver

**Risk**: Low (uses existing infrastructure)
**Priority**: Medium

---

### PR 9: EXTERNAL Flow Complete Integration 🌐 (3 hours)

**Goal**: Complete EXTERNAL cross-utilization flow

**Components**:

1. **Request Type Detection**:
```python
# In CrossUtilizationService.create_request
if requesting_department_id == donor_department_ids:
    request_type = "internal"
else:
    request_type = "external"
```

2. **Workflow Generation for EXTERNAL**:
```python
# In CrossUtilWorkflowGenerator
if request.type == "external":
    # SPG allocates (no initiator selection)
    # Donor HODs approve
    # Senior approves
else:
    # INTERNAL flow
```

3. **API Endpoint**: POST `/api/v1/cross-util/requests/{id}/spg-allocate`

**Testing**:
- End-to-end EXTERNAL flow test
- Test SPG allocation from multiple departments
- Test donor HOD approvals
- Test rejection rollback

**Risk**: Medium
**Priority**: High (completes feature)

---

### PR 10: Update API Documentation 📚 (1 hour)

**Goal**: Document all cross-util APIs with examples

**File**: Create `docs/api/CROSS_UTILIZATION_API.md`

**Content**:
- All endpoints with request/response examples
- Workflow state diagram
- Error codes and handling
- Rate limits and permissions

**Testing**: Documentation review

**Risk**: Low
**Priority**: Low (can be done anytime)

---

### PR 11: Admin UI for Resolver Configuration 🎨 (4 hours)

**Goal**: Allow admins to configure approval matrices with resolvers

**Frontend Files**:
- `apps/admin/app/[slug]/(settings)/approval-matrices/components/ResolverSelector.tsx`
- `apps/admin/app/[slug]/(settings)/approval-matrices/components/ConditionBuilder.tsx`
- `apps/admin/app/[slug]/(settings)/approval-matrices/components/StrategyBuilder.tsx`

**Features**:
- Dropdown for resolver selection (uses GET /api/v1/workflow/resolvers)
- Dropdown for condition selection (always, shortfall_exists, etc.)
- Strategy builder (parallel/sequential, require all/any)
- Live preview of approval steps

**Testing**: Manual UI testing

**Risk**: Low (frontend only)
**Priority**: Medium

---

### PR 12: Integration Tests 🧪 (3 hours)

**Goal**: End-to-end integration tests for all flows

**Test File**: `tests/integration/finance/capex/test_cross_utilization_complete_flow.py`

**Test Cases**:
1. INTERNAL - No shortfall
2. INTERNAL - With shortfall (SPG allocates)
3. EXTERNAL - SPG allocates
4. EXTERNAL - Donor HOD rejects (rollback)
5. Senior approval based on amount
6. Preview vs actual workflow comparison

**Testing**: Run all integration tests

**Risk**: Low
**Priority**: High (ensures quality)

---

## Summary

### Total PRs: 13 (including cleanup)

**By Priority**:
- **P0 (Critical - Must Do First)**: PR 0 (Cleanup)
- **P0 (Foundation)**: PR 1, 2, 3, 5 (Type defs, resolvers, generator)
- **P1 (High)**: PR 6, 9, 12 (Core Features)
- **P2 (Medium)**: PR 4, 7, 8, 11 (Enhancements)
- **P3 (Low)**: PR 10 (Documentation)

**By Estimated Time**:
- Quick (< 1 hour): PR 1, 2
- Short (1-2 hours): PR 4, 10
- Medium (2-3 hours): PR 0, 3, 5, 7, 8, 12
- Long (3-4 hours): PR 6, 9, 11

**Total Estimated Time**: ~31 hours (4 days)

---

## Recommended Order

### Day 1: Cleanup FIRST! (3 hours) 🧹
**PR 0 - Code Cleanup and Refactoring** - MUST DO BEFORE ALL OTHERS

### Week 1: Foundation (6 hours)
1. PR 1 - Extend ApprovalLevel TypedDict ⚡
2. PR 2 - Extend ApprovalConditions TypedDict ⚡
3. PR 3 - Create Resolver Registry ⚙️
4. PR 4 - Implement Condition Evaluator ⚙️

### Week 2: Core Features (11 hours)
5. PR 5 - Update CrossUtilWorkflowGenerator 🔧
6. PR 6 - Add SPG Allocation Support 🚀
7. PR 9 - EXTERNAL Flow Complete Integration 🌐

### Week 3: Enhancements (8 hours)
8. PR 7 - Workflow Preview Generation 📋
9. PR 8 - Senior Approval Integration 🎯
10. PR 12 - Integration Tests 🧪

### Week 4: Polish (5 hours)
11. PR 11 - Admin UI for Resolver Configuration 🎨
12. PR 10 - Update API Documentation 📚

---

## Risk Assessment

**Low Risk** (9 PRs): 1, 2, 3, 4, 7, 8, 10, 11, 12
**Medium Risk** (3 PRs): 5, 6, 9

**Mitigation**:
- Comprehensive unit tests for all PRs
- Integration tests before merging medium-risk PRs
- Feature flags for EXTERNAL flow (can be disabled if issues)
- Rollback plan for database changes

---

## Success Criteria

✅ All 13 PRs merged and tested (including cleanup)
✅ INTERNAL and EXTERNAL flows working
✅ Preview workflow accurate
✅ Senior approvals based on amount
✅ Admin UI for configuration
✅ Complete API documentation
✅ Integration tests passing
✅ Zero production bugs

---

**Status**: Ready for Implementation 🚀

**Next Action**: Start with **PR 0 (Code Cleanup)** 🧹

### PR 0 Quick Start:
1. Open: `core_platform/services/finance/capex/workflow/cross_util_workflow_generator.py`
2. Replace `"step_name": "Initiator HOD Approval"` → `"step_name": level_config.get("name", "Approval Step")`
3. Apply to all 4 step generator methods
4. Open: `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`
5. Replace hardcoded workflow with `CrossUtilWorkflowGenerator` call
6. Remove TODO comments
7. Run tests
8. Create PR

**Then**: PR 1 (Extend ApprovalLevel TypedDict)
