"""
Service layer for workflow definition management.

Handles business logic for creating, editing, versioning, and publishing
workflow definitions.
"""

from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID
import json
from datetime import datetime
import re

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.core.workflow_types import (
    WorkflowDefinition as WorkflowDefinitionEntity,
    WorkflowStatus as WorkflowDefinitionStatus
)
from flow.core.data_layer.workflow_definition_repository import WorkflowDefinitionRepository
from flow.core.models import WorkflowDefinition, StepGroup, Step


class WorkflowDefinitionService:
    """Service for managing workflow definitions."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = WorkflowDefinitionRepository(session)
    
    async def create_definition(
        self,
        name: str,
        description: str,
        workflow_model: WorkflowDefinition,
        account_id: Optional[UUID] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        created_by: Optional[UUID] = None
    ) -> WorkflowDefinitionEntity:
        """
        Create a new workflow definition.
        
        Args:
            name: Display name for the workflow
            description: Description of the workflow
            workflow_model: The WorkflowDefinition model from flow.core.models
            account_id: Account ID (None for global)
            category: Category for organization
            tags: Tags for search/filtering
            created_by: User creating the definition
        """
        # Generate slug from name
        slug = self._generate_slug(name)
        
        # Check if slug already exists
        existing = await self.repository.get_by_slug(slug, account_id)
        if existing:
            # Append timestamp to make unique
            slug = f"{slug}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        
        # Convert workflow model to JSON
        schema_json = workflow_model.to_dict()
        
        # Create entity
        definition = WorkflowDefinitionEntity(
            account_id=account_id,
            name=name,
            slug=slug,
            description=description,
            current_version=workflow_model.version,
            status=WorkflowDefinitionStatus.DRAFT,
            schema_json=schema_json,
            tags=tags or [],
            category=category
        )
        
        # Create with initial version
        definition = await self.repository.create_with_version(
            definition=definition,
            created_by=created_by
        )
        
        await self.session.commit()
        return definition
    
    async def update_definition(
        self,
        definition_id: UUID,
        workflow_model: WorkflowDefinition,
        change_summary: Optional[str] = None,
        updated_by: Optional[UUID] = None
    ) -> Tuple[WorkflowDefinitionEntity, WorkflowDefinitionVersion]:
        """
        Update a workflow definition by creating a new version.
        
        Args:
            definition_id: ID of the definition to update
            workflow_model: Updated WorkflowDefinition model
            change_summary: Summary of changes
            updated_by: User making the update
        """
        # Get existing definition
        definition = await self.repository.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        # Only allow updates to DRAFT definitions
        if definition.status != WorkflowDefinitionStatus.DRAFT:
            raise ValueError(f"Cannot update {definition.status.value} workflow. Create a new version instead.")
        
        # Convert workflow model to JSON
        schema_json = workflow_model.to_dict()
        
        # Create new version
        new_version = await self.repository.create_version(
            definition_id=definition_id,
            schema_json=schema_json,
            version_tag=workflow_model.version,
            change_summary=change_summary,
            created_by=updated_by
        )
        
        await self.session.commit()
        return definition, new_version
    
    async def publish_definition(
        self,
        definition_id: UUID,
        published_by: UUID
    ) -> WorkflowDefinitionEntity:
        """
        Publish a workflow definition, making it available for use.
        
        Args:
            definition_id: ID of the definition to publish
            published_by: User publishing the definition
        """
        definition = await self.repository.publish(
            definition_id=definition_id,
            published_by=published_by
        )
        
        await self.session.commit()
        return definition
    
    async def deprecate_definition(
        self,
        definition_id: UUID,
        updated_by: UUID
    ) -> WorkflowDefinitionEntity:
        """
        Deprecate a workflow definition.
        
        Args:
            definition_id: ID of the definition to deprecate
            updated_by: User deprecating the definition
        """
        definition = await self.repository.deprecate(
            definition_id=definition_id,
            updated_by=updated_by
        )
        
        await self.session.commit()
        return definition
    
    async def get_definition(
        self,
        definition_id: UUID,
        with_versions: bool = False
    ) -> Optional[WorkflowDefinitionEntity]:
        """
        Get a workflow definition by ID.
        
        Args:
            definition_id: ID of the definition
            with_versions: Include version history
        """
        if with_versions:
            return await self.repository.get_with_versions(definition_id)
        return await self.repository.get(definition_id)
    
    async def get_definition_by_slug(
        self,
        slug: str,
        account_id: Optional[UUID] = None
    ) -> Optional[WorkflowDefinitionEntity]:
        """
        Get a workflow definition by slug.
        
        Args:
            slug: URL-friendly identifier
            account_id: Account ID (None for global)
        """
        return await self.repository.get_by_slug(slug, account_id)
    
    async def list_definitions(
        self,
        account_id: Optional[UUID] = None,
        status: Optional[WorkflowDefinitionStatus] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[WorkflowDefinitionEntity]:
        """
        List workflow definitions with filters.
        
        Args:
            account_id: Account ID (None for global only)
            status: Filter by status
            category: Filter by category
            tags: Filter by tags
            skip: Pagination offset
            limit: Pagination limit
        """
        return await self.repository.list_by_account(
            account_id=account_id,
            status=status,
            category=category,
            tags=tags,
            skip=skip,
            limit=limit
        )
    
    async def search_definitions(
        self,
        query: str,
        account_id: Optional[UUID] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[WorkflowDefinitionEntity]:
        """
        Search workflow definitions.
        
        Args:
            query: Search query
            account_id: Account ID (None for global only)
            skip: Pagination offset
            limit: Pagination limit
        """
        return await self.repository.search(
            query=query,
            account_id=account_id,
            skip=skip,
            limit=limit
        )
    
    async def get_workflow_model(
        self,
        definition_id: UUID,
        version_tag: Optional[str] = None
    ) -> WorkflowDefinition:
        """
        Get the WorkflowDefinition model for execution.
        
        Args:
            definition_id: ID of the definition
            version_tag: Specific version to get (None for current)
        """
        if version_tag:
            # Get specific version
            version = await self.repository.get_version(definition_id, version_tag)
            if not version:
                raise ValueError(f"Version {version_tag} not found")
            schema_json = version.schema_json
        else:
            # Get current version
            definition = await self.repository.get(definition_id)
            if not definition:
                raise ValueError(f"Definition {definition_id} not found")
            schema_json = definition.schema_json
        
        # Convert JSON back to WorkflowDefinition model
        return WorkflowDefinition.from_dict(schema_json)
    
    async def clone_definition(
        self,
        definition_id: UUID,
        new_name: str,
        account_id: Optional[UUID] = None,
        created_by: Optional[UUID] = None
    ) -> WorkflowDefinitionEntity:
        """
        Clone an existing workflow definition.
        
        Args:
            definition_id: ID of definition to clone
            new_name: Name for the new definition
            account_id: Account for the new definition
            created_by: User creating the clone
        """
        # Get original definition
        original = await self.repository.get(definition_id)
        if not original:
            raise ValueError(f"Definition {definition_id} not found")
        
        # Get workflow model
        workflow_model = WorkflowDefinition.from_dict(original.schema_json)
        
        # Create new definition with same schema
        return await self.create_definition(
            name=new_name,
            description=f"Cloned from {original.name}",
            workflow_model=workflow_model,
            account_id=account_id,
            category=original.category,
            tags=original.tags,
            created_by=created_by
        )
    
    async def rollback_to_version(
        self,
        definition_id: UUID,
        version_tag: str,
        updated_by: UUID
    ) -> WorkflowDefinitionEntity:
        """
        Rollback a definition to a previous version.
        
        Args:
            definition_id: ID of the definition
            version_tag: Version to rollback to
            updated_by: User performing rollback
        """
        definition = await self.repository.rollback_to_version(
            definition_id=definition_id,
            version_tag=version_tag,
            updated_by=updated_by
        )
        
        await self.session.commit()
        return definition
    
    async def validate_definition(
        self,
        workflow_model: WorkflowDefinition
    ) -> List[str]:
        """
        Validate a workflow definition.
        
        Args:
            workflow_model: WorkflowDefinition to validate
        
        Returns:
            List of validation errors (empty if valid)
        """
        errors = []
        
        # Use built-in validation
        errors.extend(workflow_model.validate())
        
        # Additional business validation
        if not workflow_model.name:
            errors.append("Workflow name is required")
        
        if not workflow_model.steps and not workflow_model.step_groups:
            errors.append("Workflow must have at least one step or step group")
        
        # Validate agent types exist (would need agent registry)
        # for step in workflow_model.get_all_steps():
        #     if not self.agent_registry.get(step.agent_type):
        #         errors.append(f"Unknown agent type: {step.agent_type}")
        
        return errors
    
    def _generate_slug(self, name: str) -> str:
        """Generate a URL-friendly slug from a name."""
        # Convert to lowercase
        slug = name.lower()
        # Replace spaces and special chars with hyphens
        slug = re.sub(r'[^a-z0-9]+', '-', slug)
        # Remove leading/trailing hyphens
        slug = slug.strip('-')
        # Limit length
        if len(slug) > 50:
            slug = slug[:50].rsplit('-', 1)[0]
        return slug