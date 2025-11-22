# Permission Resolver Debug and Fix Plan

## Summary

Debugging and fixing permission resolver issues for business role resolution, specifically for kavita.desai@gmrgroup.in who has GM business role but `can_approve` returns false.

---

## 🔍 Debugging Phase (COMPLETED)

### Critical Bug Found: UUID/String Type Mismatch

**Location:** `core_platform/services/workflow/utils/permission_resolver.py` - `_resolve_eligible_users()` method

**Issue:**
- `step_run.get_resolved_users()` returns `List[str]` (user IDs as strings)
- The comparison `user_id in eligible_users` uses `UUID` objects
- Python's `in` operator fails when comparing UUID to string, causing false negatives

**Fix Applied:**
```python
# Check 1: Already resolved users (from context)
resolved_users = step_run.get_resolved_users()
if resolved_users:
    # CRITICAL: Convert strings to UUIDs for comparison
    uuid_resolved_users = [UUID(uid) if isinstance(uid, str) else uid for uid in resolved_users]
    return uuid_resolved_users, "pre_resolved"
```

### Enhanced Debugging Added

Added comprehensive logging at critical points:

1. **Step Context Logging** (line ~82):
   - Logs raw step context structure
   - Shows assignment field presence
   - Shows resolved_assignees if any

2. **Config Parsing Logging** (line ~102):
   - Logs parsed config type
   - Confirms ApprovalStep type

3. **Assignment Details Logging** (line ~127):
   - Logs assignment type (BusinessRoleAssignment, etc.)
   - Shows role_code, role_name, role_id for business roles

4. **Pre-resolved Users Logging** (line ~188):
   - Shows count and types of pre-resolved users
   - Includes type conversion logging

5. **User Eligibility Check Logging** (line ~150):
   - Shows user_id type and value
   - Shows eligible users count and types
   - Shows if user is in the list (before fix, this would always be False)

6. **Business Role Resolution Logging** (line ~237):
   - Enhanced query logging with role_code and account_id
   - Direct RoleMap verification query when no users found

---

## 🚧 Implementation Phase (TODO)

### Phase 2: Add Department Membership Filter

Even after fixing the UUID/string bug, we still need to filter users by department membership. Users with account-level business roles (GM, HOD, VP, etc.) should only be eligible to approve if they belong to the proposal's department.

#### Changes Required

**File:** `core_platform/services/workflow/utils/permission_resolver.py`

1. **Add Helper Method to Get Proposal Department ID:**
```python
async def _get_proposal_department_id(self, step_run: StepRun) -> Optional[UUID]:
    """
    Get proposal's department_id from WorkflowRun entity_snapshot.

    Returns:
        Department ID if found, None otherwise
    """
    try:
        from core_platform.repositories.workflow import WorkflowRunRepository

        workflow_run_repo = WorkflowRunRepository(self.session)
        workflow_run = await workflow_run_repo.get_by_id(step_run.workflow_run_id)

        if not workflow_run:
            logger.warning(f"WorkflowRun {step_run.workflow_run_id} not found")
            return None

        # Check entity_snapshot for department_id
        entity_snapshot = workflow_run.entity_snapshot or {}
        dept_id_str = entity_snapshot.get('department_id')

        if dept_id_str:
            return UUID(dept_id_str)

        # Fallback: Load proposal entity if needed
        if workflow_run.entity_type == 'capex_proposal':
            from core_platform.repositories.finance.capex import CapExProposalRepository
            proposal_repo = CapExProposalRepository(self.session)
            proposal = await proposal_repo.get_by_id(workflow_run.entity_id)
            if proposal and proposal.department_id:
                return proposal.department_id

        return None
    except Exception as e:
        logger.error(f"Failed to get proposal department_id: {e}", exc_info=True)
        return None
```

