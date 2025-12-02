"""
Repository layer for Workflow Definition operations.

Handles all database operations for workflow definitions including
creation, updates, publishing, and querying with multi-tenant support.
"""

from typing import Any, Dict, List, Optional, Tuple, Type
from uuid import UUID
from datetime import datetime
from sqlalchemy import select, and_, or_, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import IntegrityError

from core_platform.entities.workflow import WorkflowDefinition
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.search import build_tokenized_search

class WorkflowDefinitionRepository(BaseRepository[WorkflowDefinition]):
    """Repository for workflow definition operations."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(WorkflowDefinition, session)
    
    async def create_definition(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        name: str,
        workflow_type: str,
        definition: Dict[str, Any],
        created_by: UUID,
        is_active: bool = False,
        **kwargs
    ) -> WorkflowDefinition:
        """
        Create a new workflow definition.
        
        Args:
            account_id: Account ID for multi-tenancy
            workspace_id: Optional workspace ID
            name: Workflow name
            workflow_type: Type[Any]of workflow
            definition: Workflow definition structure
            created_by: User creating the definition
            is_active: Whether workflow is active
            **kwargs: Additional fields (settings, etc.)
        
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
        
        workflow = WorkflowDefinition(
            account_id=account_id,
            workspace_id=workspace_id,
            name=name,
            workflow_type=workflow_type,
            definition=definition,
            is_active=is_active,
            created_by=created_by,
            settings=kwargs.get('settings', {}),
            description=kwargs.get('description')
        )
        
        self.session.add(workflow)
        await self.session.flush()
        return workflow
    
    async def update_definition(
        self,
        definition_id: UUID,
        definition_data: Optional[Dict[str, Any]] = None,
        updated_by: Optional[UUID] = None,
        **kwargs
    ) -> Optional[WorkflowDefinition]:
        """
        Update a workflow definition.

        Note: This is a thin data access layer method. Business rules
        (like whether active workflows can be updated) should be enforced
        in the service layer, not here.

        Args:
            definition_id: ID of the definition to update
            definition_data: Updated definition (optional)
            updated_by: User making the update
            **kwargs: Other fields to update (including is_active)

        Returns:
            Updated WorkflowDefinition or None if not found
        """
        definition = await self.get(definition_id)
        if not definition:
            return None

        # Update definition data
        if definition_data is not None:
            definition.definition = definition_data

        # Update other fields
        for key, value in kwargs.items():
            if hasattr(definition, key):
                setattr(definition, key, value)

        # Update audit fields
        if updated_by is not None:
            definition.updated_by = updated_by

        # Update timestamp handled by BaseEntity onupdate

        await self.session.flush()
        return definition
    
    async def list_by_account(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        is_active: Optional[bool] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        search: Optional[str] = None,
        skip: int = 0,
        limit: int = 100
    ) -> Tuple[ int]:
        """
        List workflow definitions for an account with filters.
        
        Args:
            account_id: Account ID
            workspace_id: Filter by workspace (optional)
            is_active: Filter by active status (optional)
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
        
        if is_active is not None:
            query = query.where(WorkflowDefinition.is_active == is_active)
        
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
            search_filter = build_tokenized_search(
                search_term=search,
                columns=[WorkflowDefinition.name, WorkflowDefinition.description],
                match_all=True
            )
            if search_filter is not None:
                query = query.where(search_filter)
        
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
    
    async def get_by_name_and_type(
        self,
        account_id: UUID,
        name: str,
        workflow_type: str,
        workspace_id: Optional[UUID] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get workflow definition by name and type.
        
        Args:
            account_id: Account ID
            name: Workflow name
            workflow_type: Type[Any]of workflow
            workspace_id: Workspace ID (optional)
        
        Returns:
            WorkflowDefinition or None
        """
        query = select(WorkflowDefinition).where(
            and_(
                WorkflowDefinition.account_id == account_id,
                WorkflowDefinition.name == name,
                WorkflowDefinition.workflow_type == workflow_type
            )
        )
        
        if workspace_id:
            query = query.where(
                or_(
                    WorkflowDefinition.workspace_id == workspace_id,
                    WorkflowDefinition.workspace_id.is_(None)
                )
            )
        
        # Get the first active one, or any if none are active
        query = query.order_by(WorkflowDefinition.is_active.desc(), WorkflowDefinition.updated_at.desc())
        
        result = await self.session.execute(query.limit(1))
        return result.scalar_one_or_none()

    async def list_with_filters(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        domain: Optional[str] = None,
        is_active: Optional[bool] = None,
        workflow_type: Optional[str] = None,
        search_term: Optional[str] = None,
        sort_by: str = "updated_at",
        sort_order: str = "desc",
        limit: int = 20,
        offset: int = 0
    ) -> Tuple[List[WorkflowDefinition], int]:
        """
        List workflow definitions with comprehensive filtering, search, and pagination.

        Args:
            account_id: Account ID
            workspace_id: Optional workspace filter
            domain: Optional domain filter
            is_active: Optional active status filter
            workflow_type: Optional workflow type filter
            search_term: Optional search term (searches name, slug, description)
            sort_by: Column to sort by
            sort_order: "asc" or "desc"
            limit: Max results
            offset: Pagination offset

        Returns:
            Tuple of (definitions list, total count)
        """
        # Build filters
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

        # Text search - tokenized multi-word search
        if search_term:
            columns = [WorkflowDefinition.name, WorkflowDefinition.slug]
            if hasattr(WorkflowDefinition, 'description'):
                columns.append(WorkflowDefinition.description)
            search_filter = build_tokenized_search(
                search_term=search_term,
                columns=columns,
                match_all=True
            )
            if search_filter is not None:
                filters.append(search_filter)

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
        definitions = list(result.scalars().all())

        return definitions, total

    async def list_visual_workflows(
        self,
        workspace_id: Optional[UUID] = None,
        include_inactive: bool = False
    ) -> List[WorkflowDefinition]:
        """
        List all visual workflows (React Flow) in a workspace.

        Args:
            workspace_id: Optional workspace filter (None for POC/all workspaces)
            include_inactive: Whether to include inactive workflows

        Returns:
            List of WorkflowDefinition entities with workflow_flavor='visual'
        """
        filters = [WorkflowDefinition.workflow_flavor == 'visual']

        if workspace_id is not None:
            filters.append(WorkflowDefinition.workspace_id == workspace_id)

        if not include_inactive:
            filters.append(WorkflowDefinition.is_active == True)

        query = select(WorkflowDefinition).where(and_(*filters))
        result = await self.session.execute(query)

        return list(result.scalars().all())

    async def get_latest_by_type(
        self,
        workspace_id: UUID,
        account_id: UUID,
        workflow_type: str,
        is_active: Optional[bool] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get the latest workflow definition by type.

        Returns the most recently updated workflow of the specified type.
        If is_active is True, only returns active workflows.
        If is_active is None, prefers active but falls back to inactive.

        Args:
            workspace_id: Workspace ID
            account_id: Account ID
            workflow_type: Type of workflow (e.g., 'capex_approval')
            is_active: Optional active status filter

        Returns:
            Latest WorkflowDefinition or None
        """
        filters = [
            WorkflowDefinition.workspace_id == workspace_id,
            WorkflowDefinition.account_id == str(account_id),
            WorkflowDefinition.workflow_type == workflow_type
        ]

        if is_active is True:
            filters.append(WorkflowDefinition.is_active == True)
        elif is_active is False:
            filters.append(WorkflowDefinition.is_active == False)
        # is_active=None means get any (prefer active, handled by ordering)

        query = select(WorkflowDefinition).where(and_(*filters))

        # Order by is_active DESC (active first), then updated_at DESC (newest first)
        query = query.order_by(
            WorkflowDefinition.is_active.desc(),
            WorkflowDefinition.updated_at.desc()
        ).limit(1)

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def activate(
        self,
        definition_id: UUID,
        activated_by: UUID
    ) -> WorkflowDefinition:
        """
        Activate a workflow definition.
        
        Args:
            definition_id: ID of definition to activate
            activated_by: User activating the definition
        
        Returns:
            Activated WorkflowDefinition
        
        Raises:
            ValueError: If definition not found or already active
        """
        definition = await self.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        if definition.is_active:
            raise ValueError("Workflow is already active")
        
        # Deactivate other workflows of same type in the workspace
        await self._deactivate_similar_workflows(
            account_id=definition.account_id,
            workspace_id=definition.workspace_id,
            workflow_type=definition.workflow_type,
            exclude_id=definition_id
        )
        
        # Activate this workflow
        definition.is_active = True
        definition.updated_by = activated_by
        
        # Add audit metadata
        if not definition.settings:
            definition.settings = {}
        
        if 'audit' not in definition.settings:
            definition.settings['audit'] = {}
            
        definition.settings['audit']['last_activation'] = {
            'activated_at': datetime.utcnow().isoformat(),
            'activated_by': str(activated_by)
        }
        
        await self.session.flush()
        return definition
    
    async def deactivate(
        self,
        definition_id: UUID,
        deactivated_by: UUID,
        reason: Optional[str] = None
    ) -> WorkflowDefinition:
        """
        Deactivate a workflow definition.
        
        Args:
            definition_id: ID of definition to deactivate
            deactivated_by: User deactivating the definition
            reason: Optional reason for deactivation
        
        Returns:
            Deactivated WorkflowDefinition
        
        Raises:
            ValueError: If definition not found or already inactive
        """
        definition = await self.get(definition_id)
        if not definition:
            raise ValueError(f"Workflow definition {definition_id} not found")
        
        if not definition.is_active:
            raise ValueError("Workflow is already inactive")
        
        # Deactivate the workflow
        definition.is_active = False
        definition.updated_by = deactivated_by
        
        # Store deactivation info in settings
        if not definition.settings:
            definition.settings = {}
        if 'audit' not in definition.settings:
            definition.settings['audit'] = {}
            
        definition.settings['audit']['last_deactivation'] = {
            'deactivated_at': datetime.utcnow().isoformat(),
            'deactivated_by': str(deactivated_by),
            'reason': reason if reason else 'Manual deactivation'
        }
        
        await self.session.flush()
        return definition
    
    async def _deactivate_similar_workflows(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID],
        workflow_type: str,
        exclude_id: Optional[UUID] = None
    ) -> None:
        """
        Deactivate similar workflows in the same workspace.
        """
        query = update(WorkflowDefinition).where(
            and_(
                WorkflowDefinition.account_id == account_id,
                WorkflowDefinition.workspace_id == workspace_id,
                WorkflowDefinition.workflow_type == workflow_type,
                WorkflowDefinition.is_active == True
            )
        )
        
        if exclude_id:
            query = query.where(WorkflowDefinition.id != exclude_id)
        
        query = query.values(is_active=False)
        await self.session.execute(query)
    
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
    
    async def list_by_type(
        self,
        account_id: UUID,
        workflow_type: str,
        workspace_id: Optional[UUID] = None,
        active_only: bool = False
    ) -> List[WorkflowDefinition]:
        """
        List workflow definitions by type.
        
        Args:
            account_id: Account ID
            workflow_type: Type[Any]of workflow
            workspace_id: Optional workspace filter
            active_only: Only return active workflows
        
        Returns:
            List of WorkflowDefinition
        """
        query = (
            select(WorkflowDefinition)
            .where(
                and_(
                    WorkflowDefinition.account_id == account_id,
                    WorkflowDefinition.workflow_type == workflow_type
                )
            )
        )
        
        if workspace_id:
            query = query.where(WorkflowDefinition.workspace_id == workspace_id)
        
        if active_only:
            query = query.where(WorkflowDefinition.is_active == True)
        
        query = query.order_by(WorkflowDefinition.updated_at.desc())

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_active_visual_workflow(
        self,
        workspace_id: Optional[UUID] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get the most recent active visual workflow for a workspace.

        Args:
            workspace_id: Optional workspace ID (None for account-level)

        Returns:
            WorkflowDefinition or None
        """
        query = select(WorkflowDefinition).where(
            and_(
                WorkflowDefinition.workflow_flavor == 'visual',
                WorkflowDefinition.is_active == True
            )
        ).order_by(WorkflowDefinition.created_at.desc())

        # Apply workspace filter if workspace_id is not None
        if workspace_id is not None:
            query = query.where(WorkflowDefinition.workspace_id == workspace_id)

        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_active_by_name_and_type(
        self,
        account_id: UUID,
        name: str,
        workflow_type: str,
        workspace_id: Optional[UUID] = None
    ) -> Optional[WorkflowDefinition]:
        """
        Get active workflow definition by name and type.

        Args:
            account_id: Account ID
            name: Workflow name
            workflow_type: Workflow type
            workspace_id: Optional workspace ID

        Returns:
            WorkflowDefinition or None
        """
        filter_conditions = [
            WorkflowDefinition.account_id == account_id,
            WorkflowDefinition.workflow_type == workflow_type,
            WorkflowDefinition.name == name,
            WorkflowDefinition.is_active == True
        ]

        # Only filter by workspace if provided
        if workspace_id is not None:
            filter_conditions.append(WorkflowDefinition.workspace_id == workspace_id)

        stmt = select(WorkflowDefinition).where(*filter_conditions)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()