# Service Architecture Review

## Overview

Review of all platform services to ensure clean architecture compliance.

## Clean Architecture Standards

### ✅ Good Pattern
```python
class MyService(BaseService):
    def __init__(self, session: AsyncSession, current_user_id: Optional[UUID] = None):
        super().__init__(session, current_user_id)
        self._my_repo = MyRepository(session)

    async def create_entity(self, data: Dict) -> ServiceResult:
        # Use self.session (injected from router)
        entity = await self._my_repo.create(**data)
        await self.session.commit()
        return ServiceResult.success(data=entity)
```

### ❌ Bad Pattern
```python
class MyService(BaseService):
    async def create_entity(self, data: Dict) -> Entity:
        # Creates its own session!
        async with DatabaseContext(async_session, "create") as ctx:
            entity = Entity(**data)
            ctx.session.add(entity)
            await ctx.commit()
            return entity
```

## Audit Results

### 🚨 Services Using DatabaseContext (Old Pattern)

#### 1. `core/role_service.py`
**Issues:**
- `create_role()` creates own session via `DatabaseContext`
- `get_role()` creates own session
- Other methods also use `DatabaseContext`
- Direct SQL queries instead of repositories

**Impact:** High - Used for role management

**Fix Required:**
- Remove `DatabaseContext` usage
- Use `self.session` from router
- Use repositories for DB access

---

#### 2. `core/user_service.py`
**Issues:**
- TBD - needs review

**Impact:** High - Used for user management

---

#### 3. `core/membership_service.py`
**Issues:**
- TBD - needs review

**Impact:** Medium - Used for membership management

---

### ✅ Services Following Clean Architecture

#### Recent/Refactored Services
- `core/user_context_service.py` ✅ - Uses repositories, no DatabaseContext
- `finance/capex/proposal_service.py` ✅ - Uses self.session
- `finance/capex/aop_project_service.py` ✅ - Uses self.session
- `workflow/execution/submission_service.py` ✅ - Uses repositories (recently fixed)

---

## Refactoring Plan

### Phase 1: Critical Services (This Week)
1. **RoleService** - Fix create_role(), get_role(), update_role()
2. **UserService** - Audit and fix DatabaseContext usage
3. **MembershipService** - Audit and fix DatabaseContext usage

### Phase 2: Review (Next Week)
- Audit remaining services
- Document any other architectural violations
- Create migration guide for developers

---

## Testing Strategy

### For Each Refactored Service

1. **Unit Tests** - Verify service methods work correctly
2. **Integration Tests** - Test with real database
3. **API Tests** - Test full flow from router to DB
4. **Backward Compatibility** - Ensure no breaking changes

---

## Benefits of Clean Architecture

✅ **Transaction Control** - Router controls transaction boundaries
✅ **Testability** - Easy to mock sessions and repositories
✅ **Consistency** - All services follow same pattern
✅ **No Session Leaks** - Single session per request
✅ **Rollback Works** - Router can rollback entire operation

---

## Current Status

**Services Audited:** 3 services identified with issues
**Services Fixed:** 0 (work in progress)
**Services Clean:** ~90% (most services already follow clean architecture)

**Next Action:** Refactor RoleService to use self.session instead of DatabaseContext

