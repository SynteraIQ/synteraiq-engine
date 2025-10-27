# AOP Upload Testing Guide

**Date:** October 27, 2025
**Purpose:** Test AOP upload flow before testing proposal workflows

---

## 🎯 Why Start with AOP Upload?

AOP (Annual Operating Plan) establishes the **baseline budget** for each department/project. This is required for:
1. ✅ Budget availability checks in proposals
2. ✅ Cross-utilization project selection
3. ✅ Workflow routing decisions (budgeted vs unbudgeted)

---

## 📋 Prerequisites

### 1. Backend Running
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
python -m uvicorn api_gateway.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend Running
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-ui
npm run dev
```

### 3. Database Ready
- Migrations applied: ✅
- Sample account/workspace created: ✅
- User logged in: ✅

---

## 📁 Sample AOP Data

### Option 1: Create Sample Excel File

Create an Excel file named `GMR_AOP_FY2024.xlsx` with these columns:

| Project Name | Project Code | Department | Budget Allocated | Fiscal Year | Description |
|--------------|--------------|------------|------------------|-------------|-------------|
| Terminal Expansion Phase 1 | TE-2024-001 | Infrastructure | 50000000 | 2024 | New terminal building |
| Runway Maintenance | RM-2024-002 | Operations | 15000000 | 2024 | Annual runway resurfacing |
| IT System Upgrade | IT-2024-003 | IT | 8000000 | 2024 | ERP system upgrade |
| Security Enhancement | SE-2024-004 | Security | 12000000 | 2024 | New security systems |
| Retail Space Development | RSD-2024-005 | Commercial | 25000000 | 2024 | New retail outlets |

### Option 2: Use Pre-made Sample
(If you have a pre-made sample file, use that instead)

---

## 🧪 Testing Steps

### Step 1: Navigate to AOP Upload
1. Open browser: `http://localhost:3000/beezops/finance/capex/aop-upload`
2. Verify Linear-style interface loads
3. Check for:
   - ✅ Clean layout
   - ✅ Upload area visible
   - ✅ IQPanel chat available (right side)

### Step 2: Upload File
1. **Click "Choose File"** or drag & drop your Excel file
2. **Fill in form:**
   - Fiscal Year: `2024`
   - Version Note: `Initial FY2024 budget upload`
   - Validate Only: `No` (uncheck for actual upload)

3. **Click "Upload & Process"**

### Step 3: Verify Upload Progress
Watch for:
- ✅ File validation starts
- ✅ Progress indicator shows
- ✅ Success message appears
- ✅ Upload history updates

### Step 4: Check Backend Logs
```bash
# Watch backend logs
tail -f /tmp/backend.log

# Look for:
✅ "AOP upload started"
✅ "Validating file format"
✅ "Processing X rows"
✅ "Budget allocations created"
✅ "Upload completed successfully"
```

### Step 5: Verify Data in Database
```bash
# Connect to your database
psql -U <user> -d <database>

# Check AOP projects created
SELECT
    project_name,
    project_code,
    fiscal_year,
    budget_allocated
FROM aop_projects
WHERE fiscal_year = 2024;

# Check budget allocations
SELECT
    entity_type,
    entity_id,
    fiscal_year,
    allocated_amount,
    spent_amount,
    available_amount
FROM budget_allocations
WHERE fiscal_year = 2024;
```

### Step 6: Verify in UI
1. Navigate to: `http://localhost:3000/beezops/finance/capex/aop-projects`
2. Check:
   - ✅ All uploaded projects appear in list
   - ✅ Budget amounts are correct
   - ✅ Fiscal year filter works
   - ✅ Search works
   - ✅ Can click into project details

---

## ✅ Success Criteria

### Upload Success
- ✅ File uploads without errors
- ✅ All rows processed (X/X success rate)
- ✅ Budget allocations created for each project
- ✅ Upload history record created

### Data Integrity
- ✅ Project names match Excel
- ✅ Budget amounts are correct (in base currency)
- ✅ Department associations correct
- ✅ Fiscal year set properly

### UI/UX
- ✅ Linear-style table displays correctly
- ✅ Search and filters work
- ✅ No console errors
- ✅ Loading states work properly

---

## 🐛 Common Issues & Fixes

### Issue 1: "Department not found"
**Cause:** Department name in Excel doesn't match database
**Fix:**
1. Check department names in database:
   ```sql
   SELECT id, name FROM departments;
   ```
2. Update Excel to match exact names (case-sensitive)

### Issue 2: "Invalid fiscal year"
**Cause:** Fiscal year in wrong format or missing
**Fix:** Ensure fiscal year is a 4-digit number (e.g., 2024, not FY24)

### Issue 3: "Budget allocation failed"
**Cause:** Budget amount in wrong format
**Fix:**
- Ensure amounts are numeric (no commas, currency symbols)
- Use decimal format: `50000000.00` not `5,00,00,000`

### Issue 4: "Workspace not found"
**Cause:** User doesn't have workspace context
**Fix:**
1. Check workspace membership:
   ```sql
   SELECT * FROM workspace_memberships WHERE user_id = '<user_id>';
   ```
2. Ensure `X-Workspace-Id` header is set (or AOP is account-level)

---

## 📊 Expected Database State After Upload

### Tables Updated
1. `aop_projects` - 5 new rows
2. `aop_project_years` - 5 new rows (linking projects to FY2024)
3. `budget_allocations` - 5 new rows (one per project)
4. `aop_upload_history` - 1 new row (the upload record)
5. `audit_logs` - Multiple entries for tracking

### Sample Query Results
```sql
-- Check total budget allocated
SELECT
    fiscal_year,
    COUNT(*) as project_count,
    SUM(budget_allocated) as total_budget
FROM aop_projects
GROUP BY fiscal_year;

-- Expected: FY2024, 5 projects, ₹110,000,000
```

---

## 🚀 Next Steps After Successful Upload

1. ✅ **Verify budget data is available**
2. ✅ **Test budget check API:**
   ```bash
   curl -X GET "http://localhost:8000/api/v1/finance/budget-check?department_id=<dept_id>&fiscal_year=2024&amount=5000000"
   ```
3. ✅ **Test project fetch with budget:**
   ```bash
   curl -X GET "http://localhost:8000/api/v1/finance/aop/projects/with-budget?department_id=<dept_id>&fiscal_year=2024"
   ```
4. ✅ **Create a proposal** to test workflow routing

---

## 🎯 Ready for Proposal Testing

Once AOP upload is successful and verified:
1. Budget baseline established ✅
2. Projects available for cross-utilization ✅
3. Ready to test 3 workflow scenarios:
   - Standard approval (budgeted, sufficient)
   - Internal cross-util (budgeted, insufficient, same dept)
   - External cross-util (budgeted, insufficient, other dept)

---

**Let's upload that AOP data and get started!** 🚀

