# Cross-Utilization - Actual GMR Flow

**Date:** October 26, 2025  
**Source:** User clarification (actual GMR process)

---

## 🎯 **The Correct Flow**

### **Trigger Condition**
```
IF proposal.requested_amount > department.budget_available
THEN trigger Cross-Utilization
```

**Key Point:** This is for **budgeted proposals** where department has **insufficient budget**, not unbudgeted proposals.

---

## 🔄 **Complete Flow**

### **Step 1: Initiator Raises Budgeted Proposal**

**User Action:**
```
User (Initiator) creates proposal:
  - Name: "New Server Infrastructure"
  - Amount: ₹50,00,000 (₹50L)
  - Budget Status: BUDGETED
  - Department: IT Department
```

**System Check:**
```python
# Get department's available budget
dept_budget = await get_department_budget(proposal.department_id)

if proposal.amount > dept_budget.available:
    trigger_cross_utilization = True
    shortfall = proposal.amount - dept_budget.available
```

**Example:**
```
Requested: ₹50,00,000
Available: ₹30,00,000
Shortfall: ₹20,00,000 ⚠️
```

---

### **Step 2: System Triggers Cross-Utilization**

**UI Display:**
```
┌─────────────────────────────────────────────────┐
│ ⚠️ Budget Shortfall Detected                   │
├─────────────────────────────────────────────────┤
│ Requested Amount:  ₹50,00,000                  │
│ Available Budget:  ₹30,00,000                  │
│ Shortfall:         ₹20,00,000                  │
│                                                 │
│ Cross-utilization is required to proceed.      │
│                                                 │
│ [Request Budget Reallocation]                  │
└─────────────────────────────────────────────────┘
```

**User clicks:** "Request Budget Reallocation"

---

### **Step 3: Initiator Selects Type (Internal vs External)**

**Dialog:**
```
┌─────────────────────────────────────────────────┐
│ Cross-Utilization Request                       │
├─────────────────────────────────────────────────┤
│ Shortfall Amount: ₹20,00,000                   │
│                                                 │
│ Select Type:                                    │
│                                                 │
│ ○ Internal Cross-Utilization                   │
│   Reallocate from projects within IT Dept      │
│   (HOD approval only if needed)                 │
│                                                 │
│ ○ External Cross-Utilization                   │
│   Request from other departments                │
│   (HOD + Strategic approval required)           │
│                                                 │
│             [Cancel]  [Next]                    │
└─────────────────────────────────────────────────┘
```

**Decision Point:**
- **Internal:** Borrow from other projects in **same department** (IT → IT)
- **External:** Borrow from projects in **other departments** (IT → Marketing)

---

### **Step 4A: INTERNAL Cross-Utilization Flow**

**User selects:** Internal

**System Action:**
```python
# Get all projects in SAME department with available budget
available_projects = await get_projects_with_budget(
    department_id=proposal.department_id,  # Same dept (IT)
    min_available_budget=1  # Budget > 0
)
```

**UI Display:**
```
┌─────────────────────────────────────────────────────────┐
│ Select Projects for Budget Reallocation                 │
│ (Internal - IT Department)                              │
├─────────────────────────────────────────────────────────┤
│ Required Amount: ₹20,00,000                             │
│                                                         │
│ Available Projects:                                     │
│                                                         │
│ ☐ Server Upgrade Project                               │
│   Available Budget: ₹15,00,000                          │
│   [ Amount to use: ₹_________ ]                         │
│                                                         │
│ ☐ Network Infrastructure                               │
│   Available Budget: ₹10,00,000                          │
│   [ Amount to use: ₹_________ ]                         │
│                                                         │
│ ☐ Cloud Migration                                      │
│   Available Budget: ₹8,00,000                           │
│   [ Amount to use: ₹_________ ]                         │
│                                                         │
│ Total Selected: ₹0 / ₹20,00,000                         │
│                                                         │
│         [Back]  [Submit to HOD for Approval]            │
└─────────────────────────────────────────────────────────┘
```

