# CapEx Proposal Flow - End-to-End Review

**Status:** Architecture & Logic Review  
**Purpose:** Identify missing pieces, violations, and improvements

---

## 🔍 Current Flow Analysis

### 1. Create Proposal (Save as Draft)

**Endpoint:** `POST /api/v1/finance/capex/proposals`

**Current Implementation:**
```python
@router.post("")
async def create_proposal(
    data: str = Form(...),  # JSON string
    playbook_id: str = Form(...),
    files: List[UploadFile] = File(default=[]),
    ...
):
    # ✅ GOOD: Uses ServiceHandler
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="create_proposal_data",
        data=validated_data
    )
    
    # ✅ GOOD: File uploads handled separately
    # ✅ GOOD: Transaction managed by ServiceHandler
    # ✅ GOOD: Proper error handling
```

**Issues Found:**
1. ❌ **Missing Audit Trail** - No CapExBudgetMovement for proposal creation
2. ⚠️ **Incomplete Logging** - Basic logging, not verbose enough
3. ❌ **No Budget Reservation** - Should reserve budget on create if amount specified
4. ⚠️ **Cross-util not handled** - Should save cross_util_initiator_selections on create

**Recommendations:**

```python
# ADD TO CapExProposalService.create_proposal_data():

async def create_proposal_data(self, data: Dict) -> Dict:
    # ... existing creation logic ...
    
    # 🆕 ADD: Create audit trail
    movement = CapExBudgetMovement(
        id=uuid4(),
        proposal_id=proposal.id,
        movement_type='create',
        from_entity_type=None,
        to_entity_type='CapExProposal',
        to_entity_id=proposal.id,
        amount=proposal.amount,
        before_allocated=Decimal(0),
        after_allocated=Decimal(0),  # Not allocated yet, just created
        performed_by=data['created_by'],
        reason="Proposal created as draft",
        context={
            "proposal_no": proposal.proposal_no,
            "category": proposal.category,
            "cross_util_type": proposal.cross_util_type
        }
    )
    self.session.add(movement)
    
    # 🆕 ADD: Verbose logging
    logger.info(
        f"═══════════════════════════════════════════════════════════\n"
        f"📝 PROPOSAL CREATED\n"
        f"═══════════════════════════════════════════════════════════\n"
        f"Proposal ID: {proposal.id}\n"
        f"Proposal No: {proposal.proposal_no}\n"
        f"Amount: ₹{proposal.amount:,.2f}\n"
        f"Department: {proposal.department_id}\n"
        f"Cross-Util Type: {proposal.cross_util_type or 'None'}\n"
        f"Created By: {data['created_by']}\n"
        f"═══════════════════════════════════════════════════════════"
    )
    
    # 🆕 OPTIONAL: Reserve budget if internal cross-util with selections
    if proposal.cross_util_type == 'internal' and data.get('cross_util_initiator_selections'):
        logger.info("  💰 Reserving budget from selected projects...")
        # Call budget tracking service to reserve
        # This ensures budget is held even before submission
    
    return result
```

---

### 2. Submit Proposal

**Endpoint:** `POST /api/v1/finance/capex/proposals/{proposal_id}/submit`

**Current Implementation:**

```python
@router.post("/{proposal_id}/submit")
async def submit_proposal(
    proposal_id: UUID,
    submission_data: Dict[str, Any] = Body({}),
    ...
):
    # Step 1: Update status
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="update_proposal_status",
        proposal_id=proposal_id,
        status="pending_approval"
    )
    
    # Step 2: Handle cross-util (internal/external)
    if proposal.cross_util_type == 'internal':
        # Create CrossUtilizationRequest
        # Create allocations from initiator selections
        # Reserve budget
    elif proposal.cross_util_type == 'external':
        # Create CrossUtilizationRequest with shortfall
    
    # Step 3: Resolve workflow
    workflow_def = await resolution_service.resolve_workflow_for_proposal(proposal)
    
    # Step 4: Execute workflow
    workflow_result = await executor.execute_workflow(...)
```

