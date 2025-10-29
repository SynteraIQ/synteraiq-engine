# Cross-Utilization: Dual Approval Hierarchy

**Critical Insight:** Cross-utilization requests have TWO separate approval chains:

1. **Cross-Util Approval Chain** (for the shortfall/cross-util amount)
2. **Proposal Approval Chain** (for the original proposal amount)

---

## 🔍 The Complete Picture

### Example Scenario:

```
Proposal: "New Data Center Equipment"
- Total Amount: 200L
- Department Budget Available: 150L
- Shortfall (Cross-Util): 50L

This triggers TWO approval hierarchies:
```

---

## 📊 Chain 1: Cross-Utilization Approval (50L)

**Amount:** 50L (the shortfall)

**Approval Hierarchy for Cross-Util:**
```
1. SPG SPOC: Receives notification & allocates from projects ✅
2. Donor HODs: Approve giving their budget (dynamic) ✅
3. [NEW] Senior Leadership Approval based on 50L:

   If 50L > 20L:
   → CEO Final Approval

   If 50L > 15L and ≤ 20L:
   → Deputy CEO Approval

   If 50L > 10L and ≤ 15L:
   → EVP Approval

   If 50L > 5L and ≤ 10L:
   → VP Approval

   If 50L ≤ 5L:
   → No senior approval needed (HODs sufficient)
```

**Status:** Cross-util approved ✅

---

## 📊 Chain 2: Main Proposal Approval (200L)

**Amount:** 200L (total proposal)

**Approval Hierarchy for Proposal:**
```
Based on ApprovalMatrix for Department A:

1. Department HOD
2. Finance Review
3. CEO Approval (because 200L > 20L)
```

**Status:** Follows normal proposal approval flow

---

## 🎯 Complete Workflow Integration

### Full Sequence:

```
Proposal Created: 200L with 50L shortfall
└── Workflow Steps:

    ┌─────────────────────────────────────────────┐
    │ PHASE 1: CROSS-UTILIZATION APPROVAL (50L)   │
    └─────────────────────────────────────────────┘

    Step 1: SPG SPOC - Allocate Budget Sources
            Amount: 50L
            Status: Completed ✅

    Step 2: Engineering HOD - Approve Transfer (20L)
            Status: Completed ✅

    Step 3: IT HOD - Approve Transfer (30L)
            Status: Completed ✅

    Step 4: [SENIOR APPROVAL FOR CROSS-UTIL]
            Amount: 50L → Triggers CEO approval
            CEO: Approve Cross-Utilization Request
            Status: Pending ⏳

    ┌─────────────────────────────────────────────┐
    │ PHASE 2: MAIN PROPOSAL APPROVAL (200L)      │
    └─────────────────────────────────────────────┘

    Step 5: Department A HOD - Approve Proposal
            Amount: 200L
            Status: Not Started ⏸️

    Step 6: Finance - Review Proposal
            Amount: 200L
            Status: Not Started ⏸️

    Step 7: CEO - Final Approval for Proposal
            Amount: 200L
            Status: Not Started ⏸️
```

---

## 💡 Key Insight: CEO Approves TWICE

In the example above, **CEO appears twice:**

1. **Step 4:** CEO approves the **cross-utilization request** (50L)
   - "Do we allow this department to take budget from other projects?"

2. **Step 7:** CEO approves the **main proposal** (200L)
   - "Do we approve this entire capital expenditure?"

**This is correct!** Two different decisions:
- Cross-util = Budget reallocation decision
- Proposal = Capital expenditure decision

---

## 🎨 Approval Threshold Logic

### Cross-Util Approval Thresholds:

```python
def get_cross_util_senior_approver(shortfall_amount: Decimal) -> Optional[str]:
    """
    Determine if cross-util needs senior approval based on shortfall amount

    Args:
        shortfall_amount: The cross-utilization amount (not proposal amount)

    Returns:
        Approver role code or None
    """

    if shortfall_amount > 20_00_000:  # > 20L
        return "CEO"
    elif shortfall_amount > 15_00_000:  # > 15L, ≤ 20L
        return "DEPUTY_CEO"
    elif shortfall_amount > 10_00_000:  # > 10L, ≤ 15L
        return "EVP"
    elif shortfall_amount > 5_00_000:   # > 5L, ≤ 10L
        return "VP"
    else:
        return None  # ≤ 5L: No senior approval needed
```

### Main Proposal Approval:

```python
def get_proposal_approval_chain(proposal_amount: Decimal, department_id: UUID):
    """
    Get approval chain based on proposal amount and department's approval matrix
    This is the EXISTING logic - no change needed
    """
    matrix = get_approval_matrix(department_id)
    return matrix.get_approval_chain_for_amount(proposal_amount)
```

---

## 🔧 Implementation in Workflow Resolution

### Modified `_generate_workflow_definition()`:

