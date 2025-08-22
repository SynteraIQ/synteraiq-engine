"""
Production-ready audited repository with soft delete and audit trail.

Provides transactional audit logging and comprehensive soft delete functionality.
"""

from __future__ import annotations
import logging
from typing import TypeVar, Generic, Optional, Dict, Any, Type, List
from uuid import UUID
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from .base_repository import BaseRepository
from ..entities.audit_log import AuditLog
from ..entities.audit_mixins import AuditAction

T = TypeVar("T")


class AuditedRepository(BaseRepository, Generic[T]):
    """
    Enhanced repository with automatic audit trail generation.
    
    Features:
    - Automatic audit logging for all mutations
    - Transactional consistency (audit + operation)
    - Soft delete with full tracking
    - Restore with audit trail
    - Bulk operations support
    """
    
    def __init__(
        self,
        model: Type[T],
        session: AsyncSession,
        audit_enabled: bool = True,
        current_user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ):
        """
        Initialize audited repository.
        
        Args:
            model: Entity model class
            session: Database session
            audit_enabled: Enable audit logging
            current_user_id: ID of user performing operations
            request_id: Request correlation ID
            session_id: Session correlation ID
        """
        super().__init__(model, session)
        self.audit_enabled = audit_enabled
        self.current_user_id = current_user_id
        self.request_id = request_id
        self.session_id = session_id
        self.logger = logging.getLogger(f"{__name__}.{self._model_name}")
    
    def with_context(
        self,
        user_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> 'AuditedRepository':
        """
        Create a new repository instance with updated context.
        
        Useful for setting user context in request handlers.
        """
        return AuditedRepository(
            model=self.model,
            session=self.session,
            audit_enabled=self.audit_enabled,
            current_user_id=user_id or self.current_user_id,
            request_id=request_id or self.request_id,
            session_id=session_id or self.session_id
        )
    
    async def _create_audit_log(
        self,
        entity: T,
        action: AuditAction,
        old_values: Optional[Dict[str, Any]] = None,
        new_values: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
        user_id: Optional[UUID] = None
    ) -> Optional[AuditLog]:
        """
        Create an audit log entry.
        
        Returns None if audit is disabled or entity doesn't support it.
        """
        if not self.audit_enabled:
            return None
        
        # Check if entity has audit support
        if not hasattr(entity, 'create_audit_entry'):
            return None
        
        try:
            audit_log = entity.create_audit_entry(
                action=action,
                user_id=user_id or self.current_user_id,
                old_values=old_values,
                new_values=new_values,
                reason=reason,
                metadata={
                    'request_id': self.request_id,
                    'session_id': self.session_id
                }
            )
            
            # Update audit log with request/session context
            audit_log.request_id = self.request_id
            audit_log.session_id = self.session_id
            
            self.session.add(audit_log)
            return audit_log
            
        except Exception as e:
            self.logger.error(f"Failed to create audit log: {e}")
            # Don't fail the operation if audit fails
            return None
    
    async def _get_entity_state(self, entity: T) -> Dict[str, Any]:
        """Get entity state for audit logging."""
        if hasattr(entity, 'get_audit_data'):
            return entity.get_audit_data()
        
        # Fallback to all non-private attributes
        return {
            key: value
            for key, value in entity.__dict__.items()
            if not key.startswith('_')
        }
    
    # ========= Enhanced Create Operations =========
    
    async def create(self, **kwargs) -> T:
        """Create entity with audit trail."""
        entity = await super().create(**kwargs)
        
        # Create audit log
        if self.audit_enabled:
            new_values = self._get_entity_state(entity)
            await self._create_audit_log(
                entity=entity,
                action=AuditAction.CREATE,
                new_values=await new_values if hasattr(new_values, '__await__') else new_values
            )
        
        return entity
    
    async def bulk_create(self, entities_data: List[Dict[str, Any]], batch_size: int = 1000) -> List[T]:
        """Bulk create with audit trail."""
        entities = await super().bulk_create(entities_data, batch_size)
        
        # Create audit logs for all entities
        if self.audit_enabled:
            for entity in entities:
                new_values = self._get_entity_state(entity)
                await self._create_audit_log(
                    entity=entity,
                    action=AuditAction.CREATE,
                    new_values=await new_values if hasattr(new_values, '__await__') else new_values
                )
        
        return entities
    
    # ========= Enhanced Update Operations =========
    
    async def update_by_id(self, id: UUID, **kwargs) -> Optional[T]:
        """Update entity with audit trail."""
        # Get current state before update
        entity = await self.get_by_id(id)
        if not entity:
            return None
        
        old_values = None
        if self.audit_enabled:
            old_values = self._get_entity_state(entity)
            old_values = await old_values if hasattr(old_values, '__await__') else old_values
        
        # Perform update
        for key, value in kwargs.items():
            if not self._has_attr(key):
                continue
            setattr(entity, key, value)
        
        # Set updated_by if available
        if self._has_attr("updated_by") and self.current_user_id:
            setattr(entity, "updated_by", self.current_user_id)
        
        if self._has_attr("updated_at"):
            setattr(entity, "updated_at", datetime.now(timezone.utc))
        
        await self.flush()
        
        # Create audit log
        if self.audit_enabled and old_values:
            new_values = self._get_entity_state(entity)
            new_values = await new_values if hasattr(new_values, '__await__') else new_values
            await self._create_audit_log(
                entity=entity,
                action=AuditAction.UPDATE,
                old_values=old_values,
                new_values=new_values
            )
        
        return entity
    
    # ========= Enhanced Soft Delete Operations =========
    
    async def soft_delete(
        self,
        id: UUID,
        reason: Optional[str] = None,
        user_id: Optional[UUID] = None
    ) -> Optional[T]:
        """
        Soft delete with full audit trail.
        
        Args:
            id: Entity ID to soft delete
            reason: Reason for deletion
            user_id: Override user performing deletion
            
        Returns:
            Deleted entity or None if not found
        """
        entity = await self.get_by_id(id)
        if not entity:
            return None
        
        # Check if entity supports soft delete
        if not hasattr(entity, 'soft_delete'):
            self.logger.warning(f"{self._model_name} does not support soft delete")
            return None
        
        # Get state before deletion
        old_values = None
        if self.audit_enabled:
            old_values = self._get_entity_state(entity)
            old_values = await old_values if hasattr(old_values, '__await__') else old_values
        
        # Perform soft delete
        deletion_user = user_id or self.current_user_id
        entity.soft_delete(user_id=deletion_user, reason=reason)
        
        # Update audit fields
        if self._has_attr("updated_by") and deletion_user:
            setattr(entity, "updated_by", deletion_user)
        
        await self.flush()
        
        # Create audit log
        if self.audit_enabled:
            await self._create_audit_log(
                entity=entity,
                action=AuditAction.DELETE,
                old_values=old_values,
                reason=reason,
                user_id=deletion_user
            )
        
        self.logger.info(f"Soft deleted {self._model_name} {id} by user {deletion_user}")
        return entity
    
    async def restore(
        self,
        id: UUID,
        reason: Optional[str] = None,
        user_id: Optional[UUID] = None
    ) -> Optional[T]:
        """
        Restore soft-deleted entity with audit trail.
        
        Args:
            id: Entity ID to restore
            reason: Reason for restoration
            user_id: Override user performing restoration
            
        Returns:
            Restored entity or None if not found or not deleted
        """
        # Get entity including soft-deleted
        stmt = select(self.model).where(self._col("id") == id)
        res = await self.session.execute(stmt)
        entity = res.scalar_one_or_none()
        
        if not entity:
            self.logger.debug(f"{self._model_name} {id} not found")
            return None
        
        if not hasattr(entity, 'restore'):
            self.logger.warning(f"{self._model_name} does not support restore")
            return None
        
        # Check if actually deleted
        if not getattr(entity, "deleted_at"):
            self.logger.debug(f"{self._model_name} {id} is not deleted")
            return None
        
        # Perform restore
        restoration_user = user_id or self.current_user_id
        entity.restore(user_id=restoration_user)
        
        await self.flush()
        
        # Create audit log
        if self.audit_enabled:
            new_values = self._get_entity_state(entity)
            new_values = await new_values if hasattr(new_values, '__await__') else new_values
            await self._create_audit_log(
                entity=entity,
                action=AuditAction.RESTORE,
                new_values=new_values,
                reason=reason,
                user_id=restoration_user
            )
        
        self.logger.info(f"Restored {self._model_name} {id} by user {restoration_user}")
        return entity
    
    async def hard_delete(self, id: UUID, reason: Optional[str] = None) -> bool:
        """
        Permanently delete entity with audit trail.
        
        WARNING: This cannot be undone!
        
        Args:
            id: Entity ID to permanently delete
            reason: Reason for permanent deletion
            
        Returns:
            True if deleted, False if not found
        """
        entity = await self.get_by_id(id)
        if not entity:
            return False
        
        # Get state before deletion for audit
        if self.audit_enabled:
            old_values = self._get_entity_state(entity)
            old_values = await old_values if hasattr(old_values, '__await__') else old_values
            
            # Create final audit log before deletion
            await self._create_audit_log(
                entity=entity,
                action=AuditAction.DELETE,
                old_values=old_values,
                reason=f"HARD DELETE: {reason}" if reason else "HARD DELETE"
            )
        
        # Perform hard delete
        result = await super().delete_by_id(id, soft=False)
        
        if result:
            self.logger.warning(f"Hard deleted {self._model_name} {id}")
        
        return result
    
    # ========= Bulk Operations =========
    
    async def bulk_soft_delete(
        self,
        ids: List[UUID],
        reason: Optional[str] = None,
        batch_size: int = 100
    ) -> int:
        """
        Bulk soft delete with audit trail.
        
        Args:
            ids: List of entity IDs to soft delete
            reason: Reason for deletion
            batch_size: Process in batches
            
        Returns:
            Number of entities deleted
        """
        deleted_count = 0
        
        for i in range(0, len(ids), batch_size):
            batch_ids = ids[i:i + batch_size]
            
            for entity_id in batch_ids:
                result = await self.soft_delete(entity_id, reason)
                if result:
                    deleted_count += 1
        
        return deleted_count
    
    async def bulk_restore(
        self,
        ids: List[UUID],
        reason: Optional[str] = None,
        batch_size: int = 100
    ) -> int:
        """
        Bulk restore soft-deleted entities.
        
        Args:
            ids: List of entity IDs to restore
            reason: Reason for restoration
            batch_size: Process in batches
            
        Returns:
            Number of entities restored
        """
        restored_count = 0
        
        for i in range(0, len(ids), batch_size):
            batch_ids = ids[i:i + batch_size]
            
            for entity_id in batch_ids:
                result = await self.restore(entity_id, reason)
                if result:
                    restored_count += 1
        
        return restored_count
    
    # ========= Query Methods =========
    
    async def find_deleted(
        self,
        filters: Optional[Dict[str, Any]] = None,
        offset: int = 0,
        limit: int = 100
    ) -> List[T]:
        """
        Find soft-deleted entities.
        
        Args:
            filters: Additional filters
            offset: Pagination offset
            limit: Pagination limit
            
        Returns:
            List of soft-deleted entities
        """
        if not self._has_attr("deleted_at"):
            return []
        
        stmt = select(self.model).where(self._col("deleted_at").isnot(None))
        
        if filters:
            for key, value in filters.items():
                if value is not None:
                    stmt = stmt.where(self._col(key) == value)
        
        stmt = stmt.offset(offset).limit(limit)
        stmt = stmt.order_by(self._col("deleted_at").desc())
        
        res = await self.session.execute(stmt)
        return list(res.scalars().all())
    
    async def get_audit_history(
        self,
        entity_id: UUID,
        limit: int = 100
    ) -> List[AuditLog]:
        """
        Get audit history for an entity.
        
        Args:
            entity_id: Entity ID
            limit: Maximum number of audit logs
            
        Returns:
            List of audit log entries
        """
        stmt = select(AuditLog).where(
            (AuditLog.entity_type == self._model_name) &
            (AuditLog.entity_id == entity_id)
        ).order_by(AuditLog.timestamp.desc()).limit(limit)
        
        res = await self.session.execute(stmt)
        return list(res.scalars().all())
    
    @asynccontextmanager
    async def audited_transaction(self, reason: Optional[str] = None):
        """
        Context manager for audited transactions.
        
        Ensures all operations within the context are audited.
        """
        try:
            async with self.transaction():
                self.logger.debug(f"Starting audited transaction: {reason}")
                yield self
                self.logger.debug(f"Completed audited transaction: {reason}")
        except Exception as e:
            self.logger.error(f"Audited transaction failed: {e}")
            raise