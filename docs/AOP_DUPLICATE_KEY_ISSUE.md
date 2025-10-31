# AOP Duplicate Key Issue - Analysis

## Error

```
UniqueViolationError: duplicate key value violates unique constraint "uq_project_year"
Key (project_id, fiscal_year)=(090509e7-454a-4104-8ae6-00adaf50f734, 2025) already exists
```

## Root Cause Analysis

### What's Happening:
1. User uploads AOP Excel file
2. Upload service processes each row
3. For existing projects, should call `update_project()`
4. For new projects, should call `create_project()`
5. **ERROR:** Calling `create_project()` for a project that already exists!

### Why This Happens:
The upload service checks if project exists by `project_no`:

```python
# In BatchProcessor._process_single_batch():
existing = await self._find_by_project_no(account_id, project_no)

if existing:
    await project_service.update_project(...)  # ✅ Should update
else:
    await project_service.create_project(...)  # ❌ Trying to create duplicate!
```

**Possible causes:**
1. `_find_by_project_no` not finding the project (returns None)
2. workspace_id mismatch after our refactoring
3. account_id mismatch
4. Project lookup failing silently

### The Flush() Didn't Help Because:
The issue isn't in `_update_year_allocations` (which IS working)
The issue is in the **upload flow decision** - choosing create vs update

---

## Immediate Fix

**Option 1: Make create_project handle duplicates gracefully**
```python
async def create_project(...):
    # Check if project exists first
    existing = await self._find_by_project_no(account_id, project_no)
    if existing:
        logger.warning(f"Project {project_no} already exists, updating instead")
        return await self.update_project(existing.id, ...)
    
    # Otherwise create new
    ...
```

**Option 2: Fix the lookup in BatchProcessor**
The `_find_by_project_no` might not be working correctly after refactoring

**Option 3: Use upsert logic**
Instead of separate create/update, use a single upsert method

---

## Investigation Needed

1. **Check `_find_by_project_no` in upload service**
   - Is it finding existing projects?
   - Workspace/account filters correct?

2. **Add verbose logging**
   - Log whether project is found or not
   - Log the decision (create vs update)

3. **Check if this is a re-upload**
   - Same file uploaded twice?
   - Projects already exist from previous upload?

---

## Temporary Workaround

**For testing:**
- Delete the project year records manually
- OR drop and recreate database
- OR fix the create_project to handle duplicates

---

## Recommended Solution

Add defensive check in `create_project`:

```python
async def create_project(self, account_id, workspace_id, data, user_id):
    project_no = data.get('project_no')
    
    # Defensive check: Does this project already exist?
    existing = await self._find_by_project_no(account_id, project_no)
    if existing:
        logger.warning(
            f"Project {project_no} already exists (ID: {existing.id}). "
            f"Updating instead of creating."
        )
        return await self.update_project(
            existing.id, account_id, data, user_id
        )
    
    # Continue with creation...
```

This makes the upload **idempotent** - safe to run multiple times!

