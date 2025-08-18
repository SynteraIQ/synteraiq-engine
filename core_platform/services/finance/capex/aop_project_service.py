"""
AOP Project Service

Business logic for AOP Project management.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID, uuid4
from decimal import Decimal
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance import (
    AOPProject, AOPProjectYear
)
from core_platform.repositories import (
    AOPProjectRepository, AOPProjectYearRepository
)
from core_platform.schemas.finance.capex import (
    AOPProjectCreate, AOPProjectUpdate,
    AOPProjectYearCreate, AOPProjectYearUpdate
)
from ..finance_config_service import get_finance_config_service

logger = logging.getLogger(__name__)


class AOPProjectService:
    """
    Service for managing AOP Projects and their year allocations.
    
    Currency Behavior:
    - Automatically defaults to account's base currency if currency not provided
    - Requires exchange_rate when using foreign currency (not base currency)
    - Validates currency conversion accuracy to prevent calculation errors
    - Uses FinanceConfigService to determine account's base currency
    
    Example:
        If account base currency is INR:
        - Year allocation without currency defaults to INR with exchange_rate=1.0
        - Year allocation with USD requires exchange_rate (e.g., 0.012 for INR→USD)
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.project_repo = AOPProjectRepository(session)
        self.year_repo = AOPProjectYearRepository(session)
        self.finance_config = get_finance_config_service(session)
    
    async def create_project(
        self,
        account_id: UUID,
        data: AOPProjectCreate,
        years: List[AOPProjectYearCreate]
    ) -> AOPProject:
        """
        Create a new AOP Project with year allocations.
        
        Currency handling:
        - Defaults year allocations to account's base currency if not specified
        - Validates exchange_rate is provided for foreign currencies
        - Auto-computes amount_in_base if not provided
        
        Args:
            account_id: Account UUID for multi-tenancy
            data: Project creation data
            years: List of year allocation data
            
        Returns:
            Created AOPProject with years
            
        Raises:
            ValueError: If project number already exists or currency validation fails
        """
        # Get account base currency
        base_currency = await self.finance_config.get_base_currency(account_id)
        logger.info(f"Using base currency {base_currency} for account {account_id}")
        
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
        
        # Create year allocations with currency conversion validation
        for idx, year_data in enumerate(years):
            # Validate and compute currency conversion
            year_dict = year_data.model_dump(exclude_unset=True)
            
            # Default to base currency if not specified
            if 'currency' not in year_dict or year_dict.get('currency') is None:
                year_dict['currency'] = base_currency
                year_dict['exchange_rate'] = Decimal('1.0')
                logger.debug(f"Year {idx+1}: Defaulting to base currency {base_currency}")
            
            # Check if using foreign currency
            year_currency = year_dict.get('currency', '').upper()
            is_foreign_currency = year_currency != base_currency
            
            # Validate exchange rate for foreign currency
            if is_foreign_currency:
                if not year_dict.get('exchange_rate') or year_dict.get('exchange_rate') <= 0:
                    raise ValueError(
                        f"Exchange rate is required when using foreign currency {year_currency}. "
                        f"Account base currency is {base_currency}."
                    )
            elif not year_dict.get('exchange_rate'):
                # Base currency should have exchange rate of 1.0
                year_dict['exchange_rate'] = Decimal('1.0')
            
            # Ensure amount_in_base is computed if currency amount is provided
            if year_dict.get('amount_in_currency') and year_dict.get('exchange_rate'):
                computed_base = Decimal(str(year_dict['amount_in_currency'])) * Decimal(str(year_dict['exchange_rate']))
                if 'amount_in_base' not in year_dict or year_dict['amount_in_base'] is None:
                    year_dict['amount_in_base'] = computed_base
                    logger.debug(f"Year {idx+1}: Auto-computed amount_in_base = {computed_base}")
                elif abs(computed_base - Decimal(str(year_dict['amount_in_base']))) > Decimal('0.01'):
                    raise ValueError(
                        f"Currency conversion error for year {year_dict.get('fiscal_year')}: "
                        f"{year_dict['amount_in_currency']} {year_currency} * {year_dict['exchange_rate']} = {computed_base} {base_currency}, "
                        f"but amount_in_base is {year_dict['amount_in_base']} {base_currency}"
                    )
            
            year = AOPProjectYear(
                id=uuid4(),
                project_id=project.id,
                **year_dict
            )
            
            # Validate currency conversion at entity level
            year.validate_currency_conversion()
            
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
        department: Optional[str] = None,
        status: Optional[str] = None,
        project_type: Optional[str] = None,
        min_budget: Optional[Decimal] = None,
        max_budget: Optional[Decimal] = None,
        search: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[AOPProject]:
        """
        List projects for an account with optional filters including budget range.
        
        Args:
            account_id: Account UUID
            dept_id: Optional department UUID filter
            department: Optional department name filter
            status: Optional status filter
            project_type: Optional project type filter
            min_budget: Optional minimum total budget
            max_budget: Optional maximum total budget
            search: Optional search term for name/description
            limit: Maximum results
            offset: Result offset
            
        Returns:
            List of AOPProject entities
        """
        return await self.project_repo.list_by_account(
            account_id=account_id,
            dept_id=dept_id,
            department=department,
            status=status,
            project_type=project_type,
            min_budget=min_budget,
            max_budget=max_budget,
            search=search,
            limit=limit,
            offset=offset
        )
    
    async def get_filter_metadata(self, account_id: UUID) -> Dict[str, Any]:
        """
        Get metadata for filtering projects including available departments and statuses.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Dictionary with filter options
        """
        return await self.project_repo.get_filter_metadata(account_id)
    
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
        
        Currency handling:
        - Defaults to account's base currency for new year allocations
        - Validates exchange_rate for foreign currencies
        - Preserves existing currency settings when not explicitly updated
        
        Args:
            project_id: Project UUID
            account_id: Account UUID for validation
            data: Optional project update data
            years: Optional list of year updates
            increment_version: If True, increment the version number (for uploads)
            
        Returns:
            Updated AOPProject if found, None otherwise
            
        Raises:
            ValueError: If project doesn't belong to account or currency validation fails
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
            # Get base currency for validation
            base_currency = await self.finance_config.get_base_currency(account_id)
            
            year_data = []
            for year_update in years:
                year_dict = year_update.model_dump(exclude_unset=True, exclude_none=True)
                if year_dict:
                    # Only validate if currency fields are being updated
                    if 'currency' in year_dict:
                        year_currency = year_dict.get('currency', '').upper()
                        is_foreign_currency = year_currency != base_currency
                        
                        # Validate exchange rate for foreign currency
                        if is_foreign_currency and 'exchange_rate' in year_dict:
                            if not year_dict.get('exchange_rate') or year_dict.get('exchange_rate') <= 0:
                                raise ValueError(
                                    f"Exchange rate is required when updating to foreign currency {year_currency}. "
                                    f"Account base currency is {base_currency}."
                                )
                    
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
        status: str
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
            account_id, dept_id, "draft"
        )
        submitted = await self.project_repo.count_by_account(
            account_id, dept_id, "submitted"
        )
        approved = await self.project_repo.count_by_account(
            account_id, dept_id, "approved"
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
        
        Currency handling:
        - All year allocations default to account's base currency if not specified
        - Validates exchange rates for any foreign currencies
        
        Args:
            account_id: Account UUID
            projects_data: List of project data dictionaries with 'project' and 'years' keys
            
        Returns:
            List of created AOPProject entities
            
        Raises:
            ValueError: If currency validation fails
        """
        # Get base currency once for all projects
        base_currency = await self.finance_config.get_base_currency(account_id)
        logger.info(f"Bulk create: Using base currency {base_currency} for account {account_id}")
        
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
                    # Default to base currency if not specified
                    if 'currency' not in year_data or year_data.get('currency') is None:
                        year_data['currency'] = base_currency
                        year_data['exchange_rate'] = Decimal('1.0')
                    else:
                        # Validate foreign currency has exchange rate
                        year_currency = year_data.get('currency', '').upper()
                        if year_currency != base_currency:
                            if not year_data.get('exchange_rate') or year_data.get('exchange_rate') <= 0:
                                raise ValueError(
                                    f"Project {project.project_no}: Exchange rate required for {year_currency}. "
                                    f"Base currency is {base_currency}."
                                )
                    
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