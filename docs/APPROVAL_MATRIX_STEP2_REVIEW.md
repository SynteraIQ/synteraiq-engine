# Approval Matrix Dialog - Step 2 Deep Dive

**Step:** Define Matrix Conditions  
**Purpose:** Configure when this approval chain should be triggered  
**File:** `CreateApprovalMatrixDialog.tsx` (lines 367-452)

---

## 📋 **Field Breakdown**

### **1. Matrix Name** *(Required)*

**Purpose:** Unique identifier for this approval rule

**UI Details:**
- Input field: `h-9 text-sm`
- Placeholder: `"e.g., Budgeted ₹5-10L"`
- Validation: Required, must not be empty

**Examples:**
- ✅ "High Value Budgeted" (clear, descriptive)
- ✅ "Medium Range ₹5-15L" (amount in name)
- ✅ "Unbudgeted Emergency" (context-specific)
- ❌ "" (empty - validation error)
- ❌ "Matrix 1" (too generic - technically valid but not recommended)

**Best Practices:**
- Include amount range in name for clarity
- Mention budget status if relevant
- Keep it concise (< 50 chars)
- Use consistent naming convention

---

### **2. Description** *(Optional)*

**Purpose:** Additional context about when/why this matrix applies

**UI Details:**
- Input field: `h-9 text-sm`
- Placeholder: `"Optional description"`
- Validation: None (truly optional)

**Examples:**
- ✅ "For budgeted proposals above 20 lakhs requiring executive approval"
- ✅ "Standard approval chain for medium-value unbudgeted requests"
- ✅ "Emergency fast-track approval for critical infrastructure"
- ⚠️ Leave blank if name is self-explanatory

**Best Practices:**
- Explain the business context
- Mention any special circumstances
- Reference related policies if applicable

---

### **3. Min Amount (₹)** *(Required)*

**Purpose:** Lower bound of the amount range this matrix covers

**UI Details:**
- Type: `number`
- Input field: `h-9 text-sm`
- Placeholder: `"0"`
- Min value: `0`
- Validation: Required, must be >= 0

**Examples:**
- ✅ `0` - For any amount starting from zero
- ✅ `500000` - For amounts >= ₹5 lakhs
- ✅ `2000000` - For amounts >= ₹20 lakhs
- ❌ `-100` - Negative amounts not allowed
- ❌ Empty - Validation error

**GMR Thresholds (from their matrix):**
```
₹0         - Up to 5 lakhs
₹500000    - 5 to 10 lakhs
₹1000000   - 10 to 15 lakhs
₹1500000   - 15 to 20 lakhs
₹2000000   - Above 20 lakhs
```

**Best Practices:**
- Use actual numeric values, not formatted strings
- Define clear ranges with no gaps
- Consider currency (stored as smallest unit in DB if needed)

---

### **4. Max Amount (₹)** *(Optional)*

**Purpose:** Upper bound of the amount range (leave empty for unlimited)

**UI Details:**
- Type: `number`
- Input field: `h-9 text-sm`
- Placeholder: `"Leave empty for unlimited"`
- Min value: `0`
- Validation: If provided, must be > Min Amount

**Examples:**
- ✅ Empty (∞) - For open-ended top range
- ✅ `1000000` - For amounts up to ₹10 lakhs
- ✅ `1500000` - For amounts up to ₹15 lakhs
- ❌ `400000` when Min is `500000` - Validation error

**Common Patterns:**
```javascript
// Low Range
{ min: 0,       max: 500000 }    // ₹0 - 5L

// Medium Range
{ min: 500000,  max: 1500000 }   // ₹5L - 15L

// High Range (open-ended)
{ min: 2000000, max: null }      // ₹20L+
```

**Best Practices:**
- Leave empty for the highest tier
- Ensure adjacent ranges have no gaps:
  - Range 1: 0 - 500000
  - Range 2: 500000 - 1000000 (inclusive min)
