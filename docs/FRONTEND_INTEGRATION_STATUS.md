# Frontend Integration Status

**Date**: October 26, 2025
**Question**: Is the frontend part there?

---

## 🔍 **Current Frontend Status**

### ✅ **What Exists (Old Pattern)**

#### **1. Approval UI Components**
- ✅ `apps/admin/app/[slug]/finance/capex/approvals/page.tsx` - Approval list page
- ✅ `FormApprovalReason.tsx` - Form for approve/reject with reason
- ✅ `ApprovalReasonView.tsx` - View wrapper for approval form

#### **2. Approval API Hooks**
- ✅ `useApprovalAction()` - React Query hook for approval actions
- ✅ `useApprovalList()` - Fetch approvals list
- ✅ `useApprovalMetadata()` - Fetch filter metadata

#### **3. Approval Flow**
```typescript
// User clicks Approve/Reject button
onClick={() => approveItem(approval.id, reason)}

// useApprovalAction hook
POST /finance/capex/approvals/{id}/approve
{
  "reason": "Looks good"
}

// Backend processes directly (OLD pattern)
```

---

## ❌ **What's Missing (New Pattern)**

### **Frontend Hooks Needed for Workflow Signals**

#### **1. Generic Workflow Signal Hooks**
```typescript
// NEW - To be created
// apps/admin/src/features/workflow/api/useWorkflowSignals.ts

export const useSendApprovalSignal = () => {
  return useMutation({
    mutationFn: async ({
      workflowRunId,
      stepId,
      decision,
      comment
    }) => {
      return fetchClient(`/workflows/${workflowRunId}/signal/approval`, {
        method: 'POST',
        body: JSON.stringify({ step_id: stepId, decision, comment })
      });
    }
  });
};

export const useSendEditSourcesSignal = () => {
  return useMutation({
    mutationFn: async ({
      workflowRunId,
      stepId,
      businessRole,
      selectedSources,
      comment
    }) => {
      return fetchClient(`/workflows/${workflowRunId}/signal/edit-sources`, {
        method: 'POST',
        body: JSON.stringify({
          step_id: stepId,
          business_role: businessRole,
          selected_sources: selectedSources,
          comment
        })
      });
    }
  });
};

export const useSendApprovalWithEditsSignal = () => {
  return useMutation({
    mutationFn: async ({
      workflowRunId,
      stepId,
      decision,
      businessRole,
      approvedItems,
      rejectedItems,
      comment
    }) => {
      return fetchClient(`/workflows/${workflowRunId}/signal/approval-with-edits`, {
        method: 'POST',
        body: JSON.stringify({
          step_id: stepId,
          decision,
          business_role: businessRole,
          approved_items: approvedItems,
          rejected_items: rejectedItems,
          comment
        })
      });
    }
  });
};
```

#### **2. HOD Source Selection UI**
```typescript
// NEW - To be created
// apps/admin/src/features/cross-util/ui/HODSourceSelector.tsx

interface HODSourceSelectorProps {
  workflowRunId: string;
  stepId: string;
  departmentId: string;
  fiscalYear: number;
  requiredAmount: number;
}

export const HODSourceSelector = ({
  workflowRunId,
  stepId,
  departmentId,
  fiscalYear,
  requiredAmount
}: HODSourceSelectorProps) => {
  const { data: projects } = useInternalProjectsWithBudget(departmentId, fiscalYear);
  const sendSignal = useSendEditSourcesSignal();

  const [selectedSources, setSelectedSources] = useState([]);

  const handleSubmit = () => {
    sendSignal.mutate({
      workflowRunId,
      stepId,
      businessRole: "HOD", // Or get from user context
      selectedSources: selectedSources.map(s => ({
        project_id: s.projectId,
        amount: s.amount,
        project_name: s.projectName
      }))
    });
  };

  return (
    <Dialog>
      <DialogHeader>HOD: Select Budget Sources</DialogHeader>
      <DialogContent>
        {/* Show projects with available budget */}
        {/* Allow HOD to select and enter amounts */}
        {/* Total must match required amount */}
      </DialogContent>
      <DialogFooter>
        <Button onClick={handleSubmit}>Submit Selection</Button>
      </DialogFooter>
    </Dialog>
  );
};
```

#### **3. SPG Approval UI**
```typescript
// NEW - To be created
// apps/admin/src/features/cross-util/ui/SPGApprovalDialog.tsx

export const SPGApprovalDialog = ({
  workflowRunId,
  stepId,
  allocations
}: SPGApprovalDialogProps) => {
  const sendSignal = useSendApprovalWithEditsSignal();

  const [approvedItems, setApprovedItems] = useState([]);
  const [rejectedItems, setRejectedItems] = useState([]);

  const handleApprove = () => {
    sendSignal.mutate({
      workflowRunId,
      stepId,
      decision: "approved",
      businessRole: "SPG"
    });
  };

  const handlePartialApprove = () => {
    sendSignal.mutate({
      workflowRunId,
      stepId,
      decision: "partial_approved",
      businessRole: "SPG",
      approvedItems,
      rejectedItems
    });
  };

  return (
    <Dialog>
      <DialogHeader>SPG: Review Cross-Util Request</DialogHeader>
      <DialogContent>
        {/* Show HOD selections */}
        {/* Allow SPG to approve all, reject all, or partial */}
      </DialogContent>
      <DialogFooter>
        <Button onClick={handleApprove}>Approve All</Button>
        <Button onClick={handlePartialApprove}>Partial Approval</Button>
        <Button onClick={() => handleReject()}>Reject</Button>
      </DialogFooter>
    </Dialog>
  );
};
```