**Initiator Action:**
```
1. Select "Server Upgrade Project"
2. Enter: ₹15,00,000
3. Select "Network Infrastructure"
4. Enter: ₹5,00,000
5. Total: ₹20,00,000 ✅ (matches shortfall)
6. Click "Submit to HOD for Approval"
```

**System Creates:**
```json
{
  "type": "internal",
  "requesting_department_id": "dept-it",
  "requested_amount": 2000000,
  "allocations": [
    {
      "source_project_id": "project-server-upgrade",
      "amount": 1500000,
      "requested_by_initiator": true
    },
    {
      "source_project_id": "project-network-infra",
      "amount": 500000,
      "requested_by_initiator": true
    }
  ],
  "status": "pending_hod_approval"
}
```

**Approval Flow (Internal):**
```
IF (budget_available_in_dept >= requested_amount):
    HOD reviews → Approves/Edits → Done
ELSE:
    HOD reviews → Strategic Group approves → Done
```

---

### **Step 4B: EXTERNAL Cross-Utilization Flow**

**User selects:** External

**Dialog:**
```
┌─────────────────────────────────────────────────┐
│ External Cross-Utilization Request              │
├─────────────────────────────────────────────────┤
│ Requesting Department: IT Department            │
│ Required Amount: ₹20,00,000                     │
│                                                 │
│ Justification: *                                │
│ [Why is this required from other departments?] │
│ [____________________________________________]  │
│                                                 │
│             [Cancel]  [Submit Request]          │
└─────────────────────────────────────────────────┘
```

**System Creates:**
```json
{
  "type": "external",
  "requesting_department_id": "dept-it",
  "requested_amount": 2000000,
  "justification": "Critical infrastructure for company-wide initiative",
  "status": "pending_hod_approval"
}
```

**Approval Flow (External):**
```
1. IT HOD reviews → Approves
2. Strategic Planning Group (SPG) reviews → Approves
3. SPG allocates budgets from other departments
4. Source department HODs can edit required amounts
5. Final approval
6. Budget transferred
```

**Note:** For external, the **initiator does NOT select source projects**. The SPG handles that.

---

## 📋 **Detailed Step-by-Step**

### **INTERNAL Cross-Utilization (Same Department)**

#### **Step 1: Initiator Selects Projects**
```
User sees:
  - List of projects in IT dept with budget > 0
  - Can select multiple projects
  - Must specify amount from each project
  - Total must match shortfall
```

#### **Step 2: Submit to HOD**
```
Status: "pending_hod_approval"
Notification: IT HOD receives notification
```

#### **Step 3A: HOD Reviews (Budget Available)**
```
IF (total_dept_budget >= requested_amount):
    HOD can:
      - Approve as-is
      - Edit amounts from projects
      - Reject
    
    IF approved:
        Status: "approved"
        Next: Transfer budgets (automatic)
```

#### **Step 3B: HOD Reviews (Budget NOT Available)**
```
IF (total_dept_budget < requested_amount):
    HOD reviews → Forwards to SPG
    
    Status: "pending_strategic_approval"
    
    SPG can:
      - Approve
      - Reject
    
    IF approved:
        Status: "approved"
        Next: Transfer budgets
```

---

### **EXTERNAL Cross-Utilization (Different Departments)**

#### **Step 1: Initiator Provides Justification**
```
User enters:
  - Why external budget is needed
  - Business justification
  - No project selection (SPG handles this)
```

#### **Step 2: Submit to HOD**
```
Status: "pending_hod_approval"
Notification: IT HOD receives notification
```

#### **Step 3: HOD Approves**
```
IT HOD reviews justification
  - Approve: Forward to SPG
  - Reject: Request cancelled

Status: "pending_strategic_approval"
```

