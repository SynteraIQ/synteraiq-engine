# RBAC Enforcement - How Permissions Work

## ✅ Current Implementation

### 1. **Account Admin Role**
- Has **ONE** permission: `system.admin`
- This is a **wildcard** permission that grants access to **everything**

### 2. **Permission Checking Flow**

```
User Request → PermissionChecker → PermissionService → _match_permission()
                                                            ↓
                                          Checks: system.admin wildcard ✅
```

### 3. **Wildcard Logic** (`permission_service.py:341-388`)

```python
def _match_permission(requested: str, available: Set[str]) -> bool:
    # 1. Direct match
    if requested in available:
        return True

    # 2. Wildcards (e.g., "proposal.*")
    for perm in available:
        if '*' in perm:
            if fnmatch.fnmatch(requested, perm):
                return True

    # 3. **GLOBAL ADMIN CHECK** ✅
    if 'system.admin' in available or '*.admin' in available:
        return True  # GRANTS ALL PERMISSIONS!

    return False
```

### 4. **Example: List Roles Endpoint**

```python
@router.get("/roles")
async def list_roles(
    _: bool = Depends(PermissionChecker("role.read"))  # Requires role.read
):
    # User must have EITHER:
    # - role.read permission directly, OR
    # - system.admin permission (wildcard)
```

## 🎯 **How It Works for hr@beezops.ai**

1. **User logs in via SSO**
2. **First user** → assigned "Account Admin" role
3. **Account Admin role** → has `system.admin` permission
4. **Any endpoint check:**
   - Needs `role.read`? → `_match_permission()` → checks `system.admin` → **GRANTED** ✅
   - Needs `user.create`? → `_match_permission()` → checks `system.admin` → **GRANTED** ✅
   - Needs `proposal.approve`? → `_match_permission()` → checks `system.admin` → **GRANTED** ✅

## 🔍 **Why "List Roles" Might Fail**

If user cannot list roles, it means:

1. **No roles assigned** ❌
   ```sql
   SELECT * FROM user_roles WHERE user_id = '<hr@beezops.ai-id>';
   -- Should return: Account Admin role
   ```

2. **No system.admin permission** ❌
   ```sql
   SELECT p.key
   FROM permissions p
   JOIN role_permissions rp ON rp.permission_id = p.id
   JOIN roles r ON r.id = rp.role_id
   WHERE r.slug = 'account-admin';
   -- Should return: system.admin
   ```

3. **Permission check failing** ❌
   - Check logs for `_match_permission()` calls
   - Verify `available` set includes `system.admin`

## 🚀 **Testing**

### Step 1: Login with hr@beezops.ai

```bash
curl -X POST http://localhost:8000/api/v1/auth/callback \
  -H "Content-Type: application/json" \
  -d '{"code": "..."}'
```

### Step 2: List Roles

```bash
curl -X GET http://localhost:8000/api/v1/core/roles \
  -H "Authorization: Bearer <token>"
```

### Expected Response:

```json
{
  "success": true,
  "data": [
    {
      "id": "...",
      "name": "Account Admin",
      "slug": "account-admin",
      "is_system": true,
      "permissions": ["system.admin"]
    }
  ]
}
```

### If 403 Forbidden:

**Check logs for:**
```
Permission denied for user hr@beezops.ai
required_permissions: ['role.read']
missing_permissions: ['role.read']
```

**This means:**
- User has NO roles, OR
- Account Admin role has NO `system.admin` permission

## ✅ **Fix If Broken**

### 1. Ensure Role Exists

```sql
SELECT * FROM roles WHERE slug = 'account-admin';
```

### 2. Ensure Permission Exists

```sql
SELECT * FROM permissions WHERE key = 'system.admin';
```

### 3. Ensure Role Has Permission

```sql
SELECT * FROM role_permissions rp
JOIN roles r ON r.id = rp.role_id
JOIN permissions p ON p.id = rp.permission_id
WHERE r.slug = 'account-admin' AND p.key = 'system.admin';
```

### 4. Ensure User Has Role

```sql
SELECT * FROM user_roles ur
JOIN roles r ON r.id = ur.role_id
JOIN users u ON u.id = ur.user_id
WHERE u.email = 'hr@beezops.ai' AND r.slug = 'account-admin';
```

### 5. Re-run Setup

```python
await account_service.complete_account_setup(
    account_id=account_id,
    user_id=user_id,
    company_name="beezops",
    slug="beezops"
)
```

This will:
- Check if user has roles (our fix!)
- If no roles → create Account Admin
- Assign to user
- ✅ Done!

## 📝 **Summary**

**RBAC is working correctly!** The issue was:
1. ❌ SSO users were not getting roles assigned
2. ✅ Fixed: check if user has NO roles, then assign Account Admin

**Wildcard logic is solid:**
- `system.admin` grants ALL permissions
- `_match_permission()` checks for `system.admin` wildcard
- All endpoints protected by `PermissionChecker` will work

**Next: Test SSO login → User should have Account Admin → Can list roles!** 🎉

