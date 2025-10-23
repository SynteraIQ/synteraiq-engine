# update_user Method Analysis & Simplification Plan

## Current Problems

### Problem 1: Missing Method
**Router calls**: `update_user_profile` (line 114 of user.py router)
**Actual method**: DOES NOT EXIST ❌
**Result**: Runtime error when user tries to update their own profile

### Problem 2: Over-Complicated update_user
**Current update_user** (lines 1198-1391, ~193 lines):
- Updates basic fields (first_name, last_name, display_name, avatar_url)
- Syncs role assignments (add/remove roles)
- Syncs department memberships (add/remove departments)
- Syncs workspace memberships (add/remove workspaces)
- Validates and persists default workspace preference
- Uses 7+ nested transactions!
- Uses DatabaseContext wrapper

## Simplification Strategy

### Option A: Split into Focused Methods (RECOMMENDED)

**1. Create `update_user_profile` (simple)**
```python
async def update_user_profile(
    user_id: UUID,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    display_name: Optional[str] = None,
    avatar_url: Optional[str] = None,
    current_user_id: Optional[UUID] = None
) -> User:
    """Simple profile update - just basic fields"""
    user_repo = UserRepository(self.session)

    update_data = {}
    if first_name is not None:
        update_data['first_name'] = first_name
    if last_name is not None:
        update_data['last_name'] = last_name
    if display_name is not None:
        update_data['display_name'] = display_name
    if avatar_url is not None:
        update_data['avatar_url'] = avatar_url

    if update_data:
        update_data['updated_by'] = current_user_id
        return await user_repo.update_by_id(user_id, **update_data)

    return await user_repo.get_by_id(user_id)
```

**2. Simplify `update_user` (admin function)**
- Keep membership sync logic
- Remove DatabaseContext
- Use self.session
- Remove nested ctx.transaction (FastAPI handles transactions)

### Option B: Keep One Big Method
- Merge all logic into one method
- Remove DatabaseContext
- Remove nested transactions
- Still complex but cleaner

## Recommended Approach: Option A

### Why?
1. **Separation of Concerns**: Profile updates vs. membership management
2. **Fixes the Bug**: Creates the missing `update_user_profile` method
3. **Simpler**: Each method has one clear purpose
4. **Testing**: Easier to test simple methods
5. **Maintenance**: Easier to understand and modify

### Implementation Steps:

**Step 1**: Create `update_user_profile` (simple, ~30 lines)
- Basic field updates only
- Uses `self.session`
- No DatabaseContext
- No membership logic

**Step 2**: Simplify `update_user`
- Keep membership sync logic
- Remove DatabaseContext
- Remove nested ctx.transaction
- Use self.session

**Step 3**: Update Router
- Verify `update_current_user_profile` calls the new method
- Verify admin update still works

## Expected Results

**Before**:
- Missing `update_user_profile` (runtime error)
- `update_user`: 193 lines, 7+ nested transactions
- DatabaseContext violations: 2

**After**:
- `update_user_profile`: ~30 lines, clean
- `update_user`: ~150 lines, simplified
- DatabaseContext violations: 0
- Bug fixed ✅

Ready to implement?

