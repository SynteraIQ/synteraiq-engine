# Workflow Design Decisions - Finalized

**Date:** October 26, 2025
**Status:** ✅ Decisions Made, Ready to Implement

---

## ✅ **Decision 1: Timeout Handling - Configurable in UI**

### **Solution: SLA Configuration at Approval Level**

**Where Configured:**
- In `ApprovalLevel` entity (already has `sla_hours` field!)
- UI: When creating approval chain, specify SLA per level

**Example:**
```
Chain: "Standard Approval"
  L1: GM - SLA: 24 hours
  L2: VP - SLA: 48 hours
  L3: CEO - SLA: 72 hours
```

**Workflow Behavior:**
```python
# In workflow
for level in approval_chain.levels:
    timeout_hours = level.sla_hours or 48  # Default 48h if not configured

    approval_result = await workflow.wait_condition(
        lambda: self.approval_received[level.level_order],
        timeout=timedelta(hours=timeout_hours)
    )

    if approval_result is None:  # Timeout
        # Send escalation notification
        await activities.send_escalation_notification(
            proposal_id=self.proposal_id,
            level=level.level_order,
            approver_id=level.approver_id,
            overdue_by_hours=timeout_hours
        )

        # Continue waiting (extend SLA) or auto-reject
        # This can be configurable too!
```

**UI Enhancement:**
```tsx
// In CreateChainDialog
<div className="space-y-2">
  <Label>SLA Hours (optional)</Label>
  <Input
    type="number"
    value={level.sla_hours || ''}
    onChange={(e) => handleUpdateLevel(index, 'sla_hours', e.target.value)}
    placeholder="48"
    className="h-8 text-xs"
  />
  <p className="text-xs text-muted-foreground">
    Time allowed for this level's approval (default: 48 hours)
  </p>
</div>
```

**Benefits:**
- ✅ Flexible per role/level
- ✅ Business users can configure
- ✅ No code changes for different SLAs
- ✅ Already supported in entity!

---

## ✅ **Decision 2: Partial Rejections - SPG Loops Back**

### **Solution: Iterative SPG Allocation**

**Workflow Logic:**
```python
# In CrossUtilizationWorkflow

# Step 1: SPG allocates sources
await activities.notify_spg_for_allocation(request_id)
await workflow.wait_for_signal(self.spg_allocated)

# Step 2: Notify source HODs
await activities.notify_source_hods(allocations)

# Step 3: Wait for all source HOD responses
await workflow.wait_for_all_signals(
    signals=self.source_hod_responses,
    expected_count=len(allocations),
    timeout=timedelta(hours=96)  # 4 days
)

# Step 4: Check results
approved_allocations = [a for a in allocations if a.approved]
rejected_allocations = [a for a in allocations if not a.approved]
total_approved = sum(a.amount for a in approved_allocations)

if total_approved < request.requested_amount:
    # ⚠️ Shortfall due to rejections
    remaining = request.requested_amount - total_approved

    # Notify SPG to handle shortfall
    await activities.notify_spg_of_shortfall(
        request_id=request.id,
        remaining_amount=remaining,
        rejected_allocations=rejected_allocations
    )

    # LOOP BACK: Wait for SPG to add more sources
    while total_approved < request.requested_amount:
        # SPG adds more sources
        await workflow.wait_for_signal(self.spg_added_sources)

        new_allocations = self.new_allocations

        # Notify new source HODs
        await activities.notify_source_hods(new_allocations)

        # Wait for their responses
        await workflow.wait_for_all_signals(...)

        # Recalculate
        total_approved = sum(a.amount for a in all_approved_allocations)

    # Total matches → Continue

# Step 5: SPG Final Approval
await workflow.wait_for_signal(self.spg_final_decision)

if not self.spg_final_approved:
    return {"status": "rejected_by_spg"}

# Step 6: Transfer budgets
await activities.transfer_budgets(request_id)

return {"status": "approved"}
```

