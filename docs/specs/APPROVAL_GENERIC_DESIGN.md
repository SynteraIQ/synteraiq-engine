# 🎯 Generic Approval System Design

**Date:** October 25, 2025
**Goal:** Make approval system work for ANY customer, not just GMR

---

## 🌍 **The Generic Challenge**

### **Different Customers, Different Needs:**

**Customer A (GMR):**
- 5 amount ranges
- Budgeted vs Unbudgeted
- 5 approval levels (GM, VP, EVP, Dy.CEO, CEO)

**Customer B (Tech Startup):**
- 3 amount ranges
- Department-based routing
- 3 approval levels (Team Lead, Director, CEO)

**Customer C (Manufacturing):**
- 7 amount ranges
- Category-based (Safety, Production, R&D)
- 4 approval levels per category
- Different chains for each plant/location

**How do we support ALL of them generically?** 🤔

---

## 💡 **Generic Design: Condition-Based Routing**

### **Core Concept:**
Don't hardcode dimensions. Let customers define **conditions** that route to **approval chains**.

### **Entities:**

#### **1. ApprovalMatrix (The "What/When")**
```python
class ApprovalMatrix(BaseEntity, StandardEntityMixin):
    """
    Defines WHEN this approval chain applies.
    Generic condition matching.
    """
    __tablename__ = "approval_matrices"

    # Scoping
    account_id: UUID
    workspace_id: Optional[UUID]  # NULL = account-level
    playbook_id: Optional[UUID]   # NULL = all playbooks

    # Identification
    name: str  # "₹5-10L Budgeted" or "IT Expenses >₹10L"
    description: Optional[str]
    priority: int  # Higher priority = check first (1-100)
    is_active: bool

    # Conditions (JSON - flexible!)
    conditions: JSON = {
        "amount_min": 500000,
        "amount_max": 1000000,
        "is_budgeted": true,
        "category": "IT",           # Optional
        "department_id": "uuid",    # Optional
        "urgency": "normal",        # Optional
        "proposal_type": "capex"    # Optional
    }

    # What to do when conditions match
    approval_chain_id: UUID  # Link to ApprovalChain

    # Relationships
    chain: Mapped["ApprovalChain"]
```

#### **2. ApprovalChain (The "Who")**
```python
class ApprovalChain(BaseEntity, StandardEntityMixin):
    """
    Defines WHO approves (reusable across matrices).
    """
    __tablename__ = "approval_chains"

    account_id: UUID

    # Identification
    name: str  # "GM Only" or "Full Executive Chain"
    description: Optional[str]

    # Levels
    levels: Mapped[List["ApprovalLevel"]]
```

#### **3. ApprovalLevel (The "How")**
```python
class ApprovalLevel(BaseEntity, StandardEntityMixin):
    """
    Single approver in a chain.
    """
    __tablename__ = "approval_levels"

    chain_id: UUID
    level_order: int  # 1, 2, 3...

    # Role Resolution (links to BusinessRole via RoleMap)
    role_code: str  # "GM", "VP", "CFO", "IT_HEAD"
    role_title: str  # Display name

    # Level behavior (optional)
    sla_hours: Optional[int]
    can_delegate: bool = False
    is_parallel: bool = False  # Future: parallel approval
```

---

## 🎯 **How It Works (Generic Matching)**

### **When Proposal Submitted:**
```python
async def get_approval_chain(proposal):
    # 1. Build condition object from proposal
    conditions = {
        "amount": proposal.total_cost,
        "is_budgeted": proposal.is_budgeted,
        "category": proposal.category,
        "department_id": proposal.department_id,
        "urgency": proposal.urgency
    }

    # 2. Find matching matrix (by priority order)
    matrices = get_active_matrices(
        workspace_id=proposal.workspace_id,
        playbook_id=proposal.playbook_id
    ).order_by(priority.desc())

    for matrix in matrices:
        if match_conditions(matrix.conditions, conditions):
            return matrix.chain  # Found it!

    # 3. Fallback to default chain
    return get_default_chain()


def match_conditions(matrix_conditions, proposal_conditions):
    """
    Generic condition matcher.
    Only checks conditions that matrix defines.
    """
    for key, expected_value in matrix_conditions.items():
        if key.endswith("_min"):
            field = key.replace("_min", "")
            if proposal_conditions[field] < expected_value:
                return False
        elif key.endswith("_max"):
            field = key.replace("_max", "")
            if proposal_conditions[field] > expected_value:
                return False
        else:
            # Exact match
            if proposal_conditions.get(key) != expected_value:
                return False

    return True  # All conditions matched!
```

---

## 📋 **Example Configurations**

### **GMR Setup:**

**ApprovalChain 1: "GM Only"**
- Level 1: GM

**ApprovalChain 2: "GM + VP"**
- Level 1: GM
- Level 2: VP

**ApprovalChain 3: "Full Executive"**
- Level 1: GM
- Level 2: VP
- Level 3: EVP
- Level 4: Dy. CEO
- Level 5: CEO

