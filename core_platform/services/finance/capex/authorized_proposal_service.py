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
from core_platform.utils.logging import get_logger
from core_platform.utils.transaction import transactional

# Configuration constants
BULK_UPDATE_BATCH_SIZE = 50
MAX_PROPOSALS_PER_USER = 1000
APPROVAL_COMMENT_MIN_LENGTH = 10
DEFAULT_LIST_LIMIT = 100

logger = get_logger(__name__)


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
    
    # ---------- Resource-Level Authorization ----------
    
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
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["Resource does not exist"],
                    metadata={"proposal_id": str(auth_context.resource_id)}
                )
            
            # Check if user is owner
            if proposal.created_by == auth_context.user_id:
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
                        return ServiceResult.success_result(
                            message="Workspace member access granted",
                            data=True,
                            metadata={"access_type": "workspace_member"}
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
            logger.error(f"Error checking resource permission: {e}")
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
            return ServiceResult.error_result(
                message="Proposal name is required",
                errors=["Missing required field: name"]
            )
        
        # Set created_by to current user
        data["created_by"] = self.current_user_id
        
        # Call the actual service
        return await self.proposal_service.create_proposal_data(data)
    
    @BaseAuthorizedService.authorized_method(["proposal.update"])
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
        
        # Call the actual service
        return await self.proposal_service.update_proposal(proposal_id, updates)
    
    @BaseAuthorizedService.authorized_method(["proposal.approve"])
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
            return ServiceResult.error_result(
                message=f"Approval comment must be at least {APPROVAL_COMMENT_MIN_LENGTH} characters",
                errors=[f"Comment too short (minimum {APPROVAL_COMMENT_MIN_LENGTH} characters)"]
            )
        
        # Get proposal using service method
        proposal = await self.proposal_service.get_proposal_internal(proposal_id)
        if not proposal:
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
                return ServiceResult.error_result(
                    message="You are not assigned to approve this proposal",
                    errors=["Not an assigned approver"],
                    metadata={"proposal_id": str(proposal_id)}
                )
        
        # Perform approval
        # This would call workflow service
        return ServiceResult.success_result(
            message="Proposal approved",
            data={"proposal_id": str(proposal_id), "status": "approved"},
            metadata={"approved_by": str(self.current_user_id)}
        )
    
    # ---------- Bulk Operations with Special Permissions ----------
    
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
                return ServiceResult.error_result(
                    message="Bulk update permission required",
                    errors=["Missing permission: proposal.bulk_update"],
                    metadata={"proposal_count": len(proposal_ids)}
                )
        
        # Check batch size limit
        if len(proposal_ids) > BULK_UPDATE_BATCH_SIZE:
            return ServiceResult.error_result(
                message=f"Batch size too large (max {BULK_UPDATE_BATCH_SIZE})",
                errors=[f"Cannot update more than {BULK_UPDATE_BATCH_SIZE} proposals at once"]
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