"""
Feature Flag Repository

Data access layer for feature flag entities with hierarchy support and caching.
"""

from typing import Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, and_, or_, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.configuration.feature_flag import FeatureFlag, FeatureFlagAuditLog
from core_platform.repositories.base_repository import BaseRepository
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class FeatureFlagRepository(BaseRepository[FeatureFlag]):
    """
    Repository for feature flag data operations.
    
    Supports three-tier hierarchy:
    1. Workspace-level (highest priority)
    2. Account-level
    3. Global (lowest priority, fallback)
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(FeatureFlag, session)
    
    async def get_flag_value(
        self,
        flag_name: str,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> Optional[bool]:
        """
        Get feature flag value following hierarchy.
        
        Lookup order (highest priority first):
        1. Workspace-level flag (if workspace_id provided)
        2. Account-level flag (if account_id provided)
        3. Global flag
        
        Args:
            flag_name: Name of the feature flag
            workspace_id: Optional workspace ID for workspace-level override
            account_id: Optional account ID for account-level override
        
        Returns:
            Boolean value if flag exists in DB, None if not found (fallback to env var)
        """
        # Build query to check all hierarchy levels
        conditions = []
        
        # Workspace-level (highest priority)
        if workspace_id and account_id:
            conditions.append(
                and_(
                    FeatureFlag.flag_name == flag_name,
                    FeatureFlag.workspace_id == workspace_id,
                    FeatureFlag.account_id == account_id
                )
            )
        
        # Account-level
        if account_id:
            conditions.append(
                and_(
                    FeatureFlag.flag_name == flag_name,
                    FeatureFlag.workspace_id.is_(None),
                    FeatureFlag.account_id == account_id
                )
            )
        
        # Global level (lowest priority)
        conditions.append(
            and_(
                FeatureFlag.flag_name == flag_name,
                FeatureFlag.workspace_id.is_(None),
                FeatureFlag.account_id.is_(None)
            )
        )
        
        # Execute query with CASE statement for priority
        stmt = (
            select(FeatureFlag)
            .where(or_(*conditions))
            .order_by(
                # Order by priority: workspace > account > global
                FeatureFlag.workspace_id.desc().nulls_last(),
                FeatureFlag.account_id.desc().nulls_last()
            )
            .limit(1)
        )
        
        result = await self.session.execute(stmt)
        flag = result.scalar_one_or_none()
        
        if flag:
            logger.debug(f"Found DB override for {flag_name}: {flag.enabled} (scope: {flag.scope_level})")
            return flag.enabled
        
        logger.debug(f"No DB override found for {flag_name}, will use env var default")
        return None
    
    async def set_flag(
        self,
        flag_name: str,
        enabled: bool,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        description: Optional[str] = None,
        user_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> FeatureFlag:
        """
        Set a feature flag value (create or update).
        
        Args:
            flag_name: Name of the feature flag
            enabled: Whether the feature is enabled
            workspace_id: Optional workspace ID for workspace-level override
            account_id: Optional account ID for account-level override
            description: Optional description
            user_id: User making the change
            reason: Optional reason for the change
        
        Returns:
            The created or updated FeatureFlag
        """
        # Check if flag already exists at this scope
        existing = await self.get_flag_at_scope(flag_name, workspace_id, account_id)
        
        if existing:
            # Update existing flag
            old_value = existing.enabled
            existing.enabled = enabled
            existing.updated_by = user_id
            if description:
                existing.description = description
            
            await self.session.flush()
            
            # Create audit log
            await self._create_audit_log(
                feature_flag_id=existing.id,
                flag_name=flag_name,
                action="updated",
                old_value=old_value,
                new_value=enabled,
                workspace_id=workspace_id,
                account_id=account_id,
                changed_by=user_id,
                change_reason=reason
            )
            
            logger.info(f"Updated feature flag {flag_name} to {enabled} (scope: {existing.scope_level})")
            return existing
        else:
            # Create new flag
            flag = FeatureFlag(
                flag_name=flag_name,
                enabled=enabled,
                description=description,
                workspace_id=workspace_id,
                account_id=account_id,
                created_by=user_id,
                updated_by=user_id
            )
            
            self.session.add(flag)
            await self.session.flush()
            
            # Create audit log
            await self._create_audit_log(
                feature_flag_id=flag.id,
                flag_name=flag_name,
                action="created",
                old_value=None,
                new_value=enabled,
                workspace_id=workspace_id,
                account_id=account_id,
                changed_by=user_id,
                change_reason=reason
            )
            
            logger.info(f"Created feature flag {flag_name}={enabled} (scope: {flag.scope_level})")
            return flag
    
    async def get_flag_at_scope(
        self,
        flag_name: str,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> Optional[FeatureFlag]:
        """
        Get a flag at a specific scope level (exact match).
        
        Args:
            flag_name: Name of the feature flag
            workspace_id: Workspace ID (None for non-workspace scope)
            account_id: Account ID (None for global scope)
        
        Returns:
            FeatureFlag if found at exact scope, None otherwise
        """
        stmt = select(FeatureFlag).where(
            and_(
                FeatureFlag.flag_name == flag_name,
                FeatureFlag.workspace_id == workspace_id if workspace_id else FeatureFlag.workspace_id.is_(None),
                FeatureFlag.account_id == account_id if account_id else FeatureFlag.account_id.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_all_flags(
        self,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        include_global: bool = True
    ) -> List[FeatureFlag]:
        """
        Get all feature flags for a specific scope.
        
        Args:
            workspace_id: Optional workspace ID filter
            account_id: Optional account ID filter
            include_global: Whether to include global flags
        
        Returns:
            List of FeatureFlag entities
        """
        conditions = []
        
        # Workspace-level
        if workspace_id:
            conditions.append(
                and_(
                    FeatureFlag.workspace_id == workspace_id,
                    FeatureFlag.account_id == account_id
                )
            )
        
        # Account-level
        if account_id and not workspace_id:
            conditions.append(
                and_(
                    FeatureFlag.workspace_id.is_(None),
                    FeatureFlag.account_id == account_id
                )
            )
        
        # Global level
        if include_global:
            conditions.append(
                and_(
                    FeatureFlag.workspace_id.is_(None),
                    FeatureFlag.account_id.is_(None)
                )
            )
        
        if not conditions:
            return []
        
        stmt = select(FeatureFlag).where(or_(*conditions))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def delete_flag(
        self,
        flag_name: str,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
        reason: Optional[str] = None
    ) -> bool:
        """
        Delete a feature flag at a specific scope.
        
        Args:
            flag_name: Name of the feature flag
            workspace_id: Optional workspace ID
            account_id: Optional account ID
            user_id: User making the change
            reason: Optional reason for deletion
        
        Returns:
            True if deleted, False if not found
        """
        flag = await self.get_flag_at_scope(flag_name, workspace_id, account_id)
        
        if not flag:
            return False
        
        # Create audit log before deletion
        await self._create_audit_log(
            feature_flag_id=flag.id,
            flag_name=flag_name,
            action="deleted",
            old_value=flag.enabled,
            new_value=None,
            workspace_id=workspace_id,
            account_id=account_id,
            changed_by=user_id,
            change_reason=reason
        )
        
        await self.session.delete(flag)
        await self.session.flush()
        
        logger.info(f"Deleted feature flag {flag_name} (scope: {flag.scope_level})")
        return True
    
    async def get_all_flags_as_dict(
        self,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> Dict[str, bool]:
        """
        Get all flags as a dictionary of name -> enabled.
        
        Resolves hierarchy automatically for each flag.
        
        Args:
            workspace_id: Optional workspace ID
            account_id: Optional account ID
        
        Returns:
            Dictionary of flag_name -> enabled
        """
        flags = await self.get_all_flags(workspace_id, account_id, include_global=True)
        
        # Build dict with hierarchy resolution
        result = {}
        for flag in flags:
            # Only keep the highest priority value for each flag name
            if flag.flag_name not in result:
                result[flag.flag_name] = flag.enabled
            # If we already have this flag, only override if current one has higher priority
            elif flag.is_workspace_level and not result.get(f"_workspace_{flag.flag_name}"):
                result[flag.flag_name] = flag.enabled
            elif flag.is_account_level and not result.get(f"_account_{flag.flag_name}"):
                result[flag.flag_name] = flag.enabled
        
        return result
    
    async def get_audit_logs(
        self,
        flag_name: Optional[str] = None,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None,
        limit: int = 100
    ) -> List[FeatureFlagAuditLog]:
        """
        Get audit logs for feature flag changes.
        
        Args:
            flag_name: Optional filter by flag name
            workspace_id: Optional filter by workspace
            account_id: Optional filter by account
            limit: Maximum number of records to return
        
        Returns:
            List of audit log entries
        """
        conditions = []
        
        if flag_name:
            conditions.append(FeatureFlagAuditLog.flag_name == flag_name)
        if workspace_id:
            conditions.append(FeatureFlagAuditLog.workspace_id == workspace_id)
        if account_id:
            conditions.append(FeatureFlagAuditLog.account_id == account_id)
        
        stmt = (
            select(FeatureFlagAuditLog)
            .order_by(FeatureFlagAuditLog.changed_at.desc())
            .limit(limit)
        )
        
        if conditions:
            stmt = stmt.where(and_(*conditions))
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def _create_audit_log(
        self,
        feature_flag_id: UUID,
        flag_name: str,
        action: str,
        old_value: Optional[bool],
        new_value: Optional[bool],
        workspace_id: Optional[UUID],
        account_id: Optional[UUID],
        changed_by: Optional[UUID],
        change_reason: Optional[str]
    ) -> FeatureFlagAuditLog:
        """Create an audit log entry for a feature flag change."""
        audit_log = FeatureFlagAuditLog(
            feature_flag_id=feature_flag_id,
            flag_name=flag_name,
            action=action,
            old_value=old_value,
            new_value=new_value,
            workspace_id=workspace_id,
            account_id=account_id,
            changed_by=changed_by,
            change_reason=change_reason
        )
        
        self.session.add(audit_log)
        await self.session.flush()
        
        return audit_log

