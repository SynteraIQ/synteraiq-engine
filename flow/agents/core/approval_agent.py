"""
Approval Agent - Role-based Approval with Notifications

This agent handles approval requests with role resolution and manages
all notifications (before and after approval decision).
"""
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timedelta
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from flow.tools.registry import tool_registry
from core_platform.db.async_session import AsyncSessionLocal
import logging

logger = logging.getLogger(__name__)


def _get_action_url(entity_type: str, workflow_run_id: str, step_id: str) -> str:
    """
    Generate entity-specific action URL for approval notifications.

    Uses entity configuration registry for URL generation (no hardcoded mappings).

    Args:
        entity_type: Type of entity (e.g., 'capex_proposal', 'purchase_order')
        workflow_run_id: Workflow run ID
        step_id: Step ID

    Returns:
        Action URL for the entity workflow
    """
    from core_platform.services.workflow.entity_config_registry import get_entity_config_registry

    try:
        registry = get_entity_config_registry()
        config = registry.get_config(entity_type)
        return config.get_workflow_url(workflow_run_id, step_id)
    except ValueError:
        # Entity type not registered - return generic fallback
        return f"/workflow/?workflow_run_id={workflow_run_id}&step_id={step_id}"


class ApprovalAgent(BaseAgent):
    """
    Role-based approval agent with dual notifications.
    
    Flow:
    1. Receive role_id (or user_ids) as input
    2. Resolve role → users using account_id/workspace_id from context
    3. Send notification to approvers
    4. Return (workflow will wait for signal)
    5. After decision received, send notification to submitter
    """
    
    @property
    def agent_id(self) -> str:
        return "approval"
    
    @property
    def name(self) -> str:
        return "Approval"
    
    @property
    def description(self) -> str:
        return "Request approval from role or specific users"
    
    @property
    def icon(self) -> str:
        return "user-check"
    
    @property
    def category(self) -> str:
        return "action"
    
    @property
    def execution_mode(self) -> str:
        return "wait_for_event"
    
    @property
    def wait_event_name(self) -> str:
        return "workflow_approval_decision"
    
    @property
    def output_ports(self) -> List[str]:
        return ["approved", "rejected", "timeout"]
    
    @property
    def input_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "approvers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Approvers as role:uuid or user:uuid format"
                },
                "role_id": {
                    "type": "string",
                    "format": "uuid",
                    "description": "Role ID to resolve approvers (legacy)"
                },
                "user_ids": {
                    "type": "array",
                    "items": {"type": "string", "format": "uuid"},
                    "description": "Or specific user IDs (legacy)"
                },
                "approval_type": {
                    "type": "string",
                    "enum": ["any", "all", "role"],
                    "default": "any",
                    "description": "Any approver or all approvers must approve"
                },
                "timeout_hours": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 168,
                    "default": 72,
                    "description": "Hours before timeout"
                },
                "message": {
                    "type": "string",
                    "description": "Custom message for approvers"
                }
            },
            "oneOf": [
                {"required": ["approvers"]},
                {"required": ["role_id"]},
                {"required": ["user_ids"]}
            ]
        }
    
    @property
    def output_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "notification_sent": {"type": "boolean"},
                "approvers": {"type": "array"},
                "decision": {"type": "string"},
                "decided_by": {"type": "string"},
                "comment": {"type": "string"},
                "decided_at": {"type": "string"}
            }
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Send notification to approvers and return.
        Workflow will wait for signal.
        """
        
        try:
            # 1. Resolve approvers (parse approvers array or use legacy role_id/user_ids)
            approvers_input = input.inputs.get("approvers", [])
            role_id = input.inputs.get("role_id")
            user_ids = input.inputs.get("user_ids")
            
            # Debug logging
            logger.info(f"ApprovalAgent.execute() - Input details:")
            logger.info(f"  approvers_input: {approvers_input}")
            logger.info(f"  role_id: {role_id}")
            logger.info(f"  user_ids: {user_ids}")
            logger.info(f"  account_id: {input.context.get('account_id')}")
            logger.info(f"  workspace_id: {input.context.get('workspace_id')}")
            
            # Get workspace_id and account_id from context
            # workspace_id is optional and not used for approver filtering (account-level only)
            workspace_id = input.context.get("workspace_id")
            workspace_id_str = str(workspace_id) if workspace_id else None
            
            approvers = await self._resolve_approvers(
                approvers=approvers_input,
                role_id=role_id,
                user_ids=user_ids,
                account_id=str(input.context.get("account_id", "")),
                workspace_id=workspace_id_str
            )
            
            logger.info(f"Resolved approvers: {approvers}")
            
            if not approvers:
                error_msg = f"No approvers found - approvers_input={approvers_input}, role_id={role_id}, user_ids={user_ids}"
                logger.error(error_msg)
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error=error_msg
                )
            
            # 2. Prepare notification message and context data
            entity_type = input.context.get("entity_type", "item")
            entity_id = input.context.get("entity_id")
            custom_message = input.inputs.get("message", "")
            workflow_run_id = input.context.get("workflow_run_id", "unknown")
            account_id = str(input.context.get("account_id", ""))
            timeout_hours = input.inputs.get("timeout_hours", 72)
            priority = input.inputs.get("priority", "normal")
            
            # Get submitter_id from context
            submitter_id = input.context.get("started_by") or input.context.get("submitter_id")
            
            message = f"""Approval Required: {entity_type} {entity_id}

