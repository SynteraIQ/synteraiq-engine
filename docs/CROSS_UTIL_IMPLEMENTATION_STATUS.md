# Cross-Utilization Implementation Status

**Date**: October 26, 2025
**Goal**: Complete automatic workflow triggers with cross-util support

---

## ✅ **What's COMPLETE (Today)**

### **Backend - Complete Architecture** ✅

**Services & Helpers:**
- ✅ `ApproverResolutionService` - Resolve any business role to users
- ✅ `BudgetCheckHelper` - Check budget availability
- ✅ `ApprovalWorkflowHelper` - Proposal state management
- ✅ `CrossUtilWorkflowHelper` - Budget transfer execution

**Agents (Enhanced):**
- ✅ `BudgetCheckAgent` - Real budget checks
- ✅ `BudgetTransferAgent` - Execute transfers
- ✅ `ResolveApproversAgent` - Generic role resolution

**Workflow Signals (Generic):**
- ✅ `edit_sources_decision` - Any role selecting sources
- ✅ `approval_with_edits_decision` - Any role approving with mods
- ✅ `approval_decision` - Standard approve/reject

**API Endpoints:**
- ✅ `POST /workflows/{id}/signal/approval`
- ✅ `POST /workflows/{id}/signal/edit-sources`
- ✅ `POST /workflows/{id}/signal/approval-with-edits`
- ✅ Control: pause, resume, cancel

### **Frontend - UI Components** ✅

**Schema:**
- ✅ Added `department_id` (auto-populated)
- ✅ Added `cross_util_type` (internal/external/none)
- ✅ Added `cross_util_initiator_selections` (for internal)

**Components:**
- ✅ `BudgetShortfallAlert` - Shows shortfall, lets user choose type
- ✅ `InternalProjectSelector` - Project selection with amounts

**API Hooks:**
- ✅ `useCheckBudget` - Budget availability check
- ✅ `useFetchProjectsWithBudget` - Projects with budget > 0

---

## ⏳ **What's PENDING**

### **Backend - API Endpoints Needed** ⏳

**1. Budget Check Endpoint** (30 min)
```python
@router.get("/finance/budget/check")
async def check_budget_availability(
    department_id: UUID,
    fiscal_year: int,
    amount: Decimal,
    current_user: CurrentUser
):
    """
    Check if department has sufficient budget.

    Used by UI before proposal submission to determine:
    - If cross-util needed
    - What the shortfall is
    """
    helper = BudgetCheckHelper(session)

    # Create temporary proposal-like object for checking
    available = await budget_repo.get_department_available_budget(
        department_id=department_id,
        fiscal_year=fiscal_year
    )

    shortfall = max(0, amount - available)

    return {
        "has_sufficient": shortfall == 0,
        "required": amount,
        "available": available,
        "shortfall": shortfall,
        "fiscal_year": fiscal_year,
        "department_id": str(department_id)
    }
```

**2. Projects with Budget Endpoint** (30 min)
```python
@router.get("/finance/aop/projects/with-budget")
async def get_projects_with_budget(
    department_id: UUID,
    fiscal_year: int,
    min_available: Decimal = 0,
    current_user: CurrentUser
):
    """
    Get projects with available budget for cross-utilization.

    Used by initiator when selecting sources for internal cross-util.
    """
    projects = await aop_project_repo.find_by_department_and_year(
        department_id=department_id,
        fiscal_year=fiscal_year
    )

    # Get budget for each
    projects_with_budget = []
    for project in projects:
        budget = await budget_repo.get_project_budget(project.id, fiscal_year)

        if budget.available > min_available:
            projects_with_budget.append({
                "id": str(project.id),
                "project_name": project.project_name,
                "project_no": project.project_no,
                "available_budget": budget.available,
                "allocated_budget": budget.allocated,
                "spent_budget": budget.spent
            })

    return {"data": projects_with_budget}
```

**3. Update Proposal Create/Update** (1 hour)
- Accept `cross_util_type` field
- Accept `cross_util_initiator_selections` field
- Store in `CapExProposal` entity (need migration?)

---

### **Backend - Entity Updates Needed** ⏳

**CapExProposal Entity** - Add fields:
```python
# core_platform/entities/finance/capex/capex_proposal.py

cross_util_type = Column(
    String(20),
    nullable=True,
    comment="Cross-utilization type: internal | external | none"
)

cross_util_initiator_selections = Column(
    JSONB,
    nullable=True,
    comment="Initiator's project selections for internal cross-util"
)
```

**Migration needed**: Add these columns to `capex_proposals` table

---

### **Backend - Workflow Auto-Start** ⏳

