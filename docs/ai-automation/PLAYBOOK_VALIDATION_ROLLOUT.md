# Playbook Validation Rollout Plan

**Date:** October 27, 2025
**Status:** ✅ Validator Created, 🔄 Rollout In Progress

---

## ✅ Completed

### 1. PlaybookValidator Created
**File:** `api_gateway/validators/playbook_validator.py`

**Features:**
- ✅ Validate by UUID (`validate_playbook()`)
- ✅ Validate by code (`validate_playbook_by_code()`)
- ✅ Account ownership check
- ✅ Status validation (active/custom)
- ✅ Comprehensive error messages (404, 403, 400)
- ✅ Structured logging

### 2. Applied to AOP Upload
**File:** `api_gateway/routers/finance/capex/aop.py`

**Endpoint:** `POST /aop/upload`
- ✅ playbook_id is **required** Form parameter
- ✅ Uses `validate_playbook()` for validation
- ✅ Passes playbook_id through to service layer
- ✅ Every AOPProject gets playbook_id set

---

## 🔄 Rollout Plan

### Phase 1: Critical Endpoints (Require playbook_id)

These endpoints **create or modify** entities that MUST have playbook_id:

#### 1. ✅ AOP Upload
- **Status:** DONE
- **File:** `api_gateway/routers/finance/capex/aop.py`
- **Endpoint:** `POST /aop/upload`

#### 2. ⏳ Proposal Create
- **Status:** TODO
- **File:** `api_gateway/routers/finance/capex/proposal.py`
- **Endpoint:** `POST /proposals`
- **Changes Needed:**
  - Add `playbook_id: UUID = Body(...)` to request
  - Validate using `validate_playbook()`
  - Pass to `ProposalService.create_proposal()`
  - Update `CapExProposal` entity creation

#### 3. ⏳ Proposal Update
- **Status:** TODO
- **File:** `api_gateway/routers/finance/capex/proposal.py`
- **Endpoint:** `PUT /proposals/{proposal_id}`
- **Changes Needed:**
  - Validate existing proposal's playbook_id hasn't changed (or allow update with validation)

#### 4. ⏳ Cross-Utilization Request Create
- **Status:** TODO
- **File:** `api_gateway/routers/finance/cross_utilization.py`
- **Endpoint:** `POST /cross-utilization/requests`
- **Changes Needed:**
  - Add `playbook_id` parameter
  - Validate using `validate_playbook()`
  - Pass to service

---

### Phase 2: Query Endpoints (Optional playbook_id filter)

These endpoints **query** entities and can filter by playbook_id:

#### 1. ⏳ Approval Thresholds List
- **Status:** Needs Validation
- **File:** `api_gateway/routers/finance/approval_threshold.py`
- **Endpoint:** `GET /approval-thresholds`
- **Current:** `playbook_id: Optional[UUID] = Query(None)`
- **Changes Needed:**
  - If playbook_id provided, validate it
  - Use `validate_playbook()` only when playbook_id is not None

#### 2. ⏳ Approval Matrix List
- **Status:** Needs Validation
- **File:** `api_gateway/routers/finance/approval_matrix.py`
- **Endpoint:** `GET /approval-matrices`
- **Current:** `playbook_id: Optional[UUID] = Query(None, description="Playbook ID filter")`
- **Changes Needed:**
  - If playbook_id provided, validate it

#### 3. ⏳ AOP Projects List
- **Status:** Needs Enhancement
- **File:** `api_gateway/routers/finance/capex/aop.py`
- **Endpoint:** `GET /aop/projects`
- **Changes Needed:**
  - Add optional `playbook_id` filter
  - Validate if provided

#### 4. ⏳ Proposals List
- **Status:** Needs Enhancement
- **File:** `api_gateway/routers/finance/capex/proposal.py`
- **Endpoint:** `GET /proposals`
- **Changes Needed:**
  - Add optional `playbook_id` filter
  - Validate if provided

---

### Phase 3: Workflow Endpoints

#### 1. ⏳ Workflow Execution
- **Status:** TODO
- **File:** `api_gateway/routers/workflow/execution.py`
- **Endpoint:** `POST /workflows/execute`
- **Changes Needed:**
  - Validate playbook_id from workflow definition
  - Ensure workflow belongs to correct playbook