2. **Update `_resolve_business_role_members` to Accept Department ID:**
```python
async def _resolve_business_role_members(
    self,
    role_code: str,
    account_id: UUID,
    department_id: Optional[UUID] = None
) -> List[UUID]:
    """
    Get all users with a specific business role, optionally filtered by department.

    Args:
        role_code: Business role code (CEO, CFO, HOD, etc.)
        account_id: Account context
        department_id: Optional department ID to filter by

    Returns:
        List of user UUIDs with this business role (and department, if specified)
    """
    try:
        logger.debug(f"  🔍 Querying business role members:")
        logger.debug(f"    Role Code: {role_code}")
        logger.debug(f"    Account ID: {account_id}")
        logger.debug(f"    Department ID: {department_id}")

        # Resolve all users with business role at account level
        user_ids = await self.role_map_repo.get_user_ids_by_business_role_code(
            role_code=role_code,
            account_id=account_id
        )

        logger.debug(f"  ✓ Found {len(user_ids)} users with business role '{role_code}'")

        # Filter by department membership if department_id provided
        if department_id:
            from core_platform.services.core.department_membership_service import DepartmentMembershipService

            dept_service = DepartmentMembershipService(self.session)
            filtered_user_ids = []

            for user_id in user_ids:
                is_member = await dept_service.is_user_in_department(
                    user_id=user_id,
                    department_id=department_id,
                    active_only=True
                )
                if is_member:
                    filtered_user_ids.append(user_id)

            logger.debug(
                f"  ✓ Filtered to {len(filtered_user_ids)} users "
                f"belonging to department {department_id}"
            )
            user_ids = filtered_user_ids

        if user_ids:
            logger.debug(f"    User IDs (first 10): {[str(uid) for uid in user_ids[:10]]}")
        else:
            logger.warning(
                f"  ⚠️ No users found with business role '{role_code}' "
                f"{'in department ' + str(department_id) if department_id else 'in account ' + str(account_id)}"
            )

        return user_ids

    except Exception as e:
        logger.error(f"  ✗ Failed to resolve business role '{role_code}': {e}", exc_debug=True)
        return []
```

3. **Update `_resolve_eligible_users` to Pass Department ID:**
```python
# Check 2: Business Role Assignment
if isinstance(assignment, BusinessRoleAssignment):
    logger.debug(f"  → Resolving business role: {assignment.role_code}")

    # Get proposal's department_id for filtering
    department_id = await self._get_proposal_department_id(step_run)

    user_ids = await self._resolve_business_role_members(
        assignment.role_code,
        step_run.account_id,
        department_id=department_id  # Pass department_id for filtering
    )
    return user_ids, "business_role"
```

---

## 🧪 Testing Plan

### Test Case 1: UUID/String Bug Fix
- **Setup:** Create step_run with resolved_assignees as strings
- **Action:** Check can_approve for user with UUID
- **Expected:** Should return True (bug fix should handle type conversion)

### Test Case 2: Department Filter - User in Department
- **Setup:**
  - User has GM business role at account level
  - User belongs to proposal's department
  - Proposal has department_id set
- **Action:** Check can_approve
- **Expected:** Should return True

### Test Case 3: Department Filter - User NOT in Department
- **Setup:**
  - User has GM business role at account level
  - User does NOT belong to proposal's department
  - Proposal has department_id set
- **Action:** Check can_approve
- **Expected:** Should return False (filtered out)

### Test Case 4: No Department ID
- **Setup:**
  - Proposal has no department_id
  - User has business role at account level
- **Action:** Check can_approve
- **Expected:** Should return True (no filtering applied)

---

## 📋 Files Modified

1. **`core_platform/services/workflow/utils/permission_resolver.py`** ✅
   - Fixed UUID/string type mismatch bug
   - Added enhanced debugging logging
   - TODO: Add department filtering logic

---

## 🔄 Next Steps

1. **Test the UUID/String bug fix** with actual workflow runs
2. **Review debug logs** to confirm the fix resolves the issue
3. **Implement department filtering** (Phase 2)
4. **Test department filtering** with various scenarios
5. **Remove or reduce debug logging** after confirming fixes work

---

## 📝 Notes

- The UUID/string bug was likely causing most permission check failures
- Department filtering ensures proper access control even for account-level roles
- Debug logging should be reviewed and potentially made configurable (debug level only)
- Consider caching department membership checks for performance

