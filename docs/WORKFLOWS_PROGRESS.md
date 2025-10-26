# Workflows Implementation - Progress Report

**Date:** October 26, 2025
**Goal:** Complete CapEx approval workflows today

---

## ✅ **Completed (Last 2 hours)**

### **1. Workflow Design Decisions** ✅
- Timeout: Configurable SLA per level
- Partial Rejections: SPG loops back
- Parallel Approvals: All-of strategy

### **2. Workflow Files** ✅
- `CapExProposalWorkflow` (parent, 230 lines)
- `CrossUtilizationWorkflow` (child, 200 lines)
- Both with complete orchestration logic

### **3. Activities** ✅
- **Proposal activities** (7): validate, budget check, matrix matching, resolve approvers, notifications, approve/reject
- **Cross-util activities** (8): get request, HOD/SPG/Source HOD notifications, budget transfer

### **4. Repository Enhancements** ✅
- `get_department_available_budget()`
- `deduct_from_project()`
- `add_to_department()`

---

## 🔄 **In Progress / Remaining**

### **Critical Items (Must Complete Today):**

1. **Add Missing Entity Fields** (1h)
   - `CrossUtilizationRequest.type` ("internal" | "external")
   - `CrossUtilizationRequest.justification`
   - Approval tracking fields
   - Migration

2. **API Endpoints** (2h)
   - `POST /proposals/{id}/submit` - Start workflow
   - `POST /proposals/{id}/approve` - Signal approval
   - `POST /proposals/{id}/reject` - Signal rejection
   - `POST /cross-util` - Create request + signal
   - `POST /cross-util/{id}/hod-approve` - Signal HOD
   - `GET /workflows/{id}/status` - Query workflow

3. **Temporal Worker Setup** (1h)
   - Register workflows
   - Start worker
   - Test connection

4. **Basic Testing** (2h)
   - Test budget check
   - Test workflow start
   - Test approval signal
   - Test complete flow (happy path)

---

## 📋 **Deferred to Tomorrow (Frontend)**

These don't block backend completion:

1. **Proposal Detail UI** (4h)
   - Budget status display
   - Approval status timeline
   - Action buttons

2. **Cross-Util Dialogs** (6h)
   - Type selection
   - Project selection (internal)
   - Justification (external)
   - HOD/SPG review UIs

3. **Real-Time Updates** (2h)
   - Workflow status polling
   - WebSocket integration

---

## 🎯 **Today's Remaining Tasks (6 hours)**

### **Task 1: Update CrossUtilizationRequest Entity** (1h)
```python
class CrossUtilizationRequest:
    # Add fields:
    type: str  # "internal" | "external"
    justification: str | None
    hod_approved_by: UUID | None
    hod_approved_at: datetime | None
    spg_approved_by: UUID | None
    spg_approved_at: datetime | None
```

### **Task 2: Create Workflow API Router** (2h)
```python
# api_gateway/routers/workflows/proposal_workflow.py

@router.post("/proposals/{proposal_id}/submit")
async def submit_proposal_for_approval(proposal_id: UUID):
    """Start CapExProposalWorkflow"""

@router.post("/proposals/{proposal_id}/approve")
async def approve_proposal_at_level(proposal_id: UUID, level: int):
    """Signal workflow with approval"""

@router.post("/cross-utilization")
async def create_cross_util_request(...):
    """Create request + signal workflow"""

@router.get("/workflows/{workflow_id}/status")
async def get_workflow_status(workflow_id: str):
    """Query workflow state"""
```

### **Task 3: Register Workflows** (1h)
```python
# Start Temporal worker with workflows and activities

worker = Worker(
    client,
    task_queue="capex-approval",
    workflows=[
        CapExProposalWorkflow,
        CrossUtilizationWorkflow
    ],
    activities=[
        # All activities
    ]
)
```

### **Task 4: Basic Testing** (2h)
- Create test business roles
- Create test approval chain
- Create test matrix
- Submit test proposal
- Verify workflow starts
- Signal approval
- Verify workflow completes

---

## 🚀 **Execution Plan (Next 6 hours)**

### **Hour 1: Entities + Migration**
- Update CrossUtilizationRequest entity
- Create migration
- Apply migration
- Test entity changes

### **Hours 2-3: API Endpoints**
- Create workflow router
- Implement submit endpoint
- Implement approve/reject endpoints
- Implement cross-util endpoint
- Test endpoints with Postman/curl

### **Hour 4: Temporal Worker**
- Configure worker
- Register workflows + activities
- Start worker
- Test connection

### **Hours 5-6: End-to-End Testing**
- Create test data (roles, chains, matrices)
- Submit test proposal
- Approve via API
- Verify workflow completes
- Test cross-util flow (mock)

---

## ✅ **Success Criteria for Today**

By end of day, we should have:
- ✅ Complete workflow orchestration (done!)
- ✅ All activities implemented (done!)
- ✅ Entities updated with required fields
- ✅ API endpoints functional
- ✅ Temporal worker running
- ✅ Basic happy-path test working (proposal → approval → approved)
- 🟡 Cross-util flow (basic test, full UI tomorrow)

---

## 📝 **Tomorrow's Plan**

With backend complete, focus on:
1. Proposal detail page enhancements
2. Cross-util UI dialogs (all variants)
3. Workflow timeline visualization
4. Real-time status updates
5. Complete end-to-end testing

---

**Current Time Estimate:** 6 hours remaining for backend completion

**Ready to continue?** 🚀

Next: Update CrossUtilizationRequest entity (1 hour)

