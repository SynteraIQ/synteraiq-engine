# NotificationService Cleanup Plan

## 📊 Current State
- **Lines:** 387
- **Methods:** 12
- **Violations:** 17 SQL violations

## ❌ Violations Found

### 1. Direct SQLAlchemy Imports (Line 12)
```python
from sqlalchemy import select, update, delete, and_, or_, func
```

### 2. Manual Commits (8 instances)
- Line 75: `await self.session.commit()`
- Line 128: `await self.session.commit()`
- Line 226: `await self.session.commit()`
- Line 252: `await self.session.commit()`
- Line 279: `await self.session.commit()`
- Line 305: `await self.session.commit()`
- Line 349: `await self.session.commit()`
- Line 380: `await self.session.commit()`

### 3. Direct session.execute() (9 instances)
- Lines: 174, 199, 251, 278, 304, 328, 348, 379

**Total Violations:** 17

---

## 🎯 Solution: Create NotificationRepository

### Repository Methods Needed:

1. **create(notification)** → Replace line 74-76
2. **create_bulk(notifications)** → Replace bulk creation
3. **get_by_user(user_id, filters)** → Replace line 174
4. **get_by_id(notification_id)** → Replace line 199
5. **mark_as_read(notification_id)** → Replace line 251-252
6. **mark_all_as_read(user_id)** → Replace line 278-279
7. **delete_by_id(notification_id)** → Replace line 304-305
8. **delete_all_read(user_id)** → Replace line 348-349
9. **get_unread_count(user_id)** → Replace line 328
10. **cleanup_expired()** → Replace line 379-380
11. **cleanup_old_read(days_old)** → Replace cleanup logic

---

## 📋 Implementation Steps

### Step 1: Create NotificationRepository ✅
**File:** `core_platform/repositories/core/notification.py`

### Step 2: Update NotificationService
- Add repository to __init__
- Replace all SQL queries with repository calls
- Remove all session.commit() calls
- Remove SQLAlchemy imports

### Step 3: Test & Verify
- Check no SQL violations remain
- Verify all methods still work

---

## ✅ Expected Result
- **Lines:** ~300 (smaller, cleaner)
- **Violations:** 0
- **Architecture:** ✅ Clean (Service → Repository)

Ready to implement!
