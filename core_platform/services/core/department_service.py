"""
Department Service - Handles department management operations.

This service provides:
- CRUD operations for departments
- Department lookup by name or code
- Hierarchical department management
"""

from typing import Optional, List, Dict, Any
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from sqlalchemy.orm import selectinload

from core_platform.utils.logging import get_logger, log_timing
from core_platform.entities.core import Department
from core_platform.exceptions import ValidationException, BusinessException
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

logger = get_logger(__name__)


class DepartmentService(BaseService):
    """Service for managing departments with clean architecture patterns."""
    
    def __init__(self, session: AsyncSession):
        """Initialize service with database session."""
        super().__init__(session)
        self.session = session
    
    def get_service_name(self) -> str:
        """Return service name for logging and identification."""
        return "DepartmentService"
    
    # ========================================================================
    # Clean Architecture Methods with ServiceResult
    # ========================================================================
    
    @log_timing("create_department_clean")
    async def create(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create a new department using clean architecture patterns.
        
        Args:
            data: Validated input data from router/contract
            
        Returns:
            ServiceResult with created department data
        """
        logger.info(
            "Creating department",
            extra={
                'department_name': data.get('name'),
                'account_id': data.get('account_id'),
                'operation': 'create_department'
            }
        )
        
        try:
            # Validate required fields
            if not data.get('name'):
                raise ValidationException("Department name is required")
            if not data.get('account_id'):
                raise ValidationException("Account ID is required")
            if not data.get('user_id'):
                raise ValidationException("User ID is required")
            
            # Generate code if not provided
            code = data.get('code') or self._generate_code(data['name'])
            
            # Create department
            department = await self.create_department(
                account_id=data['account_id'],
                name=data['name'],
                code=code,
                user_id=data['user_id'],
                description=data.get('description'),
                parent_id=data.get('parent_id'),
                manager_id=data.get('manager_id'),
                cost_center=data.get('cost_center')
            )
            
            department_data = {
                "id": str(department.id),
                "name": department.name,
                "code": department.code,
                "description": department.description,
                "parent_id": str(department.parent_id) if department.parent_id else None,
                "manager_id": str(department.manager_id) if department.manager_id else None,
                "cost_center": department.cost_center,
                "is_active": department.is_active,
                "created_at": department.created_at.isoformat() if department.created_at else None
            }
            
            return ServiceResult.success_result(
                message="Department created successfully",
                data={"department": department_data},
                metadata={"department_id": str(department.id)}
            )
            
        except ValidationException as e:
            logger.warning(f"Validation error: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except BusinessException as e:
            logger.warning(f"Business rule violation: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["BUSINESS_RULE_VIOLATION"],
                metadata={"business_error": True}
            )
        
        except Exception as e:
            logger.error(f"Unexpected error creating department: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create department",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    @log_timing("get_department_clean")
    async def get_by_id(self, department_id: UUID, account_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """
        Get department by ID using clean architecture patterns.
        
        Args:
            department_id: Department UUID
            account_id: Account UUID for security
            
        Returns:
            ServiceResult with department data
        """
        logger.info(
            f"Retrieving department: {department_id}",
            extra={
                'department_id': str(department_id),
                'account_id': str(account_id),
                'operation': 'get_department_by_id'
            }
        )
        
        try:
            department = await self.get_department(department_id, account_id)
            
            if not department:
                return ServiceResult.error_result(
                    message="Department not found",
                    errors=["DEPARTMENT_NOT_FOUND"],
                    metadata={"department_id": str(department_id)}
                )
            
            department_data = {
                "id": str(department.id),
                "name": department.name,
                "code": department.code,
                "description": department.description,
                "parent_id": str(department.parent_id) if department.parent_id else None,
                "manager_id": str(department.manager_id) if department.manager_id else None,
                "cost_center": department.cost_center,
                "is_active": department.is_active,
                "created_at": department.created_at.isoformat() if department.created_at else None,
                "updated_at": department.updated_at.isoformat() if department.updated_at else None
            }
            
            return ServiceResult.success_result(
                message="Department retrieved successfully",
                data={"department": department_data},
                metadata={"department_id": str(department_id)}
            )
            
        except Exception as e:
            logger.error(f"Error retrieving department {department_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve department",
                errors=["SYSTEM_ERROR"],
                metadata={"department_id": str(department_id), "error_type": type(e).__name__}
            )
    
    @log_timing("update_department_clean")
    async def update(self, department_id: UUID, account_id: UUID, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Update department using clean architecture patterns.
        
        Args:
            department_id: Department UUID
            account_id: Account UUID for validation
            data: Validated update data from router/contract
            
        Returns:
            ServiceResult with updated department data
        """
        logger.info(
            f"Updating department: {department_id}",
            extra={
                'department_id': str(department_id),
                'account_id': str(account_id),
                'operation': 'update_department'
            }
        )
        
        try:
            if not data.get('user_id'):
                raise ValidationException("User ID is required for update")
            
            # Remove user_id from update_data
            user_id = data.pop('user_id')
            
            updated_department = await self.update_department(
                department_id=department_id,
                account_id=account_id,
                user_id=user_id,
                update_data=data
            )
            
            if not updated_department:
                return ServiceResult.error_result(
                    message="Department not found",
                    errors=["DEPARTMENT_NOT_FOUND"],
                    metadata={"department_id": str(department_id)}
                )
            
            department_data = {
                "id": str(updated_department.id),
                "name": updated_department.name,
                "code": updated_department.code,
                "description": updated_department.description,
                "parent_id": str(updated_department.parent_id) if updated_department.parent_id else None,
                "manager_id": str(updated_department.manager_id) if updated_department.manager_id else None,
                "cost_center": updated_department.cost_center,
                "is_active": updated_department.is_active,
                "updated_at": updated_department.updated_at.isoformat() if updated_department.updated_at else None
            }
            
            return ServiceResult.success_result(
                message="Department updated successfully",
                data={"department": department_data},
                metadata={
                    "department_id": str(department_id),
                    "fields_updated": list(data.keys())
                }
            )
            
        except ValidationException as e:
            logger.warning(f"Validation error: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except Exception as e:
            logger.error(f"Error updating department {department_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update department",
                errors=["SYSTEM_ERROR"],
                metadata={"department_id": str(department_id), "error_type": type(e).__name__}
            )
    
    @log_timing("list_departments_clean")
    async def list(self, account_id: UUID, filters: Optional[Dict[str, Any]] = None) -> ServiceResult[Dict[str, Any]]:
        """
        List departments using clean architecture patterns.
        
        Args:
            account_id: Account UUID
            filters: Optional filters (is_active, parent_id, limit, offset)
            
        Returns:
            ServiceResult with list of departments
        """
        logger.info(
            "Listing departments",
            extra={
                'account_id': str(account_id),
                'filters': filters,
                'operation': 'list_departments'
            }
        )
        
        try:
            filters = filters or {}
            departments = await self.list_departments(
                account_id=account_id,
                is_active=filters.get('is_active'),
                parent_id=filters.get('parent_id'),
                limit=filters.get('limit', 100),
                offset=filters.get('offset', 0)
            )
            
            departments_data = []
            for dept in departments:
                departments_data.append({
                    "id": str(dept.id),
                    "name": dept.name,
                    "code": dept.code,
                    "description": dept.description,
                    "parent_id": str(dept.parent_id) if dept.parent_id else None,
                    "manager_id": str(dept.manager_id) if dept.manager_id else None,
                    "cost_center": dept.cost_center,
                    "is_active": dept.is_active,
                    "created_at": dept.created_at.isoformat() if dept.created_at else None
                })
            
            return ServiceResult.success_result(
                message="Departments retrieved successfully",
                data={
                    "departments": departments_data,
                    "total": len(departments_data)
                },
                metadata={
                    "account_id": str(account_id),
                    "filters_applied": list(filters.keys())
                }
            )
            
        except Exception as e:
            logger.error(f"Error listing departments: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list departments",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    @log_timing("delete_department_clean")
    async def delete(self, department_id: UUID, account_id: UUID, user_id: UUID) -> ServiceResult[Dict[str, Any]]:
        """
        Soft delete department using clean architecture patterns.
        
        Args:
            department_id: Department UUID
            account_id: Account UUID for validation
            user_id: User performing deletion
            
        Returns:
            ServiceResult with deletion status
        """
        logger.info(
            f"Deleting department: {department_id}",
            extra={
                'department_id': str(department_id),
                'account_id': str(account_id),
                'user_id': str(user_id),
                'operation': 'delete_department'
            }
        )
        
        try:
            deleted = await self.delete_department(
                department_id=department_id,
                account_id=account_id,
                user_id=user_id
            )
            
            if not deleted:
                return ServiceResult.error_result(
                    message="Department not found",
                    errors=["DEPARTMENT_NOT_FOUND"],
                    metadata={"department_id": str(department_id)}
                )
            
            return ServiceResult.success_result(
                message="Department deleted successfully",
                data={"deleted": True, "department_id": str(department_id)},
                metadata={"deleted_by": str(user_id)}
            )
            
        except Exception as e:
            logger.error(f"Error deleting department {department_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to delete department",
                errors=["SYSTEM_ERROR"],
                metadata={"department_id": str(department_id), "error_type": type(e).__name__}
            )
    
    @log_timing("get_or_create_department_clean")
    async def get_or_create(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Get or create department using clean architecture patterns.
        
        Args:
            data: Input data containing account_id, department_name, user_id
            
        Returns:
            ServiceResult with department data
        """
        logger.info(
            "Get or create department",
            extra={
                'department_name': data.get('department_name'),
                'account_id': data.get('account_id'),
                'operation': 'get_or_create_department'
            }
        )
        
        try:
            if not data.get('department_name'):
                raise ValidationException("Department name is required")
            if not data.get('account_id'):
                raise ValidationException("Account ID is required")
            if not data.get('user_id'):
                raise ValidationException("User ID is required")
            
            department = await self.get_or_create_by_name(
                account_id=data['account_id'],
                department_name=data['department_name'],
                user_id=data['user_id']
            )
            
            department_data = {
                "id": str(department.id),
                "name": department.name,
                "code": department.code,
                "description": department.description,
                "parent_id": str(department.parent_id) if department.parent_id else None,
                "manager_id": str(department.manager_id) if department.manager_id else None,
                "cost_center": department.cost_center,
                "is_active": department.is_active,
                "created_at": department.created_at.isoformat() if department.created_at else None
            }
            
            return ServiceResult.success_result(
                message="Department retrieved or created successfully",
                data={"department": department_data},
                metadata={
                    "department_id": str(department.id),
                    "was_created": department.created_at == department.updated_at if department.updated_at else True
                }
            )
            
        except ValidationException as e:
            logger.warning(f"Validation error: {e}")
            return ServiceResult.error_result(
                message="Invalid input data",
                errors=[str(e)],
                metadata={"validation_error": True}
            )
        
        except Exception as e:
            logger.error(f"Error in get_or_create department: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get or create department",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )
    
    # ========================================================================
    # Original Methods (kept for backward compatibility)
    # ========================================================================
    
    async def get_or_create_by_name(
        self,
        account_id: UUID,
        department_name: str,
        user_id: UUID
    ) -> Department:
        """
        Get existing department by name or create a new one.
        
        Args:
            account_id: Account UUID
            department_name: Name of the department
            user_id: User performing the operation
            
        Returns:
            Department entity
        """
        # Try to find existing department by name
        department = await self.find_by_name(account_id, department_name)
        
        if not department:
            # Generate base code from name
            base_code = department_name.upper().replace(' ', '_')[:10]  # Limit to 10 chars
            code = base_code
            
            # Check if a department with this code already exists
            counter = 1
            while True:
                existing_by_code = await self.find_by_code(account_id, code)
                
                if not existing_by_code:
                    # Code is available, create the department
                    break
                    
                # If the existing department has the same name (case-insensitive), use it
                if existing_by_code.name.lower() == department_name.lower():
                    logger.info(f"Found existing department with same name (different case): '{existing_by_code.name}'")
                    return existing_by_code
                
                # Generate a new code with counter suffix
                counter += 1
                code = f"{base_code[:8]}_{counter}"  # Ensure we don't exceed length limits
                
                if counter > 99:
                    # Fallback to UUID suffix if too many conflicts
                    import uuid
                    code = f"{base_code[:6]}_{uuid.uuid4().hex[:4].upper()}"
                    break
            
            # Create new department with unique code
            department = await self.create_department(
                account_id=account_id,
                name=department_name,
                code=code,
                user_id=user_id
            )
            logger.info(f"Created new department: '{department_name}' with code '{code}' and ID {department.id}")
        
        return department
    
    async def find_by_name(
        self,
        account_id: UUID,
        name: str
    ) -> Optional[Department]:
        """
        Find department by name.
        
        Args:
            account_id: Account UUID
            name: Department name
            
        Returns:
            Department if found, None otherwise
        """
        stmt = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.name == name,
                Department.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def find_by_code(
        self,
        account_id: UUID,
        code: str
    ) -> Optional[Department]:
        """
        Find department by code.
        
        Args:
            account_id: Account UUID
            code: Department code
            
        Returns:
            Department if found, None otherwise
        """
        stmt = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.code == code,
                Department.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create_department(
        self,
        account_id: UUID,
        name: str,
        code: str,
        user_id: UUID,
        description: Optional[str] = None,
        parent_id: Optional[UUID] = None,
        manager_id: Optional[UUID] = None,
        cost_center: Optional[str] = None
    ) -> Department:
        """
        Create a new department.
        
        Args:
            account_id: Account UUID
            name: Department name
            code: Department code
            user_id: User creating the department
            description: Optional description
            parent_id: Optional parent department ID
            manager_id: Optional manager user ID
            cost_center: Optional cost center code
            
        Returns:
            Created Department entity
            
        Raises:
            ValidationException: If validation fails
            BusinessException: If department code already exists
        """
        # Validate required fields
        if not name:
            raise ValidationException("Department name is required")
        if not code:
            raise ValidationException("Department code is required")
        
        # Check if code already exists
        existing = await self.find_by_code(account_id, code)
        if existing:
            raise BusinessException(f"Department with code '{code}' already exists")
        
        # Create department
        department = Department(
            account_id=account_id,
            name=name,
            code=code,
            description=description,
            parent_id=parent_id,
            manager_id=manager_id,
            cost_center=cost_center,
            is_active=True,
            created_by=user_id,
            updated_by=user_id
        )
        
        self.session.add(department)
        await self.session.flush()
        
        logger.info(f"Created department {department.name} ({department.code}) with ID {department.id}")
        return department
    
    async def get_department(
        self,
        department_id: UUID,
        account_id: UUID
    ) -> Optional[Department]:
        """
        Get department by ID.
        
        Args:
            department_id: Department UUID
            account_id: Account UUID for security
            
        Returns:
            Department if found and belongs to account
        """
        stmt = select(Department).where(
            and_(
                Department.id == department_id,
                Department.account_id == account_id,
                Department.deleted_at.is_(None)
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_departments(
        self,
        account_id: UUID,
        is_active: Optional[bool] = None,
        parent_id: Optional[UUID] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Department]:
        """
        List departments with filters.
        
        Args:
            account_id: Account UUID
            is_active: Optional filter for active status
            parent_id: Optional filter for parent department
            limit: Maximum results
            offset: Pagination offset
            
        Returns:
            List of Department entities
        """
        query = select(Department).where(
            and_(
                Department.account_id == account_id,
                Department.deleted_at.is_(None)
            )
        )
        
        if is_active is not None:
            query = query.where(Department.is_active == is_active)
        
        if parent_id is not None:
            query = query.where(Department.parent_id == parent_id)
        
        query = query.order_by(Department.name)
        query = query.limit(limit).offset(offset)
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def update_department(
        self,
        department_id: UUID,
        account_id: UUID,
        user_id: UUID,
        update_data: Dict[str, Any]
    ) -> Optional[Department]:
        """
        Update department.
        
        Args:
            department_id: Department UUID
            account_id: Account UUID for validation
            user_id: User performing update
            update_data: Fields to update
            
        Returns:
            Updated Department if found
        """
        department = await self.get_department(department_id, account_id)
        if not department:
            return None
        
        # Update allowed fields
        allowed_fields = ['name', 'description', 'parent_id', 'manager_id', 
                         'cost_center', 'is_active']
        
        for field, value in update_data.items():
            if field in allowed_fields:
                setattr(department, field, value)
        
        department.updated_by = user_id
        department.updated_at = datetime.now()
        
        await self.session.flush()
        
        logger.info(f"Updated department {department_id}")
        return department
    
    async def delete_department(
        self,
        department_id: UUID,
        account_id: UUID,
        user_id: UUID
    ) -> bool:
        """
        Soft delete a department.
        
        Args:
            department_id: Department UUID
            account_id: Account UUID for validation
            user_id: User performing deletion
            
        Returns:
            True if deleted, False if not found
        """
        department = await self.get_department(department_id, account_id)
        if not department:
            return False
        
        department.deleted_at = datetime.now()
        department.deleted_by = user_id
        
        await self.session.flush()
        
        logger.info(f"Soft deleted department {department_id}")
        return True
    
    def _generate_code(self, name: str) -> str:
        """
        Generate department code from name.
        
        Args:
            name: Department name
            
        Returns:
            Generated code (uppercase, no spaces, max 10 chars)
        """
        # Take first 3 letters of each word, or just first 10 chars
        words = name.split()
        if len(words) > 1:
            # Multi-word: take first 3 letters of each word
            code = ''.join(word[:3].upper() for word in words if word)
        else:
            # Single word: use first 10 characters
            code = ''.join(c for c in name if c.isalnum())
            code = code.upper()
        
        # Limit to 10 characters
        return code[:10] if code else 'DEPT'