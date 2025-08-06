"""
AOP Project Service

Business logic for AOP Project management.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance import (
    AOPProject, AOPProjectYear, ProjectStatus
)
from core_platform.data_layer.finance_repository import (
    AOPProjectRepository, AOPProjectYearRepository
)
from assistants.finance.schemas import (
    AOPProjectCreate, AOPProjectUpdate,
    AOPProjectYearCreate, AOPProjectYearUpdate,
    AOPProjectResponse
)


class AOPProjectService:
    """Service for managing AOP Projects and their year allocations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.project_repo = AOPProjectRepository(session)
        self.year_repo = AOPProjectYearRepository(session)
    
    async def create_project(
        self,
        account_id: UUID,
        data: AOPProjectCreate,
        years: List[AOPProjectYearCreate]
    ) -> AOPProject:
        """
        Create a new AOP Project with year allocations.
        
        Args:
            account_id: Account UUID for multi-tenancy
            data: Project creation data
            years: List of year allocation data
            
        Returns:
            Created AOPProject with years
            
        Raises:
            ValueError: If project number already exists
        """
        # Check if project number already exists
        existing = await self.project_repo.find_by_project_no(
            data.project_no, account_id
        )
        if existing:
            raise ValueError(f"Project number '{data.project_no}' already exists in this account")
        
        # Create project entity
        project = AOPProject(
            id=uuid4(),
            account_id=account_id,
            **data.model_dump(exclude_unset=True)
        )
        
        # Save project
        project = await self.project_repo.create(project)
        
        # Create year allocations
        for year_data in years:
            year = AOPProjectYear(
                id=uuid4(),
                project_id=project.id,
                **year_data.model_dump(exclude_unset=True)
            )
            await self.year_repo.create(year)
        
        # Refresh to get all relationships
        project = await self.project_repo.find_by_id(project.id)
        
        return project
    
    async def get_project(
        self,
        project_id: UUID,
        account_id: Optional[UUID] = None
    ) -> Optional[AOPProject]:
        """
        Get a project by ID with all year data.
        
        Computed fields (balance, total_current_plan, fy25_actual_likely)
        are calculated dynamically in the response schema.
        
        Args:
            project_id: Project UUID
            account_id: Optional account filter for security
            
        Returns:
            AOPProject with years if found, None otherwise
        """
        return await self.project_repo.find_by_id(project_id, account_id)
    
    async def get_project_by_number(
        self,
        project_no: str,
        account_id: UUID
    ) -> Optional[AOPProject]:
        """
        Get a project by project number.
        
        Args:
            project_no: Project number
            account_id: Account UUID
            
        Returns:
            AOPProject if found, None otherwise
        """
        return await self.project_repo.find_by_project_no(project_no, account_id)
    
    async def list_projects(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None,
        status: Optional[ProjectStatus] = None,
        min_budget: Optional[Decimal] = None,
        max_budget: Optional[Decimal] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AOPProject]:
        """
        List projects for an account with optional filters including budget range.
        
        Args:
            account_id: Account UUID
            dept_id: Optional department filter
            status: Optional status filter
            min_budget: Optional minimum total budget
            max_budget: Optional maximum total budget
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of AOPProject entities
        """
        return await self.project_repo.list_by_account(
            account_id, dept_id, status, min_budget, max_budget, limit, offset
        )
    
    async def update_project(
        self,
        project_id: UUID,
        account_id: UUID,
        data: Optional[AOPProjectUpdate] = None,
        years: Optional[List[AOPProjectYearUpdate]] = None,
        increment_version: bool = False
    ) -> Optional[AOPProject]:
        """
        Update project and/or its year allocations.
        
        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            data: Optional project update data
            years: Optional list of year updates
            increment_version: If True, increment the version number (for uploads)
            
        Returns:
            Updated AOPProject if found, None otherwise
            
        Raises:
            ValueError: If project doesn't belong to account
        """
        # Verify project exists and belongs to account
        project = await self.project_repo.find_by_id(project_id, account_id)
        if not project:
            return None
        
        # Update project fields if provided
        if data:
            update_dict = data.model_dump(exclude_unset=True, exclude_none=True)
            
            # Increment version if requested (typically for uploads)
            if increment_version:
                update_dict['version'] = project.version + 1
            
            if update_dict:
                await self.project_repo.update(project_id, update_dict)
        elif increment_version:
            # Just increment version even if no other data changes
            await self.project_repo.update(project_id, {'version': project.version + 1})
        
        # Update year allocations if provided
        if years is not None:
            year_data = []
            for year_update in years:
                year_dict = year_update.model_dump(exclude_unset=True, exclude_none=True)
                if year_dict:
                    year_data.append(year_dict)
            
            if year_data:
                await self.year_repo.bulk_upsert(project_id, year_data)
        
        # Return updated project with all relationships
        return await self.project_repo.find_by_id(project_id)
    
    async def delete_project(
        self,
        project_id: UUID,
        account_id: UUID
    ) -> bool:
        """
        Soft delete a project and its year allocations.
        
        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            
        Returns:
            True if deleted, False if not found
        """
        # Verify project exists and belongs to account
        project = await self.project_repo.find_by_id(project_id, account_id)
        if not project:
            return False
        
        # Delete year allocations first
        await self.year_repo.delete_by_project(project_id)
        
        # Delete project
        return await self.project_repo.delete(project_id)
    
    async def update_project_status(
        self,
        project_id: UUID,
        account_id: UUID,
        status: ProjectStatus
    ) -> Optional[AOPProject]:
        """
        Update project approval status.
        
        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            status: New status
            
        Returns:
            Updated AOPProject if found, None otherwise
        """
        # Verify project exists and belongs to account
        project = await self.project_repo.find_by_id(project_id, account_id)
        if not project:
            return None
        
        # Update status
        await self.project_repo.update(project_id, {"status": status})
        
        return await self.project_repo.find_by_id(project_id)
    
    async def get_project_statistics(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get statistics for projects in an account.
        
        Args:
            account_id: Account UUID
            dept_id: Optional department filter
            
        Returns:
            Dictionary with project statistics
        """
        total = await self.project_repo.count_by_account(account_id, dept_id)
        draft = await self.project_repo.count_by_account(
            account_id, dept_id, ProjectStatus.DRAFT
        )
        submitted = await self.project_repo.count_by_account(
            account_id, dept_id, ProjectStatus.SUBMITTED
        )
        approved = await self.project_repo.count_by_account(
            account_id, dept_id, ProjectStatus.APPROVED
        )
        
        return {
            "total": total,
            "by_status": {
                "draft": draft,
                "submitted": submitted,
                "approved": approved,
                "other": total - draft - submitted - approved
            }
        }
    
    async def bulk_create_projects(
        self,
        account_id: UUID,
        projects_data: List[Dict[str, Any]]
    ) -> List[AOPProject]:
        """
        Bulk create multiple projects with their year allocations.
        
        Args:
            account_id: Account UUID
            projects_data: List of project data dictionaries with 'project' and 'years' keys
            
        Returns:
            List of created AOPProject entities
        """
        created_projects = []
        projects_with_years = []  # Keep track of project data with years
        
        for data in projects_data:
            project_data = data.get('project', {})
            years_data = data.get('years', [])
            
            # Check if project already exists
            if 'project_no' in project_data:
                existing = await self.project_repo.find_by_project_no(
                    project_data['project_no'], account_id
                )
                if existing:
                    continue  # Skip existing projects
            
            # Create project entity
            project = AOPProject(
                id=uuid4(),
                account_id=account_id,
                **project_data
            )
            created_projects.append(project)
            projects_with_years.append(data)  # Keep the original data for years
        
        # Bulk create all projects
        if created_projects:
            created_projects = await self.project_repo.bulk_create(created_projects)
            
            # Create year allocations for each project
            all_years = []
            for i, project in enumerate(created_projects):
                years_data = projects_with_years[i].get('years', [])  # Use aligned data
                for year_data in years_data:
                    year = AOPProjectYear(
                        id=uuid4(),
                        project_id=project.id,
                        **year_data
                    )
                    all_years.append(year)
            
            # Bulk create all years
            if all_years:
                await self.year_repo.bulk_create(all_years)
        
        return created_projects
    
    async def get_latest_version(self, account_id: UUID) -> int:
        """
        Get the highest version number for projects in an account.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Latest version number, or 0 if no projects exist
        """
        return await self.project_repo.get_latest_version(account_id)