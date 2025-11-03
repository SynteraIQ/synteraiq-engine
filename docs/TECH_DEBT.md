# Technical Debt Register

> **Last Updated:** November 2, 2025
> **Purpose:** Track technical debt, workarounds, and areas requiring refactoring or improvement

---

## 🔴 Critical (Fix Before Production)

### 1. HTTP Status Code Mismatch (Frontend/Backend)

**Status:** ⚠️ Workaround Applied
**Priority:** High
**Impact:** API responses inconsistent, potential frontend errors

**Issue:**
- Backend POST endpoints return `200 OK` instead of `201 Created`
- Frontend hardcodes `status === 200` checks
- RESTful best practice violated (POST should return 201)

**Current Workaround:**
- `api_gateway/routers/core/role.py` changed from `status_code=201` to default `200`
- All other POST endpoints return `200` to match frontend

**Root Cause:**
```typescript
// Frontend (problematic pattern)
if (response.status === 200) {
  // Success
} else {
  // Error
}
```

**Proper Fix:**
```typescript
// Frontend should check 2xx range
if (response.status >= 200 && response.status < 300) {
  // Success (200, 201, 204, etc.)
}
```

**Backend Fix Required:**
- Update all POST endpoints to return `201 Created`
- Update all PUT endpoints to return `200 OK` or `204 No Content`
- Update all DELETE endpoints to return `204 No Content`

**Files Affected:**
- `api_gateway/routers/core/role.py` (already fixed to 200)
- All POST endpoints across routers (~35 files)

**Estimated Effort:** 4 hours (2h backend + 2h frontend testing)

---

### 2. SQLAlchemy Async Lazy Loading Workarounds

**Status:** ⚠️ Workaround Applied
**Priority:** High
**Impact:** Potential `MissingGreenlet` errors, performance concerns

**Issue:**
- SQLAlchemy lazy loading relationships in async context causes `greenlet_spawn` errors
- Workaround uses inspection API to check if relationships are loaded

**Current Workaround:**
```python
# core_platform/services/finance/capex/proposal/proposal_service.py
from sqlalchemy import inspect as sa_inspect

insp = sa_inspect(proposal)
if 'attachments' not in insp.unloaded:
    count = len(proposal.attachments) if proposal.attachments else 0
else:
    count = 0
```

**Proper Fix:**
- Use eager loading with `selectinload()` or `joinedload()` in queries
- Explicitly load relationships when needed
- Refactor services to use repository methods that handle loading

**Files Affected:**
- `core_platform/services/finance/capex/proposal/proposal_service.py` (`_enrich_proposals_batch`)
- Potentially other services with relationship access

**Estimated Effort:** 8 hours (audit all services, refactor queries)

---

## 🟡 High Priority (Fix Soon)

### 3. Pydantic Serialization of SQLAlchemy Entities

**Status:** ⚠️ Workaround Applied
**Priority:** High
**Impact:** Serialization errors, potential runtime failures

**Issue:**
- Services returning raw SQLAlchemy entities cause `PydanticSerializationError`
- Workaround: Manual conversion to dictionaries before returning

**Current Workaround:**
```python
# core_platform/services/workflow/execution/query_service.py
workflow_run_dict = {
    'id': str(workflow_run.id),
    'status': workflow_run.status,
    # ... manual mapping ...
}
```

**Proper Fix:**
- Use Pydantic models for all service return types
- Implement mapper pattern consistently (Entity → Contract)
- Avoid returning raw entities from services

**Files Affected:**
- `core_platform/services/workflow/execution/query_service.py`
- Potentially other services returning entities

**Estimated Effort:** 6 hours (audit services, add mappers)

---

### 4. Missing Search/Filter Metadata API

**Status:** 📋 Planned but Not Implemented
**Priority:** Medium-High
**Impact:** UI cannot dynamically build search/filter interfaces

**Issue:**
- Frontend needs metadata to know what fields are searchable/filterable
- Current implementation: Hardcoded in frontend
- No generic solution across routers

**Documentation:**
- `docs/SEARCH_FILTER_METADATA_DESIGN.md` (deleted, needs recreation)
- Design documented but not implemented

