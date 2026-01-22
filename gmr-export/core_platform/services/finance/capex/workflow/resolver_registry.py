"""
Resolver Registry for Approval Chain Resolution

Provides a registry of approver resolution strategies with metadata for Admin UI configuration.

Usage:
    # Get resolver for a level
    resolver = ResolverRegistry.get("source")
    users = await resolver.resolve(session, context)

    # List available resolvers (for Admin UI)
    resolvers = ResolverRegistry.list_all()
"""

from typing import Protocol, Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.playbook.role_map import RoleMapRepository
from core_platform.repositories.core.business_role import BusinessRoleRepository
from core_platform.repositories.core.user import UserRepository
from core_platform.entities.core.user import User
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


# ========== Protocol ==========

class ResolverProtocol(Protocol):
    """
    Protocol for approver resolvers.

    All resolvers must implement:
    - can_resolve(): Check if resolver can handle given context
    - resolve(): Resolve approvers based on context
    """

    def can_resolve(self, context: Dict[str, Any]) -> bool:
        """
        Check if this resolver can handle the given context.

        Args:
            context: Resolution context

        Returns:
            True if all required context is available
        """
        ...

    async def resolve(
        self,
        session: AsyncSession,
        context: Dict[str, Any]
    ) -> List[User]:
        """
        Resolve approvers based on context.

        Args:
            session: Database session
            context: Resolution context containing:
                - account_id: UUID
                - business_role_code: str (e.g., "HOD", "VP")
                - department_id: Optional[UUID] (for department-scoped roles)
                - department_ids: Optional[List[UUID]] (for multi-department)

        Returns:
            List of User entities who can approve
        """
        ...


# ========== Metadata ==========

