# Playbook Testing Guide - Complete Workflow

**Date:** October 27, 2025
**Status:** Ready for Testing ✅

---

## 🎯 Testing Objective

Validate the complete playbook integration for CapEx:
1. Create a CapExIQ playbook
2. Upload AOP projects with playbook context
3. Create proposals with playbook context
4. Execute workflows with playbook-specific rules

---

## 📋 Pre-Testing Checklist

### Backend Running
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
python -m uvicorn api_gateway.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend Running
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-ui
npm run dev
```

### Database Migrations Applied
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
alembic upgrade head
```

---

## 🧪 Test Suite

### Test 1: Create CapExIQ Playbook via Admin UI

#### Steps:
1. Navigate to admin UI playbook page (exact URL TBD - you have admin UI)
2. Click "Create Playbook"
3. Fill in the form:
   ```
   Name: CapEx Intelligence
   Code: capex-iq
   Version: 1.0.0
   Domain: finance
   Status: active
   is_custom: false (native playbook)
   Description: Native playbook for capital expenditure management
   ```
4. Click "Save"
5. **Copy the playbook UUID** from the response/list

#### Expected Result:
✅ Playbook created successfully
✅ UUID visible in list or response
✅ Status shows "active"

#### If Fails:
- Check if playbooks admin UI exists
- Check backend logs for errors
- Verify `playbooks` table exists

---

### Test 2: AOP Upload with Playbook Context

#### Steps:
1. Navigate to:
   ```
   http://localhost:3000/beezops/finance/capex/aop?playbook_id=<UUID_FROM_TEST1>
   ```
   (Replace <UUID_FROM_TEST1> with actual UUID)

2. Select an Excel file with AOP projects
3. Enter fiscal year (e.g., 2025)
4. Click "Upload"

#### Expected Result:
✅ Upload starts processing
✅ Progress bar shows (0% → 100%)
✅ Success toast: "Created X projects, Updated Y projects"
✅ Projects appear in list with playbook_id set

#### Backend Logs Should Show:
```
INFO: === AOP Upload Started ===
INFO: Playbook: CapEx Intelligence (ID: <uuid>, Version: 1.0.0)
INFO: File: projects.xlsx (12345 bytes)
INFO: ✅ Playbook validated
```

#### If Fails:
**Error: "Playbook Required"**
- Did you add `?playbook_id=<uuid>` to URL?
- Check browser console for searchParams

**Error: "Playbook not found"**
- UUID is incorrect
- Playbook was deleted
- Check playbooks table in database

**Error: "Playbook does not belong to your account"**
- Wrong account_id in playbook
- Check current_user.account_id matches playbook.account_id

---

### Test 3: AOP Upload WITHOUT Playbook (Negative Test)

#### Steps:
1. Navigate to:
   ```
   http://localhost:3000/beezops/finance/capex/aop
   ```
   (No playbook_id in URL)

2. Try to upload a file

#### Expected Result:
✅ Frontend shows error BEFORE API call:
```
"Playbook Required"
"Please create a CapExIQ playbook in the admin UI first, then navigate to this page with ?playbook_id=<uuid> in the URL."
```
✅ No API call made
✅ User is guided on what to do

---

### Test 4: Verify Database Records

#### Query 1: Check playbook was created
```sql
SELECT id, name, code, version, status, is_custom, account_id
FROM playbooks
WHERE code = 'capex-iq';
```

#### Expected:
```
id: <uuid>
name: CapEx Intelligence
code: capex-iq
version: 1.0.0
status: active
is_custom: false
account_id: <your_account_id>
```

#### Query 2: Check AOP projects have playbook_id
```sql
SELECT id, project_no, name, playbook_id, department_id, fiscal_year
FROM aop_projects
WHERE playbook_id IS NOT NULL
LIMIT 5;
```

#### Expected:
```
All rows have playbook_id set to the UUID from Test 1
```

#### Query 3: Check for orphan projects (should be 0)
```sql
SELECT COUNT(*)
FROM aop_projects
WHERE playbook_id IS NULL;
```

#### Expected:
```
count: 0  (no orphan projects)
```

---

### Test 5: Proposal Create with Playbook (Future)

#### Steps:
1. Navigate to proposals page with playbook context
2. Create a proposal
3. Verify playbook_id is sent and saved

#### Expected Result:
✅ Proposal created with playbook_id
✅ Workflow uses playbook-specific rules

---

## 🐛 Troubleshooting Guide

### Error: "playbook_id is required"

**Cause:** Frontend not sending playbook_id
**Fix:** Add `?playbook_id=<uuid>` to URL

### Error: "Playbook not found: <uuid>"

**Cause:** Playbook doesn't exist or was deleted
**Fix:**
1. Check playbooks table: `SELECT * FROM playbooks WHERE id = '<uuid>';`
2. If missing, create new playbook
3. If exists, check account_id matches

### Error: "Playbook does not belong to your account"

**Cause:** Playbook.account_id ≠ CurrentUser.account_id
**Fix:**
1. Check current user: `/api/v1/core/auth/me`
2. Check playbook: `SELECT account_id FROM playbooks WHERE id = '<uuid>';`
3. They must match

### Error: "Playbook is not active. Status: draft"

**Cause:** Playbook status is not 'active'
**Fix:** Update playbook status via admin UI or SQL:
```sql
UPDATE playbooks SET status = 'active' WHERE id = '<uuid>';
```

### Frontend shows "Unknown error occurred"

**Cause:** Error not extracted properly from backend response
**Fix:** Check browser console → Network tab → Response
**Expected:** Should see `detail.message` in response

---

## ✅ Success Criteria

**Test is successful when:**
1. ✅ Playbook created via admin UI
2. ✅ AOP upload works with playbook_id in URL
3. ✅ All AOP projects have playbook_id set
4. ✅ No orphan projects (playbook_id IS NULL)
5. ✅ Error messages are clear and actionable
6. ✅ Backend logs show playbook name and version

---

## 📊 Next Steps After Testing

### If Tests Pass ✅
1. Apply same pattern to Proposal Create
2. Create global playbook context provider
3. Remove URL query param requirement (use context)
4. Test full workflow: AOP → Proposal → Workflow → Approval

### If Tests Fail ❌
1. Review error messages (backend and frontend)
2. Check database state (playbooks, aop_projects)
3. Verify account_id consistency
4. Fix issues and re-test

---

## 🎉 Long-term Vision

### Phase 1 (Current):
- ✅ Backend enforces playbook_id
- ✅ Frontend passes via URL query param
- ✅ Works but requires manual URL editing

### Phase 2 (Next Sprint):
- Playbook context provider (auto-adds to all API calls)
- Playbook selector in UI (if multiple instances)
- Persistent playbook selection (localStorage)

### Phase 3 (Future):
- Playbook marketplace
- One-click playbook installation
- Version migration tools
- Multi-playbook workspace support

---

**Ready to test!** 🚀

Create the CapExIQ playbook via admin UI, then test the AOP upload!