{custom_message}

Please review and approve or reject this request."""
            
            # 3. Create ApprovalRequest record in database
            approval_request_id = None
            try:
                from core_platform.repositories.workflow import ApprovalRequestRepository
                from datetime import timedelta
                
                async with AsyncSessionLocal() as session:  # type: ignore
                    approval_repo = ApprovalRequestRepository(session)
                    
                    # Calculate timeout
                    timeout_at = datetime.utcnow() + timedelta(hours=timeout_hours) if timeout_hours else None
                    
                    # Determine sequence number (get max sequence + 1 for this workflow)
                    existing_approvals = await approval_repo.get_approval_chain(UUID(workflow_run_id))
                    sequence_number = len(existing_approvals) + 1
                    
                    # Create approval request
                    approval_request = await approval_repo.create_approval_request(
                        workflow_run_id=UUID(workflow_run_id),
                        step_id=input.step_id,
                        title=f"Approval Required: {entity_type}",
                        assigned_to=approvers,
                        account_id=account_id,
                        workspace_id=workspace_id_str or account_id,
                        sequence_number=sequence_number,
                        description=custom_message,
                        priority=priority,
                        timeout_at=timeout_at,
                        entity_type=entity_type,
                        entity_id=UUID(entity_id) if entity_id else None,
                        submitter_id=UUID(submitter_id) if submitter_id else None,
                        metadata={
                            "step_id": input.step_id,
                            "agent_id": self.agent_id
                        }
                    )
                    
                    await session.commit()
                    approval_request_id = str(approval_request.id)
                    logger.info(f"Created ApprovalRequest record: {approval_request_id}")
                    
            except Exception as e:
                logger.error(f"Failed to create ApprovalRequest record: {e}", exc_info=True)
                # Continue anyway - notification will still work
            
            # 4. Send notification to approvers using send_notification tool
            notification_tool = tool_registry.get_tool("send_notification")
            notification_result = await notification_tool.run({
                "user_ids": approvers,
                "subject": f"Approval Required: {entity_type}",
                "message": message,
                "notification_type": "email_and_in_app",  # In-app + email (when Mail API configured)
                "priority": "high",
                "metadata": {
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "workflow_run_id": str(workflow_run_id),
                    "step_id": input.step_id,
                    "approval_required": True,
                    "action_url": _get_action_url(entity_type, str(workflow_run_id), input.step_id)
                }
            })
            
            logger.info(f"Sent notifications to {len(approvers)} approvers: {notification_result}")
            
            # 5. Return immediately - workflow will wait for signal
            outputs = {
                "notification_sent": notification_result.get("sent", True),
                "approvers": approvers,
                "awaiting_decision": True,
                "notification_ids": notification_result.get("notification_ids", [])
            }
            
            # Add approval_request_id if created
            if approval_request_id:
                outputs["approval_request_id"] = approval_request_id
            
            return AgentExecutionResult(
                success=True,
                outputs=outputs,
                error=None,
                metadata={
                    "approvers_count": len(approvers),
                    "notification_ids": notification_result.get("notification_ids", []),
                    "approval_request_id": approval_request_id
                }
            )
            
        except Exception as e:
            logger.error(f"ApprovalAgent execution failed: {e}")
            return AgentExecutionResult(
                success=False,
                outputs={},
                error=str(e)
            )
    
    async def _resolve_approvers(
        self,
        approvers: Optional[List[str]] = None,
        role_id: Optional[str] = None,
        user_ids: Optional[List[str]] = None,
        account_id: str = "",
        workspace_id: Optional[str] = None
    ) -> List[str]:
        """
        Resolve approvers from various input formats based on account context.
        
        Priority:
        1. Parse 'approvers' array (format: "role:uuid" or "user:uuid")
        2. If user_ids provided directly, use those
        3. If role_id provided, resolve role → users
        
        Args:
            approvers: Array of "role:uuid" or "user:uuid" strings
            role_id: Legacy direct role ID
            user_ids: Legacy direct user IDs
            account_id: Account context (required for role resolution)
            workspace_id: Workspace context (optional, not used for filtering)
            
        Returns:
            List of user ID strings
        """
        resolved_users = []
        
        # Priority 1: Parse approvers array
        if approvers:
            logger.info(f"Parsing approvers array: {approvers} (type: {type(approvers)})")
            
            for approver_str in approvers:
                logger.info(f"Processing approver: {approver_str} (type: {type(approver_str)})")
                
                if isinstance(approver_str, str):
                    # Parse format: "role:uuid" or "user:uuid"
                    if ":" in approver_str:
                        approver_type, approver_id = approver_str.split(":", 1)
                        logger.info(f"Split into type='{approver_type}', id='{approver_id}'")
                        
                        if approver_type == "role":
                            # Resolve role to users
                            logger.info(f"Resolving role {approver_id} with account_id={account_id}, workspace_id={workspace_id}")
                            role_users = await self._resolve_role_to_users(
                                role_id=approver_id,
                                account_id=account_id,
                                workspace_id=workspace_id
                            )
                            resolved_users.extend(role_users)
                            logger.info(f"Resolved role {approver_id} to {len(role_users)} users: {role_users}")
                            
                        elif approver_type == "user":
                            # Direct user ID
                            resolved_users.append(approver_id)
                            logger.info(f"Added direct user {approver_id}")
                        else:
                            logger.warning(f"Unknown approver type: {approver_type}")
                    else:
                        # Assume it's a direct user ID without prefix
                        resolved_users.append(approver_str)
                        logger.info(f"Added user without prefix: {approver_str}")
            
            if resolved_users:
                # Remove duplicates
                resolved_users = list(set(resolved_users))
                logger.info(f"Total resolved approvers: {len(resolved_users)}")
                return resolved_users
        
        # Priority 2: Direct user IDs provided (legacy)
        if user_ids:
            logger.info(f"Using direct user_ids: {len(user_ids)} users")
            return user_ids
        
        # Priority 3: Resolve role to users (legacy)
        if role_id:
            logger.info(f"Resolving legacy role_id {role_id} to users")
            role_users = await self._resolve_role_to_users(
                role_id=role_id,
                account_id=account_id,
                workspace_id=workspace_id
            )
            return role_users
        
        logger.warning("No approvers resolved from any source")
        return []
    
    async def _resolve_role_to_users(
        self,
        role_id: str,
        account_id: str,
        workspace_id: Optional[str] = None
    ) -> List[str]:
        """
        Resolve a role ID to list of user IDs based on account context.
        
        Args:
            role_id: Role UUID
            account_id: Account context (required for filtering)
            workspace_id: Workspace context (optional, not used for filtering)
            
        Returns:
            List of user ID strings
        """
        logger.info(f"_resolve_role_to_users called with role_id={role_id}, account_id={account_id}, workspace_id={workspace_id}")
        
        try:
            from core_platform.services.core.user_role_service import UserRoleService
            
            async with AsyncSessionLocal() as session:  # type: ignore
                logger.info("Created database session")
                user_role_service = UserRoleService(session)
                
                # Get all users with this role - filtering by account_id only
                # workspace_id is optional and not used for filtering approvers
                logger.info(f"Calling get_role_users with role_id={role_id}, account_id={account_id}")
                result = await user_role_service.get_role_users(
                    role_id=UUID(role_id),
                    account_id=UUID(account_id),
                    workspace_id=None,  # Not used for approver filtering - account level only
                    page=1,
                    page_size=1000  # Get all users with this role
                )
                
                logger.info(f"get_role_users result: success={result.success}, message={result.message}")
                
                if not result.success or not result.data:
                    logger.error(f"Failed to get role users: {result.message}")
                    logger.error(f"Result data: {result.data}")
                    return []
                
                # Extract user IDs from the result
                users = result.data.get("users", []) if result.data else []
                logger.info(f"Users data: {users}")
                resolved_user_ids = [user["user_id"] for user in users]
                logger.info(f"Resolved role {role_id} to {len(resolved_user_ids)} users: {resolved_user_ids}")
                return resolved_user_ids
                
        except Exception as e:
            logger.error(f"Failed to resolve role {role_id} to users: {e}", exc_info=True)
            logger.error(f"Exception details - role_id: {role_id}, account_id: {account_id}, workspace_id: {workspace_id}")
            return []
    
    async def send_decision_notification(
        self,
        decision: str,
        decided_by: str,
        comment: str,
        context: Dict[str, Any]
    ) -> bool:
        """
        Send notification to submitter after approval decision.
        Called by workflow after receiving signal.
        Also updates the ApprovalRequest record in database.
        """
        
        entity_type = context.get("entity_type", "item")
        entity_id = context.get("entity_id")
        entity = context.get("entity", {})
        workflow_run_id = context.get("workflow_run_id")
        step_id = context.get("step_id")
        
        # Try both created_by and submitter_id
        submitter_id = entity.get("created_by") or entity.get("submitter_id")
        
        if not submitter_id:
            logger.warning(f"No submitter ID found in context. Entity: {entity}")
            return False
        
        logger.info(f"Sending decision notification to submitter {submitter_id}")

        proposal_label = (
            entity.get("name")
            or entity.get("proposal_no")
            or str(entity_id or "")
        )
        
        # Update ApprovalRequest only for final approve/reject (not hold/release)
        if workflow_run_id and step_id and decision in ("approved", "rejected"):
            try:
                from core_platform.repositories.workflow import ApprovalRequestRepository
                
                async with AsyncSessionLocal() as session:  # type: ignore
                    approval_repo = ApprovalRequestRepository(session)
                    
                    # Get approval request
                    approval_request = await approval_repo.get_by_workflow_run_and_step(
                        workflow_run_id=UUID(workflow_run_id),
                        step_id=step_id
                    )
                    
                    if approval_request:
                        # Update decision
                        await approval_repo.update_decision(
                            approval_request_id=approval_request.id,
                            decision=decision,
                            decided_by=UUID(decided_by),
                            comment=comment
                        )
                        await session.commit()
                        logger.info(f"Updated ApprovalRequest {approval_request.id} with decision: {decision}")
                    else:
                        logger.warning(f"ApprovalRequest not found for workflow_run_id={workflow_run_id}, step_id={step_id}")
                        
            except Exception as e:
                logger.error(f"Failed to update ApprovalRequest: {e}", exc_info=True)
                # Continue anyway - notification will still be sent
        
        # Determine message based on decision
        if decision == "approved":
            subject = f"Approved: {proposal_label}"
            message = f"""Your proposal "{proposal_label}" has been APPROVED.