@dataclass
class ResolverMetadata:
    """
    Metadata for a resolver (used by Admin UI).

    Attributes:
        code: Unique resolver code (e.g., "source", "donors", "strategic")
        name: Human-readable name (e.g., "Requesting Department")
        description: What this resolver does
        scope: "department" | "account" | "multi_department"
        required_context: List of required context keys
        use_cases: List of typical use cases
    """
    code: str
    name: str
    description: str
    scope: str
    required_context: List[str]
    use_cases: List[str]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API responses."""
        return asdict(self)


# ========== Concrete Resolvers ==========

class RequestingDepartmentResolver:
    """
    Resolves approver from the requesting department.

    Example: Initiator's HOD
    - business_role_code: "HOD"
    - department_id: requesting_department_id
    """

    def can_resolve(self, context: Dict[str, Any]) -> bool:
        """
        Check if this resolver can handle the given context.

        Args:
            context: Resolution context

        Returns:
            True if all required context is available
        """
        required = ["account_id", "business_role_code", "department_id"]
        return all(key in context and context[key] is not None for key in required)

    async def resolve(
        self,
        session: AsyncSession,
        context: Dict[str, Any]
    ) -> List[User]:
        """
        Find approver with given role in requesting department.

        Required context:
            - account_id: UUID
            - business_role_code: str
            - department_id: UUID (requesting department)

        Returns:
            List with single User (or empty if not found)
        """
        account_id = context.get("account_id")
        business_role_code = context.get("business_role_code")
        department_id = context.get("department_id")

        if not all([account_id, business_role_code, department_id]):
            logger.warning(f"Missing required context for RequestingDepartmentResolver: {context}")
            return []

        # Find business role
        business_role_repo = BusinessRoleRepository(session)
        role = await business_role_repo.find_by_code(
            account_id=account_id,
            code=business_role_code,
            playbook_id=None
        )

        if not role:
            logger.warning(f"Business role {business_role_code} not found")
            return []

        # Find role map for this department
        role_map_repo = RoleMapRepository(session)
        role_map = await role_map_repo.resolve_role(
            account_id=account_id,
            business_role_id=role.id,
            department_id=department_id
        )

        if not role_map:
            logger.warning(f"No role map found for {business_role_code} in department {department_id}")
            return []

        # Get user
        user_repo = UserRepository(session)
        user = await user_repo.get_by_id(role_map.user_id)

        if not user:
            logger.warning(f"User {role_map.user_id} not found")
            return []

        logger.info(f"✅ Resolved {business_role_code} in dept {department_id}: {user.email}")
        return [user]


class DonorDepartmentsResolver:
    """
    Resolves approvers from multiple donor departments (parallel execution).

    Example: Donor HODs
    - business_role_code: "HOD"
    - department_ids: [donor_dept_1_id, donor_dept_2_id, ...]

    Returns one approver per department.
    """

    def can_resolve(self, context: Dict[str, Any]) -> bool:
        """
        Check if this resolver can handle the given context.

        Args:
            context: Resolution context

        Returns:
            True if all required context is available and department_ids is non-empty
        """
        required = ["account_id", "business_role_code", "department_ids"]
        has_required = all(key in context for key in required)
        return has_required and len(context.get("department_ids", [])) > 0

    async def resolve(
        self,
        session: AsyncSession,
        context: Dict[str, Any]
    ) -> List[User]:
        """
        Find approvers with given role across multiple departments.

        Required context:
            - account_id: UUID
            - business_role_code: str
            - department_ids: List[UUID] (donor departments)

        Returns:
            List of Users (one per department, may be < len(department_ids) if some not found)
        """
        account_id = context.get("account_id")
        business_role_code = context.get("business_role_code")
        department_ids = context.get("department_ids", [])

        if not all([account_id, business_role_code]) or not department_ids:
            logger.warning(f"Missing required context for DonorDepartmentsResolver: {context}")
            return []

        # Find business role
        business_role_repo = BusinessRoleRepository(session)
        role = await business_role_repo.find_by_code(
            account_id=account_id,
            code=business_role_code,
            playbook_id=None
        )

        if not role:
            logger.warning(f"Business role {business_role_code} not found")
            return []

        # Resolve for each department
        users = []
        role_map_repo = RoleMapRepository(session)
        user_repo = UserRepository(session)

        for dept_id in department_ids:
            role_map = await role_map_repo.resolve_role(
                account_id=account_id,
                business_role_id=role.id,
                department_id=dept_id
            )

            if role_map:
                user = await user_repo.get_by_id(role_map.user_id)
                if user:
                    users.append(user)
                    logger.info(f"✅ Resolved {business_role_code} in dept {dept_id}: {user.email}")
                else:
                    logger.warning(f"User {role_map.user_id} not found for dept {dept_id}")
            else:
                logger.warning(f"No {business_role_code} found in dept {dept_id}")

        logger.info(f"✅ Resolved {len(users)}/{len(department_ids)} donor department approvers")
        return users


class SimpleRoleResolver:
    """
    Resolves approver by role only (no department or context constraints).

    Example: Any user with REVIEWER role
    - business_role_code: "REVIEWER"
    - No department filter
    - No account-level constraint

    Returns all users with this role (first match used for approval).
    Use this for simple, non-contextual approvals.
    """

    def can_resolve(self, context: Dict[str, Any]) -> bool:
        """
        Check if this resolver can handle the given context.

        Args:
            context: Resolution context

        Returns:
            True if all required context is available
        """
        required = ["account_id", "business_role_code"]
        return all(key in context and context[key] is not None for key in required)

    async def resolve(
        self,
        session: AsyncSession,
        context: Dict[str, Any]
    ) -> List[User]:
        """
        Find any approver with given role (no department filter).

        Required context:
            - account_id: UUID
            - business_role_code: str

        Returns:
            List of Users with this role (may be multiple)
        """
        account_id = context.get("account_id")
        business_role_code = context.get("business_role_code")

        if not all([account_id, business_role_code]):
            logger.warning(f"Missing required context for SimpleRoleResolver: {context}")
            return []

        # Find business role
        business_role_repo = BusinessRoleRepository(session)
        role = await business_role_repo.find_by_code(
            account_id=account_id,
            code=business_role_code,
            playbook_id=None
        )

        if not role:
            logger.warning(f"Business role {business_role_code} not found")
            return []

        # Find all role maps for this role (no department/workspace filter)
        role_map_repo = RoleMapRepository(session)
        role_maps = await role_map_repo.find_by_role(
            business_role_id=role.id,
            account_id=account_id,
            workspace_id=None,  # No workspace filter
            department_id=None  # No department filter
        )

        if not role_maps:
            logger.warning(f"No role maps found for {business_role_code}")
            return []

        # Get all users
        user_repo = UserRepository(session)
        users = []
        for role_map in role_maps:
            user = await user_repo.get_by_id(role_map.user_id)
            if user:
                users.append(user)

        logger.info(f"✅ Resolved {len(users)} user(s) with role {business_role_code}")
        return users


class AccountResolver:
    """
    Resolves account-level approver (no department).

    Example: VP, EVP, CEO
    - business_role_code: "VP"
    - No department filter

    Returns single account-level approver.
    """

    def can_resolve(self, context: Dict[str, Any]) -> bool:
        """
        Check if this resolver can handle the given context.

        Args:
            context: Resolution context

        Returns:
            True if all required context is available
        """
        required = ["account_id", "business_role_code"]
        return all(key in context and context[key] is not None for key in required)

    async def resolve(
        self,
        session: AsyncSession,
        context: Dict[str, Any]
    ) -> List[User]:
        """
        Find approver with given role at account level.

        Required context:
            - account_id: UUID
            - business_role_code: str

        Returns:
            List with single User (or empty if not found)
        """
        account_id = context.get("account_id")
        business_role_code = context.get("business_role_code")

        if not all([account_id, business_role_code]):
            logger.warning(f"Missing required context for AccountResolver: {context}")
            return []

        # Find business role
        business_role_repo = BusinessRoleRepository(session)
        role = await business_role_repo.find_by_code(
            account_id=account_id,
            code=business_role_code,
            playbook_id=None
        )

        if not role:
            logger.warning(f"Business role {business_role_code} not found")
            return []

        # Find account-level role map (no department)
        role_map_repo = RoleMapRepository(session)
        role_map = await role_map_repo.resolve_role(
            account_id=account_id,
            business_role_id=role.id,
            department_id=None  # Account-level
        )

        if not role_map:
            logger.warning(f"No account-level role map found for {business_role_code}")
            return []

        # Get user
        user_repo = UserRepository(session)
        user = await user_repo.get_by_id(role_map.user_id)

        if not user:
            logger.warning(f"User {role_map.user_id} not found")
            return []

        logger.info(f"✅ Resolved account-level {business_role_code}: {user.email}")
        return [user]


# ========== Registry ==========

class ResolverRegistry:
    """
    Central registry of all approver resolvers.

    Provides:
    - Resolver lookup by code
    - Metadata for Admin UI
    - List of available resolvers
    """

    _resolvers: Dict[str, ResolverProtocol] = {}
    _metadata: Dict[str, ResolverMetadata] = {}

    @classmethod
    def register(
        cls,
        code: str,
        resolver: ResolverProtocol,
        metadata: ResolverMetadata
    ) -> None:
        """
        Register a resolver with metadata.

        Args:
            code: Unique resolver code (e.g., "source", "donors", "strategic")
            resolver: Resolver instance
            metadata: Resolver metadata for Admin UI
        """
        cls._resolvers[code] = resolver
        cls._metadata[code] = metadata
        logger.info(f"📝 Registered resolver: {code}")

    @classmethod
    def get(cls, code: str) -> Optional[ResolverProtocol]:
        """
        Get resolver by code.

        Args:
            code: Resolver code

        Returns:
            Resolver instance or None if not found
        """
        return cls._resolvers.get(code)

    @classmethod
    def get_metadata(cls, code: str) -> Optional[ResolverMetadata]:
        """
        Get resolver metadata.

        Args:
            code: Resolver code

        Returns:
            Resolver metadata or None if not found
        """
        return cls._metadata.get(code)

    @classmethod
    def list_all(cls) -> List[Dict[str, Any]]:
        """
        List all available resolvers with metadata.

        Returns:
            List of resolver metadata dicts (for API responses)
        """
        return [
            metadata.to_dict()
            for metadata in cls._metadata.values()
        ]

    @classmethod
    def exists(cls, code: str) -> bool:
        """Check if resolver exists."""
        return code in cls._resolvers


# ========== Auto-Registration ==========

# Register built-in resolvers on module import
ResolverRegistry.register(
    code="role",
    resolver=SimpleRoleResolver(),
    metadata=ResolverMetadata(
        code="role",
        name="Role-based (Simple)",
        description="Any user with this role (no department context required)",
        scope="role",
        required_context=["account_id", "business_role_code"],
        use_cases=[
            "Simple role-based approval",
            "Non-contextual approvals",
            "Generic approval steps"
        ]
    )
)

ResolverRegistry.register(
    code="source",
    resolver=RequestingDepartmentResolver(),
    metadata=ResolverMetadata(
        code="source",
        name="Requesting Department",
        description="Department making the proposal (e.g., Source HOD)",
        scope="department",
        required_context=["account_id", "business_role_code", "department_id"],
        use_cases=[
            "Source HOD approval",
            "Proposal department manager",
            "Requesting department head"
        ]
    )
)

ResolverRegistry.register(
    code="donors",
    resolver=DonorDepartmentsResolver(),
    metadata=ResolverMetadata(
        code="donors",
        name="Contributing Departments",
        description="Departments providing budget (parallel approval at runtime)",
        scope="multi_department",
        required_context=["account_id", "business_role_code", "department_ids"],
        use_cases=[
            "Donor HOD approvals (parallel)",
            "Budget contributor approvals",
            "Cross-department coordination"
        ]
    )
)

ResolverRegistry.register(
    code="strategic",
    resolver=AccountResolver(),
    metadata=ResolverMetadata(
        code="strategic",
        name="Strategic (Central)",
        description="Strategic/central approvers (SPG, VP, EVP, CFO, CEO)",
        scope="account",
        required_context=["account_id", "business_role_code"],
        use_cases=[
            "SPG allocation",
            "VP approval",
            "EVP approval",
            "CFO approval",
            "CEO approval"
        ]
    )
)

logger.info(f"✅ ResolverRegistry initialized with {len(ResolverRegistry._resolvers)} resolvers")
