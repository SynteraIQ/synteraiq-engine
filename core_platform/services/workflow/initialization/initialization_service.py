"""
⚠️ DEPRECATED: Workflow Initialization Service

THIS SERVICE IS DEPRECATED - template functionality removed.

Workflows should now be created via:
1. WorkflowDefinitionService (directly)
2. UI Workflow Builder

Kept for reference only - may be deleted in future cleanup.
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow import WorkflowTemplate, WorkflowDefinition
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
# WorkflowTemplateService - DELETED (template functionality not supported)
from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService
from core_platform.repositories.core.workspace import WorkspaceRepository
from core_platform.utils.transaction import transactional
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

# Configuration constants
DEFAULT_WORKSPACE_TYPE = "default"
MAX_WORKSPACES_PER_ACCOUNT = 50
MAX_TEMPLATES_PER_ACCOUNT = 20
MAX_DEFINITIONS_PER_WORKSPACE = 10
INITIALIZATION_TIMEOUT_SECONDS = 300
SYSTEM_USER_IDENTIFIER = "system"


class WorkflowInitializationService(BaseService):
    """
    Service to initialize and seed workflow templates and definitions.

    This ensures every account/workspace has the required workflows ready
    BEFORE any proposals are created.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        # self._template_service = WorkflowTemplateService(session)  # DELETED
        self._definition_service = WorkflowDefinitionService(session)
        self._workspace_repository = WorkspaceRepository(session)

    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowInitializationService"

    @transactional()
    async def initialize_account_workflows(
        self,
        account_id: UUID,
        created_by: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Initialize all required workflows when a new account is created.

        Called during:
        - Account provisioning
        - Account onboarding

        Args:
            account_id: New account ID
            created_by: User creating the account

        Returns:
            Summary of created workflows
        """
        # Validate inputs
        if not account_id or not created_by:
            return ServiceResult.error_result(
                message="Missing required parameters",
                errors=["account_id and created_by are required"],
                metadata={"validation_error": True}
            )

        logger.info(
            "Starting account workflow initialization",
            extra={
                "account_id": str(account_id),
                "created_by": str(created_by),
                "operation": "initialize_account_workflows"
            }
        )

        try:
            # REMOVED: Template creation - not supported
            # Workflows must be created directly via WorkflowDefinitionService or UI
            logger.warning("Template creation skipped - use WorkflowDefinitionService or UI instead")

            return ServiceResult.success_result(
                message="Template functionality disabled - create workflows via WorkflowDefinitionService",
                data=[],
                metadata={"account_id": str(account_id)}
            )

            if False:  # Disabled - template functionality removed
                templates_result = None  # Would have been from template service
            if not templates_result.success:
                logger.error(
                    "Template creation failed during account initialization",
                    extra={
                        "account_id": str(account_id),
                        "errors": templates_result.errors,
                        "message": templates_result.message
                    }
                )
                return ServiceResult.error_result(
                    message="Failed to create workflow templates",
                    errors=templates_result.errors or ["Template creation failed"],
                    metadata={
                        "account_id": str(account_id),
                        "stage": "template_creation"
                    }
                )

            created_templates = templates_result.data
            logger.info(
                "Successfully created workflow templates for account",
                extra={
                    "account_id": str(account_id),
                    "templates_created": len(created_templates),
                    "template_names": [t.name for t in created_templates]
                }
            )

            # Note: Definitions will be created when workspace is set up

            return ServiceResult.success_result(
                message=f"Successfully initialized {len(created_templates)} workflow templates",
                data={
                    "account_id": str(account_id),
                    "templates_created": len(created_templates),
                    "template_ids": [str(t.id) for t in created_templates],
                    "template_names": [t.name for t in created_templates]
                },
                metadata={
                    "operation": "initialize_account_workflows",
                    "stage": "completed"
                }
            )

        except Exception as e:
            logger.error(
                "Critical error during account workflow initialization",
                extra={
                    "account_id": str(account_id),
                    "created_by": str(created_by),
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Critical error during workflow initialization",
                errors=[str(e)],
                metadata={
                    "account_id": str(account_id),
                    "error_type": type(e).__name__
                }
            )

    @transactional()
    async def initialize_workspace_workflows(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID,
        workspace_type: str = DEFAULT_WORKSPACE_TYPE
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Initialize workflow definitions when a new workspace is created.

        Called during:
        - Workspace creation
        - Workspace provisioning

        Args:
            account_id: Account ID
            workspace_id: New workspace ID
            created_by: User creating the workspace
            workspace_type: Type of workspace (default, finance, operations, etc.)

        Returns:
            Summary of created definitions
        """
        # Validate inputs
        if not account_id or not workspace_id or not created_by:
            return ServiceResult.error_result(
                message="Missing required parameters",
                errors=["account_id, workspace_id, and created_by are required"],
                metadata={"validation_error": True}
            )

        # Validate workspace type exists in workspace table
        workspace = await self._workspace_repository.get_by_id(workspace_id)
        if not workspace:
            return ServiceResult.error_result(
                message="Workspace not found",
                errors=[f"Workspace {workspace_id} does not exist"],
                metadata={"validation_error": True}
            )

        logger.info(
            "Starting workspace workflow initialization",
            extra={
                "account_id": str(account_id),
                "workspace_id": str(workspace_id),
                "created_by": str(created_by),
                "workspace_type": workspace.workspace_type if hasattr(workspace, 'workspace_type') else 'default',
                "operation": "initialize_workspace_workflows"
            }
        )

        try:
            # REMOVED: Template-based initialization - not supported
            # Workflows must be created directly via WorkflowDefinitionService or UI
            logger.warning("Template-based workflow creation skipped - use WorkflowDefinitionService or UI instead")

            if False:  # Disabled - template functionality removed
                # Create default templates if none exist
                logger.warning(
                    "No templates found for account, creating defaults",
                    extra={
                        "account_id": str(account_id),
                        "workspace_id": str(workspace_id)
                    }
                )
                # create_result = await self._template_service.create_core_templates(  # DELETED
                #     account_id=account_id,
                #     created_by=created_by
                # )
                pass
                if not create_result.success:
                    return ServiceResult.error_result(
                        message="Failed to create required templates",
                        errors=create_result.errors or ["Template creation failed"],
                        metadata={
                            "account_id": str(account_id),
                            "workspace_id": str(workspace_id),
                            "stage": "template_creation"
                        }
                    )
                templates = create_result.data
            else:
                templates = templates_result.data

            logger.info(
                "Retrieved workflow templates for workspace initialization",
                extra={
                    "account_id": str(account_id),
                    "workspace_id": str(workspace_id),
                    "template_count": len(templates)
                }
            )

            # Create default workflow definitions using the available method
            definitions_result = await self._definition_service.create_default_definitions(
                account_id=account_id,
                workspace_id=workspace_id,
                created_by=created_by
            )

            if definitions_result.success:
                created_definitions = definitions_result.data
                logger.info(
                    "Successfully created workflow definitions for workspace",
                    extra={
                        "account_id": str(account_id),
                        "workspace_id": str(workspace_id),
                        "definitions_created": len(created_definitions),
                        "definition_names": [d.name for d in created_definitions]
                    }
                )
            else:
                logger.warning(
                    "Failed to create workflow definitions - workspace will function with limited capabilities",
                    extra={
                        "account_id": str(account_id),
                        "workspace_id": str(workspace_id),
                        "error_message": definitions_result.message
                    }
                )
                # Don't raise exception - workspace can still function without workflows
                created_definitions = []

            return ServiceResult.success_result(
                message=f"Successfully initialized workspace with {len(created_definitions)} workflow definitions",
                data={
                    "workspace_id": str(workspace_id),
                    "workspace_type": workspace.workspace_type if hasattr(workspace, 'workspace_type') else 'default',
                    "definitions_created": len(created_definitions),
                    "definition_ids": [str(d.id) for d in created_definitions],
                    "workflows": [
                        {
                            "id": str(d.id),
                            "name": d.name,
                            "type": getattr(d, 'workflow_type', 'unknown')
                        }
                        for d in created_definitions
                    ]
                },
                metadata={
                    "operation": "initialize_workspace_workflows",
                    "stage": "completed"
                }
            )

        except Exception as e:
            logger.error(
                "Critical error during workspace workflow initialization",
                extra={
                    "account_id": str(account_id),
                    "workspace_id": str(workspace_id),
                    "workspace_type": workspace.workspace_type if 'workspace' in locals() and hasattr(workspace, 'workspace_type') else 'unknown',
                    "created_by": str(created_by),
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Critical error during workspace workflow initialization",
                errors=[str(e)],
                metadata={
                    "workspace_id": str(workspace_id),
                    "error_type": type(e).__name__
                }
            )

    async def seed_system_workflows(
        self,
        system_user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Seed the system with default workflow templates.

        Called during:
        - System initialization
        - Database migration
        - Manual seed command

        Args:
            system_user_id: Optional system user ID for template creation

        Returns:
            Summary of seeded workflows
        """
        logger.info(
            "Starting system workflow seeding",
            extra={
                "operation": "seed_system_workflows",
                "system_user_id": str(system_user_id) if system_user_id else SYSTEM_USER_IDENTIFIER
            }
        )

        try:
            # For MVP, this is a placeholder as system-level seeding
            # is not yet implemented. Templates are created per-account.
            logger.info("System workflow seeding completed (placeholder implementation)")

            return ServiceResult.success_result(
                message="System workflow seeding completed",
                data={
                    "templates_seeded": 0,
                    "note": "System-level templates not implemented in MVP - templates are account-scoped"
                },
                metadata={
                    "operation": "seed_system_workflows",
                    "implementation_status": "placeholder"
                }
            )

        except Exception as e:
            logger.error(
                "Error during system workflow seeding",
                extra={"error": str(e), "error_type": type(e).__name__},
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to seed system workflows",
                errors=[str(e)],
                metadata={"error_type": type(e).__name__}
            )

    @transactional()
    async def update_account_workflows(
        self,
        account_id: UUID,
        updated_by: UUID,
        force_update: bool = False
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Update workflows for an account when templates change.

        Args:
            account_id: Account to update
            updated_by: User performing update
            force_update: Force update even if no changes detected

        Returns:
            Summary of updates
        """
        # Validate inputs
        if not account_id or not updated_by:
            return ServiceResult.error_result(
                message="Missing required parameters",
                errors=["account_id and updated_by are required"],
                metadata={"validation_error": True}
            )

        logger.info(
            "Starting account workflow update",
            extra={
                "account_id": str(account_id),
                "updated_by": str(updated_by),
                "force_update": force_update,
                "operation": "update_account_workflows"
            }
        )

        try:
            # Get all workspaces for account
            workspaces = await self._workspace_repository.find_by_account(account_id)

            if not workspaces:
                logger.warning(
                    "No workspaces found for account",
                    extra={"account_id": str(account_id)}
                )
                return ServiceResult.success_result(
                    message="No workspaces found to update",
                    data={
                        "account_id": str(account_id),
                        "definitions_updated": 0,
                        "workspaces_processed": 0
                    }
                )

            if len(workspaces) > MAX_WORKSPACES_PER_ACCOUNT:
                logger.warning(
                    "Account has unusually high number of workspaces",
                    extra={
                        "account_id": str(account_id),
                        "workspace_count": len(workspaces),
                        "max_allowed": MAX_WORKSPACES_PER_ACCOUNT
                    }
                )

            updated_count = 0
            processed_workspaces = 0

            # Note: The method calls to definition_service methods that don't exist
            # have been commented out for MVP. This is a placeholder implementation.
            logger.info(
                "Workflow update is placeholder - individual definition updates not yet implemented",
                extra={
                    "account_id": str(account_id),
                    "workspace_count": len(workspaces)
                }
            )

            processed_workspaces = len(workspaces)

            logger.info(
                "Account workflow update completed",
                extra={
                    "account_id": str(account_id),
                    "definitions_updated": updated_count,
                    "workspaces_processed": processed_workspaces
                }
            )

            return ServiceResult.success_result(
                message=f"Account workflow update completed - {updated_count} definitions updated",
                data={
                    "account_id": str(account_id),
                    "definitions_updated": updated_count,
                    "workspaces_processed": processed_workspaces,
                    "force_update": force_update
                },
                metadata={
                    "operation": "update_account_workflows",
                    "implementation_status": "placeholder"
                }
            )

        except Exception as e:
            logger.error(
                "Error during account workflow update",
                extra={
                    "account_id": str(account_id),
                    "updated_by": str(updated_by),
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to update account workflows",
                errors=[str(e)],
                metadata={
                    "account_id": str(account_id),
                    "error_type": type(e).__name__
                }
            )

    async def _get_workspace_config(self, workspace: Any) -> Dict[str, Any]:
        """
        Get configuration for workspace based on workspace entity.

        Args:
            workspace: Workspace entity

        Returns:
            Configuration from workspace settings or defaults
        """
        # Use workspace-specific configuration if available
        if hasattr(workspace, 'workflow_config') and workspace.workflow_config:
            return workspace.workflow_config

        # Default configuration for all workspaces
        return {
            "auto_escalation": True,
            "escalation_hours": 72,
            "allow_delegation": True,
            "strict_hierarchy": True
        }

    async def verify_workspace_workflows(
        self,
        workspace_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Verify that a workspace has all required workflows.

        Args:
            workspace_id: Workspace to verify

        Returns:
            ServiceResult with verification results
        """
        try:
            required_workflows = [
                "Budgeted CapEx Approval",
                "Unbudgeted CapEx Approval",
                "Cross-Utilization Approval"
            ]

            definitions_result = await self._definition_service.get_workspace_definitions(
                workspace_id=workspace_id
            )

            if not definitions_result.success:
                return ServiceResult.error_result(
                    message="Failed to retrieve workspace definitions",
                    errors=definitions_result.errors,
                    metadata={"workspace_id": str(workspace_id)}
                )

            definitions = definitions_result.data or []
            existing_names = [d.name for d in definitions]
            missing = [w for w in required_workflows if w not in existing_names]

            verification_data = {
                "workspace_id": str(workspace_id),
                "has_all_required": len(missing) == 0,
                "required_count": len(required_workflows),
                "existing_count": len(existing_names),
                "missing_workflows": missing,
                "existing_workflows": existing_names
            }

            if missing:
                return ServiceResult.success_result(
                    message=f"Workspace missing {len(missing)} required workflows",
                    data=verification_data,
                    metadata={"verification_status": "incomplete"}
                )
            else:
                return ServiceResult.success_result(
                    message="All required workflows are configured",
                    data=verification_data,
                    metadata={"verification_status": "complete"}
                )

        except Exception as e:
            logger.error(
                "Error verifying workspace workflows",
                extra={
                    "workspace_id": str(workspace_id),
                    "error": str(e),
                    "error_type": type(e).__name__
                },
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to verify workspace workflows",
                errors=[str(e)],
                metadata={
                    "workspace_id": str(workspace_id),
                    "error_type": type(e).__name__
                }
            )
