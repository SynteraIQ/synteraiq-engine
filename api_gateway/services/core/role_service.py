"""
Role Service

Business logic for role management.
Handles role creation, assignment, and organizational hierarchy.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.entities.core import Role, UserRole, User, Account
from core_platform.data_layer.base_repository import BaseRepository


class RoleService:
    """Service for managing roles and permissions."""
    
    def __init__(self, session: AsyncSession):
        """Initialize role service with database session."""
        self.session = session
        self.repository = BaseRepository(session)
    
    async def create_role(
        self,
        account_id: UUID,
        name: str,
        display_name: str,
        description: Optional[str] = None,
        permissions: List[str] = None,
        parent_role_id: Optional[UUID] = None,
        approval_level: Optional[int] = None,
        is_system: bool = False,
        metadata: Dict[str, Any] = None
    ) -> Role:
        """
        Create a new role for an account.
        
        Args:
            account_id: Account ID
            name: Role name (e.g., GM, VP)
            display_name: Display name for UI
            description: Role description
            permissions: List of permissions
            parent_role_id: Parent role for hierarchy
            approval_level: Level in approval hierarchy
            is_system: System role flag
            metadata: Additional metadata
            
        Returns:
            Created role
            
        Raises:
            ValueError: If role already exists
        """
        # Check if role already exists
        existing = await self.get_role_by_name(account_id, name)
        if existing:
            raise ValueError(f"Role '{name}' already exists for this account")
        
        role = Role(
            id=uuid4(),
            account_id=account_id,
            name=name,
            display_name=display_name,
            description=description,
            permissions=permissions or [],
            parent_role_id=parent_role_id,
            approval_level=approval_level,
            is_system=is_system,
            is_active=True,
            metadata=metadata or {}
        )
        
        self.session.add(role)
        await self.session.flush()
        
        return role
    
    async def setup_organizational_roles(
        self,
        account_id: UUID,
        create_hierarchy: bool = True
    ) -> Dict[str, Any]:
        """
        Setup standard organizational roles for workflows.
        
        Creates the complete hierarchy needed for approval workflows:
        - Executive roles: GM, VP, EVP, Dy.CEO, CEO, MD
        - C-Suite roles: CFO, CTO, CMO, COO, CHRO
        - Functional roles: Department heads, Finance teams
        
        Args:
            account_id: Account to create roles for
            create_hierarchy: Whether to create full hierarchy
            
        Returns:
            Summary of created roles
        """
        # Verify account exists
        account = await self.session.get(Account, account_id)
        if not account:
            raise ValueError("Account not found")
        
        created_roles = []
        role_map = {}
        
        # Define role hierarchy with approval levels
        role_definitions = {
            # Executive hierarchy (for CapEx approval matrix)
            "GM": {
                "display": "General Manager",
                "level": 1,
                "permissions": ["approve_capex_l1"],
                "description": "General Manager - Level 1 approval authority"
            },
            "VP": {
                "display": "Vice President",
                "level": 2,
                "permissions": ["approve_capex_l2"],
                "description": "Vice President - Level 2 approval authority"
            },
            "EVP": {
                "display": "Executive VP",
                "level": 3,
                "permissions": ["approve_capex_l3"],
                "description": "Executive Vice President - Level 3 approval authority"
            },
            "DY_CEO": {
                "display": "Deputy CEO",
                "level": 4,
                "permissions": ["approve_capex_l4"],
                "description": "Deputy CEO - Level 4 approval authority"
            },
            "CEO": {
                "display": "Chief Executive Officer",
                "level": 5,
                "permissions": ["approve_capex_l5"],
                "description": "CEO - Level 5 approval authority"
            },
            "MD": {
                "display": "Managing Director",
                "level": 6,
                "permissions": ["approve_capex_l6", "board_decisions"],
                "description": "Managing Director - Highest approval authority"
            },
            
            # C-Suite roles
            "CFO": {
                "display": "Chief Financial Officer",
                "level": 5,
                "permissions": ["approve_finance", "approve_capex_l5"],
                "description": "CFO - Financial approval authority"
            },
            "CTO": {
                "display": "Chief Technology Officer",
                "level": 5,
                "permissions": ["approve_tech", "approve_capex_l5"],
                "description": "CTO - Technology approval authority"
            },
            
            # Department roles
            "DEPT_HEAD": {
                "display": "Department Head",
                "level": 2,
                "permissions": ["approve_dept", "approve_capex_l1"],
                "description": "Department Head - Departmental approval"
            },
            "HOD": {
                "display": "Head of Department",
                "level": 2,
                "permissions": ["approve_dept", "approve_capex_l1"],
                "description": "Head of Department - Departmental approval"
            },
            
            # Finance team roles
            "FINANCE_TEAM": {
                "display": "Finance Team",
                "level": 1,
                "permissions": ["review_finance", "finance_hygiene"],
                "description": "Finance team member"
            },
            "FINANCE_CONTROLLER": {
                "display": "Finance Controller",
                "level": 3,
                "permissions": ["control_finance", "approve_payments"],
                "description": "Finance Controller"
            },
            "FINANCE_BACKOFFICE": {
                "display": "Finance Back Office",
                "level": 1,
                "permissions": ["process_finance"],
                "description": "Finance back office operations"
            },
            "FINANCE_APPROVER_L1": {
                "display": "Finance Approver L1",
                "level": 2,
                "permissions": ["approve_finance_l1"],
                "description": "Finance L1 approver (up to 25L)"
            },
            "FINANCE_APPROVER_L2": {
                "display": "Finance Approver L2",
                "level": 3,
                "permissions": ["approve_finance_l2"],
                "description": "Finance L2 approver (25L-1Cr)"
            },
            
            # Board/Committee
            "BOARD_COMMITTEE": {
                "display": "Board Committee Member",
                "level": 7,
                "permissions": ["board_decisions"],
                "description": "Board committee member"
            }
        }
        
        # Create roles
        for role_name, role_def in role_definitions.items():
            # Check if role already exists
            existing = await self.get_role_by_name(account_id, role_name)
            if existing:
                continue
            
            role = await self.create_role(
                account_id=account_id,
                name=role_name,
                display_name=role_def["display"],
                description=role_def.get("description"),
                permissions=role_def["permissions"],
                approval_level=role_def["level"],
                is_system=True,
                metadata={
                    "organizational_role": True,
                    "workflow_compatible": True
                }
            )
            
            created_roles.append(role_name)
            role_map[role_name] = str(role.id)
        
        return {
            "account_id": str(account_id),
            "roles_created": created_roles,
            "role_mapping": role_map,
            "total_created": len(created_roles),
            "hierarchy": {
                "executive": ["GM", "VP", "EVP", "DY_CEO", "CEO", "MD"],
                "c_suite": ["CFO", "CTO", "CMO", "COO", "CHRO"],
                "finance": ["FINANCE_TEAM", "FINANCE_CONTROLLER", "FINANCE_APPROVER_L1", "FINANCE_APPROVER_L2"],
                "department": ["DEPT_HEAD", "HOD"]
            }
        }
    
    async def get_role_by_name(
        self,
        account_id: UUID,
        name: str
    ) -> Optional[Role]:
        """Get role by name for an account."""
        stmt = select(Role).where(
            and_(
                Role.account_id == account_id,
                Role.name == name
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_role_by_id(self, role_id: UUID) -> Optional[Role]:
        """Get role by ID."""
        return await self.session.get(Role, role_id)
    
    async def list_roles(
        self,
        account_id: UUID,
        include_inactive: bool = False
    ) -> List[Role]:
        """List all roles for an account."""
        query = select(Role).where(Role.account_id == account_id)
        
        if not include_inactive:
            query = query.where(Role.is_active == True)
        
        query = query.order_by(Role.approval_level, Role.name)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def assign_role_to_user(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: UUID,
        assigned_by: UUID,
        workspace_id: Optional[UUID] = None,
        effective_from: Optional[datetime] = None,
        effective_until: Optional[datetime] = None
    ) -> UserRole:
        """
        Assign a role to a user.
        
        Args:
            user_id: User to assign role to
            role_id: Role to assign
            account_id: Account context
            assigned_by: User assigning the role
            workspace_id: Optional workspace scope
            effective_from: When assignment becomes effective
            effective_until: When assignment expires
            
        Returns:
            Created UserRole assignment
            
        Raises:
            ValueError: If role doesn't belong to account or assignment exists
        """
        # Verify role belongs to account
        role = await self.get_role_by_id(role_id)
        if not role or role.account_id != account_id:
            raise ValueError("Role not found or doesn't belong to account")
        
        # Verify user exists
        user = await self.session.get(User, user_id)
        if not user:
            raise ValueError("User not found")
        
        # Check if assignment already exists
        existing = await self.get_user_role(user_id, role_id, account_id)
        if existing:
            raise ValueError("User already has this role")
        
        # Determine scope
        if workspace_id:
            scope = "workspace"
        else:
            scope = "account"
        
        # Create assignment
        user_role = UserRole(
            id=uuid4(),
            user_id=user_id,
            role_id=role_id,
            account_id=account_id,
            workspace_id=workspace_id,
            scope=scope,
            granted_by=assigned_by,
            granted_at=datetime.utcnow(),
            is_active=True,
            metadata={
                "effective_from": effective_from.isoformat() if effective_from else None,
                "effective_until": effective_until.isoformat() if effective_until else None
            }
        )
        
        self.session.add(user_role)
        await self.session.flush()
        
        return user_role
    
    async def get_user_role(
        self,
        user_id: UUID,
        role_id: UUID,
        account_id: UUID
    ) -> Optional[UserRole]:
        """Check if user has a specific role."""
        stmt = select(UserRole).where(
            and_(
                UserRole.user_id == user_id,
                UserRole.role_id == role_id,
                UserRole.account_id == account_id
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_user_roles(
        self,
        user_id: UUID,
        account_id: Optional[UUID] = None
    ) -> List[UserRole]:
        """Get all roles for a user."""
        query = select(UserRole).options(
            selectinload(UserRole.role)
        ).where(UserRole.user_id == user_id)
        
        if account_id:
            query = query.where(UserRole.account_id == account_id)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())
    
    async def get_role_mappings(self, account_id: UUID) -> Dict[str, Any]:
        """
        Get mapping of template roles to organizational roles.
        
        Used by workflow engine to resolve roles like 'role:GM'
        to actual role IDs in the organization.
        
        Returns:
            Mapping of template notation to role details
        """
        roles = await self.list_roles(account_id)
        
        # Create mapping for workflow templates
        template_mapping = {}
        for role in roles:
            # Map template notation to role ID
            template_key = f"role:{role.name}"
            template_mapping[template_key] = {
                "role_id": str(role.id),
                "role_name": role.name,
                "display_name": role.display_name,
                "approval_level": role.approval_level
            }
        
        # Define group mappings (groups are collections of roles)
        group_mappings = {
            "group:BOARD_COMMITTEE": {
                "description": "Board committee members",
                "roles": ["MD", "CEO", "CFO"]
            },
            "group:FINANCE_TEAM": {
                "description": "Finance team members",
                "roles": ["FINANCE_TEAM", "FINANCE_CONTROLLER"]
            },
            "group:EXEC_COMMITTEE": {
                "description": "Executive committee",
                "roles": ["CEO", "CFO", "CTO", "COO"]
            }
        }
        
        return {
            "account_id": str(account_id),
            "role_mappings": template_mapping,
            "group_mappings": group_mappings,
            "total_roles": len(roles)
        }
    
    async def deactivate_role(self, role_id: UUID) -> Role:
        """
        Deactivate a role (soft delete).
        
        Args:
            role_id: Role to deactivate
            
        Returns:
            Deactivated role
            
        Raises:
            ValueError: If role is system role or has active assignments
        """
        role = await self.get_role_by_id(role_id)
        if not role:
            raise ValueError("Role not found")
        
        if role.is_system:
            raise ValueError("Cannot deactivate system roles")
        
        # Check if role has active assignments
        stmt = select(UserRole).where(
            and_(
                UserRole.role_id == role_id,
                UserRole.is_active == True
            )
        )
        result = await self.session.execute(stmt)
        if result.scalar_one_or_none():
            raise ValueError("Cannot deactivate role with active assignments")
        
        role.is_active = False
        await self.session.flush()
        
        return role