**Issues Found:**

1. ❌ **CRITICAL: Router doing database operations**
   ```python
   # Line 838-839 - VIOLATION!
   from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
   proposal_repo = CapExProposalRepository(session)
   proposal = await proposal_repo.get_by_id(proposal_id)
   ```
   **Fix:** Move to service layer!

2. ❌ **CRITICAL: Router doing business logic**
   ```python
   # Lines 888-1052 - HUGE violation!
   # Router creating CrossUtilizationRequest, allocations, etc.
   ```
   **Fix:** All this should be in `CapExProposalService.submit_proposal()`!

3. ❌ **Missing Audit Trail** - No CapExBudgetMovement for submission

4. ❌ **Incomplete transaction** - Multiple commits happening

5. ⚠️ **Logging is good** but inconsistent format

**MAJOR REFACTORING NEEDED:**

```python
# ✅ CORRECT ROUTER:
@router.post("/{proposal_id}/submit")
async def submit_proposal(
    proposal_id: UUID,
    submission_data: Dict[str, Any] = Body({}),
    _: bool = Depends(PermissionChecker("capex.proposal.submit")),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Submit a proposal for approval workflow.
    
    Note: Service layer handles ALL business logic.
    """
    handler = ServiceHandler(session, current_user)
    
    # ONLY call service
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="submit_proposal",
        proposal_id=proposal_id,
        submission_data=submission_data,
        submitted_by=current_user.id
    )
    
    if not service_result.success:
        handler.error_response(
            message=service_result.message,
            code=service_result.errors[0] if service_result.errors else "SUBMIT_ERROR"
        )
    
    return handler.success_response(
        data=service_result.data,
        message="Proposal submitted for approval"
    )


# ✅ CORRECT SERVICE:
class CapExProposalService:
    async def submit_proposal(
        self,
        proposal_id: UUID,
        submission_data: Dict[str, Any],
        submitted_by: UUID
    ) -> Dict[str, Any]:
        """
        Submit proposal for approval.
        
        Handles:
        1. Status update
        2. Cross-util request creation
        3. Budget reservation
        4. Workflow resolution
        5. Workflow execution
        6. Audit trail
        """
        # Get proposal
        proposal = await self.proposal_repo.get_by_id(proposal_id)
        if not proposal:
            raise ResourceNotFoundException("Proposal not found")
        
        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"📤 SUBMITTING PROPOSAL\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Proposal ID: {proposal_id}\n"
            f"Proposal No: {proposal.proposal_no}\n"
            f"Amount: ₹{proposal.amount:,.2f}\n"
            f"Cross-Util: {proposal.cross_util_type or 'None'}\n"
            f"Submitted By: {submitted_by}\n"
            f"═══════════════════════════════════════════════════════════"
        )
        
        # Update status
        proposal.status = 'pending_approval'
        proposal.submitted_by = submitted_by
        proposal.submitted_at = datetime.utcnow()
        
        # Handle cross-util
        cross_util_request_id = None
        if proposal.cross_util_type in ['internal', 'external']:
            cross_util_request_id = await self._handle_cross_util_submission(
                proposal=proposal,
                submission_data=submission_data,
                submitted_by=submitted_by
            )
        
        # Resolve workflow
        workflow_id = await self._resolve_and_create_workflow(
            proposal=proposal,
            cross_util_request_id=cross_util_request_id
        )
        
        # Execute workflow
        workflow_run_id = await self._execute_workflow(
            proposal=proposal,
            workflow_id=workflow_id,
            submission_data=submission_data,
            submitted_by=submitted_by
        )
        
        # Create audit trail
        await self._create_submission_audit_trail(
            proposal=proposal,
            submitted_by=submitted_by,
            workflow_run_id=workflow_run_id,
            cross_util_request_id=cross_util_request_id
        )
        
        logger.info(
            f"✅ PROPOSAL SUBMITTED SUCCESSFULLY\n"
            f"   Workflow Run ID: {workflow_run_id}\n"
            f"   Cross-Util Request: {cross_util_request_id or 'None'}"
        )
        
        return {
            "proposal_id": str(proposal_id),
            "workflow_run_id": workflow_run_id,
            "cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None,
            "status": proposal.status
        }
    
    async def _handle_cross_util_submission(
        self,
        proposal,
        submission_data,
        submitted_by
    ) -> Optional[UUID]:
        """Handle cross-util request creation and allocation."""
        logger.info("  🔄 Handling cross-utilization...")
        
        # Calculate shortfall
        budget_checker = BudgetCheckHelper(self.session)
        budget_status = await budget_checker.check_proposal_budget(proposal.id)
        
        # Create cross-util request
        cross_util_service = CrossUtilizationService(self.session)
        request = await cross_util_service.create_request(
            account_id=proposal.account_id,
            workspace_id=proposal.workspace_id,
            playbook_id=proposal.playbook_id,
            triggering_entity_type='CapExProposal',
            triggering_entity_id=proposal.id,
            requesting_entity_type='Department',
            requesting_entity_id=proposal.department_id,
            request_type=proposal.cross_util_type,
            requested_amount=budget_status.shortfall,
            justification=f"Cross-utilization for {proposal.proposal_no}",
            initiated_by=submitted_by
        )
        
        # For internal, create allocations
        if proposal.cross_util_type == 'internal':
            selections = submission_data.get('cross_util_initiator_selections', [])
            if selections:
                project_allocations = [
                    {
                        'aop_project_id': sel['project_id'],
                        'allocated_amount': sel['amount']
                    }
                    for sel in selections
                ]
                await cross_util_service.allocate_from_projects(
                    request_id=request.id,
                    account_id=proposal.account_id,
                    project_allocations=project_allocations,
                    allocated_by=submitted_by
                )
        
        return request.id
    
    async def _create_submission_audit_trail(
        self,
        proposal,
        submitted_by,
        workflow_run_id,
        cross_util_request_id
    ):
        """Create audit trail for proposal submission."""
        movement = CapExBudgetMovement(
            id=uuid4(),
            proposal_id=proposal.id,
            movement_type='submit',
            from_entity_type='CapExProposal',
            from_entity_id=proposal.id,
            to_entity_type='Workflow',
            to_entity_id=workflow_run_id,
            amount=proposal.amount,
            before_allocated=Decimal(0),
            after_allocated=Decimal(0),  # Not yet allocated
            cross_util_request_id=cross_util_request_id,
            performed_by=submitted_by,
            reason="Proposal submitted for approval",
            context={
                "proposal_no": proposal.proposal_no,
                "workflow_run_id": str(workflow_run_id),
                "cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None,
                "status": proposal.status
            }
        )
        self.session.add(movement)
```