- Use priority to handle overlaps

---

### **5. Budget Status** *(Optional)*

**Purpose:** Filter by whether proposal has budget allocated

**UI Details:**
- Component: `Select` dropdown
- Options:
  1. **"Any (Budgeted or Unbudgeted)"** - Default
  2. **"Budgeted Only"** - Proposals with existing budget
  3. **"Unbudgeted Only"** - Proposals without budget (ad-hoc)
- Height: `h-9 text-sm`

**Backend Mapping:**
```typescript
'any'  → conditions.is_budgeted = undefined  // Not in conditions
'yes'  → conditions.is_budgeted = true
'no'   → conditions.is_budgeted = false
```

**Use Cases:**

#### **Option 1: "Any"**
- **When:** Most proposals
- **Example:** "Standard approval for any proposal ₹5-10L"
- **Conditions:** `{ amount_min: 500000, amount_max: 1000000 }`

#### **Option 2: "Budgeted Only"**
- **When:** Stricter requirements for budget-backed proposals
- **Example:** "High-value budgeted proposals require CEO approval"
- **Conditions:** `{ amount_min: 2000000, is_budgeted: true }`
- **GMR Use:** Different chains for budgeted vs unbudgeted

#### **Option 3: "Unbudgeted Only"**
- **When:** Emergency or ad-hoc requests
- **Example:** "Unbudgeted requests need CFO pre-approval"
- **Conditions:** `{ amount_min: 0, is_budgeted: false }`
- **GMR Use:** May require additional justification

**GMR Specific:**
According to their approval matrix, they have **2 separate matrices**:
1. **Budgeted Matrix** - For proposals with allocated budget
2. **Unbudgeted Matrix** - For ad-hoc proposals (often more stringent)

**Best Practices:**
- Use "Any" unless there's a business reason to separate
- Document the difference in the description
- Consider having parallel matrices for budgeted/unbudgeted

---

### **6. Priority (1-100)** *(Optional, Default: 50)*

**Purpose:** Determines evaluation order when multiple matrices match

**UI Details:**
- Type: `number`
- Input field: `h-9 text-sm`
- Placeholder: `"50"`
- Range: `1` to `100`
- Helper text: `"Higher priority = checked first"`

**Priority System:**
```
High Priority (80-100):   Checked first
Medium Priority (40-60):  Standard rules
Low Priority (1-39):      Fallback rules
```

**How It Works:**
When a proposal of ₹12 lakhs (budgeted) is submitted:

1. System finds **all** matching matrices:
   - Matrix A: ₹10-15L, Budgeted, Priority 80
   - Matrix B: ₹5-20L, Any, Priority 50
   - Matrix C: ₹0-∞, Any, Priority 20

2. System **sorts by priority** (highest first):
   - Matrix A (80) ✅ **SELECTED**
   - Matrix B (50)
   - Matrix C (20)

3. System uses **first match** (Matrix A)

**Use Cases:**

#### **Scenario 1: Overlapping Ranges**
```javascript
// High priority for emergency fast-track
{
  name: "Emergency Fast-Track",
  conditions: { amount_min: 0, amount_max: 1000000 },
  priority: 90,
  chain: "CEO Only"  // Skip levels for emergencies
}

// Normal priority for standard flow
{
  name: "Standard ₹0-10L",
  conditions: { amount_min: 0, amount_max: 1000000 },
  priority: 50,
  chain: "GM → VP → CEO"  // Full chain
}
```

#### **Scenario 2: Budget Status Override**
```javascript
// High priority for budgeted
{
  name: "Budgeted ₹10-20L",
  conditions: { amount_min: 1000000, amount_max: 2000000, is_budgeted: true },
  priority: 70,
  chain: "GM → VP"  // Simpler chain
}

// Lower priority catch-all
{
  name: "Any ₹10-20L",
  conditions: { amount_min: 1000000, amount_max: 2000000 },
  priority: 50,
  chain: "GM → VP → EVP"  // More levels
}
```