**UI Flow:**
```
┌─────────────────────────────────────────────────┐
│ SPG - Review Source HOD Responses               │
├─────────────────────────────────────────────────┤
│ Requested: ₹20,00,000                          │
│                                                 │
│ ✅ Marketing HOD: ₹10,00,000 (Approved)        │
│ ✅ HR HOD: ₹7,00,000 (Approved)                │
│ ❌ Finance HOD: ₹3,00,000 (Rejected)           │
│                                                 │
│ Total Approved: ₹17,00,000                     │
│ Still Needed:   ₹3,00,000 ⚠️                   │
│                                                 │
│ Options:                                        │
│ [+ Add More Sources]                            │
│ [Reject Entire Request]                         │
└─────────────────────────────────────────────────┘
```

**SPG clicks "Add More Sources":**
```
Department: [Admin ▼]
Project:    [Contingency Fund ▼]
Amount:     [₹3,00,000___]

[Submit for Approval]
→ Notifies Admin HOD
→ Wait for approval
→ Loop continues until total matches
```

**Benefits:**
- ✅ Flexible - SPG can add as many sources as needed
- ✅ Iterative - Keeps trying until success or SPG rejects
- ✅ Transparent - All stakeholders see the iterations
- ✅ Audit trail - All attempts are logged

---

## ✅ **Decision 3: Parallel Approvals - All-of**

### **Solution: All Approvers Must Approve**

**Scenario:** 2 GMs in Marketing Department
```
RoleMap:
  - John → GM → Marketing Dept
  - Jane → GM → Marketing Dept
```

**Workflow Logic:**
```python
# Resolve approvers for level
approvers = await activities.resolve_approvers(
    business_role_id=level.business_role_id,
    department_id=proposal.department_id
)
# Result: [John, Jane]

if level.is_parallel and len(approvers) > 1:
    # ALL-OF: Wait for all approvers
    for approver in approvers:
        await activities.send_approval_notification(
            proposal_id=self.proposal_id,
            approver_id=approver.id,
            level=level.level_order
        )

    # Wait for ALL to respond
    approvals_received = []
    for approver in approvers:
        approval = await workflow.wait_condition(
            lambda: approver.id in self.approval_decisions,
            timeout=timedelta(hours=level.sla_hours or 48)
        )

        if not approval or not approval.approved:
            # Any rejection → Reject entire proposal
            return await activities.reject_proposal(
                proposal_id=self.proposal_id,
                reason=f"Rejected by {approver.name}"
            )

        approvals_received.append(approval)

    # All approved → Continue to next level
else:
    # Single approver (most common)
    approver = approvers[0]
    # ... wait for single approval
```

**UI Display:**
```
┌─────────────────────────────────────────────────┐
│ Proposal: Server Infrastructure                 │
│ Status: Pending Approval (Level 1)              │
├─────────────────────────────────────────────────┤
│ Current Approvers (All required):               │
│                                                 │
│ ✅ John Doe (GM) - Approved on Oct 25, 2PM     │
│ ⏳ Jane Smith (GM) - Waiting...                │
│                                                 │
│ Progress: 1 of 2 approvals received             │
└─────────────────────────────────────────────────┘
```

**Benefits:**
- ✅ Democratic - Both GMs must agree
- ✅ Accountability - Both are responsible
- ✅ Audit - Both approvals recorded
- ⚠️ Slower - Must wait for all

**Alternative (Future):**
- Add `approval_strategy` field: "all-of" | "any-of" | "majority"
- For now: Default to "all-of"

---

## 🎯 **Updated Workflow Implementation**

### **CapExProposalWorkflow (Final)**

