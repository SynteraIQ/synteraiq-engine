# Final Cleanup Plan - Before Testing

## Priority 1: CRITICAL (Must fix before testing)

### ✅ COMPLETED
1. UserService - DatabaseContext violations ✅
2. RoleService - Direct SQL queries ✅
3. MembershipService - DatabaseContext violations ✅
4. ProposalService - API-facing SQL queries + dead code ✅

### 🔴 REMAINING CRITICAL ISSUES

None! All critical services are clean.

## Priority 2: HIGH (Should fix before testing)

### Large Files (>1500 lines)
These are code smells and hard to test:

1. **knowledge_iq.py** (3,087 lines) 🔥
   - Needs major refactoring
   - Extract to multiple services

2. **approval_service.py** (2,522 lines) 🔥
   - Similar to ProposalService
   - Can delete unused methods

3. **user_service.py** (2,081 lines) ⚠️
   - Already cleaned, but still large
   - Consider extracting auth logic

4. **execution_service.py** (1,984 lines) ⚠️
   - Workflow logic
   - 10 direct SQL queries

5. **proposal_service.py** (1,924 lines) ⚠️
   - Already cleaned, acceptable size
   - Can extract helpers later

## Priority 3: MEDIUM (Nice to have)

### Services with Direct SQL (not API-critical)
These work fine but violate clean architecture:

1. **Core Services** (Low priority, internal)
   - account_service.py: 1 query
   - deletion_guardrails.py: 2 queries
   - department_service.py: 1 query
   - membership_service.py: 2 queries (lookup queries)
   - permission_service.py: 2 queries
   - user_role_service.py: 5 queries
   - user_service.py: 1 query

2. **Finance Services**
   - budget_insights_service.py: 6 queries
   - budget_service.py: 7 queries
   - aop_dashboard_service.py: 6 queries
   - aop_project_service.py: 8 queries

3. **Workflow Services**
   - tat_service.py: 6 queries
   - execution_service.py: 10 queries
   - query_service.py: 7 queries

## Priority 4: LOW (Post-testing)

### Code Quality Issues
1. TODO/FIXME comments: 6 total
2. Duplicate method names (across services)
3. Unused imports

## RECOMMENDATION FOR TESTING

### Option A: Start Testing NOW ✅
**Pros:**
- Critical services are clean (User, Role, Membership, Proposal)
- Core business logic is tested
- Can fix remaining issues incrementally

**Cons:**
- Some large files remain
- Some services still have direct SQL

### Option B: Clean 2 More Services First (~2-3 hours)
**Target:**
1. approval_service.py - Delete unused methods (like we did for ProposalService)
2. execution_service.py - Replace 10 SQL queries with repositories

**Pros:**
- Approval flow will be clean for testing
- Workflow execution will be clean
- Better foundation

**Cons:**
- Delays testing by 2-3 hours

### Option C: Clean 1 Giant Service (~3-4 hours)
**Target:**
- knowledge_iq.py - Refactor 3,087 line monster

**Pros:**
- Removes biggest code smell
- Huge win

**Cons:**
- Takes significant time
- May not be critical for initial testing

---

## MY RECOMMENDATION: Option A

**Start testing NOW** because:
1. All critical business services are clean ✅
2. User, Role, Membership, Proposal are the core
3. Testing will reveal what else needs fixing
4. Can refactor incrementally based on test needs

**What do you think?**