Approver reference: {decided_by}
Comment: {comment or 'No comment provided'}

You can now proceed with the next steps."""
        elif decision == "rejected":
            subject = f"Rejected: {proposal_label}"
            message = f"""Your proposal "{proposal_label}" has been REJECTED.

Approver reference: {decided_by}
Reason: {comment or 'No reason provided'}

Please review and make necessary changes before resubmitting."""
        elif decision == "hold":
            subject = f"On hold: {proposal_label}"
            message = f"""Your proposal "{proposal_label}" has been put ON HOLD by an approver.

Approver reference: {decided_by}
Note: {comment or 'No additional note'}

The proposal will resume when the approver releases it from hold."""
        elif decision == "release":
            subject = f"Released from hold: {proposal_label}"
            message = f"""Your proposal "{proposal_label}" has been RELEASED from hold and is back in the approval queue.

Approver reference: {decided_by}
Note: {comment or 'No additional note'}

Approvers may continue processing your proposal."""
        else:
            subject = f"Update: {entity_type} {entity_id}"
            message = f"""Your {entity_type} status was updated ({decision}).

Reference: {decided_by}
Comment: {comment or 'N/A'}"""
        
        # Send notification
        try:
            notification_tool = tool_registry.get_tool("send_notification")
            result = await notification_tool.run({
                "user_ids": [str(submitter_id)],
                "subject": subject,
                "message": message,
                "notification_type": "email_and_in_app",  # In-app + email (when Mail API configured)
                "priority": "high",
                "metadata": {
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "decision": decision,
                    "decided_by": decided_by,
                    "proposal_title": proposal_label,
                }
            })
            
            logger.info(f"Sent decision notification to submitter {submitter_id}: {result}")
            return result.get("sent", True)
            
        except Exception as e:
            logger.error(f"Failed to send decision notification: {e}")
            return False
    
    async def send_timeout_notification(self, context: Dict[str, Any]) -> bool:
        """
        Send notification to submitter when approval times out.
        Called by workflow on timeout.
        """
        
        entity_type = context.get("entity_type", "item")
        entity_id = context.get("entity_id")
        entity = context.get("entity", {})
        
        # Try both created_by and submitter_id
        submitter_id = entity.get("created_by") or entity.get("submitter_id")
        
        if not submitter_id:
            logger.warning(f"No submitter ID found in context. Entity: {entity}")
            return False
        
        logger.info(f"Sending timeout notification to submitter {submitter_id}")
        
        message = f"""Your {entity_type} approval request has TIMED OUT.

No decision was made within the allowed timeframe.

Please contact the approvers or resubmit your request."""
        
        try:
            notification_tool = tool_registry.get_tool("send_notification")
            result = await notification_tool.run({
                "user_ids": [str(submitter_id)],
                "subject": f"⏱ Timeout: {entity_type} {entity_id}",
                "message": message,
                "notification_type": "email_and_in_app",  # In-app + email (when Mail API configured)
                "priority": "high",
                "metadata": {
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "timeout": True
                }
            })
            
            logger.info(f"Sent timeout notification to submitter {submitter_id}: {result}")
            return result.get("sent", True)
            
        except Exception as e:
            logger.error(f"Failed to send timeout notification: {e}")
            return False