**ApprovalMatrix Records:**
```javascript
// Budgeted, ₹0-5L
{
  name: "Budgeted ₹0-5L",
  conditions: { amount_min: 0, amount_max: 500000, is_budgeted: true },
  approval_chain_id: "gm-only",
  priority: 10
}

// Unbudgeted, ₹0-5L
{
  name: "Unbudgeted ₹0-5L",
  conditions: { amount_min: 0, amount_max: 500000, is_budgeted: false },
  approval_chain_id: "gm-vp",
  priority: 9
}

// Budgeted, >₹20L
{
  name: "Budgeted >₹20L",
  conditions: { amount_min: 2000001, is_budgeted: true },
  approval_chain_id: "gm-vp-evp",
  priority: 5
}

// Unbudgeted, >₹20L
{
  name: "Unbudgeted >₹20L",
  conditions: { amount_min: 2000001, is_budgeted: false },
  approval_chain_id: "full-executive",
  priority: 4
}
```

---

### **Tech Startup Setup:**

**ApprovalChain 1: "Team Lead"**
- Level 1: Team Lead

**ApprovalChain 2: "Director + CEO"**
- Level 1: Director
- Level 2: CEO

**ApprovalMatrix Records:**
```javascript
// Small amounts
{
  name: "Under $5K",
  conditions: { amount_min: 0, amount_max: 5000 },
  approval_chain_id: "team-lead",
  priority: 10
}

// Medium amounts
{
  name: "$5K-$20K",
  conditions: { amount_min: 5001, amount_max: 20000 },
  approval_chain_id: "director-ceo",
  priority: 9
}
```

---

## 🎨 **UI Design (Generic)**

### **List View:**
```
┌─────────────────────────────────────────────────────┐
│ Approval Matrices                      [+ New Rule] │
├─────────────────────────────────────────────────────┤
│ Name              │ Conditions        │ Approval    │
├─────────────────────────────────────────────────────┤
│ Budgeted ₹0-5L   │ Amount: ₹0-5L     │ GM          │
│                   │ Budgeted: Yes     │             │
├─────────────────────────────────────────────────────┤
│ Unbudgeted ₹0-5L │ Amount: ₹0-5L     │ GM → VP     │
│                   │ Budgeted: No      │             │
├─────────────────────────────────────────────────────┤
│ IT Emergency     │ Category: IT      │ GM → IT Head│
│                   │ Urgency: High     │             │
└─────────────────────────────────────────────────────┘
```

### **Create Dialog (Step-by-Step):**
```
┌──────────────────────────────────────┐
│ Step 1: Define Conditions        [X] │
├──────────────────────────────────────┤
│ Rule Name: [Budgeted ₹5-10L____]    │
│                                      │
│ Amount Range:                        │
│   Min: [₹5,00,000  ]                │
│   Max: [₹10,00,000 ]                │
│                                      │
│ Additional Conditions (Optional):    │
│ ☑ Budgeted in AOP                   │
│   Value: [Yes ▼]                    │
│                                      │
│ ☐ Proposal Category                 │
│ ☐ Department                         │
│ ☐ Urgency Level                      │
│                                      │
│        [Cancel]  [Next: Approvers →]│
└──────────────────────────────────────┘

┌──────────────────────────────────────┐
│ Step 2: Define Approval Chain    [X] │
├──────────────────────────────────────┤
│ Select Existing Chain:               │
│ [Create New Chain ▼]                │
│                                      │
│ OR Build New Chain:                  │
│ ┌──────────────────────────────────┐ │
│ │ Level 1: [GM ▼] General Manager │ │
│ │ Level 2: [VP ▼] Vice President  │ │
│ │ [+ Add Level]                    │ │
│ └──────────────────────────────────┘ │
│                                      │
│ Priority: [10_____] (higher = first)│
│                                      │
│     [← Back]  [Cancel]  [Create]    │
└──────────────────────────────────────┘
```

---

## ✅ **Benefits of This Generic Design**

### **For GMR:**
✅ Can configure budgeted vs unbudgeted
✅ Can add category-based rules later
✅ Can add department-specific rules later
✅ Can reuse approval chains across conditions

### **For Any Customer:**
✅ Define ANY condition combination
✅ Flexible JSON conditions
✅ Priority-based matching
✅ Reusable approval chains
✅ No code changes needed

### **For Developers:**
✅ Clean, extensible entities
✅ Simple matching logic
✅ Easy to test
✅ Future-proof

---

## 🚀 **Implementation Plan**

### **Entities to Create:**
1. ✅ `ApprovalMatrix` - Conditions + chain reference
2. ✅ `ApprovalChain` - Reusable approval sequences
3. ✅ `ApprovalLevel` - Individual approvers

### **Migration:**
1. Create new tables
2. Migrate existing `approval_thresholds` (if any)
3. Seed default GMR configuration

### **Time Estimate:**
- Backend: 3-4 hours
- Frontend: 3-4 hours
- **Total: 6-8 hours**

---

**This design is generic, flexible, and still KISS!**

**Ready to build it?** 🎯