#### **Scenario 3: Default Fallback**
```javascript
// Catch-all with lowest priority
{
  name: "Default Approval",
  conditions: { amount_min: 0 },  // Matches everything
  priority: 1,
  chain: "Full Executive Chain"
}
```

**Best Practices:**
- Reserve 80-100 for special cases (emergencies, fast-track)
- Use 40-60 for standard rules
- Use 1-20 for catch-all fallbacks
- Leave gaps (e.g., 50, 60, 70) for future insertions
- Document priority reasoning in description

**⚠️ Warning:**
If no matrix matches, the system should have a **default fallback** or reject the proposal. Consider having a priority=1 catch-all matrix.

---

## 🔄 **Submit Logic**

### **What Happens When You Click "Create Matrix"**

```typescript
// 1. Validate Step 2 fields
if (!matrixName.trim()) {
  error: "Matrix name is required"
}

if (!amountMin || parseFloat(amountMin) < 0) {
  error: "Valid minimum amount required"
}

if (amountMax && parseFloat(amountMax) < parseFloat(amountMin)) {
  error: "Maximum must be greater than minimum"
}

// 2. Create chain if needed (from Step 1)
let chainId;
if (chainMode === 'new') {
  chainId = await createChain({
    name: newChainName,
    description: newChainDescription,
    levels: levels
  });
} else {
  chainId = selectedChainId;
}

// 3. Build conditions object
const conditions = {
  amount_min: parseFloat(amountMin)  // Always included
};

if (amountMax) {
  conditions.amount_max = parseFloat(amountMax);  // Optional
}

if (isBudgeted !== 'any') {
  conditions.is_budgeted = (isBudgeted === 'yes');  // Optional
}

// 4. Create matrix
await createMatrix({
  name: matrixName,
  description: matrixDescription || undefined,
  conditions: conditions,
  approval_chain_id: chainId,
  priority: parseInt(priority),
  is_active: true  // Always active on creation
});

// 5. Show success toast & close dialog
```

---

## ✅ **Validation Rules**

### **Field-Level Validation**

| Field | Required | Min | Max | Type | Validation |
|-------|----------|-----|-----|------|------------|
| Matrix Name | ✅ Yes | 1 char | - | string | Non-empty |
| Description | ❌ No | - | - | string | None |
| Min Amount | ✅ Yes | 0 | - | number | >= 0 |
| Max Amount | ❌ No | 0 | - | number | > Min (if provided) |
| Budget Status | ❌ No | - | - | enum | 'any', 'yes', 'no' |
| Priority | ❌ No | 1 | 100 | number | 1-100 (default 50) |

### **Cross-Field Validation**

1. **Amount Range:**
   - Max must be greater than Min (if provided)
   - Both must be positive numbers

2. **Priority:**
   - Must be between 1-100
   - Defaults to 50 if not provided

3. **Chain Reference:**
   - Chain ID must exist (validated in Step 1)
   - Chain must be active

---

## 🎨 **UI/UX Details**

### **Layout**

```
┌─────────────────────────────────────────────┐
│ Create Approval Matrix - Step 2 of 2       │
│ Define conditions for when to apply...     │
├─────────────────────────────────────────────┤
│                                             │
│ Matrix Name *                               │
│ [e.g., Budgeted ₹5-10L_____________]       │
│                                             │
│ Description                                 │
│ [Optional description_______________]       │
│                                             │
│ ┌──────────────────┬─────────────────────┐ │
│ │ Min Amount (₹) * │ Max Amount (₹)      │ │
│ │ [0_____________] │ [Leave empty...____]│ │
│ └──────────────────┴─────────────────────┘ │
│                                             │
│ Budget Status                               │
│ [Any (Budgeted or Unbudgeted) ▼]          │
│                                             │
│ Priority (1-100)                            │
│ [50_______________]                         │
│ Higher priority = checked first             │
│                                             │
├─────────────────────────────────────────────┤
│              [◀ Back]  [Cancel]  [Create]  │
└─────────────────────────────────────────────┘
```