**Proper Implementation:**
- Create `/metadata` endpoint per resource
- Return JSON schema with searchable/filterable fields
- Frontend uses metadata to build dynamic UI

**Estimated Effort:** 16 hours (8h backend + 8h frontend)

---

### 5. Infinite Scrolling Not Implemented

**Status:** 📋 Planned but Not Implemented
**Priority:** Medium
**Impact:** Large datasets require pagination clicks, poor UX

**Issue:**
- Current pagination: Page-based (1, 2, 3...)
- Modern UX expects infinite scroll or cursor-based pagination

**Documentation:**
- `docs/INFINITE_SCROLLING_GUIDE.md` (deleted, needs recreation)
- Design documented but not implemented

**Proper Implementation:**
- Add cursor-based pagination (`after_id`, `before_id`)
- Frontend implements infinite scroll
- Backward compatible with page-based pagination

**Estimated Effort:** 12 hours (6h backend + 6h frontend)

---

### 6. Audit Trail Error Handling

**Status:** ✅ Non-blocking but Needs Improvement
**Priority:** Medium
**Impact:** Audit trails may silently fail

**Issue:**
- Audit trail calls wrapped in `try-except` to prevent blocking
- Errors logged but not surfaced
- No retry mechanism or dead-letter queue

**Current Implementation:**
```python
try:
    await self._create_proposal_creation_audit_trail(...)
except Exception as e:
    logger.warning(f"Audit trail failed (proposal still created): {e}")
```

**Proper Fix:**
- Use background task queue (Celery, RQ, or async task)
- Implement retry logic with exponential backoff
- Dead-letter queue for failed audit trails
- Monitoring/alerting for audit trail failures

**Estimated Effort:** 10 hours (task queue setup + retry logic)

---

## 🟢 Medium Priority (Improvements)

### 7. Service Layer Mixin Pattern

**Status:** ✅ Implemented but Could Be Standardized
**Priority:** Low-Medium
**Impact:** Code organization, maintainability

**Issue:**
- Mixins added (`UserFetchMixin`, `DepartmentFetchMixin`, etc.)
- Pattern not consistently applied across all services
- Some services still duplicate enrichment logic

**Current State:**
- `core_platform/services/finance/capex/proposal/proposal_service.py` uses mixins
- Other services may not use mixins consistently

**Proper Fix:**
- Audit all services for enrichment patterns
- Extract common enrichment to mixins
- Create base service with common mixins

**Files to Review:**
- All services under `core_platform/services/finance/capex/`
- Services under `core_platform/services/workflow/`

**Estimated Effort:** 8 hours (refactoring + testing)

---

### 8. Workflow Auto-Generation Complexity

**Status:** ✅ Working but Complex
**Priority:** Low-Medium
**Impact:** Maintainability, debugging difficulty

**Issue:**
- Workflow generation logic in `WorkflowSubmissionService._create_workflow_from_approval_matrix`
- Coupled with `CapExWorkflowResolutionService`
- Complex nested logic (step_groups, flat steps)

**Current Implementation:**
- Dynamic workflow creation based on approval matrices
- Handles both flat and nested step structures

**Proper Fix:**
- Extract workflow definition builder to separate service
- Simplify step extraction logic
- Add comprehensive unit tests
- Consider workflow template system (if needed)

**Files Affected:**
- `core_platform/services/finance/capex/workflow/workflow_submission_service.py`
- `core_platform/services/finance/capex/workflow/capex_workflow_resolution_service.py`

**Estimated Effort:** 12 hours (refactoring + tests)

---

### 9. Currency Storage and Display Confusion

**Status:** ⚠️ Misleading Documentation
**Priority:** Low
**Impact:** Developer confusion, potential bugs

**Issue:**
- API contract says `"Budget Requested amount (in Lacs by default)"` but stores absolute rupees
- `currency: "Lacs"` is just a display label, not storage unit
- Approval matrix uses absolute values (5L = 500000 rupees)
- Developers may incorrectly enter/compare values