```python
from temporalio import workflow
from temporalio.common import RetryPolicy
from datetime import timedelta
from uuid import UUID
from decimal import Decimal

@workflow.defn
class CapExProposalWorkflow:
    """
    Main workflow for CapEx proposal approval.

    Flow:
    1. Validate
    2. Budget check
    3. Cross-util (child workflow, if needed)
    4. Approval chain (with SLA timeouts)
    5. Final approval
    """

    def __init__(self):
        self.proposal_id: UUID = None
        self.approval_decisions: dict = {}
        self.cross_util_completed: bool = False

    @workflow.run
    async def run(self, proposal_id: UUID) -> dict:
        self.proposal_id = proposal_id

        # ========== Step 1: Validate ==========
        proposal = await workflow.execute_activity(
            validate_proposal,
            args=[proposal_id],
            start_to_close_timeout=timedelta(seconds=10),
            retry_policy=RetryPolicy(maximum_attempts=3)
        )

        # ========== Step 2: Budget Check ==========
        budget_status = await workflow.execute_activity(
            check_budget_availability,
            args=[proposal_id],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # ========== Step 3: Cross-Util (if needed) ==========
        if budget_status["shortfall"] > 0:
            workflow.logger.info(f"Budget shortfall detected: ₹{budget_status['shortfall']}")

            # Start child workflow
            cross_util_result = await workflow.execute_child_workflow(
                CrossUtilizationWorkflow.run,
                args=[proposal_id, budget_status["shortfall"]],
                id=f"cross-util-{proposal_id}",
                task_queue="cross-utilization"
            )

            if cross_util_result["status"] != "approved":
                # Cross-util failed → Reject proposal
                await workflow.execute_activity(
                    reject_proposal,
                    args=[proposal_id, "Cross-utilization request not approved"]
                )
                return {"status": "rejected", "reason": "Cross-util failed"}

            workflow.logger.info("Cross-utilization completed, budget transferred")

        # ========== Step 4: Match Approval Matrix ==========
        approval_config = await workflow.execute_activity(
            match_approval_matrix,
            args=[proposal_id],
            start_to_close_timeout=timedelta(seconds=30)
        )

        # ========== Step 5: Execute Approval Chain ==========
        for level in approval_config["levels"]:
            # Resolve approvers
            approvers = await workflow.execute_activity(
                resolve_approvers,
                args=[
                    level["business_role_id"],
                    proposal.department_id,
                    proposal.workspace_id,
                    proposal.account_id
                ],
                start_to_close_timeout=timedelta(seconds=30)
            )

            # Send notifications to ALL approvers
            for approver in approvers:
                await workflow.execute_activity(
                    send_approval_notification,
                    args=[proposal_id, approver["id"], level["level_order"]]
                )

            # Wait for ALL approvals (all-of strategy)
            sla_hours = level.get("sla_hours", 48)

            for approver in approvers:
                approval = await workflow.wait_condition(
                    lambda: approver["id"] in self.approval_decisions,
                    timeout=timedelta(hours=sla_hours)
                )

                if approval is None:
                    # Timeout → Send escalation
                    await workflow.execute_activity(
                        send_escalation_notification,
                        args=[proposal_id, approver["id"], sla_hours]
                    )
                    # Continue waiting (can be enhanced with auto-reject)
                    continue

                if not self.approval_decisions[approver["id"]]["approved"]:
                    # Any rejection → Reject entire proposal
                    await workflow.execute_activity(
                        reject_proposal,
                        args=[proposal_id, f"Rejected by {approver['name']}"]
                    )
                    return {"status": "rejected"}

            workflow.logger.info(f"Level {level['level_order']} approved by all")

        # ========== Step 6: Final Approval ==========
        await workflow.execute_activity(
            approve_proposal,
            args=[proposal_id]
        )

        return {"status": "approved"}

    @workflow.signal
    def approval_received(self, approver_id: UUID, level: int, approved: bool):
        """Signal when approver makes decision."""
        self.approval_decisions[approver_id] = {
            "level": level,
            "approved": approved,
            "timestamp": workflow.now()
        }
```

---

### **CrossUtilizationWorkflow (Final)**