---

## 🚨 Critical Issues Summary

### Architectural Violations

1. **Router doing DB queries** (Line 838-839)
   - ❌ `proposal_repo = CapExProposalRepository(session)`
   - ❌ `proposal = await proposal_repo.get_by_id(proposal_id)`
   - **Fix:** Move to service layer

2. **Router doing business logic** (Lines 888-1052)
   - ❌ Creating CrossUtilizationRequest
   - ❌ Creating allocations
   - ❌ Resolving workflows
   - ❌ Executing workflows
   - **Fix:** ALL move to `CapExProposalService.submit_proposal()`

3. **Multiple transactions** (Lines 941, 1048, 1199)
   - ❌ `await session.flush()` multiple times
   - ❌ `await session.commit()` at end
   - **Fix:** ServiceHandler manages single transaction

### Missing Features

1. **No audit trail for proposal creation**
   - Need: CapExBudgetMovement on create

2. **No audit trail for proposal submission**
   - Need: CapExBudgetMovement on submit

3. **Incomplete logging**
   - Some verbose, some basic
   - Need: Consistent box-style logging everywhere

4. **No budget reservation on draft create**
   - Should reserve on create if internal + selections provided
   - Currently only reserves on submit

---

## ✅ What's Working Well

1. ✅ ServiceHandler usage in create endpoint
2. ✅ Permission checks on all endpoints
3. ✅ File upload handling
4. ✅ Cross-util detection and handling
5. ✅ Workflow resolution logic
6. ✅ Some verbose logging exists

