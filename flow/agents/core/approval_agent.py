"""
Approval Agent - Role-based Approval with Notifications

This agent handles approval requests with role resolution and manages
all notifications (before and after approval decision).
"""
from typing import Dict, Any, List, Optional
from uuid import UUID
from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from flow.tools.registry import tool_registry
import logging

logger = logging.getLogger(__name__)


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
                "role_id": {
                    "type": "string",
                    "format": "uuid",
                    "description": "Role ID to resolve approvers"
                },
                "user_ids": {
                    "type": "array",
                    "items": {"type": "string", "format": "uuid"},
                    "description": "Or specific user IDs (overrides role_id)"
                },
                "approval_type": {
                    "type": "string",
                    "enum": ["any", "all"],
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
            # 1. Resolve approvers (role_id → user_ids)
            approvers = await self._resolve_approvers(
                role_id=input.inputs.get("role_id"),
                user_ids=input.inputs.get("user_ids"),
                account_id=str(input.context.get("account_id", "")),
                workspace_id=str(input.context.get("workspace_id", ""))
            )
            
            if not approvers:
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error="No approvers found for role/users"
                )
            
            # 2. Prepare notification message
            entity_type = input.context.get("entity_type", "item")
            entity_id = input.context.get("entity_id")
            custom_message = input.inputs.get("message", "")
            
            message = f"""Approval Required: {entity_type} {entity_id}

{custom_message}

Please review and approve or reject this request."""
            
            # 3. Send notification to approvers
            notification_tool = tool_registry.get_tool("send_notification")
            notification_result = await notification_tool.run({
                "user_ids": approvers,
                "subject": f"Approval Required: {entity_type}",
                "message": message,
                "notification_type": "email",
                "priority": "high",
                "metadata": {
                    "entity_type": entity_type,
                    "entity_id": entity_id,
                    "approval_required": True
                }
            })
            
            logger.info(f"Sent approval notification to {len(approvers)} approvers")
            
            # 4. Return immediately - workflow will wait for signal
            return AgentExecutionResult(
                success=True,
                outputs={
                    "notification_sent": notification_result.get("sent", True),
                    "approvers": approvers,
                    "awaiting_decision": True
                },
                error=None,
                metadata={
                    "approvers_count": len(approvers),
                    "notification_ids": notification_result.get("notification_ids", [])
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
        role_id: Optional[str],
        user_ids: Optional[List[str]],
        account_id: str,
        workspace_id: str
    ) -> List[str]:
        """
        Resolve approvers from role_id or use direct user_ids.
        
        Priority:
        1. If user_ids provided, use those
        2. If role_id provided, resolve role → users
        """
        
        # Direct user IDs provided
        if user_ids:
            logger.info(f"Using direct user_ids: {len(user_ids)} users")
            return user_ids
        
        # Resolve role to users
        # if role_id:
        #     logger.info(f"Resolving role_id {role_id} to users")
            
        #     from core_platform.db.session import get_async_session_context
        #     from core_platform.services.auth.rbac.role_assignment_service import (
        #         RoleAssignmentService
        #     )
            
        #     async with get_async_session_context() as session:
        #         role_service = RoleAssignmentService(session)
                
        #         # Get all users with this role in workspace
        #         assignments = await role_service.get_assignments_by_role(
        #             role_id=UUID(role_id),
        #             account_id=UUID(account_id),
        #             workspace_id=UUID(workspace_id)
        #         )
                
        #         # Extract user IDs
        #         resolved_user_ids = [str(assignment.user_id) for assignment in assignments]
                # logger.info(f"Resolved role to {len(resolved_user_ids)} users")
                # return resolved_user_ids
        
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
        """
        
        entity_type = context.get("entity_type", "item")
        entity_id = context.get("entity_id")
        submitter_id = context.get("entity", {}).get("created_by")
        
        if not submitter_id:
            logger.warning("No submitter ID found in context")
            return False
        
        # Determine message based on decision
        if decision == "approved":
            subject = f"✓ Approved: {entity_type} {entity_id}"
            message = f"""Your {entity_type} has been APPROVED by {decided_by}.

Comment: {comment or 'No comment provided'}

You can now proceed with the next steps."""
        else:
            subject = f"✗ Rejected: {entity_type} {entity_id}"
            message = f"""Your {entity_type} has been REJECTED by {decided_by}.

Reason: {comment or 'No reason provided'}

Please review and make necessary changes before resubmitting."""
        
        # Send notification
        try:
            notification_tool = tool_registry.get_tool("send_notification")
            result = await notification_tool.run({
                "user_ids": [str(submitter_id)],
                "subject": subject,
                "message": message,
                "notification_type": "email",
                "priority": "high",
                "metadata": {
                    "entity_type": entity_type,
                    "entity_id": entity_id,
                    "decision": decision,
                    "decided_by": decided_by
                }
            })
            
            logger.info(f"Sent decision notification to submitter {submitter_id}")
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
        submitter_id = context.get("entity", {}).get("created_by")
        
        if not submitter_id:
            logger.warning("No submitter ID found in context")
            return False
        
        message = f"""Your {entity_type} approval request has TIMED OUT.

No decision was made within the allowed timeframe.

Please contact the approvers or resubmit your request."""
        
        try:
            notification_tool = tool_registry.get_tool("send_notification")
            result = await notification_tool.run({
                "user_ids": [str(submitter_id)],
                "subject": f"⏱ Timeout: {entity_type} {entity_id}",
                "message": message,
                "notification_type": "email",
                "priority": "high"
            })
            
            logger.info(f"Sent timeout notification to submitter {submitter_id}")
            return result.get("sent", True)
            
        except Exception as e:
            logger.error(f"Failed to send timeout notification: {e}")
            return False

