"""
Workflow Builder Service

Service for transforming React Flow visual workflows to executable format.
Uses the new type-safe transformation pipeline.

This service:
- Transforms React Flow JSON to executable WorkflowDefinition
- Validates workflow structure and business rules
- Stores both UI and executable formats
- Provides comprehensive error reporting
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow import WorkflowDefinition
from core_platform.repositories import WorkflowDefinitionRepository
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.services.base_service import BaseService
from core_platform.utils.logging import get_logger

# Import new type-safe transformer
from flow.builder.transformer import TransformationOrchestrator, PipelineResult

logger = get_logger(__name__)


class WorkflowBuilderService(BaseService):
    """
    Service for building workflows from React Flow JSON.
    
    Uses the new type-safe transformation pipeline with:
    - Pydantic validation
    - Comprehensive error reporting
    - Business rule validation
    - Performance tracking
    
    Responsibilities:
    - Transform React Flow → WorkflowDefinition
    - Validate structure and business rules
    - Store both UI and executable formats
    - Provide detailed error messages
    """
    
    def __init__(self, session: AsyncSession):
        """Initialize workflow builder service."""
        super().__init__(session)
        self.definition_repository = WorkflowDefinitionRepository(session)
        self.orchestrator = TransformationOrchestrator()
    
    def get_service_name(self) -> str:
        """Return service name for logging"""
        return "WorkflowBuilderService"
    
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
        
        This is the main method for creating workflows from the visual builder.
        
        Args:
            name: Workflow name
            react_flow_data: React Flow JSON (nodes, edges, viewport)
            workspace_id: Workspace ID
            account_id: Account ID
            workflow_type: Type of workflow (default: visual_approval)
            description: Optional description
            created_by: User who created the workflow
            include_warnings: Include warnings in validation
            
        Returns:
            ServiceResult with created WorkflowDefinition or errors
            
        Example:
            service = WorkflowBuilderService(session)
            result = await service.build_and_save_workflow(
                name="CapEx Approval Flow",
                react_flow_data={
                    "nodes": [...],
                    "edges": [...]
                },
                workspace_id=workspace_id,
                account_id=account_id,
                created_by=user_id
            )
            
            if result.success:
                workflow = result.data
                print(f"Created workflow: {workflow.id}")
            else:
                print(f"Errors: {result.errors}")
        """
        try:
            logger.info(
                f"Building workflow from React Flow",
                extra={
                    "workflow_name": name,
                    "workspace_id": str(workspace_id),
                    "account_id": str(account_id)
                }
            )
            
            # Extract React Flow JSON (handle both formats)
            rf_json = react_flow_data.get("react_flow", react_flow_data)
            
            # STEP 1: Transform using orchestrator
            transformation_result = self.orchestrator.transform(
                json_data=rf_json,
                workflow_name=name,
                validate=True,
                include_warnings=include_warnings
            )
            
            # Check if transformation succeeded
            if not transformation_result.success:
                logger.warning(
                    f"Workflow transformation failed",
                    extra={
                        "workflow_name": name,
                        "error_count": transformation_result.error_count,
                        "failed_stage": transformation_result.failed_stage
                    }
                )
                
                return ServiceResult.error_result(
                    message=f"Workflow transformation failed at {transformation_result.failed_stage} stage",
                    errors=transformation_result.errors,
                    metadata={
                        "failed_stage": transformation_result.failed_stage,
                        "error_count": transformation_result.error_count,
                        "warning_count": transformation_result.warning_count,
                        "duration_ms": transformation_result.duration_ms
                    }
                )
            
            # Get transformed workflow
            workflow_def_model = transformation_result.workflow
            if not workflow_def_model:
                return ServiceResult.error_result(
                    message="Transformation succeeded but workflow is None",
                    errors=["Internal error: workflow is None after successful transformation"]
                )
            
            logger.info(
                f"Transformation succeeded",
                extra={
                    "workflow_name": name,
                    "step_count": transformation_result.step_count,
                    "group_count": transformation_result.group_count,
                    "duration_ms": transformation_result.duration_ms
                }
            )
            
            # STEP 2: Convert to dictionary for storage
            executable_definition = workflow_def_model.to_dict()
            
            # STEP 3: Create workflow entity
            workflow_entity = WorkflowDefinition(
                account_id=account_id,
                workspace_id=workspace_id,
                name=name,
                description=description or "",
                workflow_type=workflow_type,
                workflow_flavor="visual",  # Mark as visual workflow
                definition=executable_definition,  # Executable format
                ui_definition=rf_json,  # Original React Flow JSON
                settings={
                    "created_from": "workflow_builder",
                    "transformer_version": "v2",  # New transformer
                    "node_count": len(rf_json.get("nodes", [])),
                    "edge_count": len(rf_json.get("edges", [])),
                    "step_count": transformation_result.step_count,
                    "group_count": transformation_result.group_count,
                    "transformation_duration_ms": transformation_result.duration_ms,
                    "warnings": transformation_result.warnings
                },
                is_active=True,
                created_by=created_by,
                updated_by=created_by
            )
            
            # STEP 4: Save to database
            created_workflow = await self.definition_repository.create_entity(workflow_entity)
            
            logger.info(
                f"Workflow created successfully",
                extra={
                    "workflow_id": str(created_workflow.id),
                    "workflow_name": name,
                    "step_count": transformation_result.step_count,
                    "group_count": transformation_result.group_count
                }
            )
            
            return ServiceResult.success_result(
                message=f"Workflow '{name}' created successfully",
                data=created_workflow,
                metadata={
                    "workflow_id": str(created_workflow.id),
                    "workflow_flavor": "visual",
                    "step_count": transformation_result.step_count,
                    "group_count": transformation_result.group_count,
                    "node_count": len(rf_json.get("nodes", [])),
                    "transformation_duration_ms": transformation_result.duration_ms,
                    "warnings": transformation_result.warnings,
                    "summary": transformation_result.summary
                }
            )
            
        except Exception as e:
            logger.error(
                f"Error building workflow: {str(e)}",
                extra={"workflow_name": name},
                exc_info=True
            )
            return ServiceResult.error_result(
                message="Failed to build workflow",
                errors=[str(e)],
                metadata={"exception_type": type(e).__name__}
            )
    
    async def update_workflow_from_builder(
        self,
        workflow_id: UUID,
        react_flow_data: Dict[str, Any],
        updated_by: Optional[UUID] = None,
        include_warnings: bool = True
    ) -> ServiceResult[WorkflowDefinition]:
        """
        Update existing workflow with new React Flow JSON.
        
        Args:
            workflow_id: Workflow definition ID
            react_flow_data: Updated React Flow JSON
            updated_by: User who updated the workflow
            include_warnings: Include warnings in validation
            
        Returns:
            ServiceResult with updated WorkflowDefinition or errors
        """
        try:
            # Get existing workflow
            workflow = await self.definition_repository.get_by_id(workflow_id)
            
            if not workflow:
                return ServiceResult.error_result(
                    message=f"Workflow not found: {workflow_id}",
                    errors=["Workflow does not exist"]
                )
            
            logger.info(
                f"Updating workflow from React Flow",
                extra={"workflow_id": str(workflow_id), "workflow_name": workflow.name}
            )
            
            # Extract React Flow JSON
            rf_json = react_flow_data.get("react_flow", react_flow_data)
            
            # Transform using orchestrator
            transformation_result = self.orchestrator.transform(
                json_data=rf_json,
                workflow_name=str(workflow.name),
                validate=True,
                include_warnings=include_warnings
            )
            
            if not transformation_result.success:
                return ServiceResult.error_result(
                    message=f"Workflow transformation failed at {transformation_result.failed_stage} stage",
                    errors=transformation_result.errors,
                    metadata={
                        "failed_stage": transformation_result.failed_stage,
                        "error_count": transformation_result.error_count
                    }
                )
            
            workflow_def_model = transformation_result.workflow
            if not workflow_def_model:
                return ServiceResult.error_result(
                    message="Transformation succeeded but workflow is None",
                    errors=["Internal error"]
                )
            
            # Convert to dictionary
            executable_definition = workflow_def_model.to_dict()
            
            # Update settings
            current_settings: Dict[str, Any] = {}
            if workflow.settings:  # type: ignore
                current_settings = dict(workflow.settings)  # type: ignore
            
            current_settings.update({
                "node_count": len(rf_json.get("nodes", [])),
                "edge_count": len(rf_json.get("edges", [])),
                "step_count": transformation_result.step_count,
                "group_count": transformation_result.group_count,
                "transformation_duration_ms": transformation_result.duration_ms,
                "warnings": transformation_result.warnings,
                "last_updated": datetime.utcnow().isoformat()
            })
            
            # Update using repository
            updated_workflow = await self.definition_repository.update_definition(
                definition_id=workflow_id,
                definition_data=executable_definition,
                updated_by=updated_by,
                ui_definition=rf_json,
                settings=current_settings
            )
            
            logger.info(
                f"Workflow updated successfully",
                extra={"workflow_id": str(workflow_id)}
            )
            
            return ServiceResult.success_result(
                message="Workflow updated successfully",
                data=updated_workflow,
                metadata={
                    "workflow_id": str(workflow_id),
                    "step_count": transformation_result.step_count,
                    "warnings": transformation_result.warnings
                }
            )
            
        except Exception as e:
            logger.error(f"Error updating workflow: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update workflow",
                errors=[str(e)]
            )
    
    async def validate_workflow_structure(
        self,
        react_flow_data: Dict[str, Any],
        workflow_name: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Validate React Flow JSON without saving.
        
        Useful for:
        - Real-time validation in the builder UI
        - Pre-submission checks
        - Testing workflow structures
        
        Args:
            react_flow_data: React Flow JSON to validate
            workflow_name: Optional workflow name for context
            
        Returns:
            ServiceResult with validation results
        """
        try:
            rf_json = react_flow_data.get("react_flow", react_flow_data)
            
            # Transform with validation
            transformation_result = self.orchestrator.transform(
                json_data=rf_json,
                workflow_name=workflow_name or "Validation Test",
                validate=True,
                include_warnings=True
            )
            
            if not transformation_result.success:
                return ServiceResult.error_result(
                    message=f"Validation failed at {transformation_result.failed_stage} stage",
                    errors=transformation_result.errors,
                    metadata={
                        "is_valid": False,
                        "failed_stage": transformation_result.failed_stage,
                        "error_count": transformation_result.error_count,
                        "warning_count": transformation_result.warning_count,
                        "duration_ms": transformation_result.duration_ms
                    }
                )
            
            # Validation succeeded
            return ServiceResult.success_result(
                message="Validation successful",
                data={
                    "is_valid": True,
                    "step_count": transformation_result.step_count,
                    "group_count": transformation_result.group_count,
                    "warnings": transformation_result.warnings,
                    "summary": transformation_result.summary,
                    "node_count": len(rf_json.get("nodes", [])),
                    "edge_count": len(rf_json.get("edges", []))
                },
                metadata={
                    "duration_ms": transformation_result.duration_ms,
                    "warning_count": transformation_result.warning_count
                }
            )
            
        except Exception as e:
            logger.error(f"Error validating workflow: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Validation error",
                errors=[str(e)],
                metadata={"is_valid": False}
            )
    
    async def get_transformation_summary(
        self,
        react_flow_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Get summary of what the transformation would produce.
        
        This is a lightweight method for previewing transformation results.
        
        Args:
            react_flow_data: React Flow JSON
            
        Returns:
            Dictionary with transformation summary
        """
        try:
            rf_json = react_flow_data.get("react_flow", react_flow_data)
            
            result = self.orchestrator.transform_and_summarize(
                json_data=rf_json,
                workflow_name="Preview"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Error getting transformation summary: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }
    
    # ============================================================================
    # Workflow Retrieval Methods
    # ============================================================================
    
    async def get_workflow_by_id(
        self,
        workflow_id: UUID
    ) -> ServiceResult[WorkflowDefinition]:
        """
        Get a specific workflow definition by ID.
        
        Returns both the executable definition and React Flow JSON (ui_definition).
        
        Args:
            workflow_id: Workflow definition ID
            
        Returns:
            ServiceResult with WorkflowDefinition entity
        """
        try:
            workflow = await self.definition_repository.get_by_id(workflow_id)
            
            if not workflow:
                return ServiceResult.error_result(
                    message=f"Workflow not found: {workflow_id}",
                    errors=["Workflow does not exist"]
                )
            
            logger.info(
                f"Retrieved workflow by ID",
                extra={
                    "workflow_id": str(workflow_id),
                    "workflow_name": workflow.name,
                    "workflow_type": workflow.workflow_type
                }
            )
            
            return ServiceResult.success_result(
                message="Workflow retrieved successfully",
                data=workflow,
                metadata={
                    "workflow_id": str(workflow_id),
                    "workflow_name": workflow.name,
                    "workflow_type": workflow.workflow_type,
                    "workflow_flavor": workflow.workflow_flavor,
                    "is_active": workflow.is_active
                }
            )
            
        except Exception as e:
            logger.error(f"Error retrieving workflow: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve workflow",
                errors=[str(e)]
            )
    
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
            ServiceResult with WorkflowDefinition entity or error if not found
        """
        try:
            # Get workflows by type using repository
            workflows = await self.definition_repository.list_by_type(
                account_id=account_id,
                workflow_type=workflow_type,
                workspace_id=workspace_id,
                active_only=False  # Get all, we'll prioritize active ones
            )
            
            if not workflows:
                return ServiceResult.error_result(
                    message=f"No workflow found for type: {workflow_type}",
                    errors=[f"No workflows of type '{workflow_type}' exist in this workspace"],
                    metadata={
                        "workflow_type": workflow_type,
                        "workspace_id": str(workspace_id)
                    }
                )
            
            # Prioritize active workflows, then by updated_at
            active_workflows = [w for w in workflows if w.is_active]
            latest_workflow = active_workflows[0] if active_workflows else workflows[0]
            
            logger.info(
                f"Retrieved latest workflow by type",
                extra={
                    "workflow_id": str(latest_workflow.id),
                    "workflow_name": latest_workflow.name,
                    "workflow_type": workflow_type,
                    "is_active": latest_workflow.is_active,
                    "total_found": len(workflows),
                    "active_found": len(active_workflows)
                }
            )
            
            return ServiceResult.success_result(
                message=f"Latest workflow retrieved for type: {workflow_type}",
                data=latest_workflow,
                metadata={
                    "workflow_id": str(latest_workflow.id),
                    "workflow_type": workflow_type,
                    "is_active": latest_workflow.is_active,
                    "total_workflows": len(workflows),
                    "active_workflows": len(active_workflows)
                }
            )
            
        except Exception as e:
            logger.error(
                f"Error retrieving workflow by type: {str(e)}",
                extra={"workflow_type": workflow_type},
                exc_info=True
            )
            return ServiceResult.error_result(
                message=f"Failed to retrieve workflow for type: {workflow_type}",
                errors=[str(e)]
            )
    
    # ============================================================================
    # React Flow Builder Support Methods
    # ============================================================================
    
    async def get_agent_types(
        self,
        workspace_id: Optional[UUID] = None,
        domain: Optional[str] = None
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get available agent types from the agent registry.
        
        Returns agent configurations directly from the registry, ensuring
        frontend always has the latest agent metadata.
        
        Args:
            workspace_id: Optional workspace ID to include custom agents
            domain: Optional domain filter (e.g., 'finance', 'hr', 'procurement')
            
        Returns:
            ServiceResult with list of agent configurations from registry
        """
        try:
            from flow.agents.registry import agent_registry
            
            # Get agents from registry
            agents = agent_registry.list_available_agents(
                workspace_id=workspace_id,
                domain=domain
            )
            
            # Convert AgentInfo to dict format for API response
            agents_data = []
            for agent_info in agents:
                agents_data.append({
                    "agent_id": agent_info.agent_id,
                    "name": agent_info.name,
                    "description": agent_info.description,
                    "agent_type": agent_info.agent_type,  # core, domain, custom
                    "domain": agent_info.domain,
                    "version": agent_info.version,
                    "input_schema": agent_info.input_schema,
                    "output_schema": agent_info.output_schema,
                    "config_schema": agent_info.config_schema,
                    "workspace_id": str(agent_info.workspace_id) if agent_info.workspace_id else None
                })
            
            logger.info(
                f"Retrieved {len(agents_data)} agents from registry",
                extra={
                    "workspace_id": str(workspace_id) if workspace_id else None,
                    "domain": domain,
                    "agent_count": len(agents_data)
                }
            )
            
            return ServiceResult.success_result(
                message=f"Retrieved {len(agents_data)} agents from registry",
                data=agents_data,
                metadata={
                    "agent_count": len(agents_data),
                    "domain_filter": domain,
                    "workspace_id": str(workspace_id) if workspace_id else None,
                    "agent_types": {
                        "core": len([a for a in agents if a.agent_type == "core"]),
                        "domain": len([a for a in agents if a.agent_type == "domain"]),
                        "custom": len([a for a in agents if a.agent_type == "custom"])
                    }
                }
            )
            
        except Exception as e:
            logger.error(f"Error getting agent types from registry: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve agent types from registry",
                errors=[str(e)]
            )

