# AOPUploadService - Violation Analysis

## 📊 Current State
- **Lines:** 1,253
- **Methods:** 34
- **Violations Found:** 4

## ❌ Direct DB Access Violations

### 1. Line 612: session.commit()
**Location:** `_save_upload_history()` method
```python
await self.session.commit()
```
**Context:** Documented exception for audit trail
**Comment:** "Exception to ARCHITECTURE_RULES.md - documented and justified"
**Verdict:** ⚠️ KEEP (documented exception for independent audit transaction)

### 2. Lines 626-628: Account Query
**Location:** `_load_account_configuration()` method
```python
account_stmt = select(Account).where(Account.id == account_id)
account_result = await self.session.execute(account_stmt)
account = account_result.scalar_one_or_none()
```
**Fix:** Use AccountRepository.get_by_id()
**Verdict:** ❌ VIOLATION - Fix with repository

### 3. Lines 645-653: AOPProject Query
**Location:** `_load_existing_projects()` method
```python
stmt = select(AOPProject).where(
    and_(
        AOPProject.account_id == account_id,
        AOPProject.deleted_at.is_(None)
    )
).options(selectinload(AOPProject.department_entity))
result = await self.session.execute(stmt)
```
**Fix:** Use AOPProjectRepository (already initialized!)
**Verdict:** ❌ VIOLATION - Fix with existing repository

### 4. Lines 1111-1114: User Query
**Location:** `_get_user_lookup_for_records()` method
```python
user_query = select(User.id, User.email, User.first_name, User.last_name).where(
    User.id.in_(list(user_ids))
)
user_result = await self.session.execute(user_query)
```
**Fix:** Use UserRepository or UserFetchMixin
**Verdict:** ❌ VIOLATION - Fix with repository or mixin

## 🔧 Fixes Required

### Fix 1: Add Missing Repositories to __init__
```python
# Current (Line 269-287)
def __init__(self, session: AsyncSession, batch_size: int = 50):
    super().__init__(session)
    
    # Core components
    self._project_repo = AOPProjectRepository(session)
    self._history_repo = AOPUploadHistoryRepository(session)
    self._workspace_repo = WorkspaceRepository(session)

# ADD:
    self._account_repo = AccountRepository(session)
    self._user_repo = UserRepository(session)
```

### Fix 2: _load_account_configuration (Line 626-628)
```python
# ❌ BEFORE
account_stmt = select(Account).where(Account.id == account_id)
account_result = await self.session.execute(account_stmt)
account = account_result.scalar_one_or_none()

# ✅ AFTER
account = await self._account_repo.get_by_id(account_id)
```

### Fix 3: _load_existing_projects (Line 645-653)
```python
# ❌ BEFORE
from sqlalchemy.orm import selectinload

stmt = select(AOPProject).where(
    and_(
        AOPProject.account_id == account_id,
        AOPProject.deleted_at.is_(None)
    )
).options(selectinload(AOPProject.department_entity))

result = await self.session.execute(stmt)
projects = result.scalars().all()

# ✅ AFTER
# Use existing _project_repo!
projects = await self._project_repo.find_all_by_account(
    account_id=account_id,
    include_deleted=False
)
```
**Note:** May need to add `find_all_by_account` method to AOPProjectRepository

### Fix 4: _get_user_lookup_for_records (Line 1111-1114)
```python
# ❌ BEFORE
user_query = select(User.id, User.email, User.first_name, User.last_name).where(
    User.id.in_(list(user_ids))
)
user_result = await self.session.execute(user_query)
for row in user_result:
    user_name = row.email
    if row.first_name:
        user_name = f"{row.first_name} {row.last_name or ''}".strip()
    user_lookup[str(row.id)] = user_name

# ✅ AFTER (Option 1: Use repository)
users = await self._user_repo.get_by_ids(list(user_ids))
for user in users:
    user_name = user.email
    if user.first_name:
        user_name = f"{user.first_name} {user.last_name or ''}".strip()
    user_lookup[str(user.id)] = user_name

# ✅ AFTER (Option 2: Use mixin like ProposalService)
# Inherit from UserFetchMixin
user_lookup = await self.batch_fetch_users(list(user_ids))
# Then format the names
```

## ⚠️ Exception Approved

**Line 612: await self.session.commit()**
- **Reason:** Independent audit transaction for upload history
- **Justification:** Ensures audit trail is preserved even if main upload fails
- **Documentation:** Explicit comment in code
- **Verdict:** ✅ KEEP (documented architectural exception)

## 📋 Summary

| Violation Type | Count | Fix |
|----------------|-------|-----|
| session.commit() | 1 | ⚠️ Keep (documented exception) |
| Direct SQL (Account) | 1 | ✅ Use AccountRepository |
| Direct SQL (AOPProject) | 1 | ✅ Use existing _project_repo |
| Direct SQL (User) | 1 | ✅ Use UserRepository or mixin |
| **Total Violations** | **3** | **All fixable!** |

## 🎯 Expected Result
- **Current:** 1,253 lines, 4 violations
- **After:** 1,253 lines, 1 documented exception, 0 violations
- **Cleanup:** Fix 3 architectural violations

Ready to proceed?