---

## 📊 **Comparison: Old vs New Pattern**

### **Old Pattern (CapEx Specific)**
```
User Action
  ↓
POST /finance/capex/approvals/{id}/approve
  ↓
Backend processes directly
  ↓
Database updated
```

**Limitations:**
- ❌ Tied to CapEx approvals only
- ❌ No workflow orchestration
- ❌ No cross-utilization support
- ❌ Manual state management

### **New Pattern (Generic Workflows)**
```
User Action
  ↓
POST /workflows/{workflow_run_id}/signal/approval
  ↓
Temporal receives signal
  ↓
UniversalWorkflow continues
  ↓
Next step executes (could be cross-util, notification, etc.)
  ↓
Database updated via activities
```

**Benefits:**
- ✅ Works with ANY workflow
- ✅ Supports complex orchestration
- ✅ Cross-utilization built-in
- ✅ Multi-level approvals
- ✅ Timeout handling
- ✅ State managed by Temporal

---

## 🎯 **What Needs to Be Created (Frontend)**

### **Priority 1: Generic Workflow Signal Hooks** (30 min)
Create: `apps/admin/src/features/workflow/api/useWorkflowSignals.ts`

**Hooks to create:**
1. `useSendApprovalSignal()` - For standard approve/reject
2. `useSendEditSourcesSignal()` - For HOD source selection
3. `useSendApprovalWithEditsSignal()` - For SPG partial approval
4. `usePauseWorkflow()` - Pause workflow
5. `useResumeWorkflow()` - Resume workflow
6. `useCancelWorkflow()` - Cancel workflow

### **Priority 2: Cross-Util UI Components** (2-3 hours)
Create: `apps/admin/src/features/cross-util/ui/`

**Components to create:**
1. `HODSourceSelectorDialog.tsx` - HOD picks projects
2. `SPGApprovalDialog.tsx` - SPG approves/rejects/partial
3. `CrossUtilStatusBadge.tsx` - Status indicator (already exists?)
4. `CrossUtilTimeline.tsx` - Visual timeline (already exists?)

### **Priority 3: Integration with Existing Approval Pages** (1 hour)
Modify: `apps/admin/app/[slug]/finance/capex/approvals/`

**Changes needed:**
1. Detect if approval is workflow-based
2. If workflow-based:
   - Use `useSendApprovalSignal()` instead of `useApprovalAction()`
   - Show workflow_run_id in UI
   - Show current step in workflow
3. If non-workflow (legacy):
   - Keep using `useApprovalAction()` for backward compatibility

### **Priority 4: Workflow Status Display** (1 hour)
Create: `apps/admin/src/features/workflow/ui/WorkflowStatusCard.tsx`

**Features:**
- Show current step
- Show pending approvals
- Show completed steps
- Show workflow progress
- Real-time updates (polling or WebSocket)

---

## 🚀 **Migration Strategy**

### **Phase 1: Dual Support (Recommended)**
Keep both patterns working:
- Old: `/finance/capex/approvals/{id}/approve` (existing proposals)
- New: `/workflows/{id}/signal/approval` (new workflow-based proposals)

**Detection:**
```typescript
const isWorkflowBased = approval.workflow_run_id !== null;

if (isWorkflowBased) {
  // Use new signal pattern
  sendApprovalSignal.mutate({
    workflowRunId: approval.workflow_run_id,
    stepId: approval.step_id,
    decision: "approved"
  });
} else {
  // Use old pattern
  approveItem(approval.id, reason);
}
```

### **Phase 2: Full Migration** (Future)
- Migrate all existing approvals to workflow-based
- Remove old endpoints
- Simplify frontend to single pattern

---

## 📋 **Summary**

### **Backend** ✅
- API endpoints for workflow signals: **COMPLETE**
- Agent system with helpers: **COMPLETE**
- Temporal workflows: **COMPLETE**
- Service layer: **COMPLETE**

### **Frontend** ⏳
- Generic workflow signal hooks: **TO BE CREATED**
- Cross-util UI components: **TO BE CREATED**
- Integration with approval pages: **TO BE CREATED**
- Workflow status display: **TO BE CREATED**

---

## 🎯 **Estimated Effort**

| Component | Time | Priority |
|-----------|------|----------|
| Workflow signal hooks | 30 min | P0 |
| HOD source selector | 1 hour | P0 |
| SPG approval dialog | 1 hour | P0 |
| Integration with approvals page | 1 hour | P1 |
| Workflow status display | 1 hour | P2 |
| **Total** | **4-5 hours** | |

---

## 💡 **Recommendation**

**Option A: Create New Frontend Components** (Recommended)
- Create workflow-specific UI components
- Keep existing approval UI for backward compatibility
- Dual support during transition
- Clean, modern implementation

**Option B: Enhance Existing UI**
- Modify existing approval components
- Add workflow detection logic
- Reuse existing forms/dialogs
- Faster, but more complex logic

**Recommendation: Option A** - Cleaner separation, better long-term

---

**Next Step**: Create `useWorkflowSignals.ts` hooks file 🚀

**Answer to your question**:
- ✅ Old approval frontend exists (CapEx-specific)
- ❌ New workflow signal frontend **does NOT exist yet**
- ⏳ Need to create: ~4-5 hours of frontend work

Should I create the frontend hooks and UI components now?