#### **Step 4: SPG Allocates Sources**
```
SPG (Strategic Planning Group):
  1. Reviews request
  2. Identifies source departments/projects
  3. Allocates amounts from multiple sources
  4. Notifies source department HODs

Example Allocation:
  - ₹10L from Marketing Project A
  - ₹7L from HR Project B
  - ₹3L from Finance Project C
```

#### **Step 5: Source HOD Review (Optional Edit)**
```
Marketing HOD receives:
  - Request for ₹10L from Project A
  - Can EDIT the amount/project
  - Can suggest alternative project

Example:
  - Original: ₹10L from Project A
  - HOD edits: ₹10L from Project B instead
```

#### **Step 6: Final SPG Approval**
```
SPG reviews all edits
  - Final approve
  - Transfer budgets
  
Status: "approved"
Next: Transfer budgets
```

---

## 🎭 **All Approval Combinations**

### **Internal Cross-Utilization**

| Scenario | Budget Available? | HOD Action | SPG Required? | Outcome |
|----------|-------------------|------------|---------------|---------|
| 1 | Yes (dept has enough) | Approve | No | ✅ Approved |
| 2 | Yes | Edit amounts | No | ✅ Approved (modified) |
| 3 | Yes | Reject | No | ❌ Rejected |
| 4 | No (dept insufficient) | Review | Yes | → SPG |
| 5 | No | Review | Yes → SPG Approve | ✅ Approved |
| 6 | No | Review | Yes → SPG Reject | ❌ Rejected |

---

### **External Cross-Utilization**

| Step | Actor | Action | Next |
|------|-------|--------|------|
| 1 | Initiator | Submit with justification | HOD |
| 2 | Requesting HOD | Approve | SPG |
| 2 | Requesting HOD | Reject | ❌ End |
| 3 | SPG | Allocate sources | Source HODs |
| 4 | Source HODs | Approve as-is OR Edit | SPG |
| 5 | SPG | Final approve | ✅ Transfer |
| 5 | SPG | Reject | ❌ End |

---

## 🏗️ **Entity Updates Needed**

### **CrossUtilizationRequest**

**Add Fields:**
```python
class CrossUtilizationRequest:
    # ... existing fields ...
    
    # NEW FIELDS:
    type: str  # "internal" | "external"
    justification: str | None  # Required for external
    initiator_selected_sources: bool  # True for internal, False for external
    
    # Approval tracking
    hod_approved_at: datetime | None
    hod_approved_by: UUID | None
    spg_approved_at: datetime | None
    spg_approved_by: UUID | None
```

---

### **CrossUtilizationAllocation**

**Add Fields:**
```python
class CrossUtilizationAllocation:
    # ... existing fields ...
    
    # NEW FIELDS:
    allocated_by: str  # "initiator" | "spg" | "source_hod"
    original_amount: Decimal | None  # Before HOD edit
    edited_by: UUID | None  # Source HOD who edited
    edited_at: datetime | None
    edit_reason: str | None
```

---

## 🎯 **Updated Implementation Plan**

### **Phase 1: Entity & Backend (4-5h)**

1. **Update Entities**
   - Add `type` field to CrossUtilizationRequest
   - Add `justification` field
   - Add approval tracking fields
   - Add edit tracking to CrossUtilizationAllocation

2. **Create Resolution Service**
   - Check budget availability
   - Calculate shortfall
   - Determine if cross-util needed

3. **Create Cross-Util Service Methods**
   - `create_internal_request()`
   - `create_external_request()`
   - `hod_approve()`
   - `spg_allocate_sources()`
   - `source_hod_edit_allocation()`
   - `spg_final_approve()`
   - `transfer_budgets()`

---

### **Phase 2: Frontend UI (6-8h)**

