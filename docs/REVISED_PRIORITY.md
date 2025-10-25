# 🎯 Revised Priority Plan - Cross-Utilization is Workflow-Driven

**Date:** October 25, 2025
**Key Insight:** Cross-Utilization is a **wait step** in the workflow runtime, not a standalone feature

---

## 🔄 **Understanding the Flow**

### **CapEx Proposal Workflow:**
```
1. Create Proposal
   ↓
2. Check Budget Availability
   ↓
   ├─ Budget Available → Continue to Approval
   │
   └─ Budget Insufficient → WAIT STEP: Cross-Utilization Required
      │
      ├─ User creates Cross-Util Request
      ├─ HOD allocates budgets
      ├─ Strategic approval (if needed)
      ├─ Budget transferred
      │
      └─ Workflow RESUMES → Continue to Approval
```

### **Key Implications:**
1. Cross-Util is **blocking** - Proposal can't proceed without it
2. Cross-Util is **workflow-aware** - Tied to specific workflow run
3. Cross-Util is **context-driven** - Triggered by proposal, not created standalone
4. **Workflow must resume** after Cross-Util completes

---

## 🎯 **REVISED Priority Order**

### **P0 - CRITICAL (Blocks Everything)**

#### **1. Approval Thresholds UI** ⭐⭐⭐⭐⭐
**Why FIRST:**
- Required for ANY approval to work
- Determines if proposal needs approval at all
- Determines WHICH approver (role resolution)
- Must be configured before testing workflows

**Time:** 3-4 hours
**Blocks:** Everything else

---

#### **2. Proposal Approval Flow (Basic)** ⭐⭐⭐⭐⭐
**Why SECOND:**
- Core workflow that Cross-Util depends on
- Must work end-to-end WITHOUT Cross-Util first
- Baseline for all other features

**What to Build:**
```
Proposal Detail Page:
├── Budget Status
│   ├── Required: ₹50,00,000
│   ├── Available: ₹30,00,000
│   └── Shortfall: ₹20,00,000 ⚠️
├── Approval Status
│   ├── Current status badge
│   ├── Current approver (resolved via BusinessRole + ApprovalThreshold)
│   ├── Approval timeline
│   └── Next step
└── Actions
    ├── Submit for Approval (if draft)
    ├── Approve (if user is current approver)
    ├── Reject (if user is current approver)
    └── Request Cross-Utilization (if budget insufficient) ← WAIT STEP TRIGGER
```

**Time:** 4-5 hours
**Blocks:** Cross-Utilization integration

---

#### **3. Cross-Utilization - Workflow Integration** ⭐⭐⭐⭐
**Why THIRD:**
- Depends on working approval flow
- Is a workflow wait step, not standalone
- Must integrate with Temporal

**What to Build:**

**3.1 Trigger from Proposal (1-2h):**
```tsx
// In Proposal Detail Page
{budgetShortfall > 0 && (
  <Alert variant="warning">
    <AlertCircle className="h-4 w-4" />
    <AlertDescription>
      Budget shortfall: {formatCurrency(budgetShortfall)}
      <Button onClick={handleRequestCrossUtil}>
        Request Budget Reallocation
      </Button>
    </AlertDescription>
  </Alert>
)}

// Creates Cross-Util Request + Pauses Workflow
const handleRequestCrossUtil = async () => {
  // 1. Create CrossUtilizationRequest
  const request = await createCrossUtilRequest({
    triggering_entity_type: 'CapExProposal',
    triggering_entity_id: proposal.id,
    workflow_run_id: proposal.workflow_run_id, // Link to workflow
    ...
  });

  // 2. Signal workflow to wait
  await pauseWorkflowForCrossUtil(proposal.workflow_run_id, request.id);

  // 3. Redirect to cross-util page
  router.push(`/finance/capex/cross-utilization/${request.id}`);
};
```

**3.2 Cross-Util Detail Page (2-3h):**
```
Cross-Utilization Request Detail:
├── Request Info
│   ├── Triggering Proposal (link back)
│   ├── Requesting Department
│   ├── Type (Internal/External)
│   ├── Requested Amount
│   └── Justification
├── Budget Allocation (Admin View - Phase 1)
│   ├── Available Sources (read-only list)
│   ├── Manual allocation by admin
│   └── Total allocated
├── Approval Status (if external)
│   ├── HOD approval
│   └── Strategic approval
└── Actions
    ├── Complete Allocation (admin) → Resumes workflow
    └── Cancel Request → Workflow fails/returns to draft
```

**3.3 Workflow Resume (1h):**
```python
# When Cross-Util is completed/allocated
async def complete_cross_utilization(request_id):
    request = await get_request(request_id)

    # Transfer budgets
    await transfer_budgets(request)

    # Resume workflow
    await resume_workflow(
        workflow_run_id=request.workflow_run_id,
        cross_util_completed=True
    )
```

**Time:** 4-5 hours (simplified)
**Dependencies:** Approval flow working

---

## 🚫 **What to DEFER**

### **Not Critical for Demo:**
- ❌ Advanced Cross-Util allocation UI (admin can do manually)
- ❌ HOD budget source selection UI (complex, can be admin)
- ❌ Multi-tier approval UI (threshold handles it)
- ❌ Workflow builder UI (use backend directly)
- ❌ Analytics/Reports
- ❌ Bulk operations

---

## 📋 **Today's Action Plan (Next 8 hours)**

### **Session 1: Approval Thresholds (3-4h)**
1. List page with LinearTable
2. Create dialog
3. Edit dialog
4. Test CRUD operations

### **Session 2: Proposal Approval Status (2-3h)**
1. Add budget status section to Proposal detail
2. Add approval status section
3. Show current approver (resolve via threshold + business role)
4. Add approval timeline

### **Session 3: Approval Actions (2-3h)**
1. Submit button (if draft)
2. Approve/Reject buttons (if user is approver)
3. Cross-Util trigger (if budget insufficient)
4. Test basic flow

**Total:** 7-10 hours for foundational pieces

---

## 🎯 **Success Criteria**

### **By End of Today:**
- ✅ Can configure approval thresholds via UI
- ✅ Proposal shows budget status clearly
- ✅ Proposal shows approval status
- ✅ Can submit proposal for approval
- ✅ Can approve/reject (if authorized)
- ✅ Budget shortfall triggers cross-util option

### **By End of Tomorrow:**
- ✅ Can create cross-util request from proposal
- ✅ Workflow pauses for cross-util
- ✅ Can view cross-util detail
- ✅ Admin can allocate budgets (manual)
- ✅ Workflow resumes after allocation

### **By End of Day 3:**
- ✅ Complete end-to-end flow tested
- ✅ Demo data prepared
- ✅ UI polished
- ✅ Ready for customer presentation

---

## 🎬 **Recommendation**

**START NOW WITH: Approval Thresholds UI**

This unlocks everything else. Once thresholds are configured, we can:
1. Test proposal approval flow
2. Integrate cross-utilization as wait step
3. Show complete workflow

**Shall we begin with Approval Thresholds?** 🚀

