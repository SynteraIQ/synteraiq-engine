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
from uuid import UUID, uuid4
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from core_platform.utils.logging import get_logger, log_timing
from core_platform.entities.core.department import Department
from core_platform.repositories.core.department import DepartmentRepository
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.audit import audit_event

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

    async def _write_department_entity_audit(
        self,
        session: AsyncSession,
        department: Department,
        action: str,
        performed_by: Optional[UUID] = None
    ) -> None:
        """Write one row to department_audit_logs for Version History."""
        from core_platform.entities.audit.core.department import DepartmentAuditLog

        def _snapshot(d: Department) -> Dict[str, Any]:
            return {
                "id": str(d.id),
                "code": getattr(d, "code", None),
                "name": getattr(d, "name", None),
                "account_id": str(d.account_id) if getattr(d, "account_id", None) else None,
                "parent_id": str(d.parent_id) if getattr(d, "parent_id", None) else None,
                "manager_id": str(d.manager_id) if getattr(d, "manager_id", None) else None,
                "cost_center": getattr(d, "cost_center", None),
            }

        from core_platform.services.audit.entity_audit_writers import safe_audit_write
        audit = DepartmentAuditLog(
            id=uuid4(),
            entity_id=department.id,
            action=action,
            performed_by=performed_by,
            performed_at=datetime.now(timezone.utc),
            new_values=_snapshot(department),
            department_name=getattr(department, "name", None),
            department_code=getattr(department, "code", None),
            account_id=getattr(department, "account_id", None),
            workspace_id=getattr(department, "workspace_id", None),
        )
        await safe_audit_write(session, audit)

    # ========================================================================
    # Core CRUD Operations
    # ========================================================================

    @audit_event(
        event_type="department.created",
        entity_type="department",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "code": result.data.code,
            "name": result.data.name,
            "parent_id": str(result.data.parent_id) if result.data.parent_id else None,
            "manager_id": str(result.data.manager_id) if result.data.manager_id else None
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("created_by")
    )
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
            # Validate name
            if not name or not name.strip():
                return ServiceResult.error_result("Department name is required")

            # Validate code
            code_validation = await self._validate_code(code, account_id)
            if not code_validation.success:
                return ServiceResult.error_result(code_validation.message)

            # Validate parent department if provided
            parent_validation = await self._validate_parent_department(parent_id, account_id)
            if not parent_validation.success:
                return ServiceResult.error_result(parent_validation.message)

            # Validate manager if provided
            manager_validation = await self._validate_manager(manager_id)
            if not manager_validation.success:
                return ServiceResult.error_result(manager_validation.message)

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

            # Write to entity audit table (department_audit_logs) for Version History
            try:
                await self._write_department_entity_audit(
                    session=self.session,
                    department=department,
                    action="create",
                    performed_by=created_by
                )
            except Exception as e:
                logger.warning(f"Entity audit write failed (department still created): {e}", exc_info=True)

            return ServiceResult.success_result("Operation successful", department)

        except ValueError as e:
            logger.warning(f"Department creation validation error: {str(e)}", extra={
                "error_type": "ValidationError",
                "account_id": str(account_id),
                "code": code
            })
            return ServiceResult.error_result(
                message=str(e),
                errors=["VALIDATION_ERROR"],
                metadata={"field": "code" if "code" in str(e) else "unknown"}
            )
        except IntegrityError as e:
            error_msg = str(e.orig) if hasattr(e, "orig") else str(e)
            if "unique constraint" in error_msg.lower() or "duplicate key" in error_msg.lower():
                logger.warning(f"Department code already exists: {code}", extra={
                    "error_type": "DuplicateKey",
                    "account_id": str(account_id),
                    "code": code
                })
                return ServiceResult.error_result(
                    message=f"Department with code '{code}' already exists",
                    errors=["DUPLICATE_DEPARTMENT_CODE"],
                    metadata={"code": code}
                )
            else:
                logger.error(f"Department creation integrity error: {error_msg}", extra={
                    "error_type": "IntegrityError",
                    "account_id": str(account_id)
                })
                return ServiceResult.error_result(
                    message="Database constraint violation",
                    errors=["INTEGRITY_ERROR"],
                    metadata={"error": error_msg[:200]}  # Truncate for security
                )
        except Exception as e:
            logger.error(f"Department creation failed: {str(e)}", exc_info=True, extra={
                "error_type": type(e).__name__,
                "account_id": str(account_id)
            })
            return ServiceResult.error_result(
                message="Failed to create department",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    async def get_department(self, department_id: UUID) -> ServiceResult[Optional[Department]]:
        """
        Get department by ID.

        Args:
            department_id: Department ID

        Returns:
            ServiceResult containing the department or error if not found
        """
        try:
            department = await self._repo.get_by_id(department_id)

            if not department:
                return ServiceResult.error_result(
                    message="Department not found",
                    errors=["DEPARTMENT_NOT_FOUND"]
                )

            return ServiceResult.success_result("Operation successful", department)
        except Exception as e:
            logger.error(f"Failed to get department {department_id}: {str(e)}", exc_info=True, extra={
                "error_type": type(e).__name__,
                "department_id": str(department_id)
            })
            return ServiceResult.error_result(
                message="Failed to retrieve department",
                errors=["SYSTEM_ERROR"],
                metadata={"department_id": str(department_id), "error_type": type(e).__name__}
            )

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
            logger.error(f"Failed to get department by code {code}: {str(e)}", exc_info=True, extra={
                "error_type": type(e).__name__,
                "account_id": str(account_id),
                "code": code
            })
            return ServiceResult.error_result(
                message="Failed to retrieve department by code",
                errors=["SYSTEM_ERROR"],
                metadata={"code": code, "error_type": type(e).__name__}
            )

    @audit_event(
        event_type="department.updated",
        entity_type="department",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "code": result.data.code,
            "name": result.data.name,
            "updated_fields": list(kwargs.get("updates", {}).keys()) if "updates" in kwargs else list(kwargs.keys())
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("updated_by")
    )
    async def update_department(
        self,
        department_id: UUID,
        account_id: UUID,
        updated_by: Optional[UUID] = None,
        **updates
    ) -> ServiceResult[Optional[Department]]:
        """
        Update a department.

        Args:
            department_id: Department ID
            account_id: Account ID
            updated_by: User who is updating the department
            **updates: Fields to update

        Returns:
            ServiceResult containing the updated department or None if not found
        """
        try:
            # Get existing department
            existing = await self._repo.get_by_id(department_id)
            if not existing:
                return ServiceResult.error_result("Department not found")

            # Verify department belongs to account
            if existing.account_id != account_id:
                return ServiceResult.error_result("Department not found in this account")

            # Validate code if being updated
            if 'code' in updates and updates['code'] != existing.code:
                code_validation = await self._validate_code(
                    updates['code'],
                    existing.account_id,
                    department_id
                )
                if not code_validation.success:
                    return ServiceResult.error_result(code_validation.message)

            # Validate parent department if being updated
            if 'parent_id' in updates and updates['parent_id'] != existing.parent_id:
                parent_validation = await self._validate_parent_department(
                    updates['parent_id'],
                    existing.account_id,
                    department_id
                )
                if not parent_validation.success:
                    return ServiceResult.error_result(parent_validation.message)

            # Validate manager if being updated
            if 'manager_id' in updates:
                manager_validation = await self._validate_manager(updates['manager_id'])
                if not manager_validation.success:
                    return ServiceResult.error_result(manager_validation.message)

            # Add updated_by if provided
            if updated_by:
                updates['updated_by'] = updated_by

            # Update department
            department = await self._repo.update_department(department_id, **updates)

            if department:
                logger.info(f"Updated department: {department.code} ({department.id})", extra={
                    "department_id": str(department.id),
                    "updated_by": str(updated_by) if updated_by else None,
                    "updates": list(updates.keys())
                })
                # Write to entity audit table (department_audit_logs) for Version History
                try:
                    await self._write_department_entity_audit(
                        session=self.session,
                        department=department,
                        action="update",
                        performed_by=updated_by
                    )
                except Exception as e:
                    logger.warning(f"Entity audit write failed (update still succeeded): {e}", exc_info=True)
                return ServiceResult.success_result("Operation successful", department)
            else:
                return ServiceResult.error_result("Failed to update department")

        except IntegrityError as e:
            error_msg = str(e.orig) if hasattr(e, "orig") else str(e)
            if "unique constraint" in error_msg.lower() or "duplicate key" in error_msg.lower():
                logger.warning(f"Update would create duplicate department code", extra={
                    "error_type": "DuplicateKey",
                    "department_id": str(department_id)
                })
                return ServiceResult.error_result(
                    message="Department code already exists",
                    errors=["DUPLICATE_DEPARTMENT_CODE"],
                    metadata={"department_id": str(department_id)}
                )
            else:
                logger.error(f"Department update integrity error: {error_msg}", extra={
                    "error_type": "IntegrityError",
                    "department_id": str(department_id)
                })
                return ServiceResult.error_result(
                    message="Database constraint violation",
                    errors=["INTEGRITY_ERROR"],
                    metadata={"department_id": str(department_id)}
                )
        except Exception as e:
            logger.error(f"Failed to update department {department_id}: {str(e)}", exc_info=True, extra={
                "error_type": type(e).__name__,
                "department_id": str(department_id),
                "updated_fields": list(updates.keys())
            })
            return ServiceResult.error_result(
                message="Failed to update department",
                errors=["SYSTEM_ERROR"],
                metadata={"department_id": str(department_id), "error_type": type(e).__name__}
            )

    @audit_event(
        event_type="department.deleted",
        entity_type="department",
        extract_entity_id=lambda result: UUID(result.data.get("department_id")) if result.data.get("department_id") else None,
        extract_payload=lambda args, kwargs, result: {
            "department_id": str(kwargs.get("department_id")),
            "deleted": result.data.get("deleted", False)
        },
        extract_actor_id=lambda args, kwargs: kwargs.get("deleted_by")
    )
    async def delete_department(
        self,
        department_id: UUID,
        account_id: UUID,
        deleted_by: Optional[UUID] = None
    ) -> ServiceResult[bool]:
        """
        Soft delete a department.

        Args:
            department_id: Department ID
            account_id: Account ID
            deleted_by: User who deleted the department

        Returns:
            ServiceResult containing success status
        """
        try:
            # Verify department exists and belongs to account
            department = await self._repo.get_by_id(department_id)
            if not department:
                return ServiceResult.error_result("Department not found")

            if department.account_id != account_id:
                return ServiceResult.error_result("Department not found in this account")

            success = await self._repo.soft_delete_department(department_id, deleted_by)

            if not success:
                return ServiceResult.error_result("Failed to delete department")

            logger.info(f"Deleted department: {department_id}", extra={
                "department_id": str(department_id),
                "deleted_by": str(deleted_by) if deleted_by else None
            })

            return ServiceResult.success_result(
                "Operation successful",
                {"deleted": True, "department_id": str(department_id)}
            )

        except ValueError as e:
            logger.warning(f"Department deletion validation error: {str(e)}", extra={
                "error_type": "ValidationError",
                "department_id": str(department_id)
            })
            return ServiceResult.error_result(
                message=str(e),
                errors=["VALIDATION_ERROR"],
                metadata={"department_id": str(department_id)}
            )
        except Exception as e:
            logger.error(f"Failed to delete department {department_id}: {str(e)}", exc_info=True, extra={
                "error_type": type(e).__name__,
                "department_id": str(department_id),
                "deleted_by": str(deleted_by) if deleted_by else None
            })
            return ServiceResult.error_result(
                message="Failed to delete department",
                errors=["SYSTEM_ERROR"],
                metadata={"department_id": str(department_id), "error_type": type(e).__name__}
            )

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
        parent_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None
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
            department_ids: If set, only return these departments (non-admin access)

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
                parent_id=parent_id,
                department_ids=department_ids
            )

            # Add member counts to each department
            from core_platform.repositories.core.department_membership import DepartmentMembershipRepository
            membership_repo = DepartmentMembershipRepository(self.session)

            department_list = []
            for dept in departments:
                dept_dict = dept.__dict__.copy() if hasattr(dept, '__dict__') else {}
                # Get member count for this department (active only, matches Manage Members list)
                member_count = await membership_repo.count_users(dept.id, active_only=True)
                dept_dict['member_count'] = member_count
                department_list.append(dept_dict)

            return ServiceResult.success_result("Departments retrieved successfully", {
                "items": department_list,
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

    async def find_by_account(
        self,
        account_id: UUID,
        department_id: UUID
    ) -> ServiceResult[Optional[Department]]:
        """
        Find a specific department within an account.

        Args:
            account_id: Account ID
            department_id: Department ID to find

        Returns:
            ServiceResult containing the department or None if not found
        """
        try:
            # Use repository method with department_id filter
            departments, _, _ = await self._repo.find_by_account_with_pagination(
                account_id=account_id,
                department_id=department_id,
                page=1,
                page_size=1
            )

            # Return first result or None
            department = departments[0] if departments else None

            if department:
                logger.info(f"Found department {department_id} in account {account_id}", extra={
                    "department_id": str(department_id),
                    "account_id": str(account_id)
                })
                return ServiceResult.success_result("Department found", department)
            else:
                logger.info(f"Department {department_id} not found in account {account_id}", extra={
                    "department_id": str(department_id),
                    "account_id": str(account_id)
                })
                return ServiceResult.error_result("Department not found in this account")

        except Exception as e:
            logger.error(f"Failed to find department by account: {str(e)}", exc_info=True, extra={
                "department_id": str(department_id),
                "account_id": str(account_id),
                "error_type": type(e).__name__
            })
            return ServiceResult.error_result(
                message="Failed to find department",
                errors=["SYSTEM_ERROR"],
                metadata={"department_id": str(department_id), "error_type": type(e).__name__}
            )

    async def get_department_hierarchy(
        self, account_id: UUID, department_ids: Optional[List[UUID]] = None
    ) -> ServiceResult[List[Department]]:
        """
        Get all departments for an account in hierarchical order.

        Args:
            account_id: Account ID
            department_ids: If set, only return these departments (non-admin access)

        Returns:
            ServiceResult containing hierarchical department list
        """
        try:
            departments = await self._repo.get_department_hierarchy(
                account_id, department_ids=department_ids
            )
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
    # Validation Methods
    # ========================================================================

    async def _validate_code(
        self,
        code: str,
        account_id: UUID,
        exclude_id: Optional[UUID] = None
    ) -> ServiceResult[None]:
        """
        Validate department code.

        Args:
            code: Department code to validate
            account_id: Account ID
            exclude_id: Department ID to exclude (for updates)

        Returns:
            ServiceResult with success or error
        """
        if not code or not code.strip():
            return ServiceResult.error_result("Department code is required")

        # Check if code already exists
        if await self._repo.exists_by_code(account_id, code.strip(), exclude_id):
            return ServiceResult.error_result("Department code already exists")

        return ServiceResult.success_result("Code is valid")

    async def _validate_parent_department(
        self,
        parent_id: Optional[UUID],
        account_id: UUID,
        current_department_id: Optional[UUID] = None
    ) -> ServiceResult[None]:
        """
        Validate parent department.

        Args:
            parent_id: Parent department ID to validate
            account_id: Account ID
            current_department_id: Current department ID (for update validation)

        Returns:
            ServiceResult with success or error
        """
        if not parent_id:
            return ServiceResult.success_result("No parent specified")

        # Check if parent exists
        parent = await self._repo.get_by_id(parent_id)
        if not parent:
            return ServiceResult.error_result("Parent department not found")

        # Check if parent belongs to same account
        if str(parent.account_id) != str(account_id):
            return ServiceResult.error_result("Parent department must be in the same account")

        # Check for circular reference if updating
        if current_department_id:
            if parent_id == current_department_id:
                return ServiceResult.error_result("Department cannot be its own parent")

            if await self._would_create_circular_reference(current_department_id, parent_id):
                return ServiceResult.error_result("Cannot set parent: would create circular reference")

        return ServiceResult.success_result("Parent is valid")

    async def _validate_manager(self, manager_id: Optional[UUID]) -> ServiceResult[None]:
        """
        Validate manager exists.

        Args:
            manager_id: Manager user ID to validate

        Returns:
            ServiceResult with success or error
        """
        if not manager_id:
            return ServiceResult.success_result("No manager specified")

        # Check if user exists
        # Use repository to validate manager (clean architecture)
        user_repo = UserRepository(self.session)
        user = await user_repo.get_by_id(manager_id)

        if not user:
            return ServiceResult.error_result("Manager user not found")

        return ServiceResult.success_result("Manager is valid")

    async def _would_create_circular_reference(
        self,
        department_id: UUID,
        new_parent_id: UUID
    ) -> bool:
        """
        Check if setting new_parent_id would create a circular reference.

        Args:
            department_id: Department being updated
            new_parent_id: Proposed new parent

        Returns:
            True if would create circular reference, False otherwise
        """
        if department_id == new_parent_id:
            return True  # Self-reference

        # Walk up the parent chain from new_parent_id
        current_id = new_parent_id
        visited = set()

        while current_id:
            if current_id in visited:
                break  # Avoid infinite loop in case of existing circular reference
            visited.add(current_id)

            if current_id == department_id:
                return True  # Found circular reference

            # Get parent of current
            current_dept = await self._repo.get_by_id(current_id)
            if not current_dept or not current_dept.parent_id:
                break

            current_id = current_dept.parent_id

        return False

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
                    return dept

            # Department not found, create new one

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

            return result.data

        except Exception as e:
            logger.error(f"Error in get_or_create_by_name for '{department_name}': {e}", exc_info=True)
            raise

    async def get_or_create_by_code(
        self,
        account_id: UUID,
        department_code: str,
        department_name: str,
        user_id: UUID,
        currency: str = "USD"
    ) -> Department:
        """
        Get department by code or create it if it doesn't exist.
        When creating, uses the provided department_code as the authoritative identifier.

        Args:
            account_id: Account ID
            department_code: Department code to find or create (authoritative identifier)
            department_name: Department name (used for display and as fallback)
            user_id: User ID for creation audit
            currency: Currency code (default: USD)

        Returns:
            Department entity (existing or newly created)

        Raises:
            Exception: If creation fails
        """
        try:
            # Normalize code (uppercase, strip spaces)
            normalized_code = department_code.strip().upper().replace(" ", "_")

            if not normalized_code:
                # If code is empty, fall back to name-based lookup
                logger.warning(f"Empty department code provided, falling back to name-based lookup")
                return await self.get_or_create_by_name(
                    account_id=account_id,
                    department_name=department_name,
                    user_id=user_id,
                    currency=currency
                )

            # First, try to find existing department by code
            existing_dept = await self._repo.get_by_code(account_id, normalized_code)
            if existing_dept:
                return existing_dept

            # Department not found by code, create new one with the provided code

            # Create the department with the provided code
            result = await self.create_department(
                account_id=account_id,
                code=normalized_code,
                name=department_name.strip() if department_name else normalized_code,
                description=f"Auto-created department for {department_name or normalized_code}",
                currency=currency,
                created_by=user_id
            )

            if not result.success or not result.data:
                raise Exception(f"Failed to create department: {result.message}")

            return result.data

        except IntegrityError as e:
            # If code already exists (race condition), try to fetch it again
            error_msg = str(e.orig) if hasattr(e, "orig") else str(e)
            if "unique constraint" in error_msg.lower() or "duplicate key" in error_msg.lower():
                logger.warning(f"Department code {normalized_code} already exists (race condition), fetching...")
                existing_dept = await self._repo.get_by_code(account_id, normalized_code)
                if existing_dept:
                    return existing_dept
            raise
        except Exception as e:
            logger.error(f"Error in get_or_create_by_code for code '{department_code}': {e}", exc_info=True)
            raise

    # ========================================================================
    # Tool-Specific Methods (for AI Platform Integration)
    # ========================================================================

    async def list_departments_with_result(
        self,
        *,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        search_term: Optional[str] = None,
        parent_department_id: Optional[UUID] = None,
        limit: int = 50
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List departments with filtering (optimized for tool usage).

        Args:
            account_id: Account ID
            workspace_id: Optional workspace filter (for future use)
            search_term: Search by name or code
            parent_department_id: Filter by parent department
            limit: Maximum results

        Returns:
            ServiceResult with list of departments
        """
        try:
            # Use existing list_departments method
            result = await self.list_departments(
                account_id=account_id,
                page=1,
                page_size=limit,
                search=search_term,
                is_active=None,  # Don't filter by active status - show all departments
                parent_id=parent_department_id
            )

            if not result.success or not result.data:
                return result

            items = result.data.get("items", [])

            # Serialize departments
            departments_data = []
            for dept_dict in items:
                departments_data.append({
                    "id": str(dept_dict.get("id")),
                    "code": dept_dict.get("code"),
                    "name": dept_dict.get("name"),
                    "description": dept_dict.get("description"),
                    "parent_id": str(dept_dict.get("parent_id")) if dept_dict.get("parent_id") else None,
                    "manager_id": str(dept_dict.get("manager_id")) if dept_dict.get("manager_id") else None,
                    "member_count": dept_dict.get("member_count", 0),
                    "is_active": dept_dict.get("is_active", True),
                })

            return ServiceResult.success_result(
                message=f"Found {len(departments_data)} departments",
                data={
                    "departments": departments_data,
                    "total_count": result.data.get("pagination", {}).get("total_count", len(departments_data)),
                },
                metadata={
                    "account_id": str(account_id),
                    "search_term": search_term,
                    "parent_department_id": str(parent_department_id) if parent_department_id else None,
                }
            )

        except Exception as exc:
            logger.error(f"Failed to list departments: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list departments",
                errors=[str(exc)],
                metadata={}
            )

    async def get_department_detail_with_result(
        self,
        *,
        department_id: Optional[UUID] = None,
        department_name: Optional[str] = None,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get detailed information about a department.

        Args:
            department_id: Department ID
            department_name: Department name
            account_id: Account context

        Returns:
            ServiceResult with department details including members and sub-departments
        """
        try:
            if not department_id and not department_name:
                return ServiceResult.error_result(
                    message="Either department_id or department_name is required",
                    errors=["Missing identifier"],
                    metadata={}
                )

            # Fetch department
            if department_id:
                result = await self.find_by_account(account_id, department_id)
                department = result.data if result.success else None
            else:
                # Look up by name
                result = await self.find_by_name(account_id, department_name)
                department = result.data if result.success else None

            if not department:
                return ServiceResult.error_result(
                    message="Department not found",
                    errors=["Department does not exist"],
                    metadata={"department_id": str(department_id) if department_id else None, "department_name": department_name}
                )

            # Get members
            from core_platform.repositories.core.department_membership import DepartmentMembershipRepository
            from core_platform.repositories.core.user import UserRepository

            membership_repo = DepartmentMembershipRepository(self.session)
            user_repo = UserRepository(self.session)

            # Get member count
            member_count = await membership_repo.count_users(department.id, active_only=True)

            # Get members with user details
            memberships = await membership_repo.list_users_in_department(
                department_id=department.id,
                active_only=True
            )

            members_data = []
            for membership in memberships[:10]:  # Limit to first 10 for performance
                if membership.user_id:
                    user = await user_repo.get_by_id(membership.user_id)
                    if user:
                        members_data.append({
                            "id": str(user.id),
                            "email": user.email,
                            "full_name": f"{user.first_name} {user.last_name}" if user.first_name and user.last_name else user.email,
                            "role": membership.role,
                        })

            # Get sub-departments
            sub_depts_result = await self.list_departments(
                account_id=account_id,
                page=1,
                page_size=100,
                parent_id=department.id
            )

            sub_departments_data = []
            if sub_depts_result.success and sub_depts_result.data:
                for sub_dept_dict in sub_depts_result.data.get("items", []):
                    sub_departments_data.append({
                        "id": str(sub_dept_dict.get("id")),
                        "name": sub_dept_dict.get("name"),
                        "code": sub_dept_dict.get("code"),
                    })

            department_detail = {
                "id": str(department.id),
                "code": department.code,
                "name": department.name,
                "description": department.description,
                "parent_id": str(department.parent_id) if department.parent_id else None,
                "manager_id": str(department.manager_id) if department.manager_id else None,
                "is_active": department.is_active,
                "created_at": department.created_at.isoformat() if department.created_at else None,
            }

            return ServiceResult.success_result(
                message="Department details retrieved successfully",
                data={
                    "department": department_detail,
                    "members": members_data,
                    "sub_departments": sub_departments_data,
                    "member_count": member_count,
                },
                metadata={
                    "department_id": str(department.id),
                    "sub_department_count": len(sub_departments_data),
                }
            )

        except Exception as exc:
            logger.error(f"Failed to get department detail: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get department details",
                errors=[str(exc)],
                metadata={}
            )

    async def get_department_members_with_result(
        self,
        *,
        department_id: UUID,
        include_sub_departments: bool = False
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get all members of a department.

        Args:
            department_id: Department ID
            include_sub_departments: Include members from sub-departments

        Returns:
            ServiceResult with list of members
        """
        try:
            from core_platform.repositories.core.department_membership import DepartmentMembershipRepository
            from core_platform.repositories.core.user import UserRepository

            membership_repo = DepartmentMembershipRepository(self.session)
            user_repo = UserRepository(self.session)

            # Get memberships
            memberships = await membership_repo.list_users_in_department(
                department_id=department_id,
                active_only=True
            )

            members_data = []
            for membership in memberships:
                if membership.user_id:
                    user = await user_repo.get_by_id(membership.user_id)
                    if user:
                        members_data.append({
                            "id": str(user.id),
                            "email": user.email,
                            "full_name": f"{user.first_name} {user.last_name}" if user.first_name and user.last_name else user.email,
                            "role": membership.role,
                            "status": membership.status,
                        })

            # TODO: Implement sub-department member collection if include_sub_departments is True
            if include_sub_departments:
                logger.warning("Sub-department member inclusion not yet implemented")

            return ServiceResult.success_result(
                message=f"Found {len(members_data)} members",
                data={
                    "members": members_data,
                    "total_count": len(members_data),
                },
                metadata={
                    "department_id": str(department_id),
                    "include_sub_departments": include_sub_departments,
                }
            )

        except Exception as exc:
            logger.error(f"Failed to get department members: {exc}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get department members",
                errors=[str(exc)],
                metadata={}
            )
