"""
AOP Project Service - Production-ready implementation for managing AOP projects.

This service handles:
- CRUD operations for AOP projects
- Year allocation management
- Budget tracking and validation
- Multi-currency support
- Bulk operations for uploads
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from decimal import Decimal
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func, update
from sqlalchemy.orm import selectinload, joinedload

from core_platform.utils.logging import get_logger, log_timing
from core_platform.entities.finance import AOPProject, AOPProjectYear
from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
from core_platform.exceptions import ValidationException, BusinessException
from core_platform.services.mixins.safe_update_mixin import SafeUpdateMixin

logger = get_logger(__name__)


class AOPProjectService(SafeUpdateMixin):
    """Service for managing AOP Projects with production patterns."""
    
    def __init__(self, session: AsyncSession):
        """Initialize service with database session."""
        self.session = session
        self.repository = AOPProjectRepository(session)
        
        # Required for SafeUpdateMixin
        self.entity_class = AOPProject
        self.special_fields = {'year_allocations'}  # Fields that need special handling

    @log_timing("create_aop_project")
    async def create_project(
        self,
        account_id: UUID,
        workspace_id: UUID,
        project_data: Dict[str, Any],
        user_id: UUID
    ) -> AOPProject:
        """
        Create a new AOP Project.
        
        Args:
            account_id: Account UUID
            workspace_id: Workspace UUID
            project_data: Project data dictionary
            user_id: User creating the project
            
        Returns:
            Created AOPProject
            
        Raises:
            ValidationException: If data validation fails
            BusinessException: If project already exists
        """
        logger.info(f"Creating AOP project for account {account_id}")
        
        # Validate required fields
        if not project_data.get('project_no'):
            raise ValidationException("Project number is required")
        if not project_data.get('name'):
            raise ValidationException("Project name is required")
            
        # Check for duplicate project number
        existing = await self._find_by_project_no(
            account_id,
            project_data['project_no']
        )
        if existing:
            raise BusinessException(
                f"Project number '{project_data['project_no']}' already exists"
            )

        # Get or create department if not provided
        if 'department_id' not in project_data or not project_data['department_id']:
            from core_platform.services.core import DepartmentService
            dept_service = DepartmentService(self.session)
            
            # Use provided department name or default to 'General'
            dept_name = project_data.get('department', 'General')
            department = await dept_service.get_or_create_by_name(
                account_id=account_id,
                department_name=dept_name,
                user_id=user_id
            )
            project_data['department_id'] = department.id
        
        # Create project entity
        project = AOPProject(
            account_id=account_id,
            workspace_id=workspace_id,
            project_no=project_data['project_no'],
            name=project_data['name'],
            description=project_data.get('description'),
            department_id=project_data['department_id'],  # Use department_id instead of department
            type=project_data.get('type', 'capex'),
            nature=project_data.get('nature', 'new'),
            priority=project_data.get('priority', 'medium'),
            status=project_data.get('status', 'draft'),
            # Check if WBS is issued based on io_wbs_number presence
            io_wbs_issued=bool(project_data.get('io_wbs_number') or project_data.get('wbs_number')),
            wbs_number=project_data.get('wbs_number') or project_data.get('io_wbs_number'),  # Use either field
            category=project_data.get('category'),
            location=project_data.get('location'),  # Project location/site
            fiscal_year=project_data.get('fiscal_year'),  # Handle fiscal_year field
            created_by=user_id,
            updated_by=user_id
        )
        
        self.session.add(project)
        await self.session.flush()

        # Add year allocations if provided
        if 'year_allocations' in project_data:
            for year_data in project_data['year_allocations']:
                year = AOPProjectYear(
                    account_id=account_id,  # Required by StandardEntityMixin
                    project_id=project.id,  # Changed from aop_project_id
                    fiscal_year=year_data['fiscal_year'],
                    planned=Decimal(str(year_data.get('planned', 0))),
                    approved=Decimal(str(year_data.get('approved', 0))),
                    actuals_till_date=Decimal(str(year_data.get('actuals', 0))),  # Changed from actuals
                    likely=Decimal(str(year_data.get('likely', 0))),
                    created_by=user_id,
                    updated_by=user_id
                )
                self.session.add(year)
        
        logger.info(f"Created AOP project {project.project_no} with ID {project.id}")

        return project

    async def get_project(
        self,
        project_id: UUID,
        account_id: UUID
    ) -> Optional[AOPProject]:
        """
        Get a project by ID.
        
        Args:
            project_id: Project UUID
            account_id: Account UUID for security
            
        Returns:
            AOPProject if found and belongs to account
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.id == project_id,
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        ).options(
            selectinload(AOPProject.years),
            joinedload(AOPProject.department_entity)
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _find_by_project_no(
        self,
        account_id: UUID,
        project_no: str
    ) -> Optional[AOPProject]:
        """
        Find project by number (internal helper).
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.project_no == project_no,
                AOPProject.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    @log_timing("list_aop_projects")
    async def list_projects(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department: Optional[str] = None,
        status: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AOPProject]:
        """
        List projects with filters.
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            department: Optional department filter
            status: Optional status filter
            fiscal_year: Optional fiscal year filter
            limit: Max results
            offset: Pagination offset
            
        Returns:
            List of AOPProject entities
        """
        query = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )
        
        if workspace_id:
            query = query.where(AOPProject.workspace_id == workspace_id)
        if department:
            query = query.where(AOPProject.department_id == department)
        if status:
            query = query.where(AOPProject.status == status)
            
        # Add year filter if specified
        if fiscal_year:
            query = query.join(AOPProjectYear).where(
                AOPProjectYear.fiscal_year == fiscal_year
            )
            
        query = query.options(
            selectinload(AOPProject.years),
            joinedload(AOPProject.department_entity)
        )
        query = query.limit(limit).offset(offset)
        
        result = await self.session.execute(query)
        return list(result.scalars().all())

    @log_timing("update_aop_project")
    async def update_project(
        self,
        project_id: UUID,
        account_id: UUID,
        update_data: Dict[str, Any],
        user_id: UUID
    ) -> Optional[AOPProject]:
        """
        Update an AOP project using safe update mechanism.
        
        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            update_data: Update data dictionary
            user_id: User performing update
            
        Returns:
            Updated AOPProject if found
            
        Raises:
            BusinessException: If project not found or doesn't belong to account
        """
        # Use safe_update from mixin
        return await self.safe_update(
            entity_id=project_id,
            update_data=update_data,
            user_id=user_id,
            verify_ownership={'account_id': account_id}
        )

    async def _handle_special_fields(
        self,
        entity_id: UUID,
        special_data: Dict[str, Any],
        user_id: Optional[UUID] = None
    ) -> None:
        """
        Handle special fields that need custom processing.
        
        Args:
            entity_id: Entity (project) UUID
            special_data: Dictionary containing special fields
            user_id: User performing update
        """
        # Handle year allocations if present
        if 'year_allocations' in special_data:
            await self._update_year_allocations(
                entity_id,
                special_data['year_allocations'],
                user_id
            )
    
    async def _get_entity_by_id(self, entity_id: UUID) -> Optional[AOPProject]:
        """
        Get entity by ID with eager loading for years.
        
        Override the base method to include eager loading.
        
        Args:
            entity_id: Entity UUID
            
        Returns:
            AOPProject with years loaded or None if not found
        """
        stmt = select(AOPProject).where(
            and_(
                AOPProject.id == entity_id,
                AOPProject.deleted_at.is_(None)
            )
        ).options(
            selectinload(AOPProject.years),
            joinedload(AOPProject.department_entity)
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def _update_year_allocations(
        self,
        project_id: UUID,
        year_allocations: List[Dict[str, Any]],
        user_id: Optional[UUID]
    ) -> None:
        """
        Update year allocations for a project.
        
        Args:
            project_id: Project UUID
            year_allocations: List of year allocation data
            user_id: User performing update
        """
        # For now, delete existing years and recreate
        # In future, could do more intelligent update
        from sqlalchemy import delete
        
        # Delete existing year allocations
        stmt = delete(AOPProjectYear).where(AOPProjectYear.project_id == project_id)
        await self.session.execute(stmt)
        
        # Get account_id from project
        project_stmt = select(AOPProject.account_id).where(AOPProject.id == project_id)
        result = await self.session.execute(project_stmt)
        account_id = result.scalar_one()
        
        # Create new year allocations
        for year_data in year_allocations:
            year = AOPProjectYear(
                account_id=account_id,
                project_id=project_id,
                fiscal_year=year_data.get('fiscal_year'),
                planned=Decimal(str(year_data.get('planned', 0))),
                approved=Decimal(str(year_data.get('approved', 0))),
                actuals_till_date=Decimal(str(year_data.get('actuals_till_date', 0))),
                estimate=Decimal(str(year_data.get('estimate', 0))),
                likely=Decimal(str(year_data.get('likely', 0))),
                created_by=user_id,
                updated_by=user_id
            )
            self.session.add(year)

    async def delete_project(
        self,
        project_id: UUID,
        account_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Soft delete a project.
        
        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            user_id: User performing deletion
            
        Returns:
            True if deleted, False if not found
        """
        project = await self.get_project(project_id, account_id)
        if not project:
            return False
            
        # Soft delete
        stmt = (
            update(AOPProject)
            .where(AOPProject.id == project_id)
            .values(
                deleted_at=datetime.now(),
                deleted_by=user_id
            )
        )
        await self.session.execute(stmt)
        
        logger.info(f"Soft deleted AOP project {project_id}")
        return True

    async def update_project_status(
        self,
        project_id: UUID,
        account_id: UUID,
        status: str,
        user_id: UUID
    ) -> Optional[AOPProject]:
        """
        Update project status.
        
        Args:
            project_id: Project UUID
            account_id: Account UUID
            status: New status
            user_id: User making the change
            
        Returns:
            Updated project if found
        """
        return await self.update_project(
            project_id,
            account_id,
            {'status': status},
            user_id
        )

    @log_timing("get_aop_statistics")
    async def get_project_statistics(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get statistics for AOP projects.
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            
        Returns:
            Statistics dictionary
        """
        base_query = select(func.count(AOPProject.id)).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )
        
        if workspace_id:
            base_query = base_query.where(AOPProject.workspace_id == workspace_id)
            
        # Total count
        total_result = await self.session.execute(base_query)
        total = total_result.scalar() or 0
        
        # Count by status
        status_counts = {}
        for status in ['draft', 'planned', 'approved', 'in_progress', 'completed']:
            status_query = base_query.where(AOPProject.status == status)
            result = await self.session.execute(status_query)
            status_counts[status] = result.scalar() or 0
            
        # Calculate total budget
        budget_query = select(
            func.sum(AOPProjectYear.planned)
        ).select_from(
            AOPProject
        ).join(
            AOPProjectYear
        ).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )
        
        if workspace_id:
            budget_query = budget_query.where(AOPProject.workspace_id == workspace_id)
            
        budget_result = await self.session.execute(budget_query)
        total_budget = budget_result.scalar() or Decimal('0')
        
        return {
            'total_projects': total,
            'by_status': status_counts,
            'total_budget': float(total_budget)
        }

    @log_timing("bulk_create_aop_projects")
    async def bulk_create_or_update(
        self,
        account_id: UUID,
        workspace_id: UUID,
        projects_data: List[Dict[str, Any]],
        user_id: UUID,
        mode: str = 'create_or_update'
    ) -> Dict[str, Any]:
        """
        Bulk create or update projects (used by upload service).
        
        Args:
            account_id: Account UUID
            workspace_id: Workspace UUID
            projects_data: List of project data dictionaries
            user_id: User performing the operation
            mode: 'create_or_update', 'create_only', or 'update_only'
            
        Returns:
            Dictionary with operation statistics
        """
        created = 0
        updated = 0
        skipped = 0
        errors = []
        
        logger.info(f"Bulk processing {len(projects_data)} projects in {mode} mode")
        
        for project_data in projects_data:
            try:
                project_no = project_data.get('project_no')
                if not project_no:
                    errors.append("Missing project number")
                    skipped += 1
                    continue
                    
                # Check if project exists
                existing = await self._find_by_project_no(account_id, project_no)
                
                if existing and mode == 'create_only':
                    skipped += 1
                    continue
                elif not existing and mode == 'update_only':
                    skipped += 1
                    continue
                elif existing:
                    # Update existing
                    await self.update_project(
                        existing.id,
                        account_id,
                        project_data,
                        user_id
                    )
                    updated += 1
                else:
                    # Create new
                    await self.create_project(
                        account_id,
                        workspace_id,
                        project_data,
                        user_id
                    )
                    created += 1
                    
            except Exception as e:
                logger.warning(f"Failed to process project: {str(e)}")
                errors.append(str(e))
                skipped += 1
                
        logger.info(f"Bulk operation complete: {created} created, {updated} updated, {skipped} skipped")
        
        return {
            'created': created,
            'updated': updated,
            'skipped': skipped,
            'errors': errors[:10]  # Limit errors in response
        }

    async def get_summary_statistics(
        self,
        account_id: UUID,
        fiscal_year: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Get summary statistics for AOP projects.
        
        Args:
            account_id: Account UUID
            fiscal_year: Optional fiscal year filter
            
        Returns:
            Summary statistics dictionary
        """
        query = select(
            func.count(func.distinct(AOPProject.id)).label('project_count'),
            func.sum(AOPProjectYear.planned).label('total_planned'),
            func.sum(AOPProjectYear.approved).label('total_approved'),
            func.sum(AOPProjectYear.actuals_till_date).label('total_actuals'),
            func.sum(AOPProjectYear.likely).label('total_likely')
        ).select_from(
            AOPProject
        ).join(
            AOPProjectYear, 
            AOPProjectYear.project_id == AOPProject.id,  # Changed from aop_project_id
            isouter=True
        ).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )
        
        if fiscal_year:
            query = query.where(AOPProjectYear.fiscal_year == fiscal_year)
            
        result = await self.session.execute(query)
        row = result.one()
        
        return {
            'project_count': row.project_count or 0,
            'total_planned': float(row.total_planned or 0),
            'total_approved': float(row.total_approved or 0),
            'total_actuals': float(row.total_actuals or 0),
            'total_likely': float(row.total_likely or 0)
        }
