# Sample CapEx Workflow Definitions

This directory contains the 3 standard CapEx approval workflows that enable automatic workflow routing.

---

## 📋 **Workflows**

### **1. CapEx Standard Approval** (`capex_standard_approval.json`)
**When**: Budgeted proposals with sufficient budget

**Flow**:
1. Start → Validate Proposal
2. Check Budget (verification)
3. Match Approval Matrix
4. Multi-Level Approvals (GM, VP, EVP, etc. based on amount)
5. Mark Approved → Send Notification → End

**No cross-utilization steps** - Budget already available

---

### **2. CapEx Internal Cross-Util** (`capex_internal_crossutil.json`)
**When**: Budgeted proposals with insufficient budget + User chose "internal"

**Flow**:
1. Start → Validate → Check Budget
2. Create Cross-Util Request (internal)
3. Resolve HOD → HOD Reviews Initiator's Selections → Wait for Approval
4. Check if SPG Needed → (Conditional) SPG Approval
5. Transfer Budgets (same department)
6. Match Approval Matrix → Multi-Level Approvals
7. Mark Approved → Send Notification → End

**Key**: Initiator selects projects, HOD reviews

---

### **3. CapEx External Cross-Util** (`capex_external_crossutil.json`)
**When**: Unbudgeted OR (Budgeted + insufficient + User chose "external")

**Flow**:
1. Start → Validate
2. Create Cross-Util Request (external)
3. Resolve HOD → HOD Selects Sources (any dept) → Wait for Selection
4. Save HOD Selections
5. Resolve SPG → SPG Approval (MANDATORY) → Wait for Approval
6. Transfer Budgets (cross-department)
7. Match Approval Matrix → Multi-Level Approvals
8. Mark Approved → Send Notification → End

**Key**: HOD selects from any department, SPG always required

---

## 🚀 **How to Seed Workflows**

### **Step 1: Get Your Account ID**
```bash
# From database
psql -d synteraiq -c "SELECT id, slug, name FROM accounts;"

# Or from backend logs when you login
# Look for: account_id=...
```

### **Step 2: Run Seed Script**
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine

python scripts/seed_capex_workflows.py --account-id <your-account-uuid>
```

**Example**:
```bash
python scripts/seed_capex_workflows.py --account-id 8e217eb9-7b0a-485f-911f-2c74b597296a
```

**Output**:
```
================================================================================
SEEDING CAPEX WORKFLOWS
================================================================================
Account ID: 8e217eb9-7b0a-485f-911f-2c74b597296a

1. Creating 'CapEx Standard Approval' workflow...
✅ Created workflow: CapEx Standard Approval (ID: ...)

2. Creating 'CapEx Internal Cross-Util' workflow...
✅ Created workflow: CapEx Internal Cross-Util (ID: ...)

3. Creating 'CapEx External Cross-Util' workflow...
✅ Created workflow: CapEx External Cross-Util (ID: ...)

================================================================================
✅ ALL WORKFLOWS SEEDED SUCCESSFULLY
================================================================================
```

---

## 🧪 **Testing the Workflows**

### **Test 1: Standard Approval (No Cross-Util)**
```
1. Create proposal:
   - Department: IT
   - Category: Budgeted
   - AOP Project: "IT Infrastructure 2024" (₹10L available)
   - Amount: ₹3L

2. Click Submit

3. Expected:
   - ✅ Budget sufficient message
   - ✅ No cross-util UI shown
   - ✅ Workflow "CapEx Standard Approval" started
   - ✅ Goes directly to GM approval
```

### **Test 2: Internal Cross-Util**
```
1. Create proposal:
   - Department: Marketing
   - Category: Budgeted
   - AOP Project: "Digital Marketing" (₹5L available)
   - Amount: ₹12L

2. System shows:
   - ⚠️ Budget shortfall: ₹7L
   - Radio buttons: Internal vs External

3. User selects "Internal"

4. System shows project selector:
   - Lists Marketing projects with budget > 0

5. User selects:
   - Project A: ₹4L
   - Project B: ₹3L
   - Total: ₹7L ✅

6. Click Submit

7. Expected:
   - ✅ Workflow "CapEx Internal Cross-Util" started
   - ✅ HOD receives notification to review selections
   - ✅ Workflow waits for HOD approval signal
```

### **Test 3: External Cross-Util**
```
1. Create proposal:
   - Department: IT
   - Category: Unbudgeted
   - Amount: ₹10L

2. Click Submit

3. Expected:
   - ✅ Workflow "CapEx External Cross-Util" started
   - ✅ HOD receives notification to select sources
   - ✅ HOD can pick from ANY department
   - ✅ SPG approval mandatory
```

---

## 📝 **Workflow Definition Structure**

Each workflow JSON has:

```json
{
  "name": "Workflow Name",
  "description": "Description",
  "workflow_type": "approval",
  "is_active": true,
  "step_groups": [
    {
      "name": "Group Name",
      "execution_type": "sequential",  // or "parallel"
      "stop_on_failure": true,
      "steps": [
        {
          "id": "step_id",
          "name": "Step Name",
          "type": "agent",  // or "approval", "human_task", "start", "end"
          "agent_type": "agent_name",
          "inputs": {
            "param": "{{variable}}"  // Template variables
          },
          "timeout_seconds": 300,
          "retries": 2,
          "rules": [  // Optional conditional execution
            {
              "conditions": [...],
              "action": "EXECUTE"  // or "SKIP"
            }
          ]
        }
      ]
    }
  ]
}
```

---

## 🔧 **Customization**

### **To Modify Approval Levels:**
Edit the "Proposal Approval Chain" step group in each workflow:
- Add/remove approval levels
- Change business roles (GM, VP, EVP, etc.)
- Adjust timeouts
- Modify conditions (amount thresholds)

### **To Add Steps:**
Add to appropriate step_group:
- Notification steps
- Validation steps
- Custom agent steps
- Parallel approvals

### **To Change Routing:**
Modify `ProposalService._determine_workflow_for_proposal()`:
- Add new conditions
- Change workflow names
- Add department-specific routing

---

## 📊 **Workflow Comparison**

| Feature | Standard | Internal | External |
|---------|----------|----------|----------|
| Budget Status | Budgeted + Sufficient | Budgeted + Insufficient | Unbudgeted or Insufficient |
| Cross-Util | No | Yes (same dept) | Yes (any dept) |
| Initiator Selects | N/A | ✅ Yes | ❌ No |
| HOD Selects | N/A | ❌ No (reviews only) | ✅ Yes |
| SPG Approval | ❌ No | Conditional | ✅ Mandatory |
| Budget Transfer | ❌ No | ✅ Yes (internal) | ✅ Yes (external) |
| Approval Chain | ✅ Yes | ✅ Yes | ✅ Yes |

---

## ✅ **Verification**

After seeding, verify in database:

```sql
SELECT id, name, workflow_type, is_active
FROM workflow_definitions
WHERE account_id = '<your-account-id>'
ORDER BY name;
```

Expected output:
```
id                                   | name                          | workflow_type | is_active
-------------------------------------|-------------------------------|---------------|----------
<uuid>                               | CapEx External Cross-Util     | approval      | t
<uuid>                               | CapEx Internal Cross-Util     | approval      | t
<uuid>                               | CapEx Standard Approval       | approval      | t
```

---

## 🚀 **Ready to Test!**

Once seeded:
1. Start Temporal worker
2. Start backend
3. Start frontend
4. Create proposal
5. Watch workflow auto-start! 🎉

