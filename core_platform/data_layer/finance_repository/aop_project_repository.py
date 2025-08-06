"""
AOP Project Repository

Data access layer for AOP Project entities.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID

from sqlalchemy import select, and_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.finance import AOPProject, ProjectStatus


class AOPProjectRepository:
    """Repository for AOP Project data operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, project: AOPProject) -> AOPProject:
        """
        Save a new AOP project.
        
        Args:
            project: AOPProject entity to save
            
        Returns:
            Created AOPProject with ID
        """
        self.session.add(project)
        await self.session.commit()
        await self.session.refresh(project)
        return project
    
    async def find_by_id(
        self, 
        project_id: UUID,
        account_id: Optional[UUID] = None
    ) -> Optional[AOPProject]:
        """
        Fetch project by ID with optional account filter.
        
        Args:
            project_id: Project UUID
            account_id: Optional account UUID for filtering
            
        Returns:
            AOPProject if found, None otherwise
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.id == project_id,
                AOPProject.deleted_at.is_(None)
            )
        ).options(selectinload(AOPProject.years))
        
        if account_id:
            stmt = stmt.where(AOPProject.account_id == account_id)
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def find_by_project_no(
        self,
        project_no: str,
        account_id: UUID
    ) -> Optional[AOPProject]:
        """
        Fetch project by project number within an account.
        
        Args:
            project_no: Project number
            account_id: Account UUID
            
        Returns:
            AOPProject if found, None otherwise
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.project_no == project_no,
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        ).options(selectinload(AOPProject.years))
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_by_account(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None,
        status: Optional[ProjectStatus] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AOPProject]:
        """
        Fetch all projects for an account with optional filters.
        
        Args:
            account_id: Account UUID
            dept_id: Optional department/workspace filter
            status: Optional status filter
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of AOPProject entities
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        ).options(selectinload(AOPProject.years))
        
        if dept_id:
            stmt = stmt.where(AOPProject.dept_id == dept_id)
        
        if status:
            stmt = stmt.where(AOPProject.status == status)
        
        stmt = stmt.order_by(AOPProject.created_at.desc())
        stmt = stmt.limit(limit).offset(offset)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def update(
        self,
        project_id: UUID,
        data: Dict[str, Any]
    ) -> Optional[AOPProject]:
        """
        Update project fields.
        
        Args:
            project_id: Project UUID
            data: Dictionary of fields to update
            
        Returns:
            Updated AOPProject if found, None otherwise
        """
        # Remove None values and system fields
        update_data = {
            k: v for k, v in data.items() 
            if v is not None and k not in ['id', 'created_at', 'updated_at', 'deleted_at']
        }
        
        if not update_data:
            return await self.find_by_id(project_id)
        
        stmt = (
            update(AOPProject)
            .where(
                and_(
                    AOPProject.id == project_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
            .values(**update_data)
            .returning(AOPProject)
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        # Fetch with relationships
        return await self.find_by_id(project_id)
    
    async def delete(self, project_id: UUID) -> bool:
        """
        Soft delete a project.
        
        Args:
            project_id: Project UUID
            
        Returns:
            True if deleted, False if not found
        """
        from datetime import datetime, timezone
        
        stmt = (
            update(AOPProject)
            .where(
                and_(
                    AOPProject.id == project_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
            .values(deleted_at=datetime.now(timezone.utc))
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        return result.rowcount > 0
    
    async def count_by_account(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None,
        status: Optional[ProjectStatus] = None
    ) -> int:
        """
        Count projects for an account.
        
        Args:
            account_id: Account UUID
            dept_id: Optional department filter
            status: Optional status filter
            
        Returns:
            Count of projects
        """
        from sqlalchemy import func
        
        stmt = select(func.count(AOPProject.id)).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )
        
        if dept_id:
            stmt = stmt.where(AOPProject.dept_id == dept_id)
        
        if status:
            stmt = stmt.where(AOPProject.status == status)
        
        result = await self.session.execute(stmt)
        return result.scalar() or 0