#### **2.1 Proposal Detail - Budget Check (1h)**
```tsx
// In Proposal Detail Page
const budgetStatus = await checkBudgetAvailability(proposal);

{budgetStatus.shortfall > 0 && (
  <Alert variant="warning">
    <AlertCircle className="h-4 w-4" />
    <AlertTitle>Budget Shortfall Detected</AlertTitle>
    <AlertDescription>
      <div className="space-y-2 mt-2">
        <div className="flex justify-between text-sm">
          <span>Requested:</span>
          <span className="font-mono">₹{formatAmount(proposal.amount)}</span>
        </div>
        <div className="flex justify-between text-sm">
          <span>Available:</span>
          <span className="font-mono">₹{formatAmount(budgetStatus.available)}</span>
        </div>
        <div className="flex justify-between text-sm font-semibold">
          <span>Shortfall:</span>
          <span className="font-mono text-destructive">₹{formatAmount(budgetStatus.shortfall)}</span>
        </div>
        <Button onClick={() => setShowCrossUtilDialog(true)} className="w-full mt-2">
          Request Budget Reallocation
        </Button>
      </div>
    </AlertDescription>
  </Alert>
)}
```

#### **2.2 Cross-Util Type Selection Dialog (1h)**
```tsx
<Dialog open={showCrossUtilDialog}>
  <DialogContent>
    <DialogHeader>
      <DialogTitle>Cross-Utilization Request</DialogTitle>
      <DialogDescription>
        Shortfall: ₹{formatAmount(shortfall)}
      </DialogDescription>
    </DialogHeader>
    
    <div className="space-y-4">
      <Label>Select Type:</Label>
      
      <div className="space-y-2">
        <Button
          variant={type === 'internal' ? 'default' : 'outline'}
          onClick={() => setType('internal')}
          className="w-full justify-start"
        >
          <div className="flex flex-col items-start">
            <span className="font-semibold">Internal Cross-Utilization</span>
            <span className="text-xs text-muted-foreground">
              Reallocate from projects within {department.name}
            </span>
          </div>
        </Button>
        
        <Button
          variant={type === 'external' ? 'default' : 'outline'}
          onClick={() => setType('external')}
          className="w-full justify-start"
        >
          <div className="flex flex-col items-start">
            <span className="font-semibold">External Cross-Utilization</span>
            <span className="text-xs text-muted-foreground">
              Request budget from other departments
            </span>
          </div>
        </Button>
      </div>
    </div>
    
    <DialogFooter>
      <Button variant="outline" onClick={onClose}>Cancel</Button>
      <Button onClick={handleNext} disabled={!type}>Next</Button>
    </DialogFooter>
  </DialogContent>
</Dialog>
```

#### **2.3 Internal - Project Selection UI (2h)**
```tsx
<Dialog open={showProjectSelection}>
  <DialogContent className="sm:max-w-[700px]">
    <DialogHeader>
      <DialogTitle>Select Projects for Reallocation</DialogTitle>
      <DialogDescription>
        Internal cross-utilization within {department.name}
      </DialogDescription>
    </DialogHeader>
    
    <div className="space-y-4">
      {/* Progress */}
      <div className="p-3 bg-muted rounded-md">
        <div className="flex justify-between text-sm mb-1">
          <span>Required:</span>
          <span className="font-mono">₹{formatAmount(shortfall)}</span>
        </div>
        <div className="flex justify-between text-sm font-semibold">
          <span>Selected:</span>
          <span className={cn(
            "font-mono",
            totalSelected === shortfall ? "text-green-600" : "text-orange-600"
          )}>
            ₹{formatAmount(totalSelected)}
          </span>
        </div>
        {totalSelected !== shortfall && (
          <p className="text-xs text-muted-foreground mt-1">
            {totalSelected < shortfall 
              ? `₹${formatAmount(shortfall - totalSelected)} remaining`
              : `₹${formatAmount(totalSelected - shortfall)} over budget`
            }
          </p>
        )}
      </div>
      
      {/* Projects List */}
      <div className="space-y-2 max-h-96 overflow-y-auto">
        {projects.map(project => (
          <div key={project.id} className="border rounded-md p-3">
            <div className="flex items-start gap-3">
              <Checkbox
                checked={selectedProjects.includes(project.id)}
                onCheckedChange={(checked) => handleProjectToggle(project.id, checked)}
              />
              <div className="flex-1">
                <div className="font-medium text-sm">{project.name}</div>
                <div className="text-xs text-muted-foreground mt-0.5">
                  Available: ₹{formatAmount(project.available_budget)}
                </div>
                
                {selectedProjects.includes(project.id) && (
                  <div className="mt-2">
                    <Label className="text-xs">Amount to use:</Label>
                    <Input
                      type="number"
                      value={allocations[project.id] || ''}
                      onChange={(e) => handleAmountChange(project.id, e.target.value)}
                      placeholder="Enter amount"
                      max={project.available_budget}
                      className="h-8 text-xs mt-1"
                    />
                  </div>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
    
    <DialogFooter>
      <Button variant="outline" onClick={onBack}>Back</Button>
      <Button 
        onClick={handleSubmitToHOD}
        disabled={totalSelected !== shortfall}
      >
        Submit to HOD for Approval
      </Button>
    </DialogFooter>
  </DialogContent>
</Dialog>
```

