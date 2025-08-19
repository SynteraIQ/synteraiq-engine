"""
Department Service

Handles department management including creation, lookup, and workspace association.
"""

import logging
from typing import Optional, List, Dict, Any
from uuid import UUID
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.services.base import BaseService
from core_platform.entities.core.department import Department
from core_platform.entities.core import Workspace

logger = logging.getLogger(__name__)

class DepartmentService(BaseService):
    """Service for managing departments"""
    
    async def find_or_create_department(
        self,
        account_id: UUID,
        department_code: str,
        department_name: Optional[str] = None,
        check_workspace: bool = True,
        default_workspace_id: Optional[UUID] = None
    ) -> Department:
        """
        Find existing department or create new one.
        
        Args:
            account_id: Account ID
            department_code: Department code (e.g., "IT", "FINANCE")
            department_name: Optional full name
            check_workspace: Whether to check for matching workspace
            
        Returns:
            Department entity
        """
        # Normalize department code
        dept_code = department_code.upper().strip()
        logger.info(f"[DEPT] Finding or creating department: code={dept_code}, name={department_name}, account={account_id}")
        
        # First, try to find existing department
        stmt = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.code == dept_code
            )
        )
        result = await self.session.execute(stmt)
        department = result.scalar_one_or_none()
        
        if department:
            logger.info(f"[DEPT] Found existing department: code={dept_code}, id={department.id}, name={department.name}")
            return department
        
        logger.info(f"[DEPT] Department not found, creating new: code={dept_code}, name={department_name or dept_code}")
        
        # Find workspace - either matching or default
        workspace_id = None
        
        # Check if there's a workspace matching this department
        if check_workspace:
            logger.info(f"[DEPT] Searching for matching workspace for department: {dept_code}")
            workspace = await self._find_matching_workspace(account_id, dept_code, department_name)
            if workspace:
                workspace_id = workspace.id
                logger.info(f"[DEPT] ✓ Linked department {dept_code} to workspace: id={workspace.id}, name={workspace.name}")
            else:
                logger.info(f"[DEPT] No matching workspace found for department: {dept_code}")
        
        # Use default workspace if no matching workspace found
        if not workspace_id:
            if default_workspace_id:
                workspace_id = default_workspace_id
                logger.info(f"[DEPT] Using provided default workspace: {default_workspace_id}")
            else:
                # Get any workspace for this account as fallback
                stmt = select(Workspace).where(
                    Workspace.account_id == account_id
                ).limit(1)
                result = await self.session.execute(stmt)
                workspace = result.scalar_one_or_none()
                if workspace:
                    workspace_id = workspace.id
                    logger.info(f"[DEPT] Using fallback workspace: {workspace_id}")
                else:
                    raise ValueError(f"No workspace found for account {account_id}")
        
        # Create new department with workspace_id
        department = Department(
            account_id=account_id,
            workspace_id=workspace_id,  # Always set workspace_id
            code=dept_code,
            name=department_name or dept_code,
            is_active=True
        )
        
        self.session.add(department)
        await self.session.flush()
        
        logger.info(f"[DEPT] ✓ Created new department: code={dept_code}, id={department.id}, workspace_linked={department.workspace_id is not None}")
        return department
    
    async def _find_matching_workspace(
        self,
        account_id: UUID,
        dept_code: str,
        dept_name: Optional[str] = None
    ) -> Optional[Workspace]:
        """
        Find a workspace that matches the department.
        
        Matching logic:
        1. Exact match on workspace type = 'department' and name/code match
        2. Workspace name contains department code
        3. Workspace slug matches department code
        """
        # Try exact match on workspace type and name
        stmt = select(Workspace).where(
            and_(
                Workspace.account_id == account_id,
                Workspace.type == 'department'
            )
        )
        result = await self.session.execute(stmt)
        workspaces = result.scalars().all()
        
        for workspace in workspaces:
            # Check if workspace name or slug matches department
            workspace_name_upper = workspace.name.upper()
            workspace_slug_upper = workspace.slug.upper() if workspace.slug else ""
            
            if (dept_code in workspace_name_upper or 
                dept_code == workspace_slug_upper or
                (dept_name and dept_name.upper() in workspace_name_upper)):
                return workspace
        
        # Try more flexible matching
        stmt = select(Workspace).where(
            and_(
                Workspace.account_id == account_id
            )
        )
        result = await self.session.execute(stmt)
        all_workspaces = result.scalars().all()
        
        for workspace in all_workspaces:
            workspace_name_upper = workspace.name.upper()
            # Check for common department patterns
            if (f"{dept_code} " in workspace_name_upper or
                f" {dept_code}" in workspace_name_upper or
                workspace_name_upper.startswith(dept_code)):
                return workspace
        
        return None
    
    async def get_department_by_code(
        self,
        account_id: UUID,
        code: str
    ) -> Optional[Department]:
        """Get department by code"""
        stmt = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.code == code.upper()
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_department_with_workspace(
        self,
        department_id: UUID
    ) -> Optional[Department]:
        """Get department with workspace loaded"""
        stmt = select(Department).options(
            selectinload(Department.workspace)
        ).where(
            and_(
                Department.id == department_id
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_departments(
        self,
        account_id: UUID,
        active_only: bool = True
    ) -> List[Department]:
        """List all departments for an account"""
        conditions = [
            Department.account_id == account_id
        ]
        
        if active_only:
            conditions.append(Department.is_active == True)
        
        stmt = select(Department).where(and_(*conditions)).order_by(Department.name)
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def update_department(
        self,
        department_id: UUID,
        updates: Dict[str, Any]
    ) -> Optional[Department]:
        """Update department details"""
        stmt = select(Department).where(
            and_(
                Department.id == department_id
            )
        )
        result = await self.session.execute(stmt)
        department = result.scalar_one_or_none()
        
        if not department:
            return None
        
        # Update allowed fields
        allowed_fields = [
            'name', 'description', 'code',
            'is_active', 'workspace_id'
        ]
        
        for field in allowed_fields:
            if field in updates:
                setattr(department, field, updates[field])
        
        await self.session.flush()
        return department
    
    async def create_default_departments(self, account_id: UUID) -> List[Department]:
        """
        Create default departments for a new account.
        
        Common departments:
        - IT (Information Technology)
        - FIN (Finance)
        - OPS (Operations)
        - HR (Human Resources)
        - SALES (Sales)
        - MKT (Marketing)
        """
        default_departments = [
            {"code": "IT", "name": "Information Technology"},
            {"code": "FIN", "name": "Finance"},
            {"code": "OPS", "name": "Operations"},
            {"code": "HR", "name": "Human Resources"},
            {"code": "SALES", "name": "Sales"},
            {"code": "MKT", "name": "Marketing"}
        ]
        
        created_departments = []
        for dept_data in default_departments:
            dept = await self.find_or_create_department(
                account_id=account_id,
                department_code=dept_data["code"],
                department_name=dept_data["name"]
            )
            created_departments.append(dept)
        
        await self.session.flush()
        logger.info(f"Created {len(created_departments)} default departments for account {account_id}")
        return created_departments