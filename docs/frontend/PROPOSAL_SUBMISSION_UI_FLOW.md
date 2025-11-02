# Proposal Submission UI Flow - Complete Design

**Date**: October 26, 2025
**Clarification**: Initiator selects (for internal), then regular Submit button triggers automatic workflow

---

## 🎯 **Complete User Journey**

### **Scenario 1: Budgeted + Sufficient Budget**

```
Step 1: User fills form
- Name: "New Server Infrastructure"
- Amount: ₹3,00,000
- Category: Budgeted
- AOP Project: "IT Infrastructure 2024" (has ₹5L budget)

Step 2: User clicks "Check Budget" (optional) or "Submit"
- System checks: ₹3L requested, ₹5L available
- Result: ✅ Sufficient

Step 3: User clicks "Submit"
- Proposal saved with status="submitted"
- ✅ AUTOMATIC: Workflow "Standard Approval" starts
- User sees: "Proposal submitted for approval"
- HOD/GM receives notification
```

---

### **Scenario 2: Budgeted + Insufficient + Internal**

```
Step 1: User fills form
- Name: "Office Renovation"
- Amount: ₹10,00,000
- Category: Budgeted
- AOP Project: "Facilities 2024" (has ₹3L budget)

Step 2: System detects insufficient budget
- Requested: ₹10L
- Available: ₹3L
- Shortfall: ₹7L
- UI shows alert: "⚠️ Budget shortfall detected: ₹7,00,000"

Step 3: UI shows cross-util options
┌────────────────────────────────────────────┐
│ ⚠️ Budget Shortfall: ₹7,00,000            │
│                                            │
│ Cross-Utilization Required:                │
│                                            │
│ ○ Internal (Same Department)               │
│   Pick from your department's projects     │
│                                            │
│ ○ External (Other Departments)             │
│   HOD will select from other departments   │
│                                            │
└────────────────────────────────────────────┘

Step 4: User selects "Internal"
- UI shows: List of projects in same dept with budget > 0

┌────────────────────────────────────────────┐
│ Select Budget Sources (Total needed: ₹7L) │
│                                            │
│ ☑ Project A - Server Upgrade               │
│   Available: ₹5,00,000                     │
│   Allocate: [₹5,00,000] ←input            │
│                                            │
│ ☑ Project B - Network Infrastructure       │
│   Available: ₹2,50,000                     │
│   Allocate: [₹2,00,000] ←input            │
│                                            │
│ ☐ Project C - Software Licenses            │
│   Available: ₹1,00,000                     │
│                                            │
│ Total Selected: ₹7,00,000 / ₹7,00,000 ✅  │
│                                            │
└────────────────────────────────────────────┘

Step 5: User clicks "Submit" (regular submit, NOT "submit to HOD")
- Proposal saved with:
  - status = "submitted"
  - cross_util_type = "internal"
  - cross_util_initiator_selections = [
      {project_id: "A", amount: 500000},
      {project_id: "B", amount: 200000}
    ]
- ✅ AUTOMATIC: Workflow "Internal Cross-Util" starts
- HOD receives notification: "Review initiator's project selections"
- User sees: "Proposal submitted. HOD will review your selections."
```

---

### **Scenario 3: Budgeted + Insufficient + External**

```
Step 1: User fills form (same as Scenario 2)

Step 2-3: System shows budget shortfall and cross-util options

Step 4: User selects "External"
- NO project selection by initiator
- Just radio button selection

Step 5: User clicks "Submit"
- Proposal saved with:
  - status = "submitted"
  - cross_util_type = "external"
  - cross_util_initiator_selections = null
- ✅ AUTOMATIC: Workflow "External Cross-Util" starts
- HOD receives notification: "Select projects from any department"
- User sees: "Proposal submitted. HOD will select budget sources."
```

---

### **Scenario 4: Unbudgeted**

```
Step 1: User fills form
- Category: Unbudgeted

Step 2: User clicks "Submit"
- No budget check needed (not in AOP)
- Proposal saved with:
  - status = "submitted"
  - budget_status = "unbudgeted"
  - cross_util_type = "external" (automatic)
- ✅ AUTOMATIC: Workflow "External Cross-Util" starts
- HOD receives notification
```

---

## 🎨 **UI Components Needed**

### **1. Budget Check Alert** (Show after amount entry)
```tsx
<BudgetShortfallAlert
  shortfall={700000}
  available={300000}
  required={1000000}
  onCrossUtilTypeSelect={(type) => setValue('cross_util_type', type)}
/>
```

### **2. Internal Project Selector** (Show if internal selected)
```tsx
<InternalProjectSelector
  departmentId={proposal.department_id}
  fiscalYear={proposal.fiscal_year}
  requiredAmount={shortfall}
  onSelectionsChange={(selections) =>
    setValue('cross_util_initiator_selections', selections)
  }
/>
```

### **3. Enhanced Submit Button** (Smart behavior)
```tsx
<Button onClick={handleSubmit}>
  {cross_util_type === 'none' && 'Submit for Approval'}
  {cross_util_type === 'internal' && 'Submit (HOD will review your selections)'}
  {cross_util_type === 'external' && 'Submit (HOD will select sources)'}
</Button>
```

---

## 📋 **Implementation Order**

1. ✅ Update schema (done)
2. ⏳ Create budget check API hook
3. ⏳ Create BudgetShortfallAlert component
4. ⏳ Create InternalProjectSelector component
5. ⏳ Update FormProposal to show conditional UI
6. ⏳ Update backend to handle new fields

---

**Shall I continue creating these UI components?** 🚀