#### 2. ⏳ Workflow Template Create
- **Status:** TODO
- **File:** TBD
- **Changes Needed:**
  - Link workflow templates to playbooks
  - Validate playbook_id

---

## 📋 Implementation Checklist

### For Each Endpoint:

#### If playbook_id is REQUIRED:
```python
from api_gateway.validators.playbook_validator import validate_playbook

@router.post("/entity")
async def create_entity(
    playbook_id: UUID = Body(..., description="Playbook ID (required)"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    # Validate playbook
    playbook = await validate_playbook(
        playbook_id=playbook_id,
        account_id=current_user.account_id,
        session=session,
        require_active=True
    )

    # Use playbook in service call
    result = await service.create_entity(
        ...
        playbook_id=playbook_id
    )
```

#### If playbook_id is OPTIONAL (filter):
```python
from api_gateway.validators.playbook_validator import validate_playbook

@router.get("/entities")
async def list_entities(
    playbook_id: Optional[UUID] = Query(None, description="Playbook filter"),
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    # Validate only if provided
    if playbook_id:
        playbook = await validate_playbook(
            playbook_id=playbook_id,
            account_id=current_user.account_id,
            session=session,
            require_active=False  # Allow filtering by inactive playbooks
        )

    # Query with optional filter
    result = await service.list_entities(
        account_id=current_user.account_id,
        playbook_id=playbook_id  # Can be None
    )
```

---

## 🎯 Priority Order

### High Priority (Do Now)
1. ✅ AOP Upload - DONE
2. ⏳ Proposal Create - Critical for workflow
3. ⏳ Cross-Util Request Create - Critical for workflow

### Medium Priority (Do Next)
4. ⏳ Approval Thresholds List - Optional filter
5. ⏳ Approval Matrix List - Optional filter
6. ⏳ Proposal Update - Prevent playbook changes

### Low Priority (Future)
7. ⏳ Workflow execution validation
8. ⏳ Add playbook_id filters to all list endpoints

---

## 🚀 Benefits After Full Rollout

### 1. **Data Integrity**
- ✅ No orphan entities without playbook context
- ✅ All entities traceable to a playbook
- ✅ Clear audit trail

### 2. **Multi-Playbook Support**
- ✅ Users can have multiple playbook instances
- ✅ Each instance isolated by playbook_id
- ✅ Example: "CapExIQ (Real Estate)" vs "CapExIQ (IT)"

### 3. **Marketplace Ready**
- ✅ Custom playbooks can coexist with native
- ✅ Version tracking per playbook
- ✅ Clear ownership (account_id + playbook_id)

### 4. **Security**
- ✅ Consistent account ownership validation
- ✅ No cross-account playbook access
- ✅ Status-based access control (active/inactive)

### 5. **Error Messages**
- ✅ Consistent error responses (404, 403, 400)
- ✅ Clear, actionable messages
- ✅ Structured logging for debugging

---

## 📝 Next Steps

**Immediate (Today):**
1. Apply validator to Proposal Create endpoint
2. Apply validator to Cross-Util Create endpoint
3. Test full workflow: AOP Upload → Proposal Create → Workflow Execute

**Short-term (This Week):**
1. Add optional playbook_id filters to list endpoints
2. Update frontend to pass playbook_id
3. Test multi-playbook scenarios

**Long-term (Future):**
1. Workflow validation integration
2. Playbook migration tools (version upgrades)
3. Marketplace playbook installation flow

---

## ✅ Success Criteria

**Validation is complete when:**
1. ✅ All entity creation endpoints require playbook_id
2. ✅ All endpoints use `PlaybookValidator`
3. ✅ No inline validation code (DRY)
4. ✅ Consistent error messages across all endpoints
5. ✅ Full test coverage (unit + integration)
6. ✅ Frontend sends playbook_id from context
7. ✅ Documentation updated

---

**Current Status:** 1/7 endpoints complete (14%)
**Next Target:** Proposal Create endpoint
**ETA:** 2-3 hours for Phase 1 completion

