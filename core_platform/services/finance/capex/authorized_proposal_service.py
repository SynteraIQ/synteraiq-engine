"""
Authorized CapEx Proposal Service

Example implementation of BaseAuthorizedService showing how to use
the authorization framework in practice.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_authorized_service import (
    BaseAuthorizedService,
    AuthorizationContext
)
from core_platform.services.finance.capex.proposal_service import CapExProposalService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.finance.capex import CapExProposal
from core_platform.exceptions.business import ValidationException
from core_platform.utils.logging import (
    get_logger,
    LogEvent,
    log_proposal_event,
    log_audit_trail,
    log_security_event
)
from core_platform.utils.service_logging import (
    create_service_logger,
    ServiceOperation,
    logged_service_method
)
from core_platform.utils.transaction import transactional

# Configuration constants
BULK_UPDATE_BATCH_SIZE = 50
MAX_PROPOSALS_PER_USER = 1000
APPROVAL_COMMENT_MIN_LENGTH = 10
DEFAULT_LIST_LIMIT = 100

logger = get_logger(__name__)

# Enhanced logging capabilities
service_logger = create_service_logger("authorized_capex_proposal")


class AuthorizedCapExProposalService(BaseAuthorizedService):
    """
    CapEx Proposal Service with built-in authorization.
    
    Demonstrates how to:
    1. Define permission mappings
    2. Implement resource-level checks
    3. Use authorization decorators
    4. Handle different permission scenarios
    """
    
    # Resource type for this service
    RESOURCE_TYPE = "proposal"
    
    # Permission mapping for methods
    PERMISSION_MAP = {
        # Basic CRUD
        "create_proposal": ["proposal.create"],
        "update_proposal": ["proposal.update"],
        "delete_proposal": ["proposal.delete"],
        "get_proposal": ["proposal.read"],
        "list_proposals": ["proposal.read"],
        
        # Workflow operations
        "submit_for_approval": ["proposal.submit"],
        "approve_proposal": ["proposal.approve"],
        "reject_proposal": ["proposal.approve"],  # Same permission for approve/reject
        "withdraw_proposal": ["proposal.withdraw"],
        
        # Special operations
        "bulk_update": ["proposal.bulk_update", "proposal.admin"],
        "export_proposals": ["proposal.export"],
        "archive_proposal": ["proposal.archive"],
        
        # Admin operations
        "force_unlock": ["proposal.admin"],
        "reassign_approver": ["proposal.admin", "workflow.admin"]
    }
    
    def __init__(
        self,
        session: AsyncSession,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        bypass_authorization: bool = False
    ):
        """Initialize authorized proposal service."""
        super().__init__(session, current_user_id, request_id, bypass_authorization)
        
        # Wrap the actual proposal service
        self.proposal_service = CapExProposalService(session)
        
        # Initialize service-specific logger
        self.service_logger = create_service_logger("authorized_capex_proposal")
    
    # ---------- Resource-Level Authorization ----------
    
    @logged_service_method(
        operation=ServiceOperation.AUTHORIZE,
        entity_type="CapExProposal",
        performance_threshold_ms=1000
    )
    async def check_resource_permission(
        self,
        auth_context: AuthorizationContext
    ) -> ServiceResult[bool]:
        """
        Check resource-level permissions for proposals.
        
        Implements:
        1. Owner can always access their proposals
        2. Approvers can access proposals in their queue
        3. Admins can access all proposals
        """
        if not auth_context.resource_id:
            return ServiceResult.success_result(
                message="No resource specified",
                data=True
            )
        
        try:
            # Check if user is admin
            admin_result = await self.permission_service.check_permission(
                user_id=auth_context.user_id,
                permission_key="proposal.admin",
                account_id=auth_context.account_id
            )
            has_admin = admin_result.success and admin_result.data
            
            if has_admin:
                # Log admin access granted
                self.service_logger.log_permission_check(
                    permission="proposal.admin",
                    user_id=auth_context.user_id,
                    resource_type="CapExProposal",
                    resource_id=auth_context.resource_id,
                    granted=True
                )
                
                return ServiceResult.success_result(
                    message="Admin access granted",
                    data=True,
                    metadata={"access_type": "admin"}
                )
            
            # Get the proposal using service method
            proposal_result = await self.proposal_service.get_proposal_internal(
                auth_context.resource_id
            )
            proposal = proposal_result if proposal_result else None
            
            if not proposal:
                self.service_logger.log_validation_error(
                    field="proposal_id",
                    value=str(auth_context.resource_id),
                    rule="proposal_exists",
                    entity_type="CapExProposal"
                )
                
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["Resource does not exist"],
                    metadata={"proposal_id": str(auth_context.resource_id)}
                )
            
            # Check if user is owner
            if proposal.created_by == auth_context.user_id:
                self.service_logger.log_permission_check(
                    permission="proposal.owner",
                    user_id=auth_context.user_id,
                    resource_type="CapExProposal",
                    resource_id=auth_context.resource_id,
                    granted=True
                )
                
                return ServiceResult.success_result(
                    message="Owner access granted",
                    data=True,
                    metadata={"access_type": "owner"}
                )
            
            # Check if user is current approver
            if auth_context.action in ["approve_proposal", "reject_proposal"]:
                # Check if user is in approval chain
                # This would check workflow assignment
                is_approver = await self._check_if_approver(
                    auth_context.user_id,
                    proposal
                )
                
                if is_approver:
                    self.service_logger.log_permission_check(
                        permission="proposal.approver",
                        user_id=auth_context.user_id,
                        resource_type="CapExProposal",
                        resource_id=auth_context.resource_id,
                        granted=True
                    )
                    
                    return ServiceResult.success_result(
                        message="Approver access granted",
                        data=True,
                        metadata={"access_type": "approver"}
                    )
            
            # Check if user has read permission and is in same workspace
            if auth_context.action == "get_proposal":
                if proposal.workspace_id == auth_context.workspace_id:
                    read_result = await self.permission_service.check_permission(
                        user_id=auth_context.user_id,
                        permission_key="proposal.read",
                        workspace_id=auth_context.workspace_id
                    )
                    has_read = read_result.success and read_result.data
                    
                    if has_read:
                        self.service_logger.log_permission_check(
                            permission="proposal.read",
                            user_id=auth_context.user_id,
                            resource_type="CapExProposal",
                            resource_id=auth_context.resource_id,
                            granted=True
                        )
                        
                        return ServiceResult.success_result(
                            message="Workspace member access granted",
                            data=True,
                            metadata={"access_type": "workspace_member"}
                        )
            
            # Log access denied
            self.service_logger.log_permission_check(
                permission="proposal.access",
                user_id=auth_context.user_id,
                resource_type="CapExProposal",
                resource_id=auth_context.resource_id,
                granted=False
            )
            
            return ServiceResult.error_result(
                message="Access denied to proposal",
                errors=["You don't have access to this proposal"],
                metadata={
                    "proposal_id": str(auth_context.resource_id),
                    "user_id": str(auth_context.user_id)
                }
            )
            
        except Exception as e:
            logger.error(
                f"Error checking resource permission: {e}",
                exc_info=True,
                extra={
                    'user_id': str(auth_context.user_id),
                    'resource_id': str(auth_context.resource_id) if auth_context.resource_id else None,
                    'action': auth_context.action,
                    'error_type': type(e).__name__
                }
            )
            return ServiceResult.error_result(
                message="Failed to check resource permission",
                errors=[str(e)]
            )
    
    async def _check_if_approver(
        self,
        user_id: UUID,
        proposal: CapExProposal
    ) -> bool:
        """Check if user is assigned approver for proposal."""
        # This would check workflow assignment
        # For now, return False
        return False
    
    # ---------- Authorized Methods ----------
    
    @BaseAuthorizedService.authorized_method(["proposal.create"])
    @logged_service_method(
        operation=ServiceOperation.CREATE,
        entity_type="CapExProposal",
        capture_input=True,
        performance_threshold_ms=3000
    )
    @transactional()
    async def create_proposal(
        self,
        data: Dict[str, Any],
        auth_context: Optional[AuthorizationContext] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Create a new proposal with authorization.
        
        Args:
            data: Proposal data
            auth_context: Authorization context
            
        Returns:
            ServiceResult with created proposal
        """
        # Authorization is handled by decorator
        
        # Validate data
        if not data.get("name"):
            self.service_logger.log_validation_error(
                field="name",
                value="<empty>",
                rule="required_field",
                entity_type="CapExProposal"
            )
            
            return ServiceResult.error_result(
                message="Proposal name is required",
                errors=["Missing required field: name"]
            )
        
        # Set created_by to current user
        data["created_by"] = self.current_user_id
        
        # Log proposal creation attempt
        logger.info(
            f"Authorized proposal creation initiated",
            extra={
                'user_id': str(self.current_user_id),
                'proposal_name': data.get('name'),
                'amount': data.get('amount'),
                'category': data.get('category')
            }
        )
        
        # Call the actual service
        result = await self.proposal_service.create_proposal_data(data)
        
        if result.success:
            # Log successful creation with audit trail
            proposal_id = result.data.get('proposal', {}).get('id') if result.data else None
            if proposal_id:
                log_audit_trail(
                    action="CREATE_AUTHORIZED",
                    entity_type="CapExProposal",
                    entity_id=proposal_id,
                    user_id=self.current_user_id,
                    changes={
                        "authorized_creation": True,
                        "created_by": str(self.current_user_id)
                    }
                )
        
        return result
    
    @BaseAuthorizedService.authorized_method(["proposal.update"])
    @logged_service_method(
        operation=ServiceOperation.UPDATE,
        entity_type="CapExProposal",
        capture_input=True,
        performance_threshold_ms=2000
    )
    @transactional()
    async def update_proposal(
        self,
        proposal_id: UUID,
        updates: Dict[str, Any],
        auth_context: Optional[AuthorizationContext] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Update a proposal with authorization.
        
        Args:
            proposal_id: Proposal ID
            updates: Update data
            auth_context: Authorization context
            
        Returns:
            ServiceResult with updated proposal
        """
        # Create auth context with resource ID
        if not auth_context:
            auth_context = AuthorizationContext(
                user_id=self.current_user_id,
                resource_id=proposal_id,
                resource_type=self.RESOURCE_TYPE,
                action="update_proposal"
            )
        
        # Resource-level check will be performed by decorator
        
        # Set updated_by
        updates["updated_by"] = self.current_user_id
        
        # Log authorized update attempt
        logger.info(
            f"Authorized proposal update initiated",
            extra={
                'user_id': str(self.current_user_id),
                'proposal_id': str(proposal_id),
                'update_fields': list(updates.keys())
            }
        )
        
        # Call the actual service
        result = await self.proposal_service.update_proposal(proposal_id, updates)
        
        if result.success:
            # Log successful update with audit trail
            log_audit_trail(
                action="UPDATE_AUTHORIZED",
                entity_type="CapExProposal",
                entity_id=proposal_id,
                user_id=self.current_user_id,
                changes={
                    "authorized_update": True,
                    "updated_fields": list(updates.keys()),
                    "updated_by": str(self.current_user_id)
                }
            )
        
        return result
    
    @BaseAuthorizedService.authorized_method(["proposal.approve"])
    @logged_service_method(
        operation=ServiceOperation.APPROVE,
        entity_type="CapExProposal",
        capture_input=True,
        performance_threshold_ms=3000
    )
    @transactional()
    async def approve_proposal(
        self,
        proposal_id: UUID,
        approval_data: Dict[str, Any],
        auth_context: Optional[AuthorizationContext] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Approve a proposal with authorization.
        
        Args:
            proposal_id: Proposal ID
            approval_data: Approval details
            auth_context: Authorization context
            
        Returns:
            ServiceResult with approval result
        """
        # Create auth context
        if not auth_context:
            auth_context = AuthorizationContext(
                user_id=self.current_user_id,
                resource_id=proposal_id,
                resource_type=self.RESOURCE_TYPE,
                action="approve_proposal"
            )
        
        # Additional validation for approval
        comment = approval_data.get("comment", "")
        if not comment or len(comment.strip()) < APPROVAL_COMMENT_MIN_LENGTH:
            self.service_logger.log_validation_error(
                field="comment",
                value=f"<{len(comment)} chars>",
                rule=f"minimum_length_{APPROVAL_COMMENT_MIN_LENGTH}",
                entity_type="CapExProposal"
            )
            
            return ServiceResult.error_result(
                message=f"Approval comment must be at least {APPROVAL_COMMENT_MIN_LENGTH} characters",
                errors=[f"Comment too short (minimum {APPROVAL_COMMENT_MIN_LENGTH} characters)"]
            )
        
        # Get proposal using service method
        proposal = await self.proposal_service.get_proposal_internal(proposal_id)
        if not proposal:
            self.service_logger.log_validation_error(
                field="proposal_id",
                value=str(proposal_id),
                rule="proposal_exists_for_approval",
                entity_type="CapExProposal"
            )
            
            return ServiceResult.error_result(
                message="Proposal not found",
                errors=["Proposal does not exist"]
            )
        
        # Check if user is assigned approver
        is_approver = await self._check_if_approver(
            self.current_user_id,
            proposal
        )
        
        if not is_approver:
            # Check if user has override permission
            override_result = await self.permission_service.check_permission(
                user_id=self.current_user_id,
                permission_key="proposal.approve.override"
            )
            has_override = override_result.success and override_result.data
            
            if not has_override:
                self.service_logger.log_business_rule_violation(
                    rule="user_must_be_assigned_approver",
                    entity_type="CapExProposal",
                    entity_id=proposal_id,
                    context={
                        "user_id": str(self.current_user_id),
                        "is_assigned_approver": is_approver,
                        "has_override_permission": has_override
                    }
                )
                
                return ServiceResult.error_result(
                    message="You are not assigned to approve this proposal",
                    errors=["Not an assigned approver"],
                    metadata={"proposal_id": str(proposal_id)}
                )
        
        # Log approval attempt
        logger.info(
            f"Proposal approval initiated",
            extra={
                'user_id': str(self.current_user_id),
                'proposal_id': str(proposal_id),
                'approval_amount': approval_data.get('approved_amount'),
                'has_comments': bool(comment.strip())
            }
        )
        
        # Log business event for approval
        log_proposal_event(
            event=LogEvent.PROPOSAL_APPROVED,
            message=f"Proposal {proposal_id} approved by authorized user {self.current_user_id}",
            proposal_id=proposal_id,
            user_id=str(self.current_user_id),
            extra={
                'approval_comment_length': len(comment.strip()),
                'approved_amount': approval_data.get('approved_amount'),
                'authorization_type': 'assigned_approver' if is_approver else 'override_permission'
            }
        )
        
        # Log audit trail for approval
        log_audit_trail(
            action="APPROVE_AUTHORIZED",
            entity_type="CapExProposal",
            entity_id=proposal_id,
            user_id=self.current_user_id,
            changes={
                "status": {"old": "pending_approval", "new": "approved"},
                "approved_by": str(self.current_user_id),
                "approval_comment": comment,
                "authorization_check_passed": True
            }
        )
        
        # Perform approval
        # This would call workflow service
        return ServiceResult.success_result(
            message="Proposal approved",
            data={"proposal_id": str(proposal_id), "status": "approved"},
            metadata={"approved_by": str(self.current_user_id)}
        )
    
    # ---------- Bulk Operations with Special Permissions ----------
    
    @logged_service_method(
        operation=ServiceOperation.UPDATE,
        entity_type="CapExProposal",
        capture_input=True,
        performance_threshold_ms=10000  # Higher threshold for bulk operations
    )
    @transactional()
    async def bulk_update_proposals(
        self,
        proposal_ids: List[UUID],
        updates: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Bulk update proposals - requires special permission.
        
        Args:
            proposal_ids: List of proposal IDs
            updates: Updates to apply
            
        Returns:
            ServiceResult with update results
        """
        # Check bulk update permission
        permission_result = await self.permission_service.check_permission(
            user_id=self.current_user_id,
            permission_key="proposal.bulk_update"
        )
        has_permission = permission_result.success and permission_result.data
        
        if not has_permission:
            # Check admin permission as fallback
            admin_result = await self.permission_service.check_permission(
                user_id=self.current_user_id,
                permission_key="proposal.admin"
            )
            has_admin = admin_result.success and admin_result.data
            
            if not has_admin:
                self.service_logger.log_permission_check(
                    permission="proposal.bulk_update",
                    user_id=self.current_user_id,
                    resource_type="CapExProposal",
                    granted=False
                )
                
                return ServiceResult.error_result(
                    message="Bulk update permission required",
                    errors=["Missing permission: proposal.bulk_update"],
                    metadata={"proposal_count": len(proposal_ids)}
                )
        
        # Check batch size limit
        if len(proposal_ids) > BULK_UPDATE_BATCH_SIZE:
            self.service_logger.log_validation_error(
                field="proposal_ids",
                value=f"count={len(proposal_ids)}",
                rule=f"max_batch_size_{BULK_UPDATE_BATCH_SIZE}",
                entity_type="CapExProposal"
            )
            
            return ServiceResult.error_result(
                message=f"Batch size too large (max {BULK_UPDATE_BATCH_SIZE})",
                errors=[f"Cannot update more than {BULK_UPDATE_BATCH_SIZE} proposals at once"]
            )
        
        # Log bulk update attempt
        logger.info(
            f"Bulk update operation initiated",
            extra={
                'user_id': str(self.current_user_id),
                'proposal_count': len(proposal_ids),
                'update_fields': list(updates.keys()),
                'batch_size': len(proposal_ids)
            }
        )
        
        # Perform bulk update
        results = {
            "updated": [],
            "failed": [],
            "skipped": []
        }
        
        for proposal_id in proposal_ids:
            # Check individual resource permission
            auth_context = AuthorizationContext(
                user_id=self.current_user_id,
                resource_id=proposal_id,
                resource_type=self.RESOURCE_TYPE,
                action="update_proposal"
            )
            
            resource_check = await self.check_resource_permission(auth_context)
            
            if resource_check.success:
                # Update proposal
                update_result = await self.proposal_service.update_proposal(
                    proposal_id,
                    updates
                )
                
                if update_result.success:
                    results["updated"].append(str(proposal_id))
                else:
                    results["failed"].append({
                        "id": str(proposal_id),
                        "error": update_result.message
                    })
            else:
                results["skipped"].append({
                    "id": str(proposal_id),
                    "reason": "No access"
                })
        
        # Log bulk update completion
        logger.info(
            f"Bulk update operation completed",
            extra={
                'user_id': str(self.current_user_id),
                'total_proposals': len(proposal_ids),
                'updated_count': len(results["updated"]),
                'failed_count': len(results["failed"]),
                'skipped_count': len(results["skipped"]),
                'success_rate': len(results["updated"]) / len(proposal_ids) * 100 if proposal_ids else 0
            }
        )
        
        # Log audit trail for bulk operation
        log_audit_trail(
            action="BULK_UPDATE_AUTHORIZED",
            entity_type="CapExProposal",
            entity_id=None,  # Bulk operation doesn't have single entity ID
            user_id=self.current_user_id,
            changes={
                "bulk_operation": True,
                "total_proposals": len(proposal_ids),
                "update_fields": list(updates.keys()),
                "results": {
                    "updated": len(results["updated"]),
                    "failed": len(results["failed"]),
                    "skipped": len(results["skipped"])
                }
            }
        )
        
        return ServiceResult.success_result(
            message=f"Bulk update completed: {len(results['updated'])} updated",
            data=results,
            metadata={
                "total": len(proposal_ids),
                "updated": len(results["updated"]),
                "failed": len(results["failed"]),
                "skipped": len(results["skipped"])
            }
        )
    
    # ---------- Query Methods with Automatic Filtering ----------
    
    async def list_user_proposals(
        self,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = DEFAULT_LIST_LIMIT
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        List proposals user has access to.
        
        Automatically filters based on user permissions.
        
        Args:
            filters: Additional filters
            
        Returns:
            ServiceResult with filtered proposals
        """
        # Check what level of access user has
        permissions = await self.get_user_permissions()
        
        base_filters = filters or {}
        base_filters['limit'] = min(limit, MAX_PROPOSALS_PER_USER)  # Apply limit
        
        # Apply permission-based filtering
        if "proposal.admin" in permissions:
            # Admin sees all proposals
            pass
        elif "proposal.read" in permissions:
            # Regular users see workspace proposals
            base_filters["workspace_id"] = self.current_user_id  # Would get from user context
        else:
            # Users with no read permission only see their own
            base_filters["created_by"] = self.current_user_id
        
        # Get proposals
        proposals = await self.proposal_service.list_proposals(**base_filters)
        
        # Additional filtering based on workflow state
        if "proposal.approve" in permissions:
            # Include proposals in user's approval queue
            # This would check workflow assignments
            pass
        
        return proposals