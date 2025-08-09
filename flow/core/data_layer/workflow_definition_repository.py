"""
Repository for workflow definition CRUD operations.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core_platform.entities.core.workflow_types import (
    WorkflowDefinition,
    WorkflowStatus as WorkflowDefinitionStatus
)
from core_platform.data_layer.base_repository import BaseRepository


class WorkflowDefinitionRepository(BaseRepository[WorkflowDefinition]):
    """Repository for workflow definition operations."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowDefinition, session)
    
    async def create_with_version(
        self,
        definition: WorkflowDefinition,
        created_by: Optional[UUID] = None
    ) -> WorkflowDefinition:
        """
        Create a workflow definition with initial version.
        """
        # Set audit fields
        if created_by:
            definition.created_by = created_by
            definition.updated_by = created_by
        
        # Add definition
        self.session.add(definition)
        await self.session.flush()
        
        # Create initial version
        initial_version = WorkflowDefinitionVersion(
            definition_id=definition.id,
            version_number=1,
            version_tag=definition.current_version,
            schema_json=definition.schema_json,
            change_summary="Initial version",
            created_by=created_by
        )
        self.session.add(initial_version)
        
        await self.session.flush()
        return definition
    
    async def get_by_slug(
        self,
        slug: str,
        account_id: Optional[UUID] = None
    ) -> Optional[WorkflowDefinition]:
        """Get workflow definition by slug."""
        stmt = select(WorkflowDefinition).where(
            and_(
                WorkflowDefinition.slug == slug,
                WorkflowDefinition.account_id == account_id
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_with_versions(
        self,
        definition_id: UUID
    ) -> Optional[WorkflowDefinition]:
        """Get workflow definition with all its versions."""
        stmt = (
            select(WorkflowDefinition)
            .options(selectinload(WorkflowDefinition.versions))
            .where(WorkflowDefinition.id == definition_id)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_by_account(
        self,
        account_id: Optional[UUID] = None,
        status: Optional[WorkflowDefinitionStatus] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[WorkflowDefinition]:
        """
        List workflow definitions for an account.
        
        Args:
            account_id: Account ID (None for global workflows)
            status: Filter by status
            category: Filter by category
            tags: Filter by tags (any match)
            skip: Number of records to skip
            limit: Maximum number of records to return
        """
        stmt = select(WorkflowDefinition)
        
        # Account filter (include global if account_id provided)
        if account_id:
            stmt = stmt.where(
                or_(
                    WorkflowDefinition.account_id == account_id,
                    WorkflowDefinition.account_id.is_(None)  # Global workflows
                )
            )
        else:
            stmt = stmt.where(WorkflowDefinition.account_id.is_(None))
        
        # Status filter
        if status:
            stmt = stmt.where(WorkflowDefinition.status == status)
        
        # Category filter
        if category:
            stmt = stmt.where(WorkflowDefinition.category == category)
        
        # Tags filter (any match)
        if tags:
            # Use JSON contains for PostgreSQL
            tag_conditions = []
            for tag in tags:
                tag_conditions.append(
                    func.jsonb_contains(
                        WorkflowDefinition.tags,
                        func.jsonb_build_array(tag)
                    )
                )
            stmt = stmt.where(or_(*tag_conditions))
        
        # Pagination
        stmt = stmt.offset(skip).limit(limit)
        
        # Order by updated_at desc
        stmt = stmt.order_by(WorkflowDefinition.updated_at.desc())
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def publish(
        self,
        definition_id: UUID,
        published_by: UUID
    ) -> WorkflowDefinition:
        """Publish a workflow definition."""
        definition = await self.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        definition.status = WorkflowDefinitionStatus.PUBLISHED
        definition.published_at = func.now()
        definition.published_by = published_by
        definition.updated_by = published_by
        
        await self.session.flush()
        return definition
    
    async def deprecate(
        self,
        definition_id: UUID,
        updated_by: UUID
    ) -> WorkflowDefinition:
        """Deprecate a workflow definition."""
        definition = await self.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        definition.status = WorkflowDefinitionStatus.DEPRECATED
        definition.updated_by = updated_by
        
        await self.session.flush()
        return definition
    
    async def create_version(
        self,
        definition_id: UUID,
        schema_json: Dict[str, Any],
        version_tag: str,
        change_summary: Optional[str] = None,
        created_by: Optional[UUID] = None
    ) -> WorkflowDefinitionVersion:
        """
        Create a new version of a workflow definition.
        """
        # Get current max version number
        stmt = (
            select(func.max(WorkflowDefinitionVersion.version_number))
            .where(WorkflowDefinitionVersion.definition_id == definition_id)
        )
        result = await self.session.execute(stmt)
        max_version = result.scalar() or 0
        
        # Create new version
        new_version = WorkflowDefinitionVersion(
            definition_id=definition_id,
            version_number=max_version + 1,
            version_tag=version_tag,
            schema_json=schema_json,
            change_summary=change_summary,
            created_by=created_by
        )
        self.session.add(new_version)
        
        # Update definition's current version
        definition = await self.get(definition_id)
        if definition:
            definition.current_version = version_tag
            definition.schema_json = schema_json
            definition.updated_by = created_by
        
        await self.session.flush()
        return new_version
    
    async def get_version(
        self,
        definition_id: UUID,
        version_tag: str
    ) -> Optional[WorkflowDefinitionVersion]:
        """Get a specific version of a workflow definition."""
        stmt = select(WorkflowDefinitionVersion).where(
            and_(
                WorkflowDefinitionVersion.definition_id == definition_id,
                WorkflowDefinitionVersion.version_tag == version_tag
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def rollback_to_version(
        self,
        definition_id: UUID,
        version_tag: str,
        updated_by: UUID
    ) -> WorkflowDefinition:
        """
        Rollback a workflow definition to a specific version.
        """
        # Get the version
        version = await self.get_version(definition_id, version_tag)
        if not version:
            raise ValueError(f"Version {version_tag} not found for definition {definition_id}")
        
        # Update definition with version's schema
        definition = await self.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        definition.schema_json = version.schema_json
        definition.current_version = version.version_tag
        definition.updated_by = updated_by
        
        # Create a new version entry for the rollback
        await self.create_version(
            definition_id=definition_id,
            schema_json=version.schema_json,
            version_tag=f"{version.version_tag}-rollback",
            change_summary=f"Rolled back to version {version.version_tag}",
            created_by=updated_by
        )
        
        await self.session.flush()
        return definition
    
    async def search(
        self,
        query: str,
        account_id: Optional[UUID] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[WorkflowDefinition]:
        """
        Search workflow definitions by name or description.
        """
        stmt = select(WorkflowDefinition)
        
        # Account filter
        if account_id:
            stmt = stmt.where(
                or_(
                    WorkflowDefinition.account_id == account_id,
                    WorkflowDefinition.account_id.is_(None)
                )
            )
        
        # Search filter
        search_pattern = f"%{query}%"
        stmt = stmt.where(
            or_(
                WorkflowDefinition.name.ilike(search_pattern),
                WorkflowDefinition.description.ilike(search_pattern),
                WorkflowDefinition.slug.ilike(search_pattern)
            )
        )
        
        # Only return non-deprecated
        stmt = stmt.where(
            WorkflowDefinition.status != WorkflowDefinitionStatus.DEPRECATED
        )
        
        # Pagination and ordering
        stmt = stmt.offset(skip).limit(limit)
        stmt = stmt.order_by(WorkflowDefinition.name)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())