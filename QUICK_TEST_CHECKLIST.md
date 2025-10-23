# Quick Testing Checklist - RBAC & Membership Management

## 🚀 Quick Start

### 1. Start the Servers
```bash
# Terminal 1: API Server
cd /Users/sudha/GMR/CapEX/synteraiq-engine
source venv/bin/activate
uvicorn api_gateway.main:app --reload --port 8000

# Terminal 2: UI Server
cd /Users/sudha/GMR/CapEX/synteraiq-ui/apps/admin
npm run dev
```

### 2. Run Automated Tests (Optional)
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
./scripts/test_rbac_data_isolation.sh
```

---

## ✅ Manual Testing Checklist

### Test 1: Department Membership UI ✅

**Steps**:
1. Open: `http://localhost:3000/beezops/departments`
2. Click **Users icon** on any department
3. **Add a user**:
   - Search for user
   - Select from dropdown
   - Choose role (Member/Lead/Coordinator/Viewer)
   - Click "Add"
   - ✅ User appears in list
   - ✅ Toast: "User assigned to department successfully"

4. **Change user role**:
   - Click role dropdown next to user
   - Select different role
   - ✅ Badge updates
   - ✅ Toast: "User role updated successfully"

5. **Remove user**:
   - Click UserMinus icon
   - ✅ User disappears
   - ✅ Toast: "User removed from department successfully"

**Expected**: All operations work smoothly, no errors

---

### Test 2: Workspace Membership UI ✅

**Steps**:
1. Open: `http://localhost:3000/beezops/workspaces`
2. Click **Users icon** on any workspace
3. **Add a user**:
   - Search for user
   - Select from dropdown
   - Choose status (Active/Invited/Suspended)
   - Click "Add"
   - ✅ User appears in list
   - ✅ Toast: "User assigned to workspace successfully"

4. **Change user status**:
   - Click status dropdown
   - Select different status
   - ✅ Badge updates
   - ✅ Toast: "User status updated successfully"

5. **Remove user**:
   - Click UserMinus icon
   - ✅ User disappears
   - ✅ Toast: "User removed from workspace successfully"

**Expected**: All operations work smoothly, no errors

---

### Test 3: Workspace Data Isolation ✅

#### Scenario A: Single-Workspace User
**Setup**:
1. Create user: `test-user@example.com`
2. Assign to **only** Workspace A
3. Create proposals in Workspace A and Workspace B

**Test**:
1. Login as `test-user@example.com`
2. Navigate to: `http://localhost:3000/beezops/finance/capex`
3. Check proposals list

**Expected**:
- ✅ Shows **only** Workspace A proposals
- ✅ Does **NOT** show Workspace B proposals
- ✅ No workspace selector needed (auto-selected)

---

#### Scenario B: Multi-Workspace User
**Setup**:
1. Create user: `multi-user@example.com`
2. Assign to **both** Workspace A and Workspace B
3. Create proposals in both workspaces

**Test**:
1. Login as `multi-user@example.com`
2. Navigate to: `http://localhost:3000/beezops/finance/capex`

**Expected**:
- ✅ Either shows workspace selector OR
- ✅ Auto-selects one workspace (consistent behavior)
- ✅ Can switch between workspaces
- ✅ Data updates when switching workspaces

---

#### Scenario C: Admin User
**Setup**:
1. Create user: `admin@example.com`
2. Assign `system.admin` permission
3. Create proposals in multiple workspaces

**Test**:
1. Login as `admin@example.com`
2. Navigate to: `http://localhost:3000/beezops/finance/capex`

**Expected**:
- ✅ Shows **ALL** proposals across all workspaces
- ✅ Can filter by workspace (optional)
- ✅ No restrictions

---

#### Scenario D: No-Workspace User
**Setup**:
1. Create user: `noworkspace@example.com`
2. Do **NOT** assign to any workspace

**Test**:
1. Login as `noworkspace@example.com`
2. Navigate to: `http://localhost:3000/beezops/finance/capex`

**Expected**:
- ✅ Error: "Access denied: You are not a member of any workspace"
- ✅ No data shown
- ✅ Clear error message

---

### Test 4: Projects Data Isolation ✅

Repeat **Scenario A-D** above but for:
- URL: `http://localhost:3000/beezops/finance/aop-upload`
- Check AOP projects instead of proposals

**Expected**: Same behavior as proposals

---

### Test 5: Approvals Data Isolation ✅

Repeat **Scenario A-D** above but for:
- URL: `http://localhost:3000/beezops/finance/approvals`
- Check approvals list

**Expected**: Same behavior as proposals

---

### Test 6: Cross-Workspace Access Denial ✅

**Setup**:
1. User A assigned to Workspace 1 only
2. Create Workspace 2 with some proposals

**Test** (via API or Developer Tools):
```bash
# Try to access Workspace 2 data as User A
curl -X GET "http://localhost:8000/api/v1/finance/proposals?workspace_id=workspace-2-uuid" \
  -H "Authorization: Bearer $USER_A_TOKEN"
```

**Expected**:
- ✅ HTTP 403: "Access denied: You are not a member of workspace {id}"
- ✅ No data returned
- ✅ Security enforced

---

## 🔍 What to Look For

### Success Indicators ✅
- Users see only their workspace data
- Admins see all data
- Toast notifications work
- No console errors
- Smooth UI interactions
- Clear error messages

### Red Flags ❌
- User sees data from other workspaces
- Error 500 (server error)
- Missing data that should be visible
- Confusing error messages
- UI crashes or freezes

---

## 🐛 Common Issues & Solutions

### Issue 1: "Token expired" error
**Solution**: Login again to get fresh token

### Issue 2: "Workspace not found"
**Solution**: Check workspace UUID is correct

### Issue 3: "Permission denied" for valid user
**Solution**:
1. Check user has permission in permissions table
2. Check user assigned to workspace
3. Check workspace membership is "active"

### Issue 4: Data not filtered correctly
**Solution**:
1. Check API logs for workspace_id value
2. Verify RBAC middleware is running
3. Check service layer filtering logic

---

## 📊 Testing Summary Template

```
Date: __________
Tester: __________

Department Membership:
[ ] Add user to department - Working
[ ] Change user role - Working
[ ] Remove user - Working

Workspace Membership:
[ ] Add user to workspace - Working
[ ] Change user status - Working
[ ] Remove user - Working

Data Isolation:
[ ] Single-workspace user sees only their data
[ ] Multi-workspace user can select workspace
[ ] Admin sees all data
[ ] No-workspace user blocked
[ ] Cross-workspace access denied

Issues Found:
_______________________________________
_______________________________________

Overall Status: ⭕ PASS / ❌ FAIL

Notes:
_______________________________________
_______________________________________
```

---

## 🎯 Success Criteria

For Phase 1 to be considered **COMPLETE**, all of these must pass:

- [ ] All 3 membership UIs work correctly
- [ ] Single-workspace users auto-filtered
- [ ] Multi-workspace users prompted to select
- [ ] Admin users see all data
- [ ] No-workspace users completely blocked
- [ ] No cross-workspace data leakage
- [ ] No console errors
- [ ] No server errors (500)
- [ ] Toast notifications work
- [ ] Clear error messages

**If all checked**: 🎉 **PHASE 1 READY FOR PRODUCTION!**

---

## 📞 Need Help?

**API Logs**: Check server console for error messages
**UI Errors**: Check browser DevTools → Console
**Database**: Query tables directly to verify data
**Documentation**:
- `PHASE1_DATA_ISOLATION_COMPLETE.md`
- `MEMBERSHIP_TESTING_GUIDE.md`
- `RBAC_NEXT_STEPS.md`

