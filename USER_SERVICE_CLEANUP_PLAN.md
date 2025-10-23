# UserService Cleanup & Refactoring Plan

## Summary
- **Total Methods**: 33
- **Used by Routers**: 16
- **Dead Code (DELETE)**: 3 methods
- **DatabaseContext Violations**: 13 methods
- **File Size**: 2,471 lines

## Phase 1: Delete Dead Code (Quick Win)

### Methods to DELETE:
1. ❌ **`update_user_simple`** (line ~2001)
   - Duplicate of `update_user`
   - Not called anywhere
   - Has DatabaseContext violation

2. ❌ **`change_password_simple`** (line ~2051)
   - Duplicate of `change_password`
   - Not called anywhere
   - Has DatabaseContext violation

3. ❌ **`_generate_temporary_password` (line 2330)**
   - Duplicate method! Already exists at line 618
   - Dead code

**Impact**: Remove ~150 lines, eliminate 2 DatabaseContext violations

## Phase 2: Fix DatabaseContext in Simple Methods (Medium Priority)

### Simple Methods (no nested transactions):
4. ✅ **`get_user_by_email`** (line 1513)
   - Just calls repository
   - Easy fix: `user_repo = UserRepository(self.session)`

5. ✅ **`get_user_by_id`** (line 1537)
   - Just calls repository
   - Easy fix: `user_repo = UserRepository(self.session)`

6. ✅ **`search_users`** (line 1579)
   - Just calls repository
   - Easy fix: `user_repo = UserRepository(self.session)`

7. ✅ **`suspend_user`** (line 1622)
   - Update + audit event
   - Fix: Remove `ctx.transaction`, use `self.session`

8. ✅ **`reactivate_user`** (line 1699)
   - Update + audit event
   - Fix: Remove `ctx.transaction`, use `self.session`

9. ✅ **`soft_delete_user`** (line 1933)
   - If used, fix. Otherwise delete.
   - Fix: Remove `ctx.transaction`, use `self.session`

**Impact**: Fix 6 violations (or 5 if we delete soft_delete)

## Phase 3: Fix Complex Methods (High Priority - Router Calls)

### Complex Methods with Nested Transactions:
10. ⚠️ **`authenticate_user`** (line 1036)
    - Used by auth router
    - Has rate limiting, lockout logic, audit
    - **Keep**, refactor to use `self.session`

11. ⚠️ **`update_user`** (line 1258)
    - Called by user router
    - Nested transactions for roles, departments, workspaces
    - **Keep**, refactor transactions

12. ⚠️ **`change_password`** (line 1441)
    - Called by user router
    - Password validation + audit
    - **Keep**, refactor to use `self.session`

13. ⚠️ **`list_users`** (line 1793)
    - Called by user router
    - Pagination logic
    - **Keep**, refactor to use `self.session`

14. ⚠️ **`create_user` wrapper** (line 162)
    - Wrapper around core create_user method
    - Fix session handling

**Impact**: Fix 5 critical violations

## Phase 4: Keep As-Is (Low Priority)

### Methods with DatabaseContext but OK for now:
- **Password Reset Methods**: Used by auth router, working
  - `request_password_reset`
  - `confirm_password_reset`
  - `direct_password_reset`

## Implementation Order

### Step 1: Delete Dead Code (5 minutes)
```bash
# Delete lines for:
# - update_user_simple
# - change_password_simple
# - _generate_temporary_password (duplicate)
```

### Step 2: Fix Simple Methods (15 minutes)
Fix methods 4-9 with simple pattern:
```python
# Old
async with DatabaseContext(async_session, "method_name") as ctx:
    repo = Repository(ctx.session)

# New
repo = Repository(self.session)
```

### Step 3: Fix Complex Methods (30-45 minutes)
For each complex method:
1. Remove `DatabaseContext` wrapper
2. Replace `ctx.session` with `self.session`
3. Remove `ctx.transaction` wrappers (FastAPI dependency handles transactions)
4. Test the method

## Expected Results
- **Before**: 2,471 lines, 13 violations
- **After Phase 1**: ~2,320 lines, 11 violations
- **After Phase 2**: ~2,320 lines, 5-6 violations
- **After Phase 3**: ~2,320 lines, 0 violations in critical methods

## Testing Strategy
1. Run existing integration tests
2. Manual API testing for auth/user endpoints
3. Check audit logs are still generated
4. Verify rate limiting still works

## Ready to Start?
Let's begin with **Phase 1: Delete Dead Code** - quickest win!

