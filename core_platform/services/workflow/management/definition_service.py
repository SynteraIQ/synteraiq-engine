"""
Workflow Definition Service

Generic service for managing workflow definitions (CRUD + lifecycle).
Consolidated from WorkflowAuthoringService + WorkflowDefinitionService.

NO DOMAIN-SPECIFIC LOGIC (e.g., no CapEx hardcoded workflows).
Workflows are created via UI/API only.
"""

from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime
import re
import logging

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_
from sqlalchemy.exc import IntegrityError

from core_platform.entities.workflow import WorkflowDefinition
from core_platform.repositories import WorkflowDefinitionRepository
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.transaction import transactional
from flow.core.validator import validate_and_normalize, ValidationError

# Configuration constants
DEFAULT_VERSION = "1.0.0"
DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100
SLUG_MAX_LENGTH = 50
MIN_APPROVAL_TIMEOUT_SECONDS = 3600  # 1 hour
DEFAULT_SLA_DAYS = 10
DEFAULT_TAT_HOURS = 48
MAX_WORKFLOW_NAME_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 1000
VALID_WORKFLOW_CATEGORIES = ["approval", "notification", "automation", "review"]
MAX_TAGS_COUNT = 10
MAX_TAG_LENGTH = 50

logger = logging.getLogger(__name__)