**Current Implementation:**
```python
# Proposal entity stores absolute rupees
amount = Column(DECIMAL(15, 2))  # 500000.00 = 5 lakhs

# API contract misleading
amount: Decimal = Field(
    ...,
    description="Budget Requested amount (in Lacs by default)",  # ← Wrong!
    example=500000.00  # Absolute rupees
)

# Approval matrix uses absolute values
"conditions": {"amount_min": 500001, "amount_max": 1000000}  # 5-10L
```

**Proper Fix:**
- Update API contract documentation to clarify storage is in absolute rupees
- Add validation comments explaining conversion
- Consider storing both display unit and absolute value
- Standardize currency handling across all modules

**Files Affected:**
- `api_gateway/contracts/v1/finance/capex/proposal.py` (documentation)
- `api_gateway/contracts/v1/finance/capex/approval_matrix.py` (documentation)
- `core_platform/entities/finance/capex/capex_proposal.py` (comments)

**Estimated Effort:** 2 hours (documentation + validation)

---

### 10. Missing Comprehensive Error Types

**Status:** 📋 Partial Implementation
**Priority:** Low
**Impact:** Error handling inconsistencies

**Issue:**
- Some endpoints return generic `500 Internal Server Error` for validation errors
- Fixed for `DELETE /proposals/{id}` (now returns `400` for invalid status)
- Other endpoints may need similar fixes

**Proper Fix:**
- Map `BusinessException` error codes to proper HTTP status codes
- Standardize error response format
- Document error codes per endpoint

**Estimated Effort:** 6 hours (error mapping + documentation)

---

## 📋 Low Priority (Nice to Have)

### 11. Search/List Endpoint Consolidation

**Status:** ✅ Partially Complete  
**Priority:** Low  
**Impact:** API consistency, reduced endpoint complexity

**Issue:**
- Some routers still have separate `/search` and list endpoints
- CapEx routers consolidated (proposal, approval)
- Other modules may still have duplicate endpoints
- Inconsistent query parameter naming across modules

**Completed:**
- ✅ CapEx proposal: Consolidated search into GET with filters
- ✅ CapEx approval: Removed separate search service
- ✅ Pagination standardized via `pagination_helper.py`
- ✅ All CapEx routers use consistent pagination

**Pattern (Correct):**
```python
@router.get("")  # Single endpoint for list + search
async def list_proposals(
    page: int = 1,
    page_size: int = 100,
    status: Optional[str] = None,        # Filter
    department_id: Optional[UUID] = None, # Filter
    search: Optional[str] = None,         # Search term
    sort_by: str = "created_at",
    sort_order: str = "desc",
):
    # Returns paginated response with filters_applied metadata
```

**Anti-Pattern (Deprecated):**
```python
@router.get("")           # List endpoint
@router.post("/search")   # Separate search endpoint (❌ deprecated)
@router.get("/search/metadata")  # Metadata endpoint (❌ duplicate)
```

**Remaining Work:**
- Audit non-CapEx routers for duplicate endpoints
- Knowledge module (`review.py`, `search.py`) may have separate endpoints
- Workflow module (`definition.py`, `execution.py`) may have inconsistencies

**Files to Review:**
- `api_gateway/routers/knowledge/` (review, search)
- `api_gateway/routers/workflow/` (definition, execution)
- `api_gateway/routers/core/` (may have inconsistencies)

**Estimated Effort:** 6 hours (audit + consolidation + testing)

---

### 12. Pagination Compliance Validation

**Status:** ✅ Script Created  
**Priority:** Low  
**Impact:** Prevents regression, enforces standards

**Issue:**
- Pagination standardized but no automated checks
- New endpoints may not follow the pattern
- Manual validation required

**Completed:**
- ✅ Created `scripts/validate_pagination_compliance.py`
- ✅ Checks for `pagination_helper` imports
- ✅ All current routers passing validation

**Script Output:**
```
✅ All routers use pagination_helper!

Compliant routers (15):
  ✅ capex/aop.py
  ✅ capex/approval.py
  ✅ capex/approval_matrix.py
  ✅ capex/attachment.py
  ✅ capex/proposal.py
  ✅ core/account.py
  ✅ core/department.py
  ... and 8 more
```

