"""
# 🔄 Cross-Utilization Workflow Integration

**Status:** Ready for Implementation
**Priority:** Phase 2 (Post-MVP)
**Complexity:** Medium

---

## 🎯 **Overview**

Cross-Utilization is a **workflow activity** within larger workflows (e.g., CapEx Proposal).
This document explains how to integrate it with the existing Workflow system.

---

## 🧩 **Current Workflow System**

### **Existing Entities:**
- `WorkflowRun` - Executes a workflow instance
- `ApprovalRequest` - Tracks approval steps
- `StepRun` - Tracks individual workflow steps
- `WorkflowDefinition` - Defines workflow structure

### **How It Works:**
```python
# 1. Proposal triggers workflow
proposal.workflow_run_id = workflow_run.id

# 2. Workflow creates approval requests
ApprovalRequest(
    workflow_run_id=workflow_run.id,
    entity_type='CapExProposal',
    entity_id=proposal.id,
    assigned_to=['role:HOD'],  # Resolved at runtime
    status='pending'
)

# 3. User approves
approval.status = 'approved'
workflow.signal('approval_decision', 'approved')

# 4. Workflow continues
next_step = workflow.get_next_step()
```

---

## 🔗 **Integration Points**

### **Option A: Activity in Proposal Workflow** ⭐ (Recommended)

Cross-utilization is triggered **within** the CapEx proposal workflow:

```python
# CapEx Proposal Workflow (Temporal)
@workflow.defn
class CapExProposalWorkflow:

    @workflow.run
    async def run(self, proposal_id: UUID):
        # 1. Validate proposal
        await workflow.execute_activity(validate_proposal, proposal_id)

        # 2. Check budget availability
        budget_check = await workflow.execute_activity(check_budget, proposal_id)

        # 3. If shortfall → Trigger cross-utilization
        if budget_check.has_shortfall:
            cu_request_id = await workflow.execute_activity(
                create_cross_utilization_request,
                proposal_id=proposal_id,
                shortfall_amount=budget_check.shortfall
            )

            # 4. Wait for budget allocation
            await workflow.wait_for_signal('cross_utilization_allocated')

            # 5. Approval for cross-utilization
            cu_approved = await workflow.execute_activity(
                request_approval,
                entity_type='CrossUtilizationRequest',
                entity_id=cu_request_id,
                role='HOD'  # Or 'SPG' for external
            )

            if cu_approved:
                # 6. Transfer budgets
                await workflow.execute_activity(
                    transfer_cross_utilization_budget,
                    cu_request_id
                )

        # 7. Continue with proposal approval
        proposal_approved = await workflow.execute_activity(
            request_approval,
            entity_type='CapExProposal',
            entity_id=proposal_id,
            role='CFO'
        )

        # 8. Finalize
        await workflow.execute_activity(finalize_proposal, proposal_id)
```

---

### **Option B: Standalone Workflow** (Future)

Cross-utilization can also be a standalone workflow:

```python
@workflow.defn
class CrossUtilizationWorkflow:

    @workflow.run
    async def run(self, request_id: UUID):
        # 1. Get request and config
        request = await get_cross_util_request(request_id)
        config = await get_playbook_manifest(request.playbook_id)

        # 2. Route to first approver
        if request.type == 'internal':
            role_code = config['cross_utilization']['first_level_approver_role']
            approver = await resolve_role(role_code, request.requesting_entity_id)
        else:
            role_code = config['cross_utilization']['next_level_approver_role']
            approver = await resolve_role(role_code, request.workspace_id)

        # 3. Wait for allocation
        allocated = await workflow.wait_for_signal('budget_allocated')

        # 4. Check if additional approval needed
        if needs_additional_approval(request):
            next_role = config['cross_utilization']['next_level_approver_role']
            next_approver = await resolve_role(next_role, request.workspace_id)
            additional_approved = await workflow.wait_for_signal('additional_approval')

        # 5. Transfer budgets
        await execute_transfer(request_id)

        return {'status': 'completed'}
```

---

## 📋 **Implementation Steps**

### **Phase 1: Basic Integration** (MVP)

1. **Create Cross-Util Activity**
   ```python
   # File: flow/activities/finance/cross_utilization.py

   @activity.defn(name="create_cross_utilization_request")
   async def create_cross_utilization_request(
       proposal_id: UUID,
       shortfall_amount: Decimal
   ) -> UUID:
       # Call CrossUtilizationService.create_request()
       pass

   @activity.defn(name="allocate_cross_utilization_budgets")
   async def allocate_budgets(request_id: UUID, allocations: List):
       # Call CrossUtilizationService.allocate_budgets()
       pass

   @activity.defn(name="transfer_cross_utilization_budget")
   async def transfer_budget(request_id: UUID):
       # Call CrossUtilizationService.apply_budget_transfer()
       pass
   ```

2. **Register Activities**
   ```python
   # Register with Temporal worker
   worker.register_activities([
       create_cross_utilization_request,
       allocate_budgets,
       transfer_budget
   ])
   ```

3. **Update Proposal Workflow**
   - Add cross-utilization check
   - Conditional trigger based on budget shortfall

### **Phase 2: Full Integration** (Post-MVP)

4. **Dynamic Approval Routing**
   - Use RoleResolverService in workflow
   - Create ApprovalRequest dynamically
   - Route based on request.type and playbook.manifest

5. **Workflow Signals**
   - `cross_utilization_created`
   - `cross_utilization_allocated`
   - `cross_utilization_approved`
   - `cross_utilization_transferred`

6. **Error Handling**
   - Timeout if approver doesn't respond
   - Rejection handling
   - Rollback on failure

---

## 🎯 **MVP Approach (2-Day Delivery)**

For immediate delivery, **skip workflow integration**:

### **Manual Flow:**
1. User creates proposal (normal flow)
2. If budget shortfall → User manually creates cross-util request
3. HOD manually allocates budgets via UI
4. HOD manually approves
5. System transfers budgets
6. User can now submit proposal

### **Workflow Integration = Phase 2:**
- Automatic cross-util trigger
- Workflow-driven approvals
- Automated notifications
- Error handling & retries

---

## ✅ **What's Already Built:**

1. ✅ All entities
2. ✅ All repositories
3. ✅ All services
4. ✅ All API endpoints
5. ✅ RoleResolverService (ready for workflow)

---

## 🚀 **Recommendation:**

**For 2-day delivery:**
- ✅ Ship cross-utilization as **standalone feature**
- ✅ Manual UI-driven workflow
- 📋 Document workflow integration for Phase 2
- 🎯 Focus on frontend UI next

**Post-delivery:**
- Integrate with Temporal workflows
- Add automatic triggers
- Implement approval routing

---

## 📝 **Workflow Integration Checklist**

**When implementing (Phase 2):**
- [ ] Create Temporal activities
- [ ] Register activities with worker
- [ ] Update CapEx proposal workflow
- [ ] Add cross-util check after budget validation
- [ ] Implement approval routing via RoleResolver
- [ ] Add workflow signals
- [ ] Handle timeouts and errors
- [ ] Add notifications
- [ ] Test end-to-end with Temporal
- [ ] Update UI to show workflow status

---

## ✅ **Current Status:**

**Backend:** 100% Complete (as standalone feature)
**Workflow:** 0% (documented for Phase 2)
**Frontend:** 0% (next focus)

Ready to move to frontend! 🎯
"""
EOF
cat docs/specs/CROSS_UTIL_WORKFLOW_INTEGRATION.md