```python
def _generate_workflow_definition(self, proposal, needs_cross_util, ...):
    """Generate workflow with dual approval chains for cross-util"""

    steps = []

    if needs_cross_util and proposal.cross_util_type == 'external':

        # PHASE 1: Cross-Util Approval Steps

        # Step 1: SPG allocates
        steps.append({
            "id": "cross_util_spg",
            "name": "SPG: Allocate Budget Sources",
            # ... (existing)
        })

        # Step 2-N: Donor HOD approvals (dynamic - will be injected at runtime)
        # These are added when SPG completes allocation

        # Step N+1: Senior approval for cross-util (if threshold met)
        shortfall = budget_shortfall  # e.g., 50L
        senior_approver = self._get_cross_util_senior_approver(shortfall)

        if senior_approver:
            steps.append({
                "id": f"cross_util_senior_{senior_approver.lower()}",
                "name": f"{senior_approver}: Approve Cross-Utilization",
                "type": "approval",
                "business_role_code": senior_approver,
                "is_cross_util_step": True,
                "cross_util_type": "external",
                "cross_util_request_id": str(cross_util_request_id),
                "amount": float(shortfall),  # ← Cross-util amount, NOT proposal amount
                "description": f"{senior_approver} approval for {shortfall}L budget reallocation"
            })

        # PHASE 2: Standard Proposal Approval Chain
        # This runs AFTER cross-util is fully approved

    # Add standard approval levels based on proposal amount
    approval_chain = self._get_approval_chain(proposal)
    for level in approval_chain:
        steps.append({
            "id": f"approval_{level.role}_{level.level}",
            "name": f"{level.role}: Approve Proposal",
            "type": "approval",
            "business_role_code": level.role,
            "amount": float(proposal.amount),  # ← Full proposal amount
            # ...
        })

    return {"steps": steps}
```

---

## 📊 Decision Matrix

### When to Apply Which Threshold:

| Approval Step | Amount Checked | Threshold Rules |
|--------------|----------------|-----------------|
| SPG Notification | Shortfall | Always notified |
| Donor HODs | Per allocation | Always approve their portion |
| **Cross-Util Senior** | **Shortfall** | **5L/10L/15L/20L thresholds** |
| Dept HOD | Proposal amount | From approval matrix |
| Finance | Proposal amount | From approval matrix |
| **Proposal Senior** | **Proposal amount** | **From approval matrix** |

---

## 🎯 Example Scenarios

### Scenario A: Small Shortfall

```
Proposal: 80L
Available: 77L
Shortfall: 3L

Cross-Util Approval:
✓ SPG allocates 3L
✓ Donor HOD approves 3L
✗ NO senior approval (3L ≤ 5L)

Main Approval:
✓ Dept HOD (80L)
✓ Finance (80L)
✓ CEO (80L > 20L)
```

### Scenario B: Medium Shortfall

```
Proposal: 100L
Available: 85L
Shortfall: 15L

Cross-Util Approval:
✓ SPG allocates 15L
✓ Donor HODs approve
✓ EVP approves cross-util (15L ≤ 15L)

Main Approval:
✓ Dept HOD (100L)
✓ Finance (100L)
✓ CEO (100L > 20L)
```

### Scenario C: Large Shortfall

```
Proposal: 200L
Available: 150L
Shortfall: 50L

Cross-Util Approval:
✓ SPG allocates 50L
✓ Donor HODs approve
✓ CEO approves cross-util (50L > 20L)

Main Approval:
✓ Dept HOD (200L)
✓ Finance (200L)
✓ CEO approves proposal (200L > 20L)

Note: CEO approves TWICE - once for cross-util, once for proposal
```

---

## 🚨 Important Consideration: Same Person, Two Decisions

### Scenario: CEO in Both Chains

```
Cross-Util Chain:
Step 4: CEO approves cross-util (50L) ⏳

Main Chain:
Step 7: CEO approves proposal (200L) ⏸️

Question: Is this the same approval or two separate approvals?
```

### Answer: **TWO SEPARATE APPROVALS** ✅

**Why?**
1. **Different Questions:**
   - Cross-util: "Should we reallocate budget between departments?"
   - Proposal: "Should we spend this money on this project?"

2. **Different Contexts:**
   - Cross-util decision affects multiple departments
   - Proposal decision affects company strategy

3. **User Experience:**
   ```
   CEO Dashboard:

   Pending Approvals:

   1. 📊 Cross-Utilization Request
      "Approve 50L budget reallocation from Engineering to Sales"
      [Approve] [Reject]

   2. 📝 CapEx Proposal
      "New Data Center Equipment - 200L total"
      [Approve] [Reject]
   ```

**CEO sees TWO separate approval cards, makes TWO separate decisions.**

---

## 🔄 Alternative: Consolidated Approval

### Could We Combine Them?