**Proper Fix:**
- Add to CI/CD pipeline (pre-commit or GitHub Actions)
- Fail builds if pagination pattern violated
- Add to code review checklist

**Files:**
- `scripts/validate_pagination_compliance.py` (validator)
- `.github/workflows/pagination-check.yml` (CI integration - not created yet)

**Estimated Effort:** 2 hours (CI integration)

---

### 13. Documentation Cleanup

**Status:** ✅ Partial Cleanup Done
**Priority:** Low
**Impact:** Developer experience

**Completed:**
- Removed 44 obsolete markdown files
- Organized docs into categories (ai-governance, ai-automation, etc.)

**Remaining:**
- Review remaining docs for accuracy
- Add architecture diagrams
- Improve API documentation

**Estimated Effort:** 4 hours

---

### 14. Test Coverage

**Status:** 📋 Needs Improvement
**Priority:** Low-Medium
**Impact:** Regression risk

**Issue:**
- E2E testing checklist created (`E2E_TESTING_CHECKLIST.md`)
- Unit tests may be missing for refactored services
- Integration tests needed for critical flows

**Proper Fix:**
- Add unit tests for all service methods
- Add integration tests for critical flows
- Add E2E tests for user journeys

**Estimated Effort:** 20+ hours (ongoing)

---

## 🔧 Refactoring Opportunities

### 15. Router Standardization

**Status:** ✅ Pagination standardized
**Priority:** Low
**Impact:** Code consistency

**Completed:**
- ✅ All routers use `pagination_helper.py`
- ✅ Standardized pagination response format

**Remaining:**
- Error handling could be more consistent
- Response format could be more uniform
- OpenAPI documentation could be enhanced

**Estimated Effort:** 8 hours

---

### 16. Repository Pattern Consistency

**Status:** ✅ Most repositories follow pattern
**Priority:** Low
**Impact:** Maintainability

**Current State:**
- Most repositories properly abstract database access
- Some may still have direct SQL queries

**Proper Fix:**
- Audit repositories for direct SQL
- Ensure all queries go through repositories
- Standardize repository interface

**Estimated Effort:** 6 hours (audit + refactor)

---

## 📊 Summary Statistics

| Priority | Count | Total Effort |
|----------|-------|--------------|
| 🔴 Critical | 2 | ~12 hours |
| 🟡 High | 4 | ~44 hours |
| 🟢 Medium | 5 | ~42 hours |
| 📋 Low | 5 | ~42 hours |
| **Total** | **16** | **~140 hours** |

---

## 🎯 Recommended Fix Order

1. **HTTP Status Code Fix** (Critical, 4h) - Blocks proper REST API
2. **SQLAlchemy Async Loading** (Critical, 8h) - Prevents runtime errors
3. **Pydantic Serialization** (High, 6h) - Prevents serialization errors
4. **Search/Filter Metadata** (High, 16h) - Enhances UX significantly
5. **Audit Trail Improvements** (Medium, 10h) - Important for compliance
6. **Infinite Scrolling** (Medium, 12h) - Modern UX expectation
7. **Workflow Complexity** (Medium, 12h) - Maintainability
8. **Service Mixins** (Medium, 8h) - Code organization
9. **Error Types** (Medium, 6h) - Better error handling
10. **Test Coverage** (Low, ongoing) - Quality assurance

---

## 📝 Notes

- **Demo Considerations:** HTTP status code workaround applied for immediate demo compatibility
- **Architecture:** Most critical architectural issues addressed (direct DB access, service layering)
- **Performance:** No immediate performance concerns identified
- **Security:** No security-related tech debt identified

---

## 🔄 Review Process

- **Weekly Review:** Update status, add new items, prioritize
- **Sprint Planning:** Include tech debt items in sprint backlog
- **Before Production:** Address all 🔴 Critical items
- **Quarterly:** Review and deprioritize old items

---

**Last Reviewed:** November 2, 2025
**Next Review:** November 9, 2025
