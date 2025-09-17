"""
Department Service - Production-ready department management with comprehensive features.

This service provides:
- CRUD operations for departments with pagination
- Department hierarchy management
- Department lookup by name or code
- Proper repository pattern with BaseRepository
- ServiceResult pattern for consistent responses
"""

from typing import Optional, List, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core_platform.utils.logging import get_logger, log_timing
from core_platform.entities.core.department import Department
from core_platform.repositories.core.department import DepartmentRepository
from core_platform.exceptions import ValidationException, BusinessException, ResourceNotFoundException, DuplicateResourceException
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

logger = get_logger(__name__)


class DepartmentService(BaseService):
    """Service for managing departments with clean architecture patterns."""

    def __init__(self, session: AsyncSession):
        """Initialize service with database session."""
        super().__init__(session)
        self.session = session
        self._repo = DepartmentRepository(session)

    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "DepartmentService"

    # ========================================================================
    # Core CRUD Operations
    # ========================================================================

    async def create_department(
        self,
        account_id: UUID,
        code: str,
        name: str,
        description: Optional[str] = None,
        parent_id: Optional[UUID] = None,
        manager_id: Optional[UUID] = None,
        cost_center: Optional[str] = None,
        annual_budget: Optional[str] = None,
        currency: str = "USD",
        email: Optional[str] = None,
        phone: Optional[str] = None,
        location: Optional[str] = None,
        meta_data: Optional[str] = None,
        created_by: Optional[UUID] = None
    ) -> ServiceResult[Department]:
        """
        Create a new department.

        Args:
            account_id: Account ID
            code: Department code (unique within account)
            name: Department name
            description: Optional description
            parent_id: Optional parent department ID
            manager_id: Optional manager user ID
            cost_center: Optional cost center code
            annual_budget: Optional annual budget
            currency: Currency code (default: USD)
            email: Optional department email
            phone: Optional department phone
            location: Optional department location
            meta_data: Optional metadata JSON string
            created_by: User who created the department

        Returns:
            ServiceResult containing the created department
        """
        try:
            # Validate inputs
            if not code or not code.strip():
                return ServiceResult.error_result("Department code is required")

            if not name or not name.strip():
                return ServiceResult.error_result("Department name is required")

            # Validate parent department if provided
            if parent_id:
                parent = await self._repo.get_by_id(parent_id)
                if not parent:
                    return ServiceResult.error_result("Parent department not found")
                if parent.account_id != account_id:
                    return ServiceResult.error_result("Parent department must be in the same account")

            # Create department
            department = await self._repo.create_department(
                account_id=account_id,
                code=code.strip(),
                name=name.strip(),
                description=description,
                parent_id=parent_id,
                manager_id=manager_id,
                cost_center=cost_center,
                annual_budget=annual_budget,
                currency=currency,
                email=email,
                phone=phone,
                location=location,
                meta_data=meta_data,
                created_by=created_by
            )

            logger.info(f"Created department: {department.code} ({department.id})", extra={
                "department_id": str(department.id),
                "account_id": str(account_id),
                "created_by": str(created_by) if created_by else None
            })

            return ServiceResult.success_result("Operation successful", department)

        except ValueError as e:
            logger.warning(f"Department creation validation error: {str(e)}")
            return ServiceResult.error_result(str(e))
        except IntegrityError as e:
            logger.error(f"Department creation integrity error: {str(e)}")
            return ServiceResult.error_result("Department code already exists")
        except Exception as e:
            logger.error(f"Department creation failed: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to create department")

    async def get_department(self, department_id: UUID) -> ServiceResult[Optional[Department]]:
        """
        Get department by ID.

        Args:
            department_id: Department ID

        Returns:
            ServiceResult containing the department or None
        """
        try:
            department = await self._repo.get_by_id(department_id)
            return ServiceResult.success_result("Operation successful", department)
        except Exception as e:
            logger.error(f"Failed to get department {department_id}: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to get department")

    async def get_department_by_code(self, account_id: UUID, code: str) -> ServiceResult[Optional[Department]]:
        """
        Get department by code within an account.

        Args:
            account_id: Account ID
            code: Department code

        Returns:
            ServiceResult containing the department or None
        """
        try:
            department = await self._repo.get_by_code(account_id, code)
            return ServiceResult.success_result("Operation successful", department)
        except Exception as e:
            logger.error(f"Failed to get department by code {code}: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to get department")

    async def update_department(
        self,
        department_id: UUID,
        **updates
    ) -> ServiceResult[Optional[Department]]:
        """
        Update a department.

        Args:
            department_id: Department ID
            **updates: Fields to update

        Returns:
            ServiceResult containing the updated department or None if not found
        """
        try:
            # Get existing department
            existing = await self._repo.get_by_id(department_id)
            if not existing:
                return ServiceResult.error_result("Department not found")

            # Validate code uniqueness if being updated
            if 'code' in updates and updates['code'] != existing.code:
                if await self._repo.exists_by_code(existing.account_id, updates['code'], department_id):
                    return ServiceResult.error_result("Department code already exists")

            # Update department
            department = await self._repo.update_department(department_id, **updates)

            logger.info(f"Updated department: {department.code} ({department.id})", extra={
                "department_id": str(department.id),
                "updates": list(updates.keys())
            })

            return ServiceResult.success_result("Operation successful", department)

        except Exception as e:
            logger.error(f"Failed to update department {department_id}: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to update department")

    async def delete_department(self, department_id: UUID, deleted_by: Optional[UUID] = None) -> ServiceResult[bool]:
        """
        Soft delete a department.

        Args:
            department_id: Department ID
            deleted_by: User who deleted the department

        Returns:
            ServiceResult containing success status
        """
        try:
            success = await self._repo.soft_delete_department(department_id, deleted_by)

            if not success:
                return ServiceResult.error_result("Department not found")

            logger.info(f"Deleted department: {department_id}", extra={
                "department_id": str(department_id),
                "deleted_by": str(deleted_by) if deleted_by else None
            })

            return ServiceResult.success_result("Operation successful", True)

        except ValueError as e:
            logger.warning(f"Department deletion validation error: {str(e)}")
            return ServiceResult.error_result(str(e))
        except Exception as e:
            logger.error(f"Failed to delete department {department_id}: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to delete department")

    # ========================================================================
    # List and Pagination Operations
    # ========================================================================

    async def list_departments(
        self,
        account_id: UUID,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        is_active: Optional[bool] = None,
        parent_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List departments with pagination and filtering.

        Args:
            account_id: Account ID
            page: Page number (1-based)
            page_size: Items per page
            search: Search term for name or code
            is_active: Filter by active status
            parent_id: Filter by parent department

        Returns:
            ServiceResult containing paginated department list
        """
        try:
            departments, total_count, total_pages = await self._repo.find_by_account_with_pagination(
                account_id=account_id,
                page=page,
                page_size=page_size,
                search=search,
                is_active=is_active,
                parent_id=parent_id
            )

            return ServiceResult.success_result("Departments retrieved successfully", {
                "items": departments,
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total_count": total_count,
                    "total_pages": total_pages,
                    "has_next": page < total_pages,
                    "has_prev": page > 1
                }
            })

        except Exception as e:
            logger.error(f"Failed to list departments: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to list departments")

    async def get_department_hierarchy(self, account_id: UUID) -> ServiceResult[List[Department]]:
        """
        Get all departments for an account in hierarchical order.

        Args:
            account_id: Account ID

        Returns:
            ServiceResult containing hierarchical department list
        """
        try:
            departments = await self._repo.get_department_hierarchy(account_id)
            return ServiceResult.success_result("Operation successful", departments)
        except Exception as e:
            logger.error(f"Failed to get department hierarchy: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to get department hierarchy")

    async def get_root_departments(self, account_id: UUID) -> ServiceResult[List[Department]]:
        """
        Get root departments (no parent) for an account.

        Args:
            account_id: Account ID

        Returns:
            ServiceResult containing root departments
        """
        try:
            departments = await self._repo.get_root_departments(account_id)
            return ServiceResult.success_result("Operation successful", departments)
        except Exception as e:
            logger.error(f"Failed to get root departments: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to get root departments")

    async def get_children_departments(self, parent_id: UUID) -> ServiceResult[List[Department]]:
        """
        Get child departments of a parent department.

        Args:
            parent_id: Parent department ID

        Returns:
            ServiceResult containing child departments
        """
        try:
            departments = await self._repo.get_children_departments(parent_id)
            return ServiceResult.success_result("Operation successful", departments)
        except Exception as e:
            logger.error(f"Failed to get children departments: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to get children departments")

    async def get_departments_by_manager(self, manager_id: UUID) -> ServiceResult[List[Department]]:
        """
        Get departments managed by a specific user.

        Args:
            manager_id: Manager user ID

        Returns:
            ServiceResult containing departments managed by the user
        """
        try:
            departments = await self._repo.get_by_manager(manager_id)
            return ServiceResult.success_result("Operation successful", departments)
        except Exception as e:
            logger.error(f"Failed to get departments by manager: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to get departments by manager")

    # ========================================================================
    # Legacy Methods for Backward Compatibility
    # ========================================================================

    async def create(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """Legacy create method for backward compatibility."""
        try:
            # Extract data
            account_id = data.get("account_id")
            code = data.get("code")
            name = data.get("name")

            if not account_id or not code or not name:
                return ServiceResult.error_result("Missing required fields: account_id, code, name", ServiceResultStatus.VALIDATION_ERROR)

            # Create department
            result = await self.create_department(
                account_id=UUID(account_id),
                code=code,
                name=name,
                description=data.get("description"),
                parent_id=UUID(data["parent_id"]) if data.get("parent_id") else None,
                manager_id=UUID(data["manager_id"]) if data.get("manager_id") else None,
                cost_center=data.get("cost_center"),
                annual_budget=data.get("annual_budget"),
                currency=data.get("currency", "USD"),
                email=data.get("email"),
                phone=data.get("phone"),
                location=data.get("location"),
                meta_data=data.get("meta_data"),
                created_by=UUID(data["created_by"]) if data.get("created_by") else None
            )

            if result.success:
                # Convert department to dict for legacy compatibility
                department = result.data
                return ServiceResult.success_result("Department created successfully", {
                    "id": str(department.id),
                    "account_id": str(department.account_id),
                    "code": department.code,
                    "name": department.name,
                    "description": department.description,
                    "parent_id": str(department.parent_id) if department.parent_id else None,
                    "manager_id": str(department.manager_id) if department.manager_id else None,
                    "cost_center": department.cost_center,
                    "annual_budget": department.annual_budget,
                    "currency": department.currency,
                    "is_active": department.is_active,
                    "email": department.email,
                    "phone": department.phone,
                    "location": department.location,
                    "created_at": department.created_at.isoformat() if department.created_at else None,
                    "updated_at": department.updated_at.isoformat() if department.updated_at else None
                })
            else:
                return result

        except Exception as e:
            logger.error(f"Legacy create failed: {str(e)}", exc_info=True)
            return ServiceResult.error_result("Failed to create department")

    async def get_by_id(self, department_id: UUID) -> ServiceResult[Optional[Dict[str, Any]]]:
        """Legacy get by ID method for backward compatibility."""
        result = await self.get_department(department_id)

        if result.success and result.data:
            department = result.data
            return ServiceResult.success_result("Department retrieved successfully", {
                "id": str(department.id),
                "account_id": str(department.account_id),
                "code": department.code,
                "name": department.name,
                "description": department.description,
                "parent_id": str(department.parent_id) if department.parent_id else None,
                "manager_id": str(department.manager_id) if department.manager_id else None,
                "cost_center": department.cost_center,
                "annual_budget": department.annual_budget,
                "currency": department.currency,
                "is_active": department.is_active,
                "email": department.email,
                "phone": department.phone,
                "location": department.location,
                "created_at": department.created_at.isoformat() if department.created_at else None,
                "updated_at": department.updated_at.isoformat() if department.updated_at else None
            })
        else:
            return result

    async def list_all(self, account_id: UUID) -> ServiceResult[List[Dict[str, Any]]]:
        """Legacy list all method for backward compatibility."""
        result = await self.get_department_hierarchy(account_id)

        if result.success:
            departments = []
            for dept in result.data:
                departments.append({
                    "id": str(dept.id),
                    "account_id": str(dept.account_id),
                    "code": dept.code,
                    "name": dept.name,
                    "description": dept.description,
                    "parent_id": str(dept.parent_id) if dept.parent_id else None,
                    "manager_id": str(dept.manager_id) if dept.manager_id else None,
                    "cost_center": dept.cost_center,
                    "annual_budget": dept.annual_budget,
                    "currency": dept.currency,
                    "is_active": dept.is_active,
                    "email": dept.email,
                    "phone": dept.phone,
                    "location": dept.location,
                    "created_at": dept.created_at.isoformat() if dept.created_at else None,
                    "updated_at": dept.updated_at.isoformat() if dept.updated_at else None
                })
            return ServiceResult.success_result("Operation successful", departments)
        else:
            return result

    # ========================================================================
    # Utility Methods
    # ========================================================================

    async def get_or_create_by_name(
        self,
        account_id: UUID,
        department_name: str,
        user_id: UUID,
        currency: str = "USD"
    ) -> Department:
        """
        Get department by name or create it if it doesn't exist.
        
        Args:
            account_id: Account ID
            department_name: Department name to find or create
            user_id: User ID for creation audit
            currency: Currency code (default: USD)
            
        Returns:
            Department entity (existing or newly created)
            
        Raises:
            Exception: If creation fails
        """
        try:
            # First, try to find existing department by name
            # Use the repository's search functionality
            departments, _, _ = await self._repo.find_by_account_with_pagination(
                account_id=account_id,
                page=1,
                page_size=100,
                search=department_name.strip(),
                is_active=True
            )
            
            # Look for exact name match
            for dept in departments:
                if dept.name.lower() == department_name.lower():
                    logger.info(f"Found existing department: {dept.name} (ID: {dept.id})")
                    return dept
            
            # Department not found, create new one
            logger.info(f"Creating new department: {department_name}")
            
            # Generate a unique code from the name
            base_code = department_name.strip().upper().replace(" ", "_")[:10]
            code = base_code
            
            # Check if code exists and make it unique
            attempt = 1
            while True:
                existing_dept = await self._repo.get_by_code(account_id, code)
                if not existing_dept:
                    break
                code = f"{base_code}_{attempt}"
                attempt += 1
                if attempt > 100:  # Safety check
                    raise Exception(f"Could not generate unique code for department: {department_name}")
            
            # Create the department
            result = await self.create_department(
                account_id=account_id,
                code=code,
                name=department_name.strip(),
                description=f"Auto-created department for {department_name}",
                currency=currency,
                created_by=user_id
            )
            
            if not result.success or not result.data:
                raise Exception(f"Failed to create department: {result.message}")
            
            logger.info(f"Successfully created department: {department_name} (ID: {result.data.id})")
            return result.data
            
        except Exception as e:
            logger.error(f"Error in get_or_create_by_name for '{department_name}': {e}", exc_info=True)
            raise