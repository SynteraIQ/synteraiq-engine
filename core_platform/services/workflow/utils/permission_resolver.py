"""
Workflow Permission Resolver - Centralized RBAC Logic

This utility provides consistent permission checking across all workflow services.
Used by both Query (can_approve/can_reject) and Command (execute action) services.

**Not** the same as api_gateway.dependencies.department_access.resolve_department_access:
that helper scopes **read APIs** using DepartmentMembership. This resolver decides
whether the current user may **act** on a step (approve/reject), including
BusinessRoleAssignment via RoleMap and step context department_id.

Design Principles:
1. Single source of truth for permission logic
2. Runtime resolution of assignments (business roles, roles, users)
3. Clear error messages for debugging
4. Consistent behavior across query and command services
"""

from typing import Tuple, List, Optional
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow.step_run import StepRun
from core_platform.entities.core.rbac import UserRole
from core_platform.entities.core.user import User
from core_platform.constants import USER_STATUS_ACTIVE
from core_platform.entities.workflow.steps import (
    ApprovalStep,
    BusinessRoleAssignment,
    RoleAssignment,
    UserAssignment
)
from core_platform.repositories.core import (
    UserRepository,
    RoleRepository
)
from core_platform.repositories.playbook.role_map import RoleMapRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkflowPermissionResolver:
    """
    Centralized resolver for workflow step permissions.

    Handles all assignment types:
    - business_role: Users with specific business role (CEO, CFO, HOD, etc.)
    - role: Users with organizational role
    - user: Specific user IDs
    - dynamic: Runtime-resolved assignments
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.user_repo = UserRepository(session)
        self.role_repo = RoleRepository(session)
        self.role_map_repo = RoleMapRepository(session)

    async def can_user_act_on_step(
        self,
        user_id: UUID,
        step_run: StepRun,
        action: str = "approve"
    ) -> Tuple[bool, str]:
        """
        Check if user can perform action on workflow step.

        This is the SINGLE SOURCE OF TRUTH for permission checks.
        Used by both query and command services.

        Args:
            user_id: User attempting the action
            step_run: The workflow step run
            action: Action type (approve, reject, complete, etc.)

        Returns:
            Tuple of (can_act: bool, reason: str)
        """
        # Get assignment type from step configuration
        try:
            assignment_type = step_run.get_assignment_type() if hasattr(step_run, 'get_assignment_type') else 'unknown'
        except Exception:
            assignment_type = 'unknown'

        logger.debug(
            f"🔒 Permission Check:\n"
            f"  User: {user_id}\n"
            f"  Step: {step_run.step_name} ({step_run.step_definition_id})\n"
            f"  Action: {action}\n"
            f"  Assignment Type: {assignment_type}"
        )

        # DEBUG: Log step context
        logger.debug(
            f"🔍 DEBUG - Step Context:\n"
            f"  Context keys: {list(step_run.context.keys()) if step_run.context else 'None'}\n"
            f"  Assignment in context: {'assignment' in (step_run.context or {})}\n"
            f"  Resolved assignees: {step_run.context.get('resolved_assignees') if step_run.context else 'None'}"
        )

        # Step 1: Check if step is in actionable state
        # Allow actions on: waiting (approve/reject/hold), on_hold (release), pending, running
        actionable_statuses = ['pending', 'running', 'waiting', 'on_hold']
        if step_run.status not in actionable_statuses:
            logger.debug(f"  ❌ Step not actionable (status: {step_run.status})")
            return False, f"Step is {step_run.status} and cannot be modified"

        # Step 2: Get step configuration
        try:
            config = step_run.get_config()
            logger.debug(
                f"🔍 DEBUG - Parsed Config:\n"
                f"  Config type: {type(config).__name__}\n"
                f"  Is ApprovalStep: {isinstance(config, ApprovalStep)}"
            )
        except Exception as e:
            logger.error(f"  ❌ Failed to get step config: {e}", exc_info=True)
            return False, "Invalid step configuration"

        # Step 3: Check based on assignment type
        if not isinstance(config, ApprovalStep):
            # Non-approval steps (triggers, notifications) have different rules
            logger.debug(f"  ℹ️ Non-approval step type: {type(config).__name__}")
            return True, "Non-approval steps are always actionable"

        assignment = config.assignment

        # DEBUG: Log assignment details
        logger.debug(
            f"🔍 DEBUG - Assignment Details:\n"
            f"  Assignment type: {type(assignment).__name__}\n"
            f"  Assignment object: {assignment}\n"
            f"  Is BusinessRoleAssignment: {isinstance(assignment, BusinessRoleAssignment)}"
        )
        if isinstance(assignment, BusinessRoleAssignment):
            logger.debug(
                f"  Role Code: {assignment.role_code}\n"
                f"  Role Name: {assignment.role_name}\n"
                f"  Role ID: {assignment.role_id}"
            )

        # Step 4: Resolve eligible users based on assignment type
        eligible_users, resolution_method = await self._resolve_eligible_users(
            assignment,
            step_run
        )

        logger.debug(
            f"  📋 Eligible users resolved:\n"
            f"    Method: {resolution_method}\n"
            f"    Count: {len(eligible_users)}\n"
            f"    Users: {eligible_users[:3]}{'...' if len(eligible_users) > 3 else ''}"
        )

        # Step 5: Check if current user is eligible
        logger.debug(
            f"🔍 DEBUG - User Eligibility Check:\n"
            f"  User ID (type): {user_id} ({type(user_id).__name__})\n"
            f"  Eligible users count: {len(eligible_users)}\n"
            f"  Eligible users (first 5): {[str(uid) for uid in eligible_users[:5]]}\n"
            f"  Eligible user types: {[type(uid).__name__ for uid in eligible_users[:3]] if eligible_users else 'None'}\n"
            f"  User in list: {user_id in eligible_users}"
        )
        if user_id in eligible_users:
            logger.debug(f"  ✅ User {user_id} is eligible")
            return True, "User is authorized to act on this step"
        else:
            logger.debug(f"  ❌ User {user_id} not in eligible list")
            if resolution_method == "business_role":
                return False, f"You do not have the required business role: {assignment.role_name}"
            elif resolution_method == "role":
                return False, f"You do not have the required role: {assignment.role_name}"
            elif resolution_method == "user":
                return False, "You are not assigned to this step"
            else:
                return False, "You are not eligible to act on this step"

    def _get_department_id_from_context(self, step_run: StepRun) -> Optional[UUID]:
        """
        Extract department_id from step run context.

        The department_id is stored in context.metadata.department_id (for approval steps)
        or in context.department_id (for other step types).

        This is CRITICAL for proper scope filtering in business role resolution.
        Without it, users with a business role in ANY department could approve
        steps meant for a SPECIFIC department.

        Returns:
            UUID of the department if found, None otherwise
        """
        if not step_run.context:
            return None

        # Try metadata.department_id first (approval steps store context here)
        metadata = step_run.context.get('metadata', {})
        if isinstance(metadata, dict):
            dept_id = metadata.get('department_id')
            if dept_id:
                try:
                    return UUID(dept_id) if isinstance(dept_id, str) else dept_id
                except (ValueError, TypeError):
                    pass

        # Fallback to context.department_id
        dept_id = step_run.context.get('department_id')
        if dept_id:
            try:
                return UUID(dept_id) if isinstance(dept_id, str) else dept_id
            except (ValueError, TypeError):
                pass

        return None

    async def _resolve_eligible_users(
        self,
        assignment: any,
        step_run: StepRun
    ) -> Tuple[List[UUID], str]:
        """
        Resolve eligible users based on assignment type.

        Returns:
            Tuple of (user_ids: List[UUID], resolution_method: str)
        """

        # Check 1: Already resolved users (from context)
        resolved_users = step_run.get_resolved_users()
        if resolved_users:
            logger.debug(f"  ✓ Using pre-resolved users: {len(resolved_users)}")
            logger.debug(
                f"🔍 DEBUG - Pre-resolved users:\n"
                f"  Count: {len(resolved_users)}\n"
                f"  Users (first 5): {resolved_users[:5]}\n"
                f"  Type of first user: {type(resolved_users[0]) if resolved_users else 'N/A'}"
            )
            # CRITICAL: Convert strings to UUIDs for comparison
            try:
                uuid_resolved_users = [UUID(uid) if isinstance(uid, str) else uid for uid in resolved_users]
                return uuid_resolved_users, "pre_resolved"
            except (ValueError, TypeError) as e:
                logger.error(f"  ❌ Failed to convert resolved users to UUIDs: {e}")
                logger.error(f"  Resolved users: {resolved_users}")
                # Fall through to runtime resolution

        # Check 2: Business Role Assignment
        if isinstance(assignment, BusinessRoleAssignment):
            # CRITICAL: Extract department_id from step context for proper scope filtering
            # NOTE: department_id is only used for "source" and "donors" resolvers
            department_id = self._get_department_id_from_context(step_run)

            # Extract resolver type from step metadata for resolver-type-based logic
            resolver_type = None
            if step_run.context:
                metadata = step_run.context.get('metadata', {})
                if isinstance(metadata, dict):
                    resolver_type = metadata.get('resolver')

            logger.debug(
                f"  🔍 Business Role Assignment Resolution:\n"
                f"    Role ID: {assignment.role_id}\n"
                f"    Role Code: {assignment.role_code}\n"
                f"    Resolver Type: {resolver_type}\n"
                f"    Department ID: {department_id}\n"
                f"    Will use department filter: {resolver_type in {'source', 'donors'}}"
            )

            # CRITICAL: Use role_id (UUID) if available for accurate matching, otherwise fallback to role_code
            if assignment.role_id:
                logger.debug(
                    f"  → Resolving business role by ID: {assignment.role_id} "
                    f"(code: {assignment.role_code}, department_id: {department_id}, resolver_type: {resolver_type})"
                )
                user_ids = await self._resolve_business_role_members_by_id(
                    assignment.role_id,
                    step_run.account_id,
                    department_id,  # From step context (only used for source/donors resolvers)
                    step_run.workspace_id,  # From WorkspaceScopedMixin
                    resolver_type=resolver_type  # For resolver-type-based logic
                )
            else:
                logger.warning(
                    f"  ⚠️ Resolving business role by code: {assignment.role_code} "
                    f"(role_id not available - using code fallback WITHOUT department scope filtering)"
                )
                # NOTE: Code fallback doesn't support department scope filtering
                # This may return users from ALL departments, not just the proposal's department
                user_ids = await self._resolve_business_role_members(
                    assignment.role_code,
                    step_run.account_id
                )
            return user_ids, "business_role"

        # Check 3: Role Assignment
        if isinstance(assignment, RoleAssignment):
            logger.debug(f"  → Resolving role: {assignment.role_name}")
            user_ids = await self._resolve_role_members(
                assignment.role_id,
                step_run.account_id  # Use direct account_id from TenantScopedMixin
            )
            return user_ids, "role"

        # Check 4: User Assignment
        if isinstance(assignment, UserAssignment):
            logger.debug(f"  → Using direct user assignment: {len(assignment.users)} users")
            return assignment.users, "user"

        # Unknown assignment type
        logger.warning(f"  ⚠️ Unknown assignment type: {type(assignment)}")
        return [], "unknown"

    async def _resolve_business_role_members(
        self,
        role_code: str,
        account_id: UUID
    ) -> List[UUID]:
        """
        Get all users with a specific business role.

        Args:
            role_code: Business role code (CEO, CFO, HOD, etc.)
            account_id: Account context

        Returns:
            List of user UUIDs with this business role
        """
        try:
            logger.debug(f"  🔍 Querying business role members:")
            logger.debug(f"    Role Code: {role_code}")
            logger.debug(f"    Account ID: {account_id}")

            # ✅ Use repository for clean architecture
            user_ids = await self.role_map_repo.get_user_ids_by_business_role_code(
                role_code=role_code,
                account_id=account_id
            )

            logger.debug(f"  ✓ Found {len(user_ids)} users with business role '{role_code}'")
            if user_ids:
                logger.debug(f"    User IDs (first 10): {[str(uid) for uid in user_ids[:10]]}")
                logger.debug(f"    User ID types: {[type(uid).__name__ for uid in user_ids[:3]]}")
            else:
                logger.warning(f"  ⚠️ No users found with business role '{role_code}' in account {account_id}")
                # DEBUG: Query RoleMap directly to verify
                logger.debug(
                    f"🔍 DEBUG - Verifying RoleMap data:\n"
                    f"  Querying RoleMap for role_code='{role_code}', account_id={account_id}"
                )
                try:
                    from core_platform.entities.playbook.role_map import RoleMap
                    from core_platform.entities.core.business_role import BusinessRole
                    from sqlalchemy import select
                    stmt = (
                        select(RoleMap.user_id, BusinessRole.code, RoleMap.account_id)
                        .join(BusinessRole, BusinessRole.id == RoleMap.business_role_id)
                        .where(
                            BusinessRole.code == role_code,
                            RoleMap.account_id == account_id
                        )
                    )
                    result = await self.session.execute(stmt)
                    rows = result.all()
                    logger.debug(f"  Direct query found {len(rows)} RoleMap entries")
                    if rows:
                        logger.debug(f"  Sample entries: {[(str(r[0]), r[1], str(r[2])) for r in rows[:5]]}")
                except Exception as debug_e:
                    logger.error(f"  Debug query failed: {debug_e}")

            # Ensure all user_ids are UUID objects
            return [UUID(str(uid)) if not isinstance(uid, UUID) else uid for uid in user_ids]

        except Exception as e:
            logger.error(f"  ✗ Failed to resolve business role '{role_code}': {e}", exc_debug=True)
            return []

    async def _resolve_business_role_members_by_id(
        self,
        role_id: UUID,
        account_id: UUID,
        department_id: Optional[UUID] = None,
        workspace_id: Optional[UUID] = None,
        resolver_type: Optional[str] = None
    ) -> List[UUID]:
        """
        Get all users with a specific business role by role ID (UUID).

        Resolution logic is based on resolver type:
        - Department-scoped (source, donors): User must be member of department AND have role
        - Account-level (role, strategic, account): User must have role with global assignment (department_id=NULL)

        Args:
            role_id: Business role UUID
            account_id: Account context (required)
            department_id: Optional department filter (for department-scoped roles only)
            workspace_id: Optional workspace filter (for workspace-scoped roles)
            resolver_type: Resolver type from step metadata (source, donors, role, strategic, account)

        Returns:
            List of user UUIDs with this business role
        """
        # CRITICAL: Only "source" and "donors" resolvers require department filtering
        # "role" and "strategic" are account-level and should NOT filter by department
        department_scoped_resolvers = {'source', 'donors'}

        try:
            logger.debug(
                f"  🔍 Querying business role members by ID:\n"
                f"    Role ID: {role_id}\n"
                f"    Account ID: {account_id}\n"
                f"    Department ID: {department_id}\n"
                f"    Workspace ID: {workspace_id}\n"
                f"    Resolver Type: {resolver_type}"
            )

            # Determine resolution strategy based on resolver type
            if resolver_type in department_scoped_resolvers:
                # Department-scoped (source, donors): User must be member of department AND have the business role
                if department_id:
                    logger.info(
                        f"  🏢 Department-scoped resolver '{resolver_type}': "
                        f"Using membership inference | department_id={department_id}"
                    )
                    user_ids = await self.role_map_repo.get_users_by_membership_and_role(
                        business_role_id=role_id,
                        department_id=department_id,
                        account_id=account_id
                    )
                    if user_ids:
                        logger.info(
                            f"  ✅ Found {len(user_ids)} users via department membership + business role"
                        )
                        logger.debug(f"    User IDs: {[str(uid) for uid in user_ids[:10]]}")
                    else:
                        logger.warning(
                            f"  ⚠️ No users found with business role ID '{role_id}' "
                            f"who are members of department {department_id}"
                        )
                    # Ensure all user_ids are UUID objects
                    return [UUID(str(uid)) if not isinstance(uid, UUID) else uid for uid in user_ids]
                else:
                    logger.warning(
                        f"  ⚠️ Department-scoped resolver '{resolver_type}' but no department_id provided"
                    )
                    return []

            else:
                # Account-level (role, strategic, account, or unknown): Direct RoleMap matching
                # Global roles should have department_id = NULL in role_maps
                # NOTE: "role" resolver is account-level, NOT department-scoped
                logger.info(
                    f"  🌐 Account-level resolver '{resolver_type}': "
                    f"Using direct RoleMap matching (global role, no department filter)"
                )
                user_ids = await self.role_map_repo.get_user_ids_by_business_role_id(
                    business_role_id=role_id,
                    account_id=account_id,
                    department_id=None,  # Global roles have NULL department_id
                    workspace_id=workspace_id
                )

                if user_ids:
                    logger.debug(f"  ✓ Found {len(user_ids)} users with global RoleMap assignment")
                    logger.debug(f"    User IDs (first 10): {[str(uid) for uid in user_ids[:10]]}")
                else:
                    logger.warning(
                        f"  ⚠️ No users found with global business role ID '{role_id}'"
                    )
                # Ensure all user_ids are UUID objects
                return [UUID(str(uid)) if not isinstance(uid, UUID) else uid for uid in user_ids]

        except Exception as e:
            logger.error(
                f"  ✗ Failed to resolve business role by ID '{role_id}': {e}",
                exc_debug=True
            )
            return []

    async def _resolve_role_members(
        self,
        role_id: UUID,
        account_id: UUID
    ) -> List[UUID]:
        """
        Get all users with a specific organizational role.

        Args:
            role_id: Role UUID
            account_id: Account context

        Returns:
            List of user UUIDs with this role
        """
        try:
            # Get role (RBAC); users resolved via active UserRole rows + active User.status
            role = await self.role_repo.get_by_id(role_id)
            if not role or role.account_id != account_id:
                logger.warning(f"  ⚠️ Role {role_id} not found or wrong account")
                return []

            now = datetime.now(timezone.utc).replace(tzinfo=None)
            stmt = (
                select(UserRole.user_id)
                .join(User, User.id == UserRole.user_id)
                .where(
                    and_(
                        UserRole.role_id == role_id,
                        UserRole.account_id == account_id,
                        UserRole.deleted_at.is_(None),
                        User.status == USER_STATUS_ACTIVE,
                        or_(UserRole.expires_at.is_(None), UserRole.expires_at > now),
                    )
                )
            )
            result = await self.session.execute(stmt)
            user_ids = [row[0] for row in result.all()]
            logger.debug(f"  ✓ Found {len(user_ids)} active users with role '{role.name}'")
            # Ensure all user_ids are UUID objects
            return [UUID(str(uid)) if not isinstance(uid, UUID) else uid for uid in user_ids]

        except Exception as e:
            logger.error(f"  ✗ Failed to resolve role {role_id}: {e}")
            return []

    async def resolve_and_cache_assignees(
        self,
        step_run: StepRun
    ) -> List[UUID]:
        """
        Resolve eligible users and cache in step_run context.

        This should be called when a step becomes active to pre-resolve
        all eligible users and store them in the step context.

        Args:
            step_run: The workflow step run to resolve

        Returns:
            List of resolved user IDs
        """
        try:
            config = step_run.get_config()
            if not isinstance(config, ApprovalStep):
                return []

            user_ids, method = await self._resolve_eligible_users(
                config.assignment,
                step_run
            )

            # Cache in step context for future queries
            if user_ids and method != "pre_resolved":
                step_run.update_context({
                    'resolved_assignees': [str(uid) for uid in user_ids],
                    'resolution_method': method,
                    'resolved_at': datetime.utcnow().isoformat()
                })
                logger.debug(
                    f"  ✓ Cached {len(user_ids)} resolved assignees for step {step_run.step_definition_id}"
                )

            return user_ids

        except Exception as e:
            logger.error(f"  ✗ Failed to resolve and cache assignees: {e}")
            return []


# ============================================================================
# Convenience Functions (for backward compatibility)
# ============================================================================

async def can_user_approve_step(
    session: AsyncSession,
    user_id: UUID,
    step_run: StepRun
) -> Tuple[bool, str]:
    """Check if user can approve a step."""
    resolver = WorkflowPermissionResolver(session)
    return await resolver.can_user_act_on_step(user_id, step_run, "approve")


async def can_user_reject_step(
    session: AsyncSession,
    user_id: UUID,
    step_run: StepRun
) -> Tuple[bool, str]:
    """Check if user can reject a step."""
    resolver = WorkflowPermissionResolver(session)
    return await resolver.can_user_act_on_step(user_id, step_run, "reject")


async def resolve_step_assignees(
    session: AsyncSession,
    step_run: StepRun
) -> List[UUID]:
    """Resolve all eligible users for a step."""
    resolver = WorkflowPermissionResolver(session)
    return await resolver.resolve_and_cache_assignees(step_run)
