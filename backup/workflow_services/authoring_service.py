"""
Service layer for workflow authoring and management.

Handles business logic for creating, validating, versioning, and publishing
workflow definitions with proper schema validation.
"""

from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime
import re

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from core_platform.entities.workflow import WorkflowDefinition
from core_platform.repositories import WorkflowDefinitionRepository
from flow.core.validator import validate_and_normalize, ValidationError


class WorkflowAuthoringService:
    """Service for authoring and managing workflow definitions."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = WorkflowDefinitionRepository(session)

    async def create_workflow(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        name: str,
        description: str,
        schema_json: Dict[str, Any],
        created_by: UUID,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        requires_dop: Optional[str] = None,
        sla_days: Optional[int] = None,
        tat_hours: Optional[int] = None,
        approval_matrix: Optional[Dict[str, Any]] = None
    ) -> Tuple[WorkflowDefinition, List[str]]:
        """
        Create a new workflow definition in draft status.

        Args:
            account_id: Account ID for multi-tenancy
            workspace_id: Optional workspace ID
            name: Workflow name
            description: Workflow description
            schema_json: Workflow schema definition
            created_by: User creating the workflow
            category: Category for organization
            tags: Tags for search/filtering
            metadata: Additional metadata
            requires_dop: Required Delegation of Power level
            sla_days: Service Level Agreement in days
            tat_hours: Turn Around Time in hours
            approval_matrix: Approval thresholds and rules

        Returns:
            Tuple of (created WorkflowDefinition, validation warnings)

        Raises:
            ValueError: If schema validation fails
            IntegrityError: If slug already exists
        """
        # Validate schema
        validation_errors = await self.validate_schema(schema_json)
        if any(error.startswith("ERROR") for error in validation_errors):
            raise ValueError(f"Schema validation failed: {validation_errors}")

        # Generate slug from name
        slug = self._generate_slug(name)

        # Extract version from schema or default
        version = schema_json.get('version', '1.0.0')

        # Enhance metadata with audit info
        enhanced_metadata = metadata or {}
        enhanced_metadata.update({
            'audit': {
                'created_from': 'workflow_authoring_service',
                'initial_version': version,
                'validation_warnings': [e for e in validation_errors if e.startswith("WARNING")]
            }
        })

        # Create the definition
        try:
            definition = await self.repository.create_draft(
                account_id=account_id,
                workspace_id=workspace_id,
                name=name,
                slug=slug,
                version=version,
                schema_json=schema_json,
                description=description,
                created_by=created_by,
                category=category,
                tags=tags or [],
                metadata=enhanced_metadata,
                requires_dop=requires_dop,
                sla_days=sla_days,
                tat_hours=tat_hours,
                approval_matrix=approval_matrix
            )

            await self.session.commit()

            # Return definition and any warnings
            warnings = [e for e in validation_errors if e.startswith("WARNING")]
            return definition, warnings

        except IntegrityError as e:
            await self.session.rollback()
            # Try with timestamp suffix
            slug = f"{slug}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

            definition = await self.repository.create_draft(
                account_id=account_id,
                workspace_id=workspace_id,
                name=name,
                slug=slug,
                version=version,
                schema_json=schema_json,
                description=description,
                created_by=created_by,
                category=category,
                tags=tags or [],
                metadata=enhanced_metadata,
                requires_dop=requires_dop,
                sla_days=sla_days,
                tat_hours=tat_hours,
                approval_matrix=approval_matrix
            )

            await self.session.commit()
            warnings = [e for e in validation_errors if e.startswith("WARNING")]
            return definition, warnings

    async def update_workflow(
        self,
        definition_id: UUID,
        schema_json: Optional[Dict[str, Any]] = None,
        name: Optional[str] = None,
        description: Optional[str] = None,
        updated_by: Optional[UUID] = None,
        **kwargs
    ) -> Tuple[WorkflowDefinition, List[str]]:
        """
        Update a draft workflow definition.

        Args:
            definition_id: ID of the definition to update
            schema_json: Updated schema (optional)
            name: Updated name (optional)
            description: Updated description (optional)
            updated_by: User making the update
            **kwargs: Other fields to update

        Returns:
            Tuple of (updated WorkflowDefinition, validation warnings)

        Raises:
            ValueError: If definition not found, not draft, or validation fails
        """
        # Validate schema if provided
        warnings = []
        if schema_json:
            validation_errors = await self.validate_schema(schema_json)
            if any(error.startswith("ERROR") for error in validation_errors):
                raise ValueError(f"Schema validation failed: {validation_errors}")
            warnings = [e for e in validation_errors if e.startswith("WARNING")]

        # Update the definition
        definition = await self.repository.update_draft(
            definition_id=definition_id,
            schema_json=schema_json,
            name=name,
            description=description,
            updated_by=updated_by,
            **kwargs
        )

        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")

        await self.session.commit()
        return definition, warnings

    async def publish_workflow(
        self,
        definition_id: UUID,
        published_by: UUID,
        new_version: Optional[str] = None,
        publish_message: Optional[str] = None,
        force: bool = False
    ) -> WorkflowDefinition:
        """
        Publish a workflow definition, making it available for execution.

        Args:
            definition_id: ID of the definition to publish
            published_by: User publishing the definition
            new_version: Optional new version number (creates new version)
            publish_message: Optional message for audit
            force: Force publish even with validation warnings

        Returns:
            Published WorkflowDefinition

        Raises:
            ValueError: If validation fails or definition not found
            IntegrityError: If version already published
        """
        # Get the definition
        definition = await self.repository.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")

        # Validate before publishing
        validation_errors = await self.validate_schema(definition.schema_json)
        errors = [e for e in validation_errors if e.startswith("ERROR")]
        warnings = [e for e in validation_errors if e.startswith("WARNING")]

        if errors:
            raise ValueError(f"Cannot publish with validation errors: {errors}")

        if warnings and not force:
            raise ValueError(
                f"Validation warnings found: {warnings}. Use force=True to publish anyway."
            )

        # If new version specified, create a new version
        if new_version and new_version != definition.version:
            # Create new version entry
            definition.version = new_version
            await self.repository.update_draft(
                definition_id=definition_id,
                version=new_version,
                updated_by=published_by
            )

        # Publish the definition
        published_def = await self.repository.publish(
            definition_id=definition_id,
            published_by=published_by,
            publish_message=publish_message
        )

        await self.session.commit()
        return published_def

    async def deprecate_workflow(
        self,
        definition_id: UUID,
        deprecated_by: UUID,
        reason: str,
        replacement_id: Optional[UUID] = None
    ) -> WorkflowDefinition:
        """
        Deprecate a workflow definition.

        Args:
            definition_id: ID of the definition to deprecate
            deprecated_by: User deprecating the definition
            reason: Reason for deprecation
            replacement_id: Optional ID of replacement definition

        Returns:
            Deprecated WorkflowDefinition

        Raises:
            ValueError: If definition not found or already deprecated
        """
        deprecated_def = await self.repository.deprecate(
            definition_id=definition_id,
            deprecated_by=deprecated_by,
            reason=reason,
            replacement_id=replacement_id
        )

        await self.session.commit()
        return deprecated_def

    async def validate_schema(self, schema_json: Dict[str, Any]) -> List[str]:
        """
        Validate a workflow schema using comprehensive dataclass validators.

        Args:
            schema_json: Workflow schema to validate

        Returns:
            List of validation errors/warnings (empty if valid)
        """
        errors = []
        warnings = []

        try:
            # Use the new comprehensive validator
            workflow_model = validate_and_normalize(schema_json)

            # Additional business validations specific to CapEx
            all_steps = workflow_model.get_all_steps()

            # CapEx specific validations
            if 'approval' in workflow_model.name.lower() or 'capex' in workflow_model.name.lower():
                has_approval_step = any(
                    step.type.value == 'approval' or step.agent_type == 'approval'
                    for step in all_steps
                )
                if not has_approval_step:
                    warnings.append("WARNING: CapEx workflow should have at least one approval step")

            # Check for minimum timeout recommendations
            for step in all_steps:
                if step.type.value == 'approval' and step.timeout_seconds and step.timeout_seconds < 3600:
                    warnings.append(f"WARNING: Approval step '{step.id}' has short timeout ({step.timeout_seconds}s)")

        except ValidationError as e:
            # Extract errors and warnings from ValidationError
            errors.extend([f"ERROR: {err}" for err in e.errors])
            warnings.extend([f"WARNING: {warn}" for warn in e.warnings])
        except Exception as e:
            errors.append(f"ERROR: Unexpected validation error: {str(e)}")

        # Combine errors and warnings
        return errors + warnings

    async def get_workflow(
        self,
        account_id: UUID,
        slug: str,
        version: Optional[str] = None,
        workspace_id: Optional[UUID] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get a workflow definition by slug and version.

        Args:
            account_id: Account ID
            slug: Workflow slug
            version: Specific version (None for latest published)
            workspace_id: Workspace ID (optional)

        Returns:
            WorkflowDefinition or None
        """
        return await self.repository.get_by_slug_and_version(
            account_id=account_id,
            slug=slug,
            version=version,
            workspace_id=workspace_id
        )
    
    async def get_workflow_by_id(
        self,
        definition_id: UUID
    ) -> Optional[WorkflowDefinition]:
        """
        Get a workflow definition by ID.
        
        Args:
            definition_id: Workflow definition ID
            
        Returns:
            WorkflowDefinition or None
        """
        return await self.repository.get(definition_id)
    
    async def get_version_history(
        self,
        account_id: UUID,
        slug: str
    ) -> List[WorkflowDefinition]:
        """
        Get version history for a workflow.
        
        Args:
            account_id: Account ID
            slug: Workflow slug
            
        Returns:
            List of workflow definitions
        """
        return await self.repository.get_version_history(
            account_id=account_id,
            slug=slug
        )

    async def list_workflows(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        is_active: Optional[bool] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 10
    ) -> Tuple[List[WorkflowDefinition], int, bool]:
        """
        List workflow definitions with filters and pagination.

        Args:
            account_id: Account ID
            workspace_id: Filter by workspace
            status: Filter by status
            category: Filter by category
            tags: Filter by tags
            search: Search query
            page: Page number (1-based)
            page_size: Items per page

        Returns:
            Tuple of (definitions, total count, has more pages)
        """
        skip = (page - 1) * page_size

        definitions, total = await self.repository.list_by_account(
            account_id=account_id,
            workspace_id=workspace_id,
            is_active=is_active,
            category=category,
            tags=tags,
            search=search,
            skip=skip,
            limit=page_size
        )

        has_more = (skip + len(definitions)) < total

        return definitions, total, has_more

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
