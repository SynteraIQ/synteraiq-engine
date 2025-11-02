"""
React Flow Workflow Service

Service for managing workflows created from React Flow visual builder.
Handles transformation, validation, and storage of React Flow workflows.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from core_platform.entities.workflow import WorkflowDefinition, WorkflowRun
from core_platform.repositories import WorkflowDefinitionRepository, WorkflowRunRepository
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.exceptions.workflow_exceptions import (
    WorkflowNotFoundException,
    WorkflowValidationException
)
from core_platform.utils.logging import get_logger

# Import our transformer
from flow.utils.react_flow_transformer import ReactFlowTransformer, transform_react_flow
from flow.core.models import WorkflowDefinition as WorkflowDefModel

logger = get_logger(__name__)


class ReactFlowWorkflowService:
    """
    Service for managing React Flow workflows.

    Responsibilities:
    - Transform React Flow JSON to executable format
    - Store both UI and executable definitions
    - Validate workflow structure
    - Manage workflow definitions
    """

    def __init__(self, session: AsyncSession):
        """Initialize visual workflow service."""
        self.session = session
        self.definition_repository = WorkflowDefinitionRepository(session)
        self.run_repository = WorkflowRunRepository(session)
        self.transformer = ReactFlowTransformer()

    async def create_visual_workflow(
        self,
        name: str,
        react_flow_data: Dict[str, Any],
        workspace_id: UUID,
        account_id: UUID,
        workflow_type: str = "visual_approval",
        description: Optional[str] = None,
        created_by: Optional[UUID] = None,
        is_draft: bool = False
    ) -> ServiceResult[WorkflowDefinition]:
        """
        Create a new visual workflow from React Flow JSON.

        Args:
            name: Workflow name
            react_flow_data: Complete React Flow JSON (nodes, edges, viewport)
            workspace_id: Workspace ID
            account_id: Account ID
            workflow_type: Type of workflow
            description: Optional description
            created_by: User who created the workflow
            is_draft: If True, creates as inactive draft (default: False)

        Returns:
            ServiceResult with created WorkflowDefinition
        """
        try:
            logger.info(
                f"Creating visual workflow {'(draft)' if is_draft else '(published)'}",
                extra={
                    "workflow_name": name,
                    "workspace_id": str(workspace_id),
                    "account_id": str(account_id),
                    "is_draft": is_draft
                }
            )

            # Step 1: Validate React Flow structure
            validation_result = self._validate_react_flow(react_flow_data)
            if not validation_result["is_valid"]:
                return ServiceResult.error_result(
                    message="Invalid React Flow structure",
                    errors=validation_result["errors"],
                    metadata={"validation_errors": validation_result["errors"]}
                )

            # Step 2: Transform React Flow to executable format
            try:
                workflow_def_model = transform_react_flow(react_flow_data)
            except ValueError as e:
                return ServiceResult.error_result(
                    message="Failed to transform React Flow",
                    errors=[str(e)],
                    metadata={"transformation_error": str(e)}
                )

            # Step 3: Convert to dictionary for storage
            executable_definition = workflow_def_model.to_dict()

            # Step 4: Create entity
            workflow_entity = WorkflowDefinition(
                account_id=account_id,
                workspace_id=workspace_id,
                name=name,
                description=description or react_flow_data.get("description", ""),
                workflow_type=workflow_type,
                workflow_flavor="visual",  # Mark as visual workflow
                definition=executable_definition,  # Executable format
                ui_definition=react_flow_data.get("react_flow", react_flow_data),  # UI format
                settings={
                    "created_from": "react_flow",
                    "node_count": len(react_flow_data.get("react_flow", {}).get("nodes", [])),
                    "edge_count": len(react_flow_data.get("react_flow", {}).get("edges", [])),
                    "is_draft": is_draft  # Track draft status in settings
                },
                is_active=not is_draft,  # Drafts are inactive, published workflows are active
                created_by=created_by,
                updated_by=created_by
            )

            # Step 5: Save to database
            created_workflow = await self.definition_repository.create_entity(workflow_entity)

            logger.info(
                f"Visual workflow created successfully",
                extra={
                    "workflow_id": str(created_workflow.id),
                    "workflow_name": name,
                    "node_count": workflow_entity.settings["node_count"]
                }
            )

            return ServiceResult.success_result(
                message=f"Visual workflow '{name}' created successfully",
                data=created_workflow,
                metadata={
                    "workflow_id": str(created_workflow.id),
                    "workflow_flavor": "visual",
                    "node_count": workflow_entity.settings["node_count"],
                    "step_groups": len(executable_definition["step_groups"])
                }
            )

        except Exception as e:
            logger.error(
                f"Error creating visual workflow: {str(e)}",
                extra={"workflow_name": name},
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to create visual workflow",
                errors=[str(e)],
                metadata={"exception_type": type(e).__name__}
            )

    async def get_visual_workflow(
        self,
        workflow_id: UUID,
        include_ui: bool = True
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get visual workflow by ID.

        Args:
            workflow_id: Workflow definition ID
            include_ui: Whether to include UI definition

        Returns:
            ServiceResult with workflow data
        """
        try:
            workflow = await self.definition_repository.get_by_id(workflow_id)

            if not workflow:
                return ServiceResult.error_result(
                    message=f"Workflow not found: {workflow_id}",
                    errors=["Workflow does not exist"]
                )

            # Build response
            response_data = {
                "id": str(workflow.id),
                "name": workflow.name,
                "description": workflow.description,
                "workflow_type": workflow.workflow_type,
                "workflow_flavor": workflow.workflow_flavor,
                "is_active": workflow.is_active,
                "definition": workflow.definition,
                "settings": workflow.settings,
                "created_at": workflow.created_at.isoformat() if workflow.created_at else None,
                "updated_at": workflow.updated_at.isoformat() if workflow.updated_at else None
            }

            # Include UI definition if requested
            ui_def = workflow.ui_definition  # type: ignore
            if include_ui and ui_def is not None:
                response_data["ui_definition"] = ui_def

            return ServiceResult.success_result(
                message="Workflow retrieved successfully",
                data=response_data,
                metadata={"workflow_id": str(workflow_id)}
            )

        except Exception as e:
            logger.error(f"Error retrieving workflow: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workflow",
                errors=[str(e)]
            )

    async def update_visual_workflow(
        self,
        workflow_id: UUID,
        react_flow_data: Dict[str, Any],
        updated_by: Optional[UUID] = None,
        is_draft: bool = False
    ) -> ServiceResult[WorkflowDefinition]:
        """
        Update visual workflow with new React Flow JSON.

        Args:
            workflow_id: Workflow definition ID
            react_flow_data: Updated React Flow JSON
            updated_by: User who updated the workflow
            is_draft: If True, keeps workflow as inactive draft (default: False)

        Returns:
            ServiceResult with updated WorkflowDefinition
        """
        try:
            # Get existing workflow
            workflow = await self.definition_repository.get_by_id(workflow_id)

            if not workflow:
                return ServiceResult.error_result(
                    message=f"Workflow not found: {workflow_id}",
                    errors=["Workflow does not exist"]
                )

            # Business Rule: Check if workflow can be updated
            # Active workflows can only be updated if we're keeping them as drafts
            # or explicitly making them inactive
            if workflow.is_active and not is_draft:
                logger.warning(
                    f"Attempt to update active workflow blocked",
                    extra={
                        "workflow_id": str(workflow_id),
                        "workflow_name": workflow.name,
                        "is_active": True,
                        "is_draft": is_draft
                    }
                )
                return ServiceResult.error_result(
                    message="Cannot update active workflow",
                    errors=[
                        "Active workflows cannot be modified directly",
                        "Either save as draft or deactivate the workflow first"
                    ],
                    metadata={
                        "workflow_id": str(workflow_id),
                        "is_active": True,
                        "workflow_name": workflow.name
                    }
                )

            # Validate new React Flow structure
            validation_result = self._validate_react_flow(react_flow_data)
            if not validation_result["is_valid"]:
                return ServiceResult.error_result(
                    message="Invalid React Flow structure",
                    errors=validation_result["errors"]
                )

            # Transform to executable format
            try:
                workflow_def_model = transform_react_flow(react_flow_data)
                executable_definition = workflow_def_model.to_dict()
            except ValueError as e:
                return ServiceResult.error_result(
                    message="Failed to transform React Flow",
                    errors=[str(e)]
                )

            # Update using repository method
            current_settings: Dict[str, Any] = {}
            if workflow.settings:  # type: ignore
                current_settings = dict(workflow.settings)  # type: ignore
            current_settings["node_count"] = len(react_flow_data.get("react_flow", {}).get("nodes", []))
            current_settings["edge_count"] = len(react_flow_data.get("react_flow", {}).get("edges", []))
            current_settings["last_updated"] = datetime.utcnow().isoformat()
            current_settings["is_draft"] = is_draft  # Track draft status

            updated_workflow = await self.definition_repository.update_definition(
                definition_id=workflow_id,
                definition_data=executable_definition,
                updated_by=updated_by,
                ui_definition=react_flow_data.get("react_flow", react_flow_data),
                settings=current_settings,
                is_active=not is_draft  # Drafts are inactive, published workflows are active
            )

            logger.info(
                f"Visual workflow updated successfully {'(draft)' if is_draft else '(published)'}",
                extra={
                    "workflow_id": str(workflow_id),
                    "is_draft": is_draft
                }
            )

            return ServiceResult.success_result(
                message="Visual workflow updated successfully",
                data=updated_workflow,
                metadata={"workflow_id": str(workflow_id)}
            )

        except Exception as e:
            logger.error(f"Error updating workflow: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update workflow",
                errors=[str(e)]
            )

    async def list_visual_workflows(
        self,
        workspace_id: Optional[UUID],
        include_inactive: bool = False
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        List all visual workflows in a workspace.

        Args:
            workspace_id: Workspace ID (can be None for POC)
            include_inactive: Whether to include inactive workflows

        Returns:
            ServiceResult with list of workflows
        """
        try:
            # Build query with optional workspace filter
            filters = [WorkflowDefinition.workflow_flavor == 'visual']
            if workspace_id is not None:
                filters.append(WorkflowDefinition.workspace_id == workspace_id)

            query = select(WorkflowDefinition).where(and_(*filters))

            if not include_inactive:
                query = query.where(WorkflowDefinition.is_active == True)

            result = await self.session.execute(query)
            workflows = result.scalars().all()

            # Convert to response format
            workflow_list = [
                {
                    "id": str(w.id),
                    "name": w.name,
                    "description": w.description,
                    "workflow_type": w.workflow_type,
                    "is_active": w.is_active,
                    "node_count": w.settings.get("node_count", 0),
                    "created_at": w.created_at.isoformat() if w.created_at else None,
                    "updated_at": w.updated_at.isoformat() if w.updated_at else None
                }
                for w in workflows
            ]

            return ServiceResult.success_result(
                message=f"Found {len(workflow_list)} visual workflows",
                data=workflow_list,
                metadata={
                    "workspace_id": str(workspace_id),
                    "count": len(workflow_list)
                }
            )

        except Exception as e:
            logger.error(f"Error listing workflows: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list workflows",
                errors=[str(e)]
            )

    async def validate_visual_workflow(
        self,
        react_flow_data: Dict[str, Any]
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Validate React Flow JSON without saving.

        Args:
            react_flow_data: React Flow JSON to validate

        Returns:
            ServiceResult with validation results
        """
        try:
            # Validate structure
            validation_result = self._validate_react_flow(react_flow_data)

            if not validation_result["is_valid"]:
                return ServiceResult.error_result(
                    message="Validation failed",
                    errors=validation_result["errors"],
                    metadata=validation_result
                )

            # Try transformation
            try:
                workflow_def_model = transform_react_flow(react_flow_data)
                summary = self.transformer.get_graph_summary()

                return ServiceResult.success_result(
                    message="Validation successful",
                    data={
                        "is_valid": True,
                        "summary": summary,
                        "step_groups": len(workflow_def_model.step_groups),
                        "total_steps": len(workflow_def_model.get_all_steps())
                    },
                    metadata=summary
                )
            except ValueError as e:
                return ServiceResult.error_result(
                    message="Transformation validation failed",
                    errors=[str(e)],
                    metadata={"transformation_error": str(e)}
                )

        except Exception as e:
            logger.error(f"Error validating workflow: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Validation error",
                errors=[str(e)]
            )

    def _validate_react_flow(self, react_flow_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate React Flow JSON structure.

        Args:
            react_flow_data: React Flow JSON

        Returns:
            Dictionary with validation results
        """
        errors = []

        # Check top-level structure
        if "react_flow" not in react_flow_data and "nodes" not in react_flow_data:
            errors.append("Missing 'react_flow' or 'nodes' in data")
            return {"is_valid": False, "errors": errors}

        # Extract React Flow structure
        rf_json = react_flow_data.get("react_flow", react_flow_data)

        # Validate nodes
        if "nodes" not in rf_json:
            errors.append("Missing 'nodes' array")
        elif not isinstance(rf_json["nodes"], list):
            errors.append("'nodes' must be an array")
        elif len(rf_json["nodes"]) == 0:
            errors.append("Workflow must have at least one node")
        else:
            # Validate each node
            for i, node in enumerate(rf_json["nodes"]):
                if "id" not in node:
                    errors.append(f"Node {i} missing 'id'")
                if "type" not in node:
                    errors.append(f"Node {i} missing 'type'")
                if "data" not in node:
                    errors.append(f"Node {i} missing 'data'")

        # Validate edges
        if "edges" not in rf_json:
            errors.append("Missing 'edges' array")
        elif not isinstance(rf_json["edges"], list):
            errors.append("'edges' must be an array")
        else:
            # Validate each edge
            for i, edge in enumerate(rf_json["edges"]):
                if "source" not in edge:
                    errors.append(f"Edge {i} missing 'source'")
                if "target" not in edge:
                    errors.append(f"Edge {i} missing 'target'")

        return {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "node_count": len(rf_json.get("nodes", [])),
            "edge_count": len(rf_json.get("edges", []))
        }

    # ========================================
    # Additional Methods (from WorkflowBuilderService)
    # ========================================

    async def get_latest_workflow_by_type(
        self,
        workspace_id: UUID,
        account_id: UUID,
        workflow_type: str
    ) -> ServiceResult[WorkflowDefinition]:
        """
        Get the latest active workflow definition by type.

        Returns the most recently updated active workflow of the specified type.
        If no active workflow exists, returns the latest inactive workflow.

        Args:
            workspace_id: Workspace ID
            account_id: Account ID
            workflow_type: Type of workflow (e.g., 'capex_approval')

        Returns:
            ServiceResult with WorkflowDefinition entity
        """
        try:
            # Query for latest active workflow
            stmt = select(WorkflowDefinition).where(
                and_(
                    WorkflowDefinition.workspace_id == workspace_id,
                    WorkflowDefinition.account_id == str(account_id),
                    WorkflowDefinition.workflow_type == workflow_type,
                    WorkflowDefinition.is_active == True
                )
            ).order_by(WorkflowDefinition.updated_at.desc()).limit(1)

            result = await self.session.execute(stmt)
            workflow = result.scalar_one_or_none()

            if workflow:
                return ServiceResult.success_result(
                    message=f"Found latest workflow of type {workflow_type}",
                    data=workflow
                )

            # If no active workflow, try inactive
            stmt = select(WorkflowDefinition).where(
                and_(
                    WorkflowDefinition.workspace_id == workspace_id,
                    WorkflowDefinition.account_id == str(account_id),
                    WorkflowDefinition.workflow_type == workflow_type
                )
            ).order_by(WorkflowDefinition.updated_at.desc()).limit(1)

            result = await self.session.execute(stmt)
            workflow = result.scalar_one_or_none()

            if not workflow:
                return ServiceResult.error_result(
                    message=f"No workflow found for type {workflow_type}",
                    errors=["WORKFLOW_NOT_FOUND"]
                )

            return ServiceResult.success_result(
                message=f"Found latest workflow of type {workflow_type} (inactive)",
                data=workflow
            )

        except Exception as e:
            logger.error(f"Error getting latest workflow: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get latest workflow",
                errors=[str(e)]
            )

    async def get_agent_types(
        self,
        workspace_id: Optional[UUID] = None,
        domain: Optional[str] = None
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get available agent types from the agent registry.

        Returns agent configurations for the workflow builder UI.

        Args:
            workspace_id: Optional workspace ID for custom agents
            domain: Optional domain filter (e.g., 'finance', 'hr')

        Returns:
            ServiceResult with list of agent type configurations
        """
        try:
            from flow.agents.registry import get_all_agent_types

            # Get all registered agent types
            agent_types = get_all_agent_types(domain=domain)

            # Format for frontend
            formatted_agents = []
            for agent_type in agent_types:
                formatted_agents.append({
                    "id": agent_type.get("id"),
                    "name": agent_type.get("name"),
                    "description": agent_type.get("description"),
                    "domain": agent_type.get("domain"),
                    "category": agent_type.get("category"),
                    "inputs": agent_type.get("inputs", []),
                    "outputs": agent_type.get("outputs", []),
                    "icon": agent_type.get("icon"),
                    "color": agent_type.get("color")
                })

            return ServiceResult.success_result(
                message=f"Found {len(formatted_agents)} agent types",
                data=formatted_agents
            )

        except Exception as e:
            logger.error(f"Error getting agent types: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get agent types",
                errors=[str(e)]
            )

    async def validate_workflow_structure(
        self,
        react_flow_data: Dict[str, Any],
        workflow_name: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Validate React Flow JSON structure without saving.

        Alias for validate_visual_workflow() to maintain compatibility
        with WorkflowBuilderService API.

        Args:
            react_flow_data: React Flow JSON to validate
            workflow_name: Optional workflow name for context

        Returns:
            ServiceResult with validation results
        """
        return await self.validate_visual_workflow(react_flow_data)

    async def get_workflow_by_id(
        self,
        workflow_id: UUID
    ) -> ServiceResult[WorkflowDefinition]:
        """
        Get a specific workflow definition by ID.

        Alias for get_visual_workflow() to maintain compatibility
        with WorkflowBuilderService API.

        Args:
            workflow_id: Workflow definition ID

        Returns:
            ServiceResult with WorkflowDefinition entity
        """
        return await self.get_visual_workflow(workflow_id)

    async def build_and_save_workflow(
        self,
        name: str,
        react_flow_data: Dict[str, Any],
        workspace_id: UUID,
        account_id: UUID,
        workflow_type: str = "visual_approval",
        description: Optional[str] = None,
        created_by: Optional[UUID] = None,
        include_warnings: bool = True
    ) -> ServiceResult[WorkflowDefinition]:
        """
        Transform React Flow JSON and save as workflow definition.

        Alias for create_visual_workflow() to maintain compatibility
        with WorkflowBuilderService API.

        Args:
            name: Workflow name
            react_flow_data: React Flow JSON (nodes, edges, viewport)
            workspace_id: Workspace ID
            account_id: Account ID
            workflow_type: Type of workflow
            description: Optional description
            created_by: User creating the workflow
            include_warnings: Include warnings in response

        Returns:
            ServiceResult with created WorkflowDefinition
        """
        return await self.create_visual_workflow(
            name=name,
            react_flow_data=react_flow_data,
            workspace_id=workspace_id,
            account_id=account_id,
            workflow_type=workflow_type,
            description=description,
            created_by=created_by,
            is_draft=False
        )

    async def update_workflow_from_builder(
        self,
        workflow_id: UUID,
        react_flow_data: Dict[str, Any],
        updated_by: Optional[UUID] = None,
        include_warnings: bool = True
    ) -> ServiceResult[WorkflowDefinition]:
        """
        Update workflow from builder.

        Alias for update_visual_workflow() to maintain compatibility
        with WorkflowBuilderService API.

        Args:
            workflow_id: Workflow ID to update
            react_flow_data: New React Flow JSON
            updated_by: User updating the workflow
            include_warnings: Include warnings in response

        Returns:
            ServiceResult with updated WorkflowDefinition
        """
        return await self.update_visual_workflow(
            workflow_id=workflow_id,
            react_flow_data=react_flow_data,
            updated_by=updated_by
        )