#### **2.4 External - Justification UI (1h)**
```tsx
<Dialog open={showExternalJustification}>
  <DialogContent>
    <DialogHeader>
      <DialogTitle>External Cross-Utilization Justification</DialogTitle>
      <DialogDescription>
        Requesting ₹{formatAmount(shortfall)} from other departments
      </DialogDescription>
    </DialogHeader>
    
    <div className="space-y-4">
      <div className="space-y-2">
        <Label>Justification *</Label>
        <Textarea
          value={justification}
          onChange={(e) => setJustification(e.target.value)}
          placeholder="Explain why budget is needed from other departments..."
          rows={5}
          className="text-sm"
        />
        <p className="text-xs text-muted-foreground">
          This will be reviewed by your HOD and the Strategic Planning Group
        </p>
      </div>
    </div>
    
    <DialogFooter>
      <Button variant="outline" onClick={onBack}>Back</Button>
      <Button 
        onClick={handleSubmitExternal}
        disabled={!justification.trim()}
      >
        Submit Request
      </Button>
    </DialogFooter>
  </DialogContent>
</Dialog>
```

---

## 🎯 **HOD Approval UI**

### **Internal - HOD Review**

```tsx
<Dialog open={showHODReview}>
  <DialogContent className="sm:max-w-[700px]">
    <DialogHeader>
      <DialogTitle>Review Internal Cross-Utilization</DialogTitle>
      <DialogDescription>
        Request from: {initiator.name}
      </DialogDescription>
    </DialogHeader>
    
    <div className="space-y-4">
      {/* Request Summary */}
      <div className="border rounded-md p-3 bg-muted/30">
        <div className="text-sm font-semibold mb-2">Request Details</div>
        <div className="space-y-1 text-sm">
          <div className="flex justify-between">
            <span>Proposal:</span>
            <span className="font-medium">{proposal.name}</span>
          </div>
          <div className="flex justify-between">
            <span>Required Amount:</span>
            <span className="font-mono">₹{formatAmount(request.requested_amount)}</span>
          </div>
          <div className="flex justify-between">
            <span>Type:</span>
            <Badge>Internal</Badge>
          </div>
        </div>
      </div>
      
      {/* Selected Projects (Editable by HOD) */}
      <div className="space-y-2">
        <Label>Budget Sources (You can edit):</Label>
        {request.allocations.map(allocation => (
          <div key={allocation.id} className="border rounded-md p-3">
            <div className="flex items-center justify-between mb-2">
              <span className="font-medium text-sm">{allocation.source_project.name}</span>
              <Badge variant="outline">₹{formatAmount(allocation.source_project.available_budget)} available</Badge>
            </div>
            <div className="flex items-center gap-2">
              <Label className="text-xs">Amount:</Label>
              <Input
                type="number"
                value={allocation.amount}
                onChange={(e) => handleEditAllocation(allocation.id, e.target.value)}
                max={allocation.source_project.available_budget}
                className="h-8 text-xs w-32"
              />
            </div>
          </div>
        ))}
        
        <div className="flex justify-between text-sm font-semibold pt-2 border-t">
          <span>Total:</span>
          <span className="font-mono">₹{formatAmount(totalAllocated)}</span>
        </div>
      </div>
      
      {/* Department Budget Check */}
      {departmentBudget < request.requested_amount && (
        <Alert variant="warning">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription className="text-xs">
            Department budget (₹{formatAmount(departmentBudget)}) is less than requested amount.
            This will require Strategic Planning Group approval.
          </AlertDescription>
        </Alert>
      )}
    </div>
    
    <DialogFooter>
      <Button variant="outline" onClick={handleReject}>Reject</Button>
      <Button onClick={handleHODApprove}>
        {departmentBudget >= request.requested_amount ? 'Approve' : 'Forward to SPG'}
      </Button>
    </DialogFooter>
  </DialogContent>
</Dialog>
```