```
Option B: Single CEO Approval
"Approve 200L proposal with 50L cross-utilization"
[Approve Both] [Reject]
```

**Pros:**
- One decision for CEO
- Faster workflow

**Cons:**
- Less granular control
- Can't approve cross-util but reject proposal
- Can't reject cross-util but approve proposal (with different budget)
- Less clear audit trail

### Recommendation: **Keep Separate** ✅

More flexibility, clearer decision points, better audit trail.

---

## 💾 Database Schema Addition

### Track Senior Approval for Cross-Util:

```python
# Add to CrossUtilizationRequest entity:

class CrossUtilizationRequest(BaseEntity):
    # ... existing fields ...

    # New fields for senior approval:
    requires_senior_approval: Mapped[bool] = mapped_column(default=False)
    senior_approval_level: Mapped[Optional[str]] = mapped_column(nullable=True)
    # Values: "VP", "EVP", "DEPUTY_CEO", "CEO"

    senior_approved_by: Mapped[Optional[UUID]] = mapped_column(ForeignKey("users.id"), nullable=True)
    senior_approved_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    senior_approval_notes: Mapped[Optional[str]] = mapped_column(nullable=True)
```

---

## 🎨 UI Considerations

### Cross-Util Request Detail Page:

```typescript
<CrossUtilRequestCard>
  <div>
    <h3>Amount: ₹50L</h3>
    <p>Status: Pending Senior Approval</p>
  </div>

  <ApprovalChain>
    <Step completed>✓ SPG Allocated</Step>
    <Step completed>✓ Engineering HOD Approved (20L)</Step>
    <Step completed>✓ IT HOD Approved (30L)</Step>
    <Step active>⏳ CEO Approval Required</Step>
  </ApprovalChain>

  <Alert type="info">
    This cross-utilization requires CEO approval because
    the shortfall amount (50L) exceeds 20L threshold.
  </Alert>
</CrossUtilRequestCard>
```

---

## 📋 Implementation Checklist

### Backend (3-4 hours):

```
✅ 1. Add cross-util senior approval thresholds
✅ 2. Modify workflow resolution to inject senior step
✅ 3. Add cross-util amount tracking
✅ 4. Update CrossUtilizationRequest entity
✅ 5. Create senior approval API endpoint
```

### Frontend (2 hours):

```
✅ 1. Display cross-util senior approval step
✅ 2. Show amount and threshold context
✅ 3. Add senior approval card UI
✅ 4. Update progress indicators
```

### Testing (2 hours):

```
✅ 1. Test with shortfall < 5L (no senior)
✅ 2. Test with shortfall 5-10L (VP)
✅ 3. Test with shortfall 10-15L (EVP)
✅ 4. Test with shortfall 15-20L (Deputy CEO)
✅ 5. Test with shortfall > 20L (CEO)
✅ 6. Test CEO appearing twice in workflow
```

---

## 🚀 Total Implementation Time

```
Original estimate: 3-4 hours (donor HOD approvals)
New estimate: 6-8 hours (+ senior approvals)

Breakdown:
- Dynamic donor HOD injection: 3 hours
- Senior approval thresholds: 1 hour
- Frontend UI updates: 2 hours
- Testing both chains: 2 hours
```

---

## 💡 Key Takeaways

1. **Two Amount Checks:**
   - Cross-util senior approval checks: **Shortfall amount**
   - Proposal approval checks: **Total proposal amount**

2. **Two Approval Chains:**
   - Cross-util chain completes FIRST
   - Main proposal chain runs AFTER

3. **CEO May Appear Twice:**
   - Once for cross-util (if shortfall > 20L)
   - Once for proposal (if proposal > 20L)
   - Two separate decisions, both valid

4. **Threshold Flexibility:**
   - Cross-util thresholds are fixed (5L, 10L, 15L, 20L)
   - Proposal thresholds come from ApprovalMatrix (configurable)

---

## 🎯 Updated Timeline for Today

### Realistic Assessment:

**Option 1: Full Implementation** (8 hours)
- Dynamic donor HODs ✅
- Senior approval thresholds ✅
- Complete testing ✅
- **Risk:** Tight timeline

**Option 2: Donor HODs Only** (4 hours)
- Dynamic donor HODs ✅
- Document senior approvals for Phase 1.1 📝
- **Risk:** Lower, more achievable

### My Recommendation:

**Do Option 2 today:**
- Implement dynamic donor HOD approvals (core feature)
- Add senior approval thresholds in Phase 1.1 (next week)
- Be transparent with customer about phasing

**Rationale:**
- Donor HOD approval is the CRITICAL missing piece
- Senior thresholds are enhancement (nice-to-have)
- Better to deliver donor HODs well than rush both

---

**What do you think?** Should we:
1. Go for full implementation (8 hours, higher risk)?
2. Do donor HODs today, senior approvals next week (safer)?

Let me know and we'll proceed! 💪

