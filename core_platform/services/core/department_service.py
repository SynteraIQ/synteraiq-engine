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

from core_platform.utils.logging import get_logger
from core_platform.entities.core import Department
from core_platform.exceptions import ValidationException, BusinessException

logger = get_logger(__name__)


class DepartmentService:
    """Service for managing departments."""
    
    def __init__(self, session: AsyncSession):
        """Initialize service with database session."""
        self.session = session
    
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