---

### **External - HOD Review**

```tsx
<Dialog open={showExternalHODReview}>
  <DialogContent>
    <DialogHeader>
      <DialogTitle>Review External Cross-Utilization</DialogTitle>
    </DialogHeader>
    
    <div className="space-y-4">
      <div className="border rounded-md p-3 bg-muted/30">
        <div className="space-y-2 text-sm">
          <div><strong>Requesting Department:</strong> {department.name}</div>
          <div><strong>Amount:</strong> ₹{formatAmount(request.requested_amount)}</div>
          <div><strong>Initiator:</strong> {initiator.name}</div>
        </div>
      </div>
      
      <div className="space-y-2">
        <Label>Justification:</Label>
        <div className="border rounded-md p-3 bg-background text-sm">
          {request.justification}
        </div>
      </div>
      
      <Alert>
        <Info className="h-4 w-4" />
        <AlertDescription className="text-xs">
          If approved, this will be forwarded to Strategic Planning Group for source allocation.
        </AlertDescription>
      </Alert>
    </div>
    
    <DialogFooter>
      <Button variant="outline" onClick={handleReject}>Reject</Button>
      <Button onClick={handleForwardToSPG}>Approve & Forward to SPG</Button>
    </DialogFooter>
  </DialogContent>
</Dialog>
```

---

## 🔧 **Backend Service Methods Needed**

### **1. Budget Check Service**
```python
async def check_budget_availability(proposal_id: UUID):
    """
    Check if department has enough budget for proposal.
    
    Returns:
    {
        "available": Decimal,
        "required": Decimal,
        "shortfall": Decimal,
        "has_sufficient": bool
    }
    """
```

### **2. Cross-Util Creation**
```python
async def create_internal_cross_util_request(
    proposal_id: UUID,
    allocations: List[{source_project_id, amount}],
    current_user_id: UUID
):
    """
    Create internal cross-util request with user-selected projects.
    """

async def create_external_cross_util_request(
    proposal_id: UUID,
    justification: str,
    current_user_id: UUID
):
    """
    Create external cross-util request with justification.
    SPG will allocate sources later.
    """
```

### **3. HOD Approval**
```python
async def hod_approve_cross_util(
    request_id: UUID,
    edited_allocations: List[{allocation_id, new_amount}] | None,
    hod_user_id: UUID
):
    """
    HOD approves and optionally edits allocations.
    
    Logic:
    - If internal + budget available → Approve directly
    - If internal + budget insufficient → Forward to SPG
    - If external → Always forward to SPG
    """
```