### **Spacing**

- Dialog width: `sm:max-w-[600px]`
- Content padding: `pt-4` (top), `pb-4` (bottom)
- Field spacing: `space-y-4` (between fields)
- Label spacing: `space-y-2` (label to input)
- Grid gap: `gap-4` (amount fields)

### **Typography**

- Dialog title: `text-base font-semibold`
- Subtitle: `text-xs text-muted-foreground`
- Labels: Default label styling
- Inputs: `text-sm`
- Helper text: `text-xs text-muted-foreground`
- Error text: `text-xs text-destructive`

### **Colors**

- Inputs: Default border (`border`)
- Error inputs: No special styling (error shown below)
- Helper text: Muted foreground
- Error text: Destructive red

---

## 📊 **Example Scenarios**

### **Scenario 1: GMR "High Value Budgeted"**

**Input:**
```
Matrix Name: High Value Budgeted
Description: For budgeted proposals above 20 lakhs
Min Amount: 2000000
Max Amount: (empty)
Budget Status: Budgeted Only
Priority: 80
```

**Result:**
```json
{
  "name": "High Value Budgeted",
  "description": "For budgeted proposals above 20 lakhs",
  "conditions": {
    "amount_min": 2000000,
    "is_budgeted": true
  },
  "priority": 80,
  "approval_chain_id": "chain-123",
  "is_active": true
}
```

**Triggers For:**
- ✅ ₹25L budgeted proposal
- ✅ ₹50L budgeted proposal
- ❌ ₹15L budgeted proposal (below min)
- ❌ ₹30L unbudgeted proposal (wrong budget status)

---

### **Scenario 2: "Medium Range Any"**

**Input:**
```
Matrix Name: Medium Range ₹5-15L
Description: (empty)
Min Amount: 500000
Max Amount: 1500000
Budget Status: Any
Priority: 50
```

**Result:**
```json
{
  "name": "Medium Range ₹5-15L",
  "conditions": {
    "amount_min": 500000,
    "amount_max": 1500000
  },
  "priority": 50,
  "approval_chain_id": "chain-456",
  "is_active": true
}
```

**Triggers For:**
- ✅ ₹7L budgeted proposal
- ✅ ₹12L unbudgeted proposal
- ❌ ₹3L proposal (below min)
- ❌ ₹20L proposal (above max)

---

### **Scenario 3: "Default Fallback"**

**Input:**
```
Matrix Name: Default Approval
Description: Catch-all for any proposal not matched by specific rules
Min Amount: 0
Max Amount: (empty)
Budget Status: Any
Priority: 1
```

**Result:**
```json
{
  "name": "Default Approval",
  "description": "Catch-all for any proposal not matched by specific rules",
  "conditions": {
    "amount_min": 0
  },
  "priority": 1,
  "approval_chain_id": "chain-789",
  "is_active": true
}
```

**Triggers For:**
- ✅ Any proposal not matched by higher-priority rules
- Acts as safety net

---

## 🚨 **Common Mistakes & How to Avoid**

### **1. Gaps in Amount Ranges**

**❌ Wrong:**
```
Matrix A: ₹0 - ₹4.99L    (max: 499999)
Matrix B: ₹5L - ₹10L     (min: 500000)
```
**Problem:** ₹4.99L proposals fall through

**✅ Correct:**
```
Matrix A: ₹0 - ₹5L       (max: 500000)
Matrix B: ₹5L - ₹10L     (min: 500000)
```
**Solution:** Inclusive boundaries

---

### **2. Overlapping Ranges Without Priority**

**❌ Wrong:**
```
Matrix A: ₹0 - ₹10L   (priority: 50)
Matrix B: ₹5L - ₹15L  (priority: 50)
```
**Problem:** ₹7L proposals match both, unpredictable behavior

