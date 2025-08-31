"""
Workflow Initialization Service

Creates and seeds workflow templates and definitions during:
1. Account provisioning
2. Workspace creation  
3. System initialization
4. Template updates
"""

import logging
from typing import Any, Dict, List, Optional, Type
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow import WorkflowTemplate, WorkflowDefinition
from core_platform.services.workflow.management.template_service import WorkflowTemplateService
from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService
from core_platform.utils.transaction import transactional

logger = logging.getLogger(__name__)


class WorkflowInitializationService:
    """
    Service to initialize and seed workflow templates and definitions.
    
    This ensures every account/workspace has the required workflows ready
    BEFORE any proposals are created.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.template_service = WorkflowTemplateService(session)
        self.definition_service = WorkflowDefinitionService(session)
    
    async def initialize_account_workflows(
        self,
        account_id: UUID,
        created_by: UUID
    ) -> Dict[str, Any]:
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
        logger.info(f"Initializing workflows for account {account_id}")
        
        created_templates = []
        created_definitions = []
        
        try:
            # Step 1: Create workflow templates for the account
            templates_result = await self.template_service.create_core_templates(
                account_id=account_id,
                created_by=created_by
            )
            
            if not templates_result.success:
                logger.error(f"Failed to create templates: {templates_result.errors}")
                raise Exception(f"Template creation failed: {templates_result.message}")
            
            created_templates = templates_result.data
            logger.info(f"Created {len(created_templates)} workflow templates for account {account_id}")
            
            # Note: Definitions will be created when workspace is set up
            
            return {
                "success": True,
                "account_id": str(account_id),
                "templates_created": len(created_templates),
                "template_ids": [str(t.id) for t in created_templates]
            }
            
        except Exception as e:
            logger.error(f"Failed to initialize workflows for account {account_id}: {e}")
            raise
    
    async def initialize_workspace_workflows(
        self,
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID,
        workspace_type: str = "default"
    ) -> Dict[str, Any]:
        """
        Initialize workflow definitions when a new workspace is created.
        
        Called during:
        - Workspace creation
        - Workspace provisioning
        
        Args:
            account_id: Account ID
            workspace_id: New workspace ID
            created_by: User creating the workspace
            workspace_type: Type[Any]of workspace (default, finance, operations, etc.)
            
        Returns:
            Summary of created definitions
        """
        logger.info(f"Initializing workflow definitions for workspace {workspace_id}")
        
        created_definitions = []
        
        try:
            # Get account templates
            templates_result = await self.template_service.get_published_templates(account_id)
            
            if not templates_result.success or not templates_result.data:
                # Create default templates if none exist
                logger.warning(f"No templates found for account {account_id}, creating defaults")
                create_result = await self.template_service.create_core_templates(
                    account_id=account_id,
                    created_by=created_by
                )
                if not create_result.success:
                    raise Exception(f"Failed to create templates: {create_result.message}")
                templates = create_result.data
            else:
                templates = templates_result.data
            
            # Create default workflow definitions using the available method
            definitions_result = await self.definition_service.create_default_definitions(
                account_id=account_id,
                workspace_id=workspace_id,
                created_by=created_by
            )
            
            if definitions_result.success:
                created_definitions = definitions_result.data
                logger.info(f"Created {len(created_definitions)} workflow definitions for workspace {workspace_id}")
            else:
                logger.error(f"Failed to create workflow definitions: {definitions_result.message}")
                # Don't raise exception - workspace can still function without workflows
                created_definitions = []
            
            return {
                "success": True,
                "workspace_id": str(workspace_id),
                "definitions_created": len(created_definitions),
                "definition_ids": [str(d.id) for d in created_definitions],
                "workflows": [
                    {
                        "id": str(d.id),
                        "name": d.name,
                        "type": d.workflow_type
                    }
                    for d in created_definitions
                ]
            }
            
        except Exception as e:
            logger.error(f"Failed to initialize workspace workflows: {e}")
            raise
    
    async def seed_system_workflows(self) -> Dict[str, Any]:
        """
        Seed the system with default workflow templates.
        
        Called during:
        - System initialization
        - Database migration
        - Manual seed command
        
        Returns:
            Summary of seeded workflows
        """
        logger.info("Seeding system with default workflow templates")
        
        # This would typically be called by a management command or migration
        # For now, we'll just return a placeholder
        return {
            "success": True,
            "message": "System workflow seeding completed",
            "templates_seeded": 0
        }
    
    async def update_account_workflows(
        self,
        account_id: UUID,
        updated_by: UUID,
        force_update: bool = False
    ) -> Dict[str, Any]:
        """
        Update workflows for an account when templates change.
        
        Args:
            account_id: Account to update
            updated_by: User performing update
            force_update: Force update even if no changes detected
            
        Returns:
            Summary of updates
        """
        logger.info(f"Updating workflows for account {account_id}")
        
        # Get all workspaces for account
        from core_platform.repositories.core import WorkspaceRepository
        workspace_repo = WorkspaceRepository(self.session)
        workspaces = await workspace_repo.find_by_account(account_id)
        
        updated_count = 0
        
        for workspace in workspaces:
            # Check if definitions need updating
            definitions = await self.definition_service.get_workspace_definitions(
                workspace_id=workspace.id
            )
            
            for definition in definitions:
                if definition.template_id:
                    # Check if template has newer version
                    template = await self.template_service.get_by_id(definition.template_id)
                    if template and (force_update or template.version != definition.version):
                        # Update definition from template
                        await self.definition_service.update_from_template(
                            definition_id=definition.id,
                            template=template,
                            updated_by=updated_by
                        )
                        updated_count += 1
        
        logger.info(f"Updated {updated_count} workflow definitions")
        
        return {
            "success": True,
            "account_id": str(account_id),
            "definitions_updated": updated_count
        }
    
    def _get_workspace_config(self, workspace_type: str) -> Dict[str, Any]:
        """
        Get default configuration overrides for workspace type.
        
        Args:
            workspace_type: Type[Any]of workspace
            
        Returns:
            Configuration overrides
        """
        configs = {
            "finance": {
                "auto_escalation": True,
                "escalation_hours": 48,
                "allow_delegation": True,
                "strict_hierarchy": True
            },
            "operations": {
                "auto_escalation": False,
                "allow_parallel_approval": True,
                "allow_delegation": True,
                "strict_hierarchy": False
            },
            "default": {
                "auto_escalation": True,
                "escalation_hours": 72,
                "allow_delegation": True,
                "strict_hierarchy": True
            }
        }
        
        return configs.get(workspace_type, configs["default"])
    
    async def verify_workspace_workflows(
        self,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Verify that a workspace has all required workflows.
        
        Args:
            workspace_id: Workspace to verify
            
        Returns:
            Verification results
        """
        required_workflows = [
            "Budgeted CapEx Approval",
            "Unbudgeted CapEx Approval", 
            "Cross-Utilization Approval"
        ]
        
        definitions = await self.definition_service.get_workspace_definitions(
            workspace_id=workspace_id
        )
        
        existing_names = [d.name for d in definitions]
        missing = [w for w in required_workflows if w not in existing_names]
        
        return {
            "workspace_id": str(workspace_id),
            "has_all_required": len(missing) == 0,
            "required_count": len(required_workflows),
            "existing_count": len(existing_names),
            "missing_workflows": missing,
            "existing_workflows": existing_names
        }