### **4. SPG Allocation (External)**
```python
async def spg_allocate_sources(
    request_id: UUID,
    allocations: List[{source_project_id, amount}],
    spg_user_id: UUID
):
    """
    SPG allocates budget sources for external requests.
    
    Creates CrossUtilizationAllocation records.
    Notifies source department HODs.
    """
```

### **5. Source HOD Edit**
```python
async def source_hod_edit_allocation(
    allocation_id: UUID,
    new_amount: Decimal | None,
    alternative_project_id: UUID | None,
    hod_user_id: UUID,
    reason: str
):
    """
    Source department HOD can edit their allocation.
    
    Options:
    - Change amount from same project
    - Change to different project in their dept
    - Reject their portion (set amount to 0)
    """
```

### **6. SPG Final Approval**
```python
async def spg_final_approve(
    request_id: UUID,
    spg_user_id: UUID
):
    """
    SPG final approval after source HOD edits.
    
    Triggers budget transfer.
    Resumes proposal workflow.
    """
```

### **7. Budget Transfer**
```python
async def transfer_budgets(request_id: UUID):
    """
    Execute actual budget transfers.
    
    For each allocation:
    1. Deduct from source project
    2. Add to requesting proposal/department
    3. Create budget transaction audit trail
    4. Update BudgetAllocation records
    """
```

---

## 📊 **State Machine**

### **Cross-Util Request States**

```
draft
  ↓
pending_hod_approval (after initiator submits)
  ↓
[HOD Approves]
  ↓
  ├─ [Internal + Budget Available] → approved
  ├─ [Internal + Budget Insufficient] → pending_strategic_approval
  └─ [External] → pending_strategic_approval
  ↓
[SPG Allocates Sources] (external only)
  ↓
pending_source_hod_review (external only)
  ↓
[Source HODs Edit/Approve]
  ↓
pending_spg_final_approval
  ↓
[SPG Final Approval]
  ↓
approved
  ↓
[Budget Transfer]
  ↓
completed
```

---

## ✅ **Implementation Checklist**

### **Backend:**
- [ ] Add `type`, `justification` fields to CrossUtilizationRequest entity
- [ ] Add approval tracking fields (hod_approved_at, spg_approved_at)
- [ ] Add edit tracking to CrossUtilizationAllocation
- [ ] Create migration
- [ ] Implement budget check service
- [ ] Implement create_internal_request
- [ ] Implement create_external_request
- [ ] Implement hod_approve
- [ ] Implement spg_allocate_sources
- [ ] Implement source_hod_edit_allocation
- [ ] Implement spg_final_approve
- [ ] Implement transfer_budgets
- [ ] Add all API endpoints

### **Frontend:**
- [ ] Budget status display in proposal detail
- [ ] "Request Reallocation" button
- [ ] Type selection dialog (Internal vs External)
- [ ] Internal: Project selection UI with amount inputs
- [ ] External: Justification textarea
- [ ] HOD review dialog (internal - with edit capability)
- [ ] HOD review dialog (external - justification only)
- [ ] SPG allocation UI (external)
- [ ] Source HOD edit UI (external)
- [ ] SPG final approval UI
- [ ] Status tracking and timeline

---

## 🎯 **Success Criteria**

**Internal Flow:**
```
✅ Initiator selects projects from same dept
✅ Total matches shortfall exactly
✅ HOD can approve or edit amounts
✅ If dept budget sufficient → Direct approval
✅ If dept budget insufficient → SPG approval
✅ Budget transfers correctly
```

**External Flow:**
```
✅ Initiator provides justification only
✅ HOD reviews justification
✅ SPG allocates sources from other depts
✅ Source HODs can edit their allocations
✅ SPG final approval
✅ Budget transfers correctly
```

---

**Ready to start implementation?** 

**Recommended approach:**
1. Start with entities and migration (30 min)
2. Build backend services (4-5h)
3. Build frontend UI (6-8h)
4. Test all combinations (2-3h)

**Shall we begin?** 🚀

