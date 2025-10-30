# Customer Enhancements - Discussion & Design 📋

**Date:** 2025-10-31
**Purpose:** Design 4 critical enhancements for today's demo
**Status:** Discussion phase before implementation

---

## 🎯 Enhancement 1: Auto-Generate Project Numbers

### Requirement from Image:

**Format:** `{DEPT_CODE}-{YYYY}-{XXX}`

**Examples:**
- AERO → `AR-2025-001`
- IT → `IT-2025-001`
- HR → `HR-2025-001`

**Department Code Mapping:**
```
AERO → AR
AOCC → AP
ARFF → AF
ASO → AS
Cargo → CG
CFL → CF
Corp Comm → CC
FMS → FM
EM → EM
GTD → GT
Guest Relations → GR
HR → HR
IT → IT
Landscape → LP
Non-Aero → NA
P & C → PC
P&E → PE
Pax Ex → PX
S & V → SV
Environment → EV
Safety → SA
TOPS → TO
Transportation → TP
Innovex → IX
```

---

### Questions to Clarify:

**Q1: Where to generate?**
- Option A: AOP Project number (when uploading AOP)?
- Option B: Proposal number (when creating proposal)?

**Q2: Department code source?**
- Option A: From Department entity (add `code` field)?
- Option B: Hardcoded mapping in config?
- Option C: From upload file column?

**Q3: Counter scope?**
- By department per year? (AR-2025-001, AR-2025-002)
- Global per year? (001, 002, 003 regardless of dept)
- By department all-time? (AR-001, AR-002 forever)

**Q4: What if department not in mapping?**
- Fallback to department name initials?
- Error and require code?
- Use generic code?

---

### Recommended Design:

**Option A: Department Entity with Code** ⭐

```python
# 1. Add code to Department entity
class Department:
    code = Column(String(10), unique=True)  # 'AR', 'IT', 'HR'
    name = Column(String(255))              # 'AERO', 'IT', 'HR'

# 2. Auto-generate on AOP upload
project_no = f"{department.code}-{fiscal_year}-{sequence:03d}"

# 3. Sequence: Department + Year scoped
SELECT MAX(project_no) FROM aop_projects
WHERE department_id = ? AND fiscal_year = ?
→ AR-2025-005 → Next = AR-2025-006
```

**Implementation Time:** 1-2 hours
- Migration to add code to departments
- Update proposal number generation
- Add sequence tracking

---

## 🎯 Enhancement 2: Add Available Budget Field

### Current State:

**AOPProjectYear has:**
```python
planned = Column(DECIMAL(15, 2))  # Total budget
# ❌ No available_budget field
```

**Calculated on-the-fly:**
```python
@property
def available_budget(self):
    # From budget_allocations table
    return total - allocated - reserved
```

---

### Requirement:

**Add explicit field or keep calculated?**

**Option A: Keep Calculated** ⭐ (Recommended)
```python
# In budget_allocations table (already exists!)
@property
def available_budget(self) -> Decimal:
    return self.total_budget - self.allocated_amount - self.reserved
```

**Benefit:** Always accurate, no sync issues

**Option B: Add Field to AOPProjectYear**
```python
available_budget = Column(DECIMAL(15, 2))
# Needs to be updated on every proposal approval/rejection
# Risk: Can get out of sync
```

**Risk:** Data inconsistency

---

### Questions:

**Q1: Which table needs available_budget?**
- AOPProjectYear (project planning)?
- BudgetAllocation (actual tracking)? ← Already has it!

**Q2: Display where?**
- AOP project list?
- Proposal creation form?
- Cross-util allocation?

**Recommendation:** Use existing `budget_allocations.available_budget` property!

---

## 🎯 Enhancement 3: Linked Proposals Display

### Requirement:

**"Upon clicking any project, all linked proposals to be displayed"**

---

### Questions:

**Q1: Which view?**
- AOP Project detail page?
- Budget allocation detail page?
- New page?

**Q2: "Linked" means?**
- Proposals using this project's budget (cross-util)?
- Proposals tagged with this AOP project?
- All proposals from same department?

**Q3: What to show?**
```
Project: MLCP (₹2 Crores)

Linked Proposals:
1. PROP-001: Equipment (₹50L) - Approved
2. PROP-002: Software (₹30L) - Pending
3. PROP-005: Maintenance (₹20L) - Cross-util donor

Total Allocated: ₹1 Crore
Available: ₹1 Crore
```

---

### Recommended Design:

**API Endpoint:**
```
GET /finance/capex/aop/projects/{project_id}/proposals
```

**Returns:**
```json
{
    "project": {
        "id": "uuid",
        "name": "MLCP",
        "total_budget": 20000000,
        "available_budget": 10000000
    },
    "proposals": [
        {
            "id": "uuid",
            "proposal_no": "AR-2025-001",
            "name": "Equipment",
            "amount": 5000000,
            "status": "approved",
            "link_type": "primary"  // or "cross_util_donor", "cross_util_receiver"
        }
    ],
    "budget_summary": {
        "total": 20000000,
        "allocated": 8000000,
        "pending": 2000000,
        "available": 10000000
    }
}
```

**Implementation Time:** 1-2 hours

---

## 🎯 Enhancement 4: Budget Summary in Details

### Requirement:

**Under details, show:**
- Total Budget
- Approved Budget (allocated to approved proposals)
- Pending Budget (reserved by pending proposals)
- Available Budget = Total - Approved - Pending

---

### Questions:

**Q1: Which "details"?**
- AOP Project detail page?
- Department detail page?
- Budget allocation page?
- All of above?

**Q2: Level of detail?**
- Just numbers?
- Breakdown by proposal?
- Timeline/history?

---

### Recommended Design:

**Add to AOP Project Detail / Budget Allocation Detail:**

```typescript
<Card>
  <CardHeader>Budget Summary</CardHeader>
  <CardContent>
    <BudgetSummaryDisplay
      totalBudget={20000000}
      approvedBudget={8000000}
      pendingBudget={2000000}
      availableBudget={10000000}
    />

    // Breakdown
    <BudgetBreakdown>
      - Approved Proposals: ₹80L (5 proposals)
      - Pending Approvals: ₹20L (2 proposals)
      - Available: ₹1 Cr
    </BudgetBreakdown>
  </CardContent>
</Card>
```

**Data Source:**
```
GET /finance/budget/allocations/{allocation_id}
```

**Response includes:**
```json
{
    "total_budget": 20000000,
    "allocated_amount": 8000000,  // Approved
    "reserved": 2000000,           // Pending
    "available_budget": 10000000,  // Calculated

    "breakdown": {
        "approved_proposals_count": 5,
        "pending_proposals_count": 2,
        "cross_util_allocations": 3
    }
}
```

**Implementation Time:** 1 hour (mostly frontend)

---

## 📊 Implementation Priority

| Enhancement | Backend | Frontend | Migration | Total Time | Priority |
|-------------|---------|----------|-----------|------------|----------|
| 1. Auto Project No | 1 hour | 30 min | 30 min | 2 hours | 🔴 HIGH |
| 2. Available Budget | 0 (exists!) | 30 min | 0 | 30 min | 🟢 LOW |
| 3. Linked Proposals | 1 hour | 1 hour | 0 | 2 hours | 🟠 MEDIUM |
| 4. Budget Summary | 30 min | 1 hour | 0 | 1.5 hours | 🟠 MEDIUM |

**Total: 6 hours**

---

## 🎯 Recommended Approach

### Phase 1: Quick Wins (1 hour) - For Demo Today

**Do Enhancement 2 & 4 first:**
- Use existing available_budget property ✅
- Add budget summary display ✅
- **Impact:** Shows budget tracking working!

### Phase 2: Project Numbers (2 hours) - After Demo

**Do Enhancement 1:**
- Add department codes
- Auto-generate project numbers
- Migration for existing data

### Phase 3: Linked Proposals (2 hours) - Post-Demo

**Do Enhancement 3:**
- API endpoint
- UI display
- Proposal linkage

---

## 📝 Detailed Questions for Each

### Enhancement 1: Project Numbers

1. **Where to store department codes?**
   - In Department entity? ✅ (Best)
   - In configuration file?
   - Hardcoded?

2. **Sequence counter:**
   - Per department per year? ✅ (Recommended: AR-2025-001, AR-2025-002)
   - Global counter?

3. **Existing projects:**
   - Regenerate all project numbers?
   - Keep existing, use new format for new projects?

4. **Frontend:**
   - Auto-generate on save?
   - Show preview before save?
   - Allow manual edit?

---

### Enhancement 2: Available Budget

**Already exists in `budget_allocations` table!**

**Just need to:**
1. Return in API response ✅ (already returned)
2. Display in frontend ✅ (30 min)

---

### Enhancement 3: Linked Proposals

1. **Link definition:**
   - Proposal.aop_project_id = project? ✅
   - Cross-util allocations pointing to project? ✅
   - Both? ✅

2. **Display:**
   - Separate tab in project detail?
   - Inline list?
   - Expandable section?

3. **Filters:**
   - Show all proposals?
   - Filter by status?
   - Group by type (primary, donor, receiver)?

---

### Enhancement 4: Budget Summary

1. **Display location:**
   - AOP Project detail page? ✅
   - Department page?
   - Budget dashboard?

2. **Level of detail:**
   - Just 4 numbers (Total, Approved, Pending, Available)? ✅
   - With breakdown?
   - With chart?

3. **Real-time:**
   - Refresh on approval?
   - Poll for updates?
   - Static until page refresh?

---

## 🚀 My Recommendation for TODAY'S DEMO

### Do First (1 hour):

**Enhancement 2 + 4: Budget Display**
- Show available_budget (already exists in backend!)
- Add budget summary component
- **Impact:** Proves budget tracking works! ✅

**Why:**
- Quick win (1 hour)
- High visual impact
- Core to demo
- Uses existing data

---

### Do After Demo:

**Enhancement 1: Project Numbers (2 hours)**
- Add department codes
- Auto-generation logic
- Migration

**Enhancement 3: Linked Proposals (2 hours)**
- API endpoint
- UI display

---

## 💬 Which approach do you prefer?

**Option A: Quick wins for demo (1 hour)**
- Do Enhancement 2 + 4 now
- Project numbers + linked proposals after demo

**Option B: All 4 enhancements (6 hours)**
- Implement everything before demo
- Longer timeline

**Option C: Just project numbers (2 hours)**
- Most visible change
- Skip budget display

**What would you like to prioritize for today's demo?**

