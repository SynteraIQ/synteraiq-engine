"""
Workspace Module Management Service

Handles IQ module activation, deactivation, and setup tracking for workspaces.
"""

from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.repositories.core.workspace import WorkspaceRepository
from core_platform.configuration.module_setup_tracking import (
    MODULE_SETUP_REQUIREMENTS,
    get_module_setup_status,
    validate_module_config,
    SetupStepStatus
)
from core_platform.configuration.iq_modules_catalog import get_module_by_id
from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    BusinessRuleViolationException
)
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class WorkspaceModuleService(BaseService):
    """Service for managing workspace IQ modules and their setup."""

    def __init__(self, session: AsyncSession):
        """Initialize workspace module service."""
        super().__init__(session)
        self._workspace_repo = WorkspaceRepository(session)

    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "WorkspaceModuleService"

    async def enable_module(
        self,
        workspace_id: UUID,
        module_id: str,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Enable an IQ module for a workspace.

        Args:
            workspace_id: Workspace to enable module for
            module_id: Module ID to enable (e.g., 'capex', 'field')
            current_user_id: User performing the action

        Returns:
            ServiceResult with module setup status
        """
        logger.info(f"Enabling module '{module_id}' for workspace {workspace_id}")

        try:
            # Get workspace
            workspace = await self._workspace_repo.get_by_id(workspace_id)
            if not workspace:
                return ServiceResult.error(f"Workspace {workspace_id} not found")

            # Verify module exists
            module = get_module_by_id(module_id)
            if not module:
                return ServiceResult.error(f"Module '{module_id}' not found")

            # Check if module is already enabled
            enabled_modules = workspace.settings.get('iq_modules', [])
            if module_id in enabled_modules:
                logger.info(f"Module '{module_id}' already enabled for workspace {workspace_id}")
                # Return current setup status
                setup_status = get_module_setup_status(workspace.settings, module_id)
                return ServiceResult.success({
                    "message": "Module already enabled",
                    "module_id": module_id,
                    "setup_status": setup_status
                })

            # Add module to enabled list
            enabled_modules.append(module_id)
            workspace.settings['iq_modules'] = enabled_modules

            # Initialize module configuration if it has setup requirements
            if module_id in MODULE_SETUP_REQUIREMENTS:
                if 'module_configs' not in workspace.settings:
                    workspace.settings['module_configs'] = {}

                workspace.settings['module_configs'][module_id] = {}
                for step in MODULE_SETUP_REQUIREMENTS[module_id]:
                    workspace.settings['module_configs'][module_id][step['id']] = {
                        'status': SetupStepStatus.NOT_STARTED,
                        'created_at': datetime.now(timezone.utc).isoformat(),
                        'created_by': str(current_user_id) if current_user_id else None
                    }

            # Update workspace
            workspace.updated_by = current_user_id
            await self.session.commit()

            logger.info(f"Module '{module_id}' enabled successfully for workspace {workspace_id}")

            # Return setup status
            setup_status = get_module_setup_status(workspace.settings, module_id)
            return ServiceResult.success({
                "message": "Module enabled successfully",
                "module_id": module_id,
                "setup_status": setup_status
            })

        except Exception as e:
            logger.error(f"Error enabling module '{module_id}' for workspace {workspace_id}: {e}")
            await self.session.rollback()
            return ServiceResult.error(str(e))

    async def disable_module(
        self,
        workspace_id: UUID,
        module_id: str,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Disable an IQ module for a workspace.

        Args:
            workspace_id: Workspace to disable module for
            module_id: Module ID to disable
            current_user_id: User performing the action

        Returns:
            ServiceResult with success status
        """
        logger.info(f"Disabling module '{module_id}' for workspace {workspace_id}")

        try:
            # Get workspace
            workspace = await self._workspace_repo.get_by_id(workspace_id)
            if not workspace:
                return ServiceResult.error(f"Workspace {workspace_id} not found")

            # Check if module is enabled
            enabled_modules = workspace.settings.get('iq_modules', [])
            if module_id not in enabled_modules:
                return ServiceResult.success({
                    "message": "Module not enabled",
                    "module_id": module_id
                })

            # Remove module from enabled list
            enabled_modules.remove(module_id)
            workspace.settings['iq_modules'] = enabled_modules

            # Note: We keep the module_configs to preserve setup data
            # in case the module is re-enabled later

            # Update workspace
            workspace.updated_by = current_user_id
            await self.session.commit()

            logger.info(f"Module '{module_id}' disabled successfully for workspace {workspace_id}")

            return ServiceResult.success({
                "message": "Module disabled successfully",
                "module_id": module_id
            })

        except Exception as e:
            logger.error(f"Error disabling module '{module_id}' for workspace {workspace_id}: {e}")
            await self.session.rollback()
            return ServiceResult.error(str(e))

    async def update_module_setup(
        self,
        workspace_id: UUID,
        module_id: str,
        step_id: str,
        config_data: Dict[str, Any],
        status: str = SetupStepStatus.COMPLETED,
        current_user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Update module setup configuration for a specific step.

        Args:
            workspace_id: Workspace ID
            module_id: Module ID (e.g., 'capex')
            step_id: Setup step ID (e.g., 'approval_workflow')
            config_data: Configuration data for the step
            status: Step status (not_started, in_progress, completed, skipped)
            current_user_id: User performing the action

        Returns:
            ServiceResult with updated setup status
        """
        logger.info(f"Updating module setup for {module_id}/{step_id} in workspace {workspace_id}")

        try:
            # Get workspace
            workspace = await self._workspace_repo.get_by_id(workspace_id)
            if not workspace:
                return ServiceResult.error(f"Workspace {workspace_id} not found")

            # Verify module is enabled
            enabled_modules = workspace.settings.get('iq_modules', [])
            if module_id not in enabled_modules:
                return ServiceResult.error(f"Module '{module_id}' is not enabled for this workspace")

            # Verify step exists in requirements
            if module_id not in MODULE_SETUP_REQUIREMENTS:
                return ServiceResult.error(f"Module '{module_id}' has no setup requirements")

            step_exists = any(step['id'] == step_id for step in MODULE_SETUP_REQUIREMENTS[module_id])
            if not step_exists:
                return ServiceResult.error(f"Setup step '{step_id}' not found for module '{module_id}'")

            # Initialize module config if needed
            if 'module_configs' not in workspace.settings:
                workspace.settings['module_configs'] = {}

            if module_id not in workspace.settings['module_configs']:
                workspace.settings['module_configs'][module_id] = {}

            # Update step configuration
            workspace.settings['module_configs'][module_id][step_id] = {
                'status': status,
                **config_data,
                'updated_at': datetime.now(timezone.utc).isoformat(),
                'updated_by': str(current_user_id) if current_user_id else None
            }

            # Validate configuration
            validation = validate_module_config(module_id, workspace.settings['module_configs'][module_id])
            if not validation['valid']:
                return ServiceResult.error(
                    "Configuration validation failed",
                    data={"errors": validation['errors'], "warnings": validation['warnings']}
                )

            # Update workspace
            workspace.updated_by = current_user_id
            await self.session.commit()

            logger.info(f"Module setup updated for {module_id}/{step_id} in workspace {workspace_id}")

            # Return updated setup status
            setup_status = get_module_setup_status(workspace.settings, module_id)
            return ServiceResult.success({
                "message": "Setup configuration updated",
                "module_id": module_id,
                "step_id": step_id,
                "setup_status": setup_status,
                "warnings": validation.get('warnings', [])
            })

        except Exception as e:
            logger.error(f"Error updating module setup: {e}")
            await self.session.rollback()
            return ServiceResult.error(str(e))

    async def get_module_setup_status(
        self,
        workspace_id: UUID,
        module_id: str
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get the setup status for a specific module in a workspace.

        Args:
            workspace_id: Workspace ID
            module_id: Module ID

        Returns:
            ServiceResult with setup status
        """
        logger.info(f"Getting setup status for module '{module_id}' in workspace {workspace_id}")

        try:
            # Get workspace
            workspace = await self._workspace_repo.get_by_id(workspace_id)
            if not workspace:
                return ServiceResult.error(f"Workspace {workspace_id} not found")

            # Check if module is enabled
            enabled_modules = workspace.settings.get('iq_modules', [])
            if module_id not in enabled_modules:
                return ServiceResult.success({
                    "module_id": module_id,
                    "enabled": False,
                    "setup_status": None
                })

            # Get setup status
            setup_status = get_module_setup_status(workspace.settings, module_id)

            return ServiceResult.success({
                "module_id": module_id,
                "enabled": True,
                "setup_status": setup_status
            })

        except Exception as e:
            logger.error(f"Error getting module setup status: {e}")
            return ServiceResult.error(str(e))

    async def list_enabled_modules(
        self,
        workspace_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List all enabled modules for a workspace with their setup status.

        Args:
            workspace_id: Workspace ID

        Returns:
            ServiceResult with list of enabled modules and their status
        """
        logger.info(f"Listing enabled modules for workspace {workspace_id}")

        try:
            # Get workspace
            workspace = await self._workspace_repo.get_by_id(workspace_id)
            if not workspace:
                return ServiceResult.error(f"Workspace {workspace_id} not found")

            # Get enabled modules
            enabled_modules = workspace.settings.get('iq_modules', [])

            # Build response with setup status for each module
            modules_with_status = []
            for module_id in enabled_modules:
                module = get_module_by_id(module_id)
                if module:
                    setup_status = get_module_setup_status(workspace.settings, module_id)
                    modules_with_status.append({
                        "id": module_id,
                        "name": module['name'],
                        "description": module['description'],
                        "setup_status": setup_status
                    })

            return ServiceResult.success({
                "workspace_id": str(workspace_id),
                "modules": modules_with_status,
                "total": len(modules_with_status)
            })

        except Exception as e:
            logger.error(f"Error listing enabled modules: {e}")
            return ServiceResult.error(str(e))