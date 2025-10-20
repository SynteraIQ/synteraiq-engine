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

from sqlalchemy import select, and_, update, delete, func
from sqlalchemy.orm import selectinload, joinedload
from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.utils.transaction import transactional
from core_platform.utils.audit_decorator import audit_financial, audit_action
from core_platform.utils.logging import (
    get_logger,
    log_timing,
    LogEvent,
    log_audit_trail
)
from core_platform.entities.finance import AOPProject, AOPProjectYear
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
from core_platform.repositories.finance.capex.aop_project_year import AOPProjectYearRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.exceptions import ValidationException, BusinessException
from core_platform.services.mixins.safe_update_mixin import SafeUpdateMixin

logger = get_logger(__name__)



class AOPProjectService(BaseService, SafeUpdateMixin):
    """Service for managing AOP Projects with production patterns."""
    
    def __init__(self, session: AsyncSession):
        """Initialize service with database session."""
        super().__init__(session)
        
        # Initialize repositories
        self._project_repo = AOPProjectRepository(session)
        self._year_repo = AOPProjectYearRepository(session)
        self._budget_repo = BudgetAllocationRepository(session)
        
        # Required for SafeUpdateMixin
        self.entity_class = AOPProject
        self.special_fields = {'year_allocations'}  # Fields that need special handling
        
        # Keep repository for backward compatibility
        self.repository = self._project_repo
    
    def get_service_name(self) -> str:
        """Return the service name for logging and metrics."""
        return "AOPProjectService"

    @transactional()
    @log_timing("create_aop_project")
    @audit_financial("CREATE_AOP_PROJECT", amount_param="total_budget", currency_param="currency")
    async def create_project(
        self,
        account_id: UUID,
        workspace_id: UUID,
        project_data: Dict[str, Any],
        user_id: UUID
    ) -> ServiceResult[AOPProject]:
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
        try:
            logger.info(f"Creating AOP project for account {account_id}")
            
            # Validate required fields
            if not project_data.get('project_no'):
                self.service_logger.log_validation_error(
                    field="project_no",
                    value="<empty>",
                    rule="required_field",
                    entity_type="AOPProject"
                )
                return ServiceResult.error_result(
                    message="Project number is required",
                    errors=["project_no field is required"],
                    metadata={"validation_error": True}
                )
            if not project_data.get('name'):
                self.service_logger.log_validation_error(
                    field="name",
                    value="<empty>",
                    rule="required_field",
                    entity_type="AOPProject"
                )
                return ServiceResult.error_result(
                    message="Project name is required",
                    errors=["name field is required"],
                    metadata={"validation_error": True}
                )
                
            # Check for duplicate project number using repository
            existing = await self._project_repo.find_by_project_no(
                project_data['project_no'],  # project_no first
                account_id                    # account_id second
            )
            if existing:
                self.service_logger.log_business_rule_violation(
                    rule="unique_project_number_per_account",
                    entity_type="AOPProject",
                    context={
                        "project_no": project_data['project_no'],
                        "account_id": str(account_id),
                        "existing_project_id": str(existing.id)
                    }
                )
                
                return ServiceResult.error_result(
                    message=f"Project number '{project_data['project_no']}' already exists",
                    errors=[f"Duplicate project number: {project_data['project_no']}"],
                    metadata={"validation_error": True, "field": "project_no"}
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
            
            # Create project using repository
            project_entity = AOPProject(
                account_id=account_id,
                workspace_id=workspace_id,
                project_no=project_data['project_no'],
                name=project_data['name'],
                description=project_data.get('description'),
                department_id=project_data['department_id'],
                type=project_data.get('type', 'capex'),
                nature=project_data.get('nature', 'new'),
                priority=project_data.get('priority', 'medium'),
                status=project_data.get('status', 'draft'),
                io_wbs_issued=bool(project_data.get('io_wbs_number') or project_data.get('wbs_number')),
                wbs_number=project_data.get('wbs_number') or project_data.get('io_wbs_number'),
                category=project_data.get('category'),
                location=project_data.get('location'),
                fiscal_year=project_data.get('fiscal_year'),
                created_by=user_id,
                updated_by=user_id
            )
            
            project = await self._project_repo.create_entity(project_entity)

            # Add year allocations if provided using repository
            total_project_budget = Decimal('0')
            if 'year_allocations' in project_data:
                for year_data in project_data['year_allocations']:
                    year_entity = AOPProjectYear(
                        account_id=account_id,
                        project_id=project.id,
                        fiscal_year=year_data['fiscal_year'],
                        planned=Decimal(str(year_data.get('planned', 0))),
                        approved=Decimal(str(year_data.get('approved', 0))),
                        actuals_till_date=Decimal(str(year_data.get('actuals', 0))),
                        likely=Decimal(str(year_data.get('likely', 0))),
                        created_by=user_id,
                        updated_by=user_id
                    )
                    await self._year_repo.create_entity(year_entity)
                    
                    # Accumulate total budget from planned amounts
                    total_project_budget += year_entity.planned

            # Commit the project first to ensure it's saved
            await self.session.flush()  # Flush to get the project ID but stay in transaction

            # Create or update budget allocation for this project if there's a budget
            # This is done after project creation to ensure project succeeds even if budget fails
            if total_project_budget > 0:
                # Get current fiscal year if not provided
                fiscal_year = project_data.get('fiscal_year')
                if not fiscal_year:
                    from datetime import datetime
                    current_year = datetime.now().year
                    # Default to current year
                    fiscal_year = current_year

                # Try to create budget allocation in a separate operation that won't affect project
                try:
                    # Use a savepoint to isolate budget allocation from project creation
                    async with self.session.begin_nested():
                        # Check if allocation already exists for this combination
                        from sqlalchemy import select, and_
                        stmt = select(BudgetAllocation).where(
                            and_(
                                BudgetAllocation.account_id == account_id,
                                BudgetAllocation.workspace_id == workspace_id,
                                BudgetAllocation.fiscal_year == fiscal_year,
                                BudgetAllocation.department_id == project.department_id,
                                BudgetAllocation.category == (project.category or "General"),
                                BudgetAllocation.budget_type == ("capex" if not project.type or project.type.upper() in ["CAPEX", "GROWTH"] else project.type.lower())
                            )
                        )
                        result = await self.session.execute(stmt)
                        existing_allocation = result.scalar_one_or_none()

                        if existing_allocation:
                            # Update existing allocation
                            existing_allocation.total_budget += total_project_budget
                            existing_allocation.updated_by = user_id
                            existing_allocation.description = f"Budget allocation for multiple projects including {project.project_no}"
                            logger.info(
                                f"Updated existing budget allocation for project {project.project_no}: "
                                f"Added {total_project_budget} INR to existing budget"
                            )
                        else:
                            # Create new allocation
                            budget_allocation = BudgetAllocation(
                                account_id=account_id,
                                workspace_id=workspace_id,
                                fiscal_year=fiscal_year,
                                department_id=project.department_id,
                                project_id=project.id,  # Link to the project
                                budget_type="capex" if not project.type or project.type.upper() in ["CAPEX", "GROWTH"] else project.type.lower(),  # Normalize to capex/opex
                                category=project.category or "General",
                                total_budget=total_project_budget,
                                currency="INR",  # Default currency
                                description=f"Budget allocation for project {project.project_no}",
                                created_by=user_id,
                                updated_by=user_id
                            )
                            self.session.add(budget_allocation)
                            logger.info(
                                f"Created budget allocation for project {project.project_no}: "
                                f"{total_project_budget} INR"
                            )
                except Exception as e:
                    logger.warning(
                        f"Budget allocation skipped for project {project.project_no}: {str(e)}"
                    )
                    # The savepoint will be rolled back automatically, but project remains saved
                    # This is intentional - we want the project to succeed even if budget allocation fails
            
            logger.info(f"Created AOP project {project.project_no} with ID {project.id}")

            # Log successful AOP project creation with audit trail
            log_audit_trail(
                action="CREATE",
                entity_type="AOPProject",
                entity_id=project.id,
                user_id=user_id,
                changes={
                    "initial_data": {
                        "project_no": project.project_no,
                        "name": project.name,
                        "department_id": str(project.department_id) if project.department_id else None,
                        "type": project.type,
                        "status": project.status,
                        "fiscal_year": project.fiscal_year
                    },
                    "year_allocations_count": len(project_data.get('year_allocations', []))
                }
            )
            
            return ServiceResult.success_result(
                message=f"AOP project '{project.project_no}' created successfully",
                data=project,
                metadata={
                    "project_id": str(project.id),
                    "project_no": project.project_no,
                    "name": project.name,
                    "year_allocations_count": len(project_data.get('year_allocations', [])),
                    "total_budget_allocated": str(total_project_budget),
                    "budget_allocation_created": total_project_budget > 0
                }
            )
            
        except ValidationException as e:
            logger.error(
                f"AOP project creation validation error: {e}",
                extra={
                    'project_no': project_data.get('project_no'),
                    'project_name': project_data.get('name'),
                    'account_id': str(account_id),
                    'validation_error': str(e)
                }
            )
            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Validation error: {str(e)}"],
                metadata={"validation_error": True}
            )
        except BusinessException as e:
            logger.error(
                f"AOP project creation business error: {e}",
                extra={
                    'project_no': project_data.get('project_no'),
                    'project_name': project_data.get('name'),
                    'account_id': str(account_id),
                    'business_error': str(e)
                }
            )
            return ServiceResult.error_result(
                message=str(e),
                errors=[f"Business error: {str(e)}"],
                metadata={"business_error": True}
            )
        except Exception as e:
            logger.error(f"Error creating AOP project: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create AOP project",
                errors=[f"System error: {str(e)}"]
            )

    async def get_project(
        self,
        project_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Optional[AOPProject]]:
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
        
        try:
            result = await self.session.execute(stmt)
            project = result.scalar_one_or_none()
            
            if project:
                return ServiceResult.success_result(
                    message="AOP project found",
                    data=project
                )
            else:
                self.service_logger.log_validation_error(
                    field="project_id",
                    value=str(project_id),
                    rule="project_exists_in_account",
                    entity_type="AOPProject"
                )
                
                return ServiceResult.success_result(
                    message="AOP project not found",
                    data=None
                )
        except Exception as e:
            logger.error(f"Error getting AOP project: {e}")
            return ServiceResult.error_result(
                message="Failed to retrieve AOP project",
                errors=[f"Database error: {str(e)}"]
            )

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
        search: Optional[str] = None,
        department: Optional[str] = None,
        status: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        limit: int = 100,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List projects with filters using repository pagination.
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            search: Optional search term
            department: Optional department filter
            status: Optional status filter
            fiscal_year: Optional fiscal year filter
            limit: Max results
            offset: Pagination offset
            
        Returns:
            ServiceResult with items and total count
        """
        try:
            # Calculate page from offset and limit
            page = (offset // limit) + 1 if limit > 0 else 1
            page_size = limit
            
            # Build filters
            filters = {"account_id": account_id}
            if workspace_id:
                filters["workspace_id"] = workspace_id
            if department:
                filters["department_id"] = department
            if status:
                filters["status"] = status
            # Note: fiscal_year filter would need special handling with join
            
            # Use repository's list_by_account method with workspace support
            projects = await self._project_repo.list_by_account(
                account_id=account_id,
                workspace_id=workspace_id,
                dept_id=department,  # department is actually dept_id
                status=status,
                fiscal_year=fiscal_year,  # Now properly handled in repository
                search=search,
                limit=limit,
                offset=offset
            )
            
            # Get total count with same filters
            # Note: count_by_account also needs fiscal_year support for accurate counts
            total = await self._project_repo.count_by_account(
                account_id=account_id,
                workspace_id=workspace_id,
                dept_id=department,
                status=status
            )
            total_pages = (total + page_size - 1) // page_size if total > 0 else 1
            
            return ServiceResult.success_result(
                message=f"Found {len(projects)} AOP projects",
                data={
                    "items": projects,
                    "total": total
                },
                metadata={
                    "count": len(projects),
                    "limit": limit,
                    "offset": offset,
                    "total_pages": total_pages,
                    "filters": {
                        "workspace_id": str(workspace_id) if workspace_id else None,
                        "department": department,
                        "status": status,
                        "fiscal_year": fiscal_year,
                        "search": search
                    }
                }
            )
        except Exception as e:
            logger.error(f"Error listing AOP projects: {e}")
            return ServiceResult.error_result(
                message="Failed to list AOP projects",
                errors=[f"Database error: {str(e)}"]
            )

    @log_timing("update_aop_project")
    @audit_financial("UPDATE_AOP_PROJECT", amount_param="total_budget", currency_param="currency")
    async def update_project(
        self,
        project_id: UUID,
        account_id: UUID,
        update_data: Dict[str, Any],
        user_id: UUID
    ) -> ServiceResult[AOPProject]:
        """
        Update an AOP project using safe update mechanism.

        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            update_data: Update data dictionary
            user_id: User performing update

        Returns:
            ServiceResult containing updated AOPProject if found
        """
        try:
            # Log update attempt
            logger.info(
                f"Updating AOP project {project_id}",
                extra={
                    'project_id': str(project_id),
                    'account_id': str(account_id),
                    'update_fields': list(update_data.keys()),
                    'user_id': str(user_id)
                }
            )
            
            # Use safe_update from mixin
            result = await self.safe_update(
                entity_id=project_id,
                update_data=update_data,
                user_id=user_id,
                verify_ownership={'account_id': account_id}
            )
            
            if result:
                # Log successful update with audit trail
                log_audit_trail(
                    action="UPDATE",
                    entity_type="AOPProject",
                    entity_id=project_id,
                    user_id=user_id,
                    changes={
                        "updated_fields": list(update_data.keys()),
                        "project_no": result.project_no,
                        "project_name": result.name
                    }
                )
                
                return ServiceResult.success_result(
                    message=f"AOP project {result.project_no} updated successfully",
                    data=result
                )
            else:
                return ServiceResult.error_result(
                    message=f"AOP project {project_id} not found or access denied",
                    errors=["PROJECT_NOT_FOUND"]
                )
                
        except Exception as e:
            logger.error(f"Error updating AOP project: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update AOP project",
                errors=[f"Update error: {str(e)}"]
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
            special_data: Dict[str, Any]ionary containing special fields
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

    @audit_action("DELETE_AOP_PROJECT", capture_args=["project_id", "account_id", "user_id"])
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
        project_result = await self.get_project(project_id, account_id)
        if not project_result.success or not project_result.data:
            self.service_logger.log_validation_error(
                field="project_id",
                value=str(project_id),
                rule="project_exists_for_deletion",
                entity_type="AOPProject"
            )
            return False
        
        project = project_result.data
            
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
        
        # Log project deletion with audit trail
        log_audit_trail(
            action="SOFT_DELETE",
            entity_type="AOPProject",
            entity_id=project_id,
            user_id=user_id,
            changes={
                "status": {"old": "active", "new": "deleted"},
                "project_no": project.project_no,
                "project_name": project.name,
                "deleted_by": str(user_id)
            }
        )
        
        logger.info(f"Soft deleted AOP project {project_id}")
        return True

    async def update_project_status(
        self,
        project_id: UUID,
        account_id: UUID,
        status: str,
        user_id: UUID
    ) -> ServiceResult[AOPProject]:
        """
        Update project status.
        
        Args:
            project_id: Project UUID
            account_id: Account UUID
            status: New status
            user_id: User making the change
            
        Returns:
            ServiceResult containing updated project if found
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
    @audit_financial("BULK_UPDATE_AOP_PROJECTS")
    async def bulk_create_or_update(
        self,
        account_id: UUID,
        workspace_id: UUID,
        projects_data: List[Dict[str, Any]],
        user_id: UUID,
        mode: str = 'create_or_update'
    ) -> ServiceResult[Dict[str, Any]]:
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
        
        logger.info(
            f"AOP project bulk operation started",
            extra={
                'account_id': str(account_id),
                'workspace_id': str(workspace_id),
                'project_count': len(projects_data),
                'operation_mode': mode,
                'user_id': str(user_id)
            }
        )
        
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
                
        # Log bulk operation completion with audit trail
        log_audit_trail(
            action="BULK_OPERATION",
            entity_type="AOPProject",
            entity_id=None,  # Bulk operation doesn't have single entity ID
            user_id=user_id,
            changes={
                "operation_type": "bulk_create_or_update",
                "mode": mode,
                "total_processed": len(projects_data),
                "results": {
                    "created": created,
                    "updated": updated,
                    "skipped": skipped,
                    "errors_count": len(errors)
                }
            }
        )
        
        logger.info(
            f"AOP project bulk operation completed",
            extra={
                'account_id': str(account_id),
                'total_processed': len(projects_data),
                'projects_created': created,
                'projects_updated': updated,
                'projects_skipped': skipped,
                'error_count': len(errors),
                'success_rate': ((created + updated) / len(projects_data)) * 100 if projects_data else 0
            }
        )
        
        result_data = {
            'created': created,
            'updated': updated,
            'skipped': skipped,
            'errors': errors[:10]  # Limit errors in response
        }
        
        return ServiceResult.success_result(
            message=f"Bulk operation completed: {created} created, {updated} updated, {skipped} skipped",
            data=result_data,
            metadata={
                "total_processed": len(projects_data),
                "success_rate": ((created + updated) / len(projects_data)) * 100 if projects_data else 0,
                "mode": mode
            }
        )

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
    
    @log_timing("get_project_metadata")
    async def get_project_metadata(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get comprehensive metadata for project filtering and analytics.
        
        This method encapsulates all business logic for calculating:
        - Unique departments, statuses, types, natures, priorities
        - Budget ranges and totals
        - Summary statistics
        - Fiscal years
        
        Args:
            account_id: Account UUID
            workspace_id: Optional workspace filter
            
        Returns:
            ServiceResult containing metadata dictionary
        """
        try:
            logger.info(
                f"Calculating AOP project metadata",
                extra={
                    'account_id': str(account_id),
                    'workspace_id': str(workspace_id) if workspace_id else None,
                    'operation': 'get_project_metadata'
                }
            )
            
            # Get all projects (internal method that returns ServiceResult)
            projects_result = await self.list_projects(
                account_id=account_id,
                workspace_id=workspace_id,
                limit=1000  # Get all for metadata
            )
            
            # Handle ServiceResult properly
            if not projects_result.success:
                return ServiceResult(
                    success=False,
                    status=ServiceResultStatus.ERROR,
                    message="Failed to retrieve projects for metadata",
                    errors=projects_result.errors
                )
            
            # Extract actual projects list from ServiceResult data dictionary
            projects = projects_result.data.get("items", []) if projects_result.data else []
            
            # Extract unique departments
            departments = self._extract_departments(projects)
            
            # Calculate status counts
            status_counts = self._calculate_status_counts(projects)
            statuses = self._format_status_options(status_counts, len(projects))
            
            # Calculate type counts
            type_counts = self._calculate_type_counts(projects)
            types = self._format_count_options(type_counts)
            
            # Calculate nature counts
            nature_counts = self._calculate_nature_counts(projects)
            natures = self._format_count_options(nature_counts)
            
            # Calculate priority counts
            priority_counts = self._calculate_priority_counts(projects)
            priorities = self._format_count_options(priority_counts)
            
            # Calculate budget metrics
            budget_metrics = self._calculate_budget_metrics(projects)
            
            # Time ranges (static for now)
            time_ranges = self._get_time_range_options()
            
            # Summary statistics
            summary = self._calculate_summary_statistics(
                projects, 
                status_counts,
                budget_metrics
            )
            
            return ServiceResult(
                success=True,
                status=ServiceResultStatus.SUCCESS,
                message="Project metadata calculated successfully",
                data={
                    "departments": departments,
                    "statuses": statuses,
                    "types": types,
                    "natures": natures,
                    "priorities": priorities,
                    "budget_range": {
                        "min": float(budget_metrics['min_budget']) if budget_metrics['min_budget'] else 0,
                        "max": float(budget_metrics['max_budget']) if budget_metrics['max_budget'] else 0
                    },
                    "fiscal_years": sorted(list(budget_metrics['fiscal_years'])),
                    "time_ranges": time_ranges,
                    "summary": summary
                }
            )
            
        except Exception as e:
            logger.error(f"Error calculating project metadata: {e}", exc_info=True)
            return ServiceResult(
                success=False,
                status=ServiceResultStatus.SERVER_ERROR,
                message="Failed to calculate project metadata",
                errors=[str(e)]
            )
    
    # Private helper methods for metadata calculation
    
    def _extract_departments(self, projects: List[AOPProject]) -> List[str]:
        """Extract unique departments from projects."""
        departments = set()
        for project in projects:
            if hasattr(project, 'department_entity') and project.department_entity:
                departments.add(project.department_entity.name)
            else:
                departments.add('Unknown')
        return sorted(list(departments))
    
    def _calculate_status_counts(self, projects: List[AOPProject]) -> Dict[str, int]:
        """Calculate project counts by status."""
        counts = {}
        for project in projects:
            status = project.status or 'unknown'
            counts[status] = counts.get(status, 0) + 1
        return counts
    
    def _calculate_type_counts(self, projects: List[AOPProject]) -> Dict[str, int]:
        """Calculate project counts by type."""
        counts = {}
        for project in projects:
            proj_type = project.type or 'unknown'
            counts[proj_type] = counts.get(proj_type, 0) + 1
        return counts
    
    def _calculate_nature_counts(self, projects: List[AOPProject]) -> Dict[str, int]:
        """Calculate project counts by nature."""
        counts = {}
        for project in projects:
            nature = project.nature or 'unknown'
            counts[nature] = counts.get(nature, 0) + 1
        return counts
    
    def _calculate_priority_counts(self, projects: List[AOPProject]) -> Dict[str, int]:
        """Calculate project counts by priority."""
        counts = {}
        for project in projects:
            priority = project.priority or 'unknown'
            counts[priority] = counts.get(priority, 0) + 1
        return counts
    
    def _format_status_options(self, status_counts: Dict[str, int], total: int) -> List[Dict[str, Any]]:
        """Format status options with counts."""
        options = [
            {"value": "all", "label": "All Status", "count": total}
        ]
        options.extend([
            {"value": status, "label": status.replace('_', ' ').title(), "count": count}
            for status, count in status_counts.items()
        ])
        return options
    
    def _format_count_options(self, counts: Dict[str, int]) -> List[Dict[str, Any]]:
        """Format count options for dropdowns."""
        return [
            {"value": key, "label": key.replace('_', ' ').title(), "count": count}
            for key, count in counts.items()
        ]
    
    def _calculate_budget_metrics(self, projects: List[AOPProject]) -> Dict[str, Any]:
        """Calculate budget-related metrics from projects."""
        total_planned = Decimal("0")
        total_actuals = Decimal("0")
        min_budget = None
        max_budget = None
        fiscal_years = set()
        
        for project in projects:
            # Process year allocations
            if hasattr(project, 'years') and project.years:
                for year in project.years:
                    fiscal_years.add(year.fiscal_year)
                    
                    planned = year.planned or Decimal("0")
                    actuals = year.actuals_till_date or Decimal("0")
                    
                    total_planned += planned
                    total_actuals += actuals
                    
                    # Track min/max
                    if planned > 0:
                        if min_budget is None or planned < min_budget:
                            min_budget = planned
                        if max_budget is None or planned > max_budget:
                            max_budget = planned
        
        return {
            'total_planned': total_planned,
            'total_actuals': total_actuals,
            'min_budget': min_budget,
            'max_budget': max_budget,
            'fiscal_years': fiscal_years
        }
    
    def _get_time_range_options(self) -> List[Dict]:
        """Get time range filter options."""
        return [
            {"value": "last7", "label": "Last 7 days"},
            {"value": "last30", "label": "Last 30 days"},
            {"value": "last90", "label": "Last 90 days"},
            {"value": "quarter", "label": "This Quarter"},
            {"value": "year", "label": "This Year"},
            {"value": "all", "label": "All Time"}
        ]
    
    def _calculate_summary_statistics(
        self, 
        projects: List[AOPProject],
        status_counts: Dict[str, int],
        budget_metrics: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Calculate summary statistics for dashboard."""
        total_planned = budget_metrics['total_planned']
        total_actuals = budget_metrics['total_actuals']
        
        return {
            "total_projects": len(projects),
            "total_planned": float(total_planned),
            "total_actuals": float(total_actuals),
            "total_balance": float(total_planned - total_actuals),
            "avg_completion_rate": float(total_actuals / total_planned * 100) if total_planned > 0 else 0,
            "projects_by_status": status_counts
        }