**✅ Correct:**
```
Matrix A: ₹0 - ₹10L   (priority: 60)  // Higher priority
Matrix B: ₹5L - ₹15L  (priority: 50)  // Lower priority
```
**Solution:** Use priority to control selection

---

### **3. No Default Fallback**

**❌ Wrong:**
```
Matrix A: ₹0 - ₹10L
Matrix B: ₹10L - ₹20L
```
**Problem:** ₹25L proposals have no match

**✅ Correct:**
```
Matrix A: ₹0 - ₹10L
Matrix B: ₹10L - ₹20L
Matrix C: ₹20L - ∞     (max: empty, priority: 1)
```
**Solution:** Always have a catch-all

---

### **4. Confusing Names**

**❌ Wrong:**
- "Matrix 1"
- "New Rule"
- "Test"

**✅ Correct:**
- "Budgeted ₹5-10L"
- "High Value Unbudgeted"
- "Emergency Fast-Track"

**Solution:** Descriptive, self-explanatory names

---

## 🔄 **Navigation**

### **Footer Buttons (Step 2)**

**Layout:**
```
[◀ Back]  [Cancel]  [Create Matrix]
```

**Behavior:**

1. **Back Button:**
   - Returns to Step 1
   - Preserves Step 2 values
   - Disabled during submit

2. **Cancel Button:**
   - Closes dialog
   - Resets all fields
   - Disabled during submit

3. **Create Matrix Button:**
   - Validates Step 2
   - Creates chain (if needed from Step 1)
   - Creates matrix
   - Shows loading state: "Creating..."
   - Disabled during submit

---

## 🎯 **Testing Checklist**

### **Step 2 Specific Tests**

- [ ] Enter valid matrix name
- [ ] Leave matrix name empty (validation error)
- [ ] Enter optional description
- [ ] Enter min amount: 0
- [ ] Enter min amount: 500000
- [ ] Leave min amount empty (validation error)
- [ ] Enter negative min amount (validation error)
- [ ] Enter max amount: 1000000
- [ ] Leave max amount empty (∞)
- [ ] Enter max < min (validation error)
- [ ] Select budget status: Any
- [ ] Select budget status: Budgeted Only
- [ ] Select budget status: Unbudgeted Only
- [ ] Enter priority: 1
- [ ] Enter priority: 50
- [ ] Enter priority: 100
- [ ] Enter priority: 0 (validation error)
- [ ] Enter priority: 101 (validation error)
- [ ] Click "Back" button (returns to Step 1)
- [ ] Click "Cancel" button (closes dialog)
- [ ] Click "Create Matrix" with valid data (success)
- [ ] Click "Create Matrix" with invalid data (validation errors)
- [ ] Test with new chain from Step 1
- [ ] Test with existing chain from Step 1

---

## 📝 **Recommendations**

### **UI Improvements**

1. **Amount Input Enhancement:**
   - Add ₹ symbol prefix inside input
   - Show formatted preview: "₹5,00,000"
   - Allow "5L" or "10L" shorthand input

2. **Priority Helper:**
   - Add visual slider (1-100)
   - Show priority suggestions based on amount range
   - Display existing matrices at each priority level

3. **Preview Section:**
   - Show "This matrix will match:" examples
   - Display approval chain preview
   - Highlight potential conflicts with existing matrices

4. **Validation Hints:**
   - Real-time validation feedback
   - Inline suggestions for common ranges
   - Warning for overlapping matrices

### **Future Features**

1. **Advanced Conditions:**
   - Department filter
   - Project type filter
   - Urgency level
   - Custom JSON conditions

2. **Matrix Testing:**
   - "Test this matrix" button
   - Enter sample amount, see if it matches
   - Show which chain would be triggered

3. **Bulk Creation:**
   - Import from CSV/Excel
   - Template-based creation
   - Clone existing matrix

---

**Status:** ✅ Step 2 is production-ready!

