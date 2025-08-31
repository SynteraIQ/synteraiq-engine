# Type stub file for RBAC entities
from typing import Optional, List, Any, Dict
from datetime import datetime
from uuid import UUID
from sqlalchemy.orm import relationship

class Permission:
    """Type stub for Permission entity - defines available attributes"""
    # From BaseEntity
    id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID]
    updated_by: Optional[UUID]
    
    # From StandardEntityMixin
    account_id: UUID
    deleted_at: Optional[datetime]
    
    # Permission specific fields
    key: str  # e.g., "capex.request.create"
    description: Optional[str]
    
    # Relationships
    role_permissions: List['RolePermission']
    
    # Methods
    def __init__(self, **kwargs: Any) -> None: ...
    
    # IMPORTANT: These fields DO NOT EXIST - will cause AttributeError
    # name: str  # DOES NOT EXIST
    # category: str  # DOES NOT EXIST  
    # metadata: Dict[str, Any]  # DOES NOT EXIST

class Role:
    """Type stub for Role entity"""
    # From BaseEntity
    id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID]
    updated_by: Optional[UUID]
    
    # From StandardEntityMixin
    account_id: UUID
    deleted_at: Optional[datetime]
    
    # Role specific fields
    name: str
    slug: str
    description: Optional[str]
    
    # Relationships
    role_permissions: List['RolePermission']
    user_roles: List['UserRole']
    
    # Properties
    @property
    def is_system_role(self) -> bool: ...
    
    def __init__(self, **kwargs: Any) -> None: ...

class RolePermission:
    """Type stub for RolePermission entity"""
    # From BaseEntity
    id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID]
    updated_by: Optional[UUID]
    
    # Junction table fields
    role_id: UUID
    permission_id: UUID
    
    # Relationships
    role: Role
    permission: Permission
    
    def __init__(self, **kwargs: Any) -> None: ...

class UserRole:
    """Type stub for UserRole entity"""
    # From BaseEntity
    id: UUID
    created_at: datetime
    updated_at: datetime
    created_by: Optional[UUID]
    updated_by: Optional[UUID]
    
    # Junction table fields
    user_id: UUID
    role_id: UUID
    scope: str  # 'global', 'account', 'workspace'
    scope_id: Optional[UUID]
    
    # Relationships
    role: Role
    
    def __init__(self, **kwargs: Any) -> None: ...