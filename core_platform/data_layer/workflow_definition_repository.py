"""
Repository layer for Workflow Definition operations.

Handles all database operations for workflow definitions including
creation, updates, publishing, and querying with multi-tenant support.
"""

from typing import List, Optional, Dict, Any, Tuple
from uuid import UUID
from datetime import datetime
from sqlalchemy import select, and_, or_, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError

from core_platform.entities.core.workflow_types import (
    WorkflowDefinition,
    WorkflowStatus as WorkflowDefinitionStatus
)
from core_platform.data_layer.base_repository import BaseRepository


class WorkflowDefinitionRepository(BaseRepository[WorkflowDefinition]):
    """Repository for workflow definition operations."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowDefinition, session)
    
    async def create_draft(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        name: str,
        slug: str,
        version: str,
        schema_json: Dict[str, Any],
        created_by: UUID,
        **kwargs
    ) -> WorkflowDefinition:
        """
        Create a new draft workflow definition.
        
        Args:
            account_id: Account ID for multi-tenancy
            workspace_id: Optional workspace ID
            name: Workflow name
            slug: URL-friendly identifier
            version: Semantic version
            schema_json: Workflow schema definition
            created_by: User creating the definition
            **kwargs: Additional fields (category, tags, metadata, etc.)
        
        Returns:
            Created WorkflowDefinition
        
        Raises:
            IntegrityError: If slug already exists for account
        """
        # Check if parent_version_id is provided for lineage tracking
        parent_version_id = kwargs.pop('parent_version_id', None)
        
        # Enhance metadata if this is a new version
        if parent_version_id and 'metadata' in kwargs:
            metadata = kwargs.get('metadata', {})
            if 'audit' not in metadata:
                metadata['audit'] = {}
            metadata['audit']['created_from_parent'] = str(parent_version_id)
            kwargs['metadata'] = metadata
        
        definition = WorkflowDefinition(
            account_id=account_id,
            workspace_id=workspace_id,
            name=name,
            slug=slug,
            version=version,
            status=WorkflowDefinitionStatus.DRAFT.value,
            schema_json=schema_json,
            created_by=created_by,
            parent_version_id=parent_version_id,
            **kwargs
        )
        
        self.session.add(definition)
        await self.session.flush()
        return definition
    
    async def update_draft(
        self,
        definition_id: UUID,
        schema_json: Optional[Dict[str, Any]] = None,
        updated_by: Optional[UUID] = None,
        **kwargs
    ) -> Optional[WorkflowDefinition]:
        """
        Update a draft workflow definition.
        
        Args:
            definition_id: ID of the definition to update
            schema_json: Updated schema (optional)
            updated_by: User making the update
            **kwargs: Other fields to update
        
        Returns:
            Updated WorkflowDefinition or None if not found/not draft
        
        Raises:
            ValueError: If definition is not in DRAFT status
        """
        definition = await self.get(definition_id)
        if not definition:
            return None
        
        if definition.status != WorkflowDefinitionStatus.DRAFT.value:
            raise ValueError(f"Cannot update {definition.status.value} workflow. Only DRAFT workflows can be updated.")
        
        # Update fields
        if schema_json is not None:
            definition.schema_json = schema_json
        
        for key, value in kwargs.items():
            if hasattr(definition, key):
                setattr(definition, key, value)
        
        # Update timestamp handled by BaseEntity
        
        await self.session.flush()
        return definition
    
    async def list_by_account(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        status: Optional[WorkflowDefinitionStatus] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        search: Optional[str] = None,
        skip: int = 0,
        limit: int = 100
    ) -> Tuple[List[WorkflowDefinition], int]:
        """
        List workflow definitions for an account with filters.
        
        Args:
            account_id: Account ID
            workspace_id: Filter by workspace (optional)
            status: Filter by status (optional)
            category: Filter by category (optional)
            tags: Filter by tags - OR condition (optional)
            search: Search in name and description (optional)
            skip: Pagination offset
            limit: Pagination limit
        
        Returns:
            Tuple of (definitions list, total count)
        """
        # Base query
        query = select(WorkflowDefinition).where(
            WorkflowDefinition.account_id == account_id
        )
        
        # Apply filters
        if workspace_id is not None:
            query = query.where(
                or_(
                    WorkflowDefinition.workspace_id == workspace_id,
                    WorkflowDefinition.workspace_id.is_(None)  # Include account-level
                )
            )
        
        if status:
            query = query.where(WorkflowDefinition.status == status)
        
        if category:
            query = query.where(WorkflowDefinition.category == category)
        
        if tags:
            # Use JSONB contains for any tag match
            tag_conditions = []
            for tag in tags:
                tag_conditions.append(
                    func.jsonb_contains(
                        WorkflowDefinition.tags,
                        func.jsonb_build_array(tag)
                    )
                )
            query = query.where(or_(*tag_conditions))
        
        if search:
            search_pattern = f"%{search}%"
            query = query.where(
                or_(
                    WorkflowDefinition.name.ilike(search_pattern),
                    WorkflowDefinition.description.ilike(search_pattern),
                    WorkflowDefinition.slug.ilike(search_pattern)
                )
            )
        
        # Get total count
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.session.execute(count_query)
        total = total_result.scalar() or 0
        
        # Apply pagination and ordering
        query = query.order_by(WorkflowDefinition.updated_at.desc())
        query = query.offset(skip).limit(limit)
        
        # Execute query
        result = await self.session.execute(query)
        definitions = list(result.scalars().all())
        
        return definitions, total
    
    async def get_by_slug_and_version(
        self,
        account_id: UUID,
        slug: str,
        version: Optional[str] = None,
        workspace_id: Optional[UUID] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get workflow definition by slug and version.
        
        Args:
            account_id: Account ID
            slug: Workflow slug
            version: Specific version (None for latest published)
            workspace_id: Workspace ID (optional)
        
        Returns:
            WorkflowDefinition or None
        """
        query = select(WorkflowDefinition).where(
            and_(
                WorkflowDefinition.account_id == account_id,
                WorkflowDefinition.slug == slug
            )
        )
        
        if workspace_id:
            query = query.where(
                or_(
                    WorkflowDefinition.workspace_id == workspace_id,
                    WorkflowDefinition.workspace_id.is_(None)
                )
            )
        
        if version:
            query = query.where(WorkflowDefinition.version == version)
        else:
            # Get latest published version
            query = query.where(
                WorkflowDefinition.status == WorkflowDefinitionStatus.PUBLISHED.value
            ).order_by(WorkflowDefinition.published_at.desc())
        
        result = await self.session.execute(query.limit(1))
        return result.scalar_one_or_none()
    
    async def publish(
        self,
        definition_id: UUID,
        published_by: UUID,
        publish_message: Optional[str] = None
    ) -> WorkflowDefinition:
        """
        Publish a workflow definition.
        
        Args:
            definition_id: ID of definition to publish
            published_by: User publishing the definition
            publish_message: Optional message for audit
        
        Returns:
            Published WorkflowDefinition
        
        Raises:
            ValueError: If definition not found or already published
            IntegrityError: If published version already exists
        """
        definition = await self.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        if definition.status == WorkflowDefinitionStatus.PUBLISHED.value:
            raise ValueError("Workflow is already published")
        
        if definition.status == WorkflowDefinitionStatus.DEPRECATED.value:
            raise ValueError("Cannot publish deprecated workflow")
        
        # Check if this version is already published for this account/slug
        existing = await self.get_by_slug_and_version(
            account_id=definition.account_id,
            slug=definition.slug,
            version=definition.version,
            workspace_id=definition.workspace_id
        )
        
        if existing and existing.id != definition_id and existing.status == WorkflowDefinitionStatus.PUBLISHED.value:
            raise IntegrityError(
                f"Version {definition.version} already published for {definition.slug}",
                None, None
            )
        
        # Update status
        definition.status = WorkflowDefinitionStatus.PUBLISHED.value
        definition.published_at = datetime.utcnow()
        definition.published_by = published_by
        
        # Add audit metadata
        if not definition.metadata:
            definition.metadata = {}
        
        if 'audit' not in definition.metadata:
            definition.metadata['audit'] = {}
            
        definition.metadata['audit']['publish_event'] = {
            'published_at': datetime.utcnow().isoformat(),
            'published_by': str(published_by),
            'publish_message': publish_message if publish_message else 'Published',
            'previous_status': 'draft'
        }
        
        # Track version history
        if 'version_history' not in definition.metadata:
            definition.metadata['version_history'] = []
        
        definition.metadata['version_history'].append({
            'version': definition.version,
            'action': 'published',
            'timestamp': datetime.utcnow().isoformat(),
            'by': str(published_by)
        })
        
        await self.session.flush()
        return definition
    
    async def deprecate(
        self,
        definition_id: UUID,
        deprecated_by: UUID,
        reason: str,
        replacement_id: Optional[UUID] = None
    ) -> WorkflowDefinition:
        """
        Deprecate a workflow definition.
        
        Args:
            definition_id: ID of definition to deprecate
            deprecated_by: User deprecating the definition
            reason: Reason for deprecation
            replacement_id: Optional ID of replacement definition
        
        Returns:
            Deprecated WorkflowDefinition
        
        Raises:
            ValueError: If definition not found or already deprecated
        """
        definition = await self.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        if definition.status == WorkflowDefinitionStatus.DEPRECATED.value:
            raise ValueError("Workflow is already deprecated")
        
        # Update status
        definition.status = WorkflowDefinitionStatus.DEPRECATED.value
        definition.archived_at = datetime.utcnow()
        definition.archived_by = deprecated_by
        
        # Store deprecation info in metadata
        if not definition.metadata:
            definition.metadata = {}
        definition.metadata['deprecation'] = {
            'reason': reason,
            'replacement_id': str(replacement_id) if replacement_id else None,
            'deprecated_at': datetime.utcnow().isoformat()
        }
        
        await self.session.flush()
        return definition
    
    async def get_with_versions(
        self,
        definition_id: UUID
    ) -> Optional[WorkflowDefinition]:
        """
        Get workflow definition.
        
        Args:
            definition_id: ID of the definition
        
        Returns:
            WorkflowDefinition or None
        """
        return await self.get(definition_id)
    
    async def get_version_history(
        self,
        account_id: UUID,
        slug: str
    ) -> List[WorkflowDefinition]:
        """
        Get version history for a workflow by slug.
        
        Args:
            account_id: Account ID
            slug: Workflow slug
        
        Returns:
            List of WorkflowDefinition versions
        """
        query = (
            select(WorkflowDefinition)
            .where(
                and_(
                    WorkflowDefinition.account_id == account_id,
                    WorkflowDefinition.slug == slug
                )
            )
            .order_by(WorkflowDefinition.created_at.desc())
        )
        
        result = await self.session.execute(query)
        return list(result.scalars().all())