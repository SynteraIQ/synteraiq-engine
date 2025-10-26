"""
Resolve Approvers Agent

Generic agent for resolving business roles to actual users.
Uses ApproverResolutionService for business logic.

Works with ANY business role (HOD, SPG, GM, VP, CEO, etc.).
NOT tied to specific roles.

Pattern:
  Agent (thin) → Service (business logic) → Repository → DB
"""
from uuid import UUID
from typing import Optional
import logging

from flow.agents.base_agent import BaseAgent
from flow.temporal.models import AgentExecutionInput, AgentExecutionResult
from core_platform.db.async_session import get_async_session_context
from core_platform.services.finance.approver_resolution_service import ApproverResolutionService

logger = logging.getLogger(__name__)


class ResolveApproversAgent(BaseAgent):
    """
    Agent for resolving business roles to actual users.
    
    GENERIC - Works with any business role.
    Uses ApproverResolutionService for scope-aware resolution.
    
    Example use cases:
    - Resolve HOD for a department
    - Resolve SPG for an account
    - Resolve GM for a workspace
    - Any business role configured in RoleMap
    """
    
    @property
    def agent_id(self) -> str:
        return "resolve_approvers_agent"
    
    @property
    def name(self) -> str:
        return "Resolve Approvers"
    
    @property
    def description(self) -> str:
        return "Resolve business role to actual users based on scope"
    
    @property
    def domain(self) -> str:
        return "core"
    
    @property
    def input_schema(self):
        return {
            "type": "object",
            "properties": {
                "business_role_id": {
                    "type": "string",
                    "format": "uuid",
                    "description": "Business role UUID to resolve"
                },
                "business_role_code": {
                    "type": "string",
                    "description": "Business role code (alternative to ID)"
                },
                "department_id": {
                    "type": ["string", "null"],
                    "format": "uuid",
                    "description": "Department context (for department-scoped roles)"
                },
                "workspace_id": {
                    "type": ["string", "null"],
                    "format": "uuid",
                    "description": "Workspace context (for workspace-scoped roles)"
                },
                "account_id": {
                    "type": "string",
                    "format": "uuid",
                    "description": "Account context (required)"
                }
            },
            "required": ["account_id"]
        }
    
    @property
    def output_schema(self):
        return {
            "type": "object",
            "properties": {
                "approvers": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "name": {"type": "string"},
                            "email": {"type": "string"}
                        }
                    },
                    "description": "List of users who can approve"
                },
                "business_role_code": {
                    "type": "string",
                    "description": "Resolved business role code"
                },
                "business_role_scope": {
                    "type": "string",
                    "description": "Role scope (department/workspace/account)"
                }
            },
            "required": ["approvers"]
        }
    
    async def execute(self, input: AgentExecutionInput) -> AgentExecutionResult:
        """
        Resolve business role to actual users using ApproverResolutionService.
        
        Input Sources:
        - business_role_id OR business_role_code (one required)
        - department_id (from inputs or context)
        - workspace_id (from inputs or context or workflow)
        - account_id (from inputs or context or workflow)
        
        Returns:
        - AgentExecutionResult with list of approvers
        - success=True if approvers found
        - success=False if no approvers or error
        """
        try:
            # Extract business role ID or code
            business_role_id_str: Optional[str] = input.inputs.get("business_role_id")
            business_role_code: Optional[str] = input.inputs.get("business_role_code")
            
            if not business_role_id_str and not business_role_code:
                logger.error("Neither business_role_id nor business_role_code provided")
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error="Either business_role_id or business_role_code is required"
                )
            
            # Extract context IDs (multiple sources)
            department_id_str = (
                input.inputs.get("department_id") or
                input.context.get("department_id") or
                (str(input.entity_id) if input.context.get("entity_type") == "Department" else None)
            )
            
            workspace_id_str = (
                input.inputs.get("workspace_id") or
                str(input.workspace_id) if input.workspace_id else
                input.context.get("workspace_id")
            )
            
            account_id_str = (
                input.inputs.get("account_id") or
                str(input.account_id) if input.account_id else
                input.context.get("account_id")
            )
            
            if not account_id_str:
                logger.error("account_id not found")
                return AgentExecutionResult(
                    success=False,
                    outputs={},
                    error="account_id is required for role resolution"
                )
            
            # Convert to UUIDs
            business_role_id = UUID(business_role_id_str) if business_role_id_str else None
            department_id = UUID(department_id_str) if department_id_str else None
            workspace_id = UUID(workspace_id_str) if workspace_id_str else None
            account_id = UUID(account_id_str)
            
            logger.info(
                f"Resolving approvers | "
                f"role_id={business_role_id} | "
                f"role_code={business_role_code} | "
                f"dept={department_id} | "
                f"workspace={workspace_id} | "
                f"account={account_id}"
            )
            
            async with get_async_session_context() as session:
                service = ApproverResolutionService(session)
                
                # If only code provided, resolve to ID first
                if business_role_code and not business_role_id:
                    from core_platform.repositories.playbook.business_role import BusinessRoleRepository
                    role_repo = BusinessRoleRepository(session)
                    
                    business_role = await role_repo.find_by_code_and_account(
                        code=business_role_code,
                        account_id=account_id
                    )
                    
                    if not business_role:
                        return AgentExecutionResult(
                            success=False,
                            outputs={},
                            error=f"Business role '{business_role_code}' not found in account"
                        )
                    
                    business_role_id = business_role.id
                    logger.info(f"Resolved role code '{business_role_code}' to ID: {business_role_id}")
                
                # Call service (contains all business logic)
                users = await service.resolve_approvers_for_role(
                    business_role_id=business_role_id,
                    department_id=department_id,
                    workspace_id=workspace_id,
                    account_id=account_id
                )
                
                if not users:
                    logger.warning("No approvers found")
                    return AgentExecutionResult(
                        success=False,
                        outputs={"approvers": []},
                        error="No active approvers found for this role in the given scope"
                    )
                
                logger.info(f"Resolved {len(users)} approver(s)")
                
                # Get business role for metadata
                from core_platform.repositories.playbook.business_role import BusinessRoleRepository
                role_repo = BusinessRoleRepository(session)
                business_role = await role_repo.get_by_id(business_role_id)
                
                # Transform to Temporal-safe outputs
                outputs = {
                    "approvers": [
                        {
                            "id": str(user.id),
                            "name": user.full_name,
                            "email": user.email
                        }
                        for user in users
                    ],
                    "business_role_code": business_role.code if business_role else business_role_code,
                    "business_role_scope": business_role.scope if business_role else "unknown"
                }
                
                return AgentExecutionResult(
                    success=True,
                    outputs=outputs
                )
        
        except Exception as e:
            logger.error(
                f"Approver resolution failed: {str(e)}",
                exc_info=True
            )
            return AgentExecutionResult(
                success=False,
                outputs={},
                error=f"Approver resolution failed: {str(e)}"
            )