**ProposalService Enhancement** (1-2 hours)
```python
async def submit_proposal(
    self,
    proposal_id: UUID,
    submitter_id: UUID
) -> ServiceResult[CapExProposal]:
    # Update status
    proposal.status = "submitted"
    await proposal_repo.update(proposal)

    # ✅ AUTO-START WORKFLOW
    workflow_name = await self._determine_workflow(proposal)
    workflow_run_id = await self._start_workflow(proposal, workflow_name)

    proposal.workflow_run_id = workflow_run_id
    await proposal_repo.update(proposal)

    return ServiceResult.success_result(proposal)

async def _determine_workflow(self, proposal):
    """Smart routing based on conditions"""
    if proposal.budget_status == "unbudgeted":
        return "CapEx External Cross-Util"

    if proposal.budget_status == "budgeted":
        # Check budget
        helper = BudgetCheckHelper(self.session)
        result = await helper.check_proposal_budget(proposal.id)

        if result.has_sufficient:
            return "CapEx Standard Approval"
        else:
            # Check user's choice
            if proposal.cross_util_type == "internal":
                return "CapEx Internal Cross-Util"
            else:
                return "CapEx External Cross-Util"
```

---

### **Frontend - Integration Needed** ⏳

**FormProposal Updates** (2-3 hours)
1. Auto-populate department_id from useAuth()
2. Show BudgetShortfallAlert when insufficient
3. Show InternalProjectSelector when internal selected
4. Update submit handler to include new fields

```tsx
// In FormProposal
const { user } = useAuth();

// Auto-populate department
useEffect(() => {
  if (user?.department_id && !formData.department_id) {
    setValue('department_id', user.department_id);
  }
}, [user]);

// Budget check (reactive)
const { data: budgetCheck } = useCheckBudget({
  department_id: formData.department_id,
  fiscal_year: getCurrentFiscalYear(),
  amount: formData.amount,
  enabled: formData.category === 'budgeted' && formData.amount > 0
});

// Show cross-util UI
{budgetCheck && !budgetCheck.has_sufficient && (
  <BudgetShortfallAlert
    shortfall={budgetCheck.shortfall}
    available={budgetCheck.available}
    required={budgetCheck.required}
    selectedType={formData.cross_util_type}
    onTypeChange={(type) => setValue('cross_util_type', type)}
  />
)}

{formData.cross_util_type === 'internal' && (
  <InternalProjectSelector
    departmentId={formData.department_id}
    fiscalYear={getCurrentFiscalYear()}
    requiredAmount={budgetCheck?.shortfall || 0}
    value={formData.cross_util_initiator_selections || []}
    onChange={(selections) =>
      setValue('cross_util_initiator_selections', selections)
    }
  />
)}
```

---

## 📊 **Implementation Progress**

| Component | Status | Time Estimate |
|-----------|--------|---------------|
| **Backend - Architecture** | ✅ Complete | Done |
| **Backend - Agents** | ✅ Complete | Done |
| **Backend - Signals** | ✅ Complete | Done |
| **Backend - API Signals** | ✅ Complete | Done |
| **Frontend - Schema** | ✅ Complete | Done |
| **Frontend - Components** | ✅ Complete | Done |
| **Frontend - Hooks** | ✅ Complete | Done |
| | | |
| **Backend - Budget Check API** | ⏳ Pending | 30 min |
| **Backend - Projects API** | ⏳ Pending | 30 min |
| **Backend - Entity Migration** | ⏳ Pending | 30 min |
| **Backend - Auto-Start Logic** | ⏳ Pending | 1-2 hours |
| **Frontend - Form Integration** | ⏳ Pending | 2-3 hours |
| **E2E Testing** | ⏳ Pending | 2 hours |
| | | |
| **TOTAL REMAINING** | | **6-8 hours** |

---

## 🚀 **Next Immediate Steps**

### **Priority Order:**

1. **Backend Entity Migration** (30 min)
   - Add `cross_util_type` column
   - Add `cross_util_initiator_selections` column

2. **Backend API Endpoints** (1 hour)
   - Budget check endpoint
   - Projects with budget endpoint

3. **Backend Auto-Start Logic** (2 hours)
   - Smart workflow routing in ProposalService
   - Auto-start workflow on submit
   - Handle all 3 cases (standard, internal, external)

4. **Frontend Integration** (2-3 hours)
   - Auto-populate department from user
   - Show components conditionally
   - Update submit handler

5. **E2E Testing** (2 hours)
   - Test all 3 workflows
   - Test budget checks
   - Test signal handling

---

## 📝 **Summary**

**Progress**: ~50% complete
- ✅ Architecture & design
- ✅ UI components
- ⏳ API endpoints
- ⏳ Integration
- ⏳ Testing

**Next Session**: Create backend endpoints and entity migration

**You're making excellent progress!** 🎉