```python
@workflow.defn
class CrossUtilizationWorkflow:
    """
    Child workflow for budget reallocation.

    Flow:
    1. Wait for request creation
    2. HOD approval
    3. SPG allocation (if needed)
    4. Source HOD approvals (with loop-back for rejections)
    5. SPG final approval
    6. Budget transfer
    """

    def __init__(self):
        self.request_id: UUID = None
        self.cross_util_request_created: bool = False
        self.hod_decision: dict = None
        self.spg_allocations: list = []
        self.source_hod_responses: dict = {}
        self.spg_final_approved: bool = False

    @workflow.run
    async def run(self, proposal_id: UUID, shortfall_amount: Decimal) -> dict:

        # ========== Step 1: Wait for Request Creation ==========
        workflow.logger.info(f"Waiting for user to create cross-util request (shortfall: ₹{shortfall_amount})")

        # Wait for user to create request in UI (24h timeout)
        await workflow.wait_condition(
            lambda: self.cross_util_request_created,
            timeout=timedelta(hours=24)
        )

        if not self.cross_util_request_created:
            workflow.logger.warning("User did not create cross-util request within 24h")
            return {"status": "timeout", "reason": "User did not create request"}

        # ========== Step 2: HOD Approval ==========
        request = await workflow.execute_activity(
            get_cross_util_request,
            args=[self.request_id]
        )

        await workflow.execute_activity(
            notify_hod_for_cross_util,
            args=[self.request_id]
        )

        # Wait for HOD decision (48h SLA)
        await workflow.wait_condition(
            lambda: self.hod_decision is not None,
            timeout=timedelta(hours=48)
        )

        if not self.hod_decision or not self.hod_decision["approved"]:
            return {"status": "rejected_by_hod"}

        # ========== Step 3: Check if SPG Needed ==========
        hod_total = self.hod_decision["total"]

        if request.type == "external" or hod_total < request.requested_amount:
            workflow.logger.info(f"SPG required | type={request.type} | hod_total={hod_total}")

            # ========== Step 3a: SPG Allocation ==========
            if request.type == "external":
                # SPG must allocate all sources
                await workflow.execute_activity(
                    notify_spg_for_allocation,
                    args=[self.request_id]
                )

                await workflow.wait_condition(
                    lambda: len(self.spg_allocations) > 0,
                    timeout=timedelta(hours=72)  # 3 days
                )
            else:
                # Internal: SPG handles remaining shortfall
                remaining = request.requested_amount - hod_total
                await workflow.execute_activity(
                    notify_spg_for_shortfall,
                    args=[self.request_id, remaining]
                )

                await workflow.wait_condition(
                    lambda: len(self.spg_allocations) > 0,
                    timeout=timedelta(hours=72)
                )

            # ========== Step 3b: Source HOD Loop (with rejections) ==========
            total_approved = 0
            max_iterations = 5  # Prevent infinite loops
            iteration = 0

            while total_approved < request.requested_amount and iteration < max_iterations:
                iteration += 1
                workflow.logger.info(f"Source HOD iteration {iteration}")

                # Notify source HODs for current allocations
                current_allocations = self.spg_allocations
                await workflow.execute_activity(
                    notify_source_hods,
                    args=[[a["id"] for a in current_allocations]]
                )

                # Wait for all source HOD responses (96h = 4 days)
                await workflow.wait_condition(
                    lambda: len(self.source_hod_responses) == len(current_allocations),
                    timeout=timedelta(hours=96)
                )

                # Calculate approved total
                approved_allocations = [
                    a for a_id, a in self.source_hod_responses.items()
                    if a["approved"]
                ]
                total_approved = sum(a["amount"] for a in approved_allocations)

                if total_approved < request.requested_amount:
                    # ⚠️ Still short → Notify SPG
                    remaining = request.requested_amount - total_approved

                    await workflow.execute_activity(
                        notify_spg_of_shortfall,
                        args=[self.request_id, remaining, self.source_hod_responses]
                    )

                    # LOOP BACK: Wait for SPG to add more sources
                    self.spg_allocations = []  # Reset
                    self.source_hod_responses = {}  # Reset

                    await workflow.wait_condition(
                        lambda: len(self.spg_allocations) > 0,
                        timeout=timedelta(hours=48)
                    )

                    # Continue loop with new allocations
                else:
                    # Total matches! → Break loop
                    break

            if total_approved < request.requested_amount:
                # Max iterations reached or still short
                return {"status": "failed", "reason": "Could not secure sufficient budget"}

            # ========== Step 3c: SPG Final Approval ==========
            await workflow.execute_activity(
                notify_spg_for_final_approval,
                args=[self.request_id]
            )

            await workflow.wait_condition(
                lambda: self.spg_final_approved is not None,
                timeout=timedelta(hours=48)
            )

            if not self.spg_final_approved:
                return {"status": "rejected_by_spg_final"}

        # ========== Step 4: Transfer Budgets ==========
        transfer_result = await workflow.execute_activity(
            transfer_budgets,
            args=[self.request_id],
            start_to_close_timeout=timedelta(minutes=5)
        )

        workflow.logger.info(f"✅ Budgets transferred: ₹{transfer_result['total']}")

        return {"status": "approved", "transferred_amount": transfer_result["total"]}

    # ========== Signals ==========

    @workflow.signal
    def cross_util_request_created(self, request_id: UUID):
        """User created cross-util request in UI."""
        self.request_id = request_id
        self.cross_util_request_created = True

    @workflow.signal
    def hod_decision_received(self, approved: bool, total: Decimal):
        """HOD approved/rejected."""
        self.hod_decision = {"approved": approved, "total": total}

    @workflow.signal
    def spg_allocated(self, allocations: list):
        """SPG allocated sources."""
        self.spg_allocations = allocations

    @workflow.signal
    def source_hod_responded(self, allocation_id: UUID, approved: bool, amount: Decimal):
        """Source HOD approved/rejected their allocation."""
        self.source_hod_responses[allocation_id] = {
            "approved": approved,
            "amount": amount
        }

    @workflow.signal
    def spg_final_decision(self, approved: bool):
        """SPG final approval."""
        self.spg_final_approved = approved
```