class WorkflowDefinitionService(BaseService):
    """
    Generic service for managing workflow definitions.

    Handles:
    - CRUD operations
    - Lifecycle management (draft → published → deprecated)
    - Schema validation
    - Version management
    - Search and filtering
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._repository = WorkflowDefinitionRepository(session)

    def get_service_name(self) -> str:
        """Required by BaseService"""
        return "WorkflowDefinitionService"

    # ========================================================================
    # CREATE
    # ========================================================================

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
        version = schema_json.get('version', DEFAULT_VERSION)

        # Enhance metadata with audit info
        enhanced_metadata = metadata or {}
        enhanced_metadata.update({
            'audit': {
                'created_from': 'workflow_definition_service',
                'initial_version': version,
                'validation_warnings': [e for e in validation_errors if e.startswith("WARNING")]
            }
        })

        # Create the definition
        try:
            definition = await self._repository.create_draft(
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

            definition = await self._repository.create_draft(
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

    # ========================================================================
    # READ
    # ========================================================================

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
        return await self._repository.get_by_slug_and_version(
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
        return await self._repository.get(definition_id)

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
        return await self._repository.get_version_history(
            account_id=account_id,
            slug=slug
        )

    async def list_definitions(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        # Filters
        domain: Optional[str] = None,
        is_active: Optional[bool] = None,
        workflow_type: Optional[str] = None,
        # Search
        search_term: Optional[str] = None,
        # Sorting
        sort_by: str = "updated_at",
        sort_order: str = "desc",
        # Pagination
        limit: int = 20,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List/Search workflow definitions with filtering, search, and pagination.

        Single method for both listing and searching definitions.
        """
        try:
            # Build query filters
            filters = [
                WorkflowDefinition.account_id == account_id,
                WorkflowDefinition.deleted_at.is_(None)
            ]

            if workspace_id:
                filters.append(WorkflowDefinition.workspace_id == workspace_id)

            if domain:
                filters.append(WorkflowDefinition.domain == domain)

            if is_active is not None:
                filters.append(WorkflowDefinition.is_active == is_active)

            if workflow_type:
                filters.append(WorkflowDefinition.workflow_type == workflow_type)

            # Text search
            if search_term:
                filters.append(
                    or_(
                        WorkflowDefinition.name.ilike(f"%{search_term}%"),
                        WorkflowDefinition.slug.ilike(f"%{search_term}%"),
                        WorkflowDefinition.description.ilike(f"%{search_term}%") if hasattr(WorkflowDefinition, 'description') else False
                    )
                )

            # Count total
            count_query = select(func.count()).select_from(WorkflowDefinition).where(and_(*filters))
            total_result = await self.session.execute(count_query)
            total = total_result.scalar() or 0

            # Get paginated results with sorting
            query = select(WorkflowDefinition).where(and_(*filters))

            # Dynamic sorting
            if hasattr(WorkflowDefinition, sort_by):
                sort_column = getattr(WorkflowDefinition, sort_by)
                if sort_order.lower() == "asc":
                    query = query.order_by(sort_column.asc())
                else:
                    query = query.order_by(sort_column.desc())
            else:
                # Default sorting
                query = query.order_by(WorkflowDefinition.updated_at.desc())

            query = query.limit(limit).offset(offset)

            result = await self.session.execute(query)
            definitions = result.scalars().all()

            return ServiceResult.success_result(
                message=f"Found {len(definitions)} workflow definitions",
                data={
                    'items': definitions,
                    'total': total
                }
            )

        except Exception as e:
            logger.error(f"Error listing definitions: {e}")
            return ServiceResult.error_result(
                message="Failed to list workflow definitions",
                errors=[str(e)]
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
    ) -> ServiceResult[Tuple[List[WorkflowDefinition], int, bool]]:
        """
        List workflow definitions with filters and pagination.

        Legacy method - prefer list_definitions for new code.

        Args:
            account_id: Account ID
            workspace_id: Filter by workspace
            is_active: Filter by status
            category: Filter by category
            tags: Filter by tags
            search: Search query
            page: Page number (1-based)
            page_size: Items per page

        Returns:
            Tuple of (definitions, total count, has more pages)
        """
        skip = (page - 1) * page_size

        # Validate page parameters
        if page < 1:
            page = 1
        if page_size > MAX_PAGE_SIZE:
            page_size = MAX_PAGE_SIZE

        definitions, total = await self._repository.list_by_account(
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

        return ServiceResult.success_result(
            message=f"Found {len(definitions)} workflows (page {page})",
            data=(definitions, total, has_more),
            metadata={
                "page": page,
                "page_size": page_size,
                "total_count": total,
                "has_more": has_more
            }
        )

    # ========================================================================
    # UPDATE
    # ========================================================================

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
        definition = await self._repository.update_draft(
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

    # ========================================================================
    # LIFECYCLE
    # ========================================================================

    @transactional()
    async def publish_workflow(
        self,
        definition_id: UUID,
        published_by: UUID,
        new_version: Optional[str] = None,
        publish_message: Optional[str] = None,
        force: bool = False
    ) -> ServiceResult[WorkflowDefinition]:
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
        definition = await self._repository.get(definition_id)
        if not definition:
            return ServiceResult.error_result(
                message="Workflow definition not found",
                errors=[f"Definition {definition_id} not found"],
                metadata={"definition_id": str(definition_id)}
            )

        # Validate before publishing
        validation_errors = await self.validate_schema(definition.schema_json)
        errors = [e for e in validation_errors if e.startswith("ERROR")]
        warnings = [e for e in validation_errors if e.startswith("WARNING")]

        if errors:
            return ServiceResult.error_result(
                message="Cannot publish with validation errors",
                errors=errors,
                metadata={"definition_id": str(definition_id)}
            )

        if warnings and not force:
            return ServiceResult.error_result(
                message="Validation warnings found. Use force=True to publish anyway.",
                errors=warnings,
                metadata={"definition_id": str(definition_id), "force_required": True}
            )

        # If new version specified, create a new version
        if new_version and new_version != definition.version:
            # Create new version entry
            definition.version = new_version
            await self._repository.update_draft(
                definition_id=definition_id,
                version=new_version,
                updated_by=published_by
            )

        # Publish the definition
        published_def = await self._repository.publish(
            definition_id=definition_id,
            published_by=published_by,
            publish_message=publish_message
        )

        # Transaction committed automatically by @transactional decorator
        return ServiceResult.success_result(
            message=f"Workflow published successfully",
            data=published_def,
            metadata={
                "definition_id": str(definition_id),
                "version": published_def.version,
                "published_by": str(published_by),
                "warnings_count": len(warnings)
            }
        )

    @transactional()
    async def deprecate_workflow(
        self,
        definition_id: UUID,
        deprecated_by: UUID,
        reason: str,
        replacement_id: Optional[UUID] = None
    ) -> ServiceResult[WorkflowDefinition]:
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
        deprecated_def = await self._repository.deprecate(
            definition_id=definition_id,
            deprecated_by=deprecated_by,
            reason=reason,
            replacement_id=replacement_id
        )

        # Transaction committed automatically by @transactional decorator
        return ServiceResult.success_result(
            message="Workflow deprecated successfully",
            data=deprecated_def,
            metadata={
                "definition_id": str(definition_id),
                "deprecated_by": str(deprecated_by),
                "reason": reason,
                "replacement_id": str(replacement_id) if replacement_id else None
            }
        )

    # ========================================================================
    # VALIDATION
    # ========================================================================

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
            # Use the comprehensive validator
            workflow_model = validate_and_normalize(schema_json)

            # Additional business validations
            all_steps = workflow_model.get_all_steps()

            # Generic approval workflow validations
            if 'approval' in workflow_model.name.lower():
                has_approval_step = any(
                    step.type.value == 'approval' or step.agent_type == 'approval'
                    for step in all_steps
                )
                if not has_approval_step:
                    warnings.append("WARNING: Approval workflow should have at least one approval step")

            # Check for minimum timeout recommendations
            for step in all_steps:
                if step.type.value == 'approval' and step.timeout_seconds and step.timeout_seconds < MIN_APPROVAL_TIMEOUT_SECONDS:
                    warnings.append(f"WARNING: Approval step '{step.id}' has short timeout ({step.timeout_seconds}s)")

        except ValidationError as e:
            # Extract errors and warnings from ValidationError
            errors.extend([f"ERROR: {err}" for err in e.errors])
            warnings.extend([f"WARNING: {warn}" for warn in e.warnings])
        except Exception as e:
            errors.append(f"ERROR: Unexpected validation error: {str(e)}")

        # Combine errors and warnings
        return errors + warnings

    # ========================================================================
    # PRIVATE HELPERS
    # ========================================================================

    def _generate_slug(self, name: str) -> str:
        """Generate a URL-friendly slug from a name."""
        # Convert to lowercase
        slug = name.lower()
        # Replace spaces and special chars with hyphens
        slug = re.sub(r'[^a-z0-9]+', '-', slug)
        # Remove leading/trailing hyphens
        slug = slug.strip('-')
        # Limit length
        if len(slug) > SLUG_MAX_LENGTH:
            slug = slug[:SLUG_MAX_LENGTH].rsplit('-', 1)[0]
        return slug

    def _validate_create_inputs(
        self,
        name: str,
        description: str,
        category: Optional[str],
        tags: Optional[List[str]],
        sla_days: Optional[int],
        tat_hours: Optional[int]
    ) -> ServiceResult[bool]:
        """Validate input parameters for workflow creation."""
        errors = []

        # Validate name
        if not name or len(name.strip()) == 0:
            errors.append("Workflow name is required")
        elif len(name) > MAX_WORKFLOW_NAME_LENGTH:
            errors.append(f"Workflow name too long (max {MAX_WORKFLOW_NAME_LENGTH} characters)")

        # Validate description
        if not description or len(description.strip()) == 0:
            errors.append("Workflow description is required")
        elif len(description) > MAX_DESCRIPTION_LENGTH:
            errors.append(f"Description too long (max {MAX_DESCRIPTION_LENGTH} characters)")

        # Validate category
        if category and category not in VALID_WORKFLOW_CATEGORIES:
            errors.append(f"Invalid category. Must be one of: {VALID_WORKFLOW_CATEGORIES}")

        # Validate tags
        if tags:
            if len(tags) > MAX_TAGS_COUNT:
                errors.append(f"Too many tags (max {MAX_TAGS_COUNT})")
            for tag in tags:
                if len(tag) > MAX_TAG_LENGTH:
                    errors.append(f"Tag '{tag}' too long (max {MAX_TAG_LENGTH} characters)")

        # Validate SLA and TAT
        if sla_days and (sla_days < 1 or sla_days > 365):
            errors.append("SLA days must be between 1 and 365")

        if tat_hours and (tat_hours < 1 or tat_hours > 8760):  # 1 year in hours
            errors.append("TAT hours must be between 1 and 8760")

        if errors:
            return ServiceResult.error_result(
                message="Input validation failed",
                errors=errors,
                metadata={"validation_type": "input"}
            )

        return ServiceResult.success_result(
            message="Input validation passed",
            data=True
        )