---

## 📋 Action Items (Priority Order)

### CRITICAL - Must Fix Before Weekend

1. **Refactor submit_proposal endpoint** (2-3 hours)
   - Move all business logic to `CapExProposalService.submit_proposal()`
   - Router should ONLY call service via ServiceHandler
   - Remove all DB queries from router
   - Remove session.flush/commit from router

2. **Add audit trail** (1 hour)
   - CapExBudgetMovement on create
   - CapExBudgetMovement on submit
   - Include all context (proposal_no, amount, cross-util, workflow)

3. **Standardize logging** (30 min)
   - Use box-style (═══) everywhere
   - Include before/after values
   - Clear step indicators

### HIGH - Should Have

4. **Add budget reservation on create** (1 hour)
   - For internal cross-util with selections
   - Reserve budget immediately
   - Release if proposal cancelled

5. **Add ServiceResult wrapping** (30 min)
   - Ensure all service methods return proper data
   - ServiceHandler wraps automatically

### MEDIUM - Nice to Have

6. **Add update audit trail** (30 min)
   - CapExBudgetMovement on any proposal update
   - Track field changes

7. **Add cancellation flow** (1 hour)
   - Cancel proposal
   - Release reserved budget
   - Create audit trail

---

## 🎯 Weekend Implementation Plan

### Step 1: Create CapExProposalService.submit_proposal() [2 hours]

**New file:** Create helper methods in service

```python
# Add to core_platform/services/finance/capex/proposal_service.py

async def submit_proposal(
    self, proposal_id, submission_data, submitted_by
) -> Dict:
    """Complete submission logic here"""
    pass

async def _handle_cross_util_submission(...):
    """Extract cross-util logic"""
    pass

async def _resolve_and_create_workflow(...):
    """Extract workflow resolution"""
    pass

async def _execute_workflow(...):
    """Extract workflow execution"""
    pass

async def _create_submission_audit_trail(...):
    """Create audit records"""
    pass
```

### Step 2: Simplify Router [30 min]

```python
# In api_gateway/routers/finance/capex/proposal.py

@router.post("/{proposal_id}/submit")
async def submit_proposal(...):
    handler = ServiceHandler(session, current_user)
    
    service_result = await handler.execute_service(
        service_class=CapExProposalService,
        method_name="submit_proposal",
        proposal_id=proposal_id,
        submission_data=submission_data,
        submitted_by=current_user.id
    )
    
    if not service_result.success:
        handler.error_response(message=service_result.message)
    
    return handler.success_response(data=service_result.data)
```

### Step 3: Add Audit Trails [1 hour]

- Create audit on proposal create
- Create audit on proposal submit
- Create audit on budget reservation

### Step 4: Test End-to-End [1 hour]

- Create proposal
- Submit proposal
- Verify audit trail
- Verify workflow execution
- Verify cross-util flow

---

## 📝 Testing Checklist

- [ ] Create proposal as draft (no cross-util)
- [ ] Create proposal with internal cross-util
- [ ] Submit proposal (no cross-util)
- [ ] Submit proposal with internal cross-util
- [ ] Submit proposal with external cross-util
- [ ] Verify audit trail created for each step
- [ ] Verify budget reserved correctly
- [ ] Verify workflow triggered
- [ ] Verify cross-util request created
- [ ] Check logs are verbose and helpful

---

**Estimated Total Time:** 5-6 hours  
**Priority:** CRITICAL for clean architecture  
**Status:** Ready to implement

Would you like me to start implementing these fixes?