---

## 📊 **Workflow Summary**

### **Key Features:**

| Feature | CapExProposalWorkflow | CrossUtilizationWorkflow |
|---------|----------------------|--------------------------|
| **Type** | Parent/Orchestrator | Child/Subprocess |
| **Duration** | Days to weeks | Hours to days |
| **User Actions** | Submit, Approve/Reject | Create request, HOD/SPG actions |
| **SLA** | Configurable per level ✅ | Fixed timeouts |
| **Parallel** | All-of strategy ✅ | N/A |
| **Loop-back** | No | Yes (SPG adds sources) ✅ |
| **Reusable** | No (CapEx specific) | Yes (any entity) ✅ |

---

## 🔧 **Configuration Storage**

### **ApprovalLevel (Entity)**
```python
class ApprovalLevel:
    sla_hours: int | None     # ✅ Configurable timeout
    can_delegate: bool        # Future: delegation
    is_parallel: bool         # ✅ All-of if multiple approvers
```

### **UI Configuration**
```tsx
// In CreateChainDialog
<Input
  type="number"
  value={level.sla_hours || ''}
  onChange={(e) => handleUpdateLevel(index, 'sla_hours', parseInt(e.target.value))}
  placeholder="48"
  label="SLA Hours"
  helperText="Timeout for this approval level"
/>

<Checkbox
  checked={level.is_parallel}
  onCheckedChange={(checked) => handleUpdateLevel(index, 'is_parallel', checked)}
  label="Parallel Approval (all approvers must approve)"
/>
```

---

## ✅ **Final Decisions Summary**

1. **Timeout Handling:**
   - ✅ Configurable via `sla_hours` in ApprovalLevel
   - ✅ UI field in CreateChainDialog
   - ✅ Escalation notification on timeout (continue waiting)
   - ✅ Future: Can add auto-reject after N escalations

2. **Partial Rejections:**
   - ✅ SPG loops back to add more sources
   - ✅ Iterative until total matches or SPG gives up
   - ✅ Max 5 iterations to prevent infinite loops
   - ✅ Clear UI showing shortfall and options

3. **Parallel Approvals:**
   - ✅ All-of strategy (all approvers must approve)
   - ✅ Controlled by `is_parallel` flag
   - ✅ UI shows progress: "1 of 2 approvals received"
   - ✅ Any rejection → Entire proposal rejected

---

## 🚀 **Implementation Plan**

### **Phase 1: Workflow Skeletons** (Today - 3h)
- [ ] Create `CapExProposalWorkflow` class
- [ ] Create `CrossUtilizationWorkflow` class
- [ ] Define all signals
- [ ] Basic orchestration logic

### **Phase 2: Activities** (Tomorrow - 4h)
- [ ] Implement all proposal activities
- [ ] Implement all cross-util activities
- [ ] Test activities independently

### **Phase 3: Integration** (Day 3 - 4h)
- [ ] Wire up signals from API endpoints
- [ ] Test complete flows
- [ ] Handle edge cases (timeouts, rejections)

### **Phase 4: UI Integration** (Day 4 - 6h)
- [ ] Connect proposal detail to workflow status
- [ ] Add action buttons that trigger signals
- [ ] Real-time status updates
- [ ] Timeline visualization

---

## 📋 **Ready to Implement?**

**Recommended start:**
1. Create workflow skeleton files (30 min)
2. Implement core activities (budget check, matrix matching) (2h)
3. Test basic orchestration (1h)
4. Build from there

**Shall we begin?** 🚀

