"""
Audit Repository

Generic repository for querying audit logs across all entity types.
Uses AuditTableRegistry to support any registered entity type.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from sqlalchemy import select, desc, asc
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.base_repository import BaseRepository
from core_platform.services.audit.audit_table_registry import get_audit_table_registry, AuditTableConfig


class AuditRepository(BaseRepository):
    """
    Generic repository for audit log queries.

    Uses AuditTableRegistry to query the correct audit table for each entity type.
    Follows clean architecture - all database access goes through repositories.
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize audit repository.

        Args:
            session: SQLAlchemy async session
        """
        super().__init__(session)
        self.registry = get_audit_table_registry()

    async def get_entity_history(
        self,
        entity_type: str,
        entity_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get audit history for a specific entity.

        Args:
            entity_type: Type of entity (capex_proposal, aop_project, user, role)
            entity_id: Entity UUID
            start_date: Optional start date filter
            end_date: Optional end date filter
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            List of audit record dictionaries

        Raises:
            ValueError: If entity type not registered
        """
        if not self.registry.is_registered(entity_type):
            raise ValueError(
                f"Entity type '{entity_type}' not registered in audit table registry. "
                f"Registered types: {self.registry.get_registered_types()}"
            )

        config = self.registry.get_config(entity_type)
        audit_table = config.audit_table_class

        # Build query
        stmt = select(audit_table).where(
            getattr(audit_table, config.entity_id_field) == entity_id
        )

        # Apply date filters
        if start_date:
            stmt = stmt.where(
                getattr(audit_table, config.performed_at_field) >= start_date
            )
        if end_date:
            stmt = stmt.where(
                getattr(audit_table, config.performed_at_field) <= end_date
            )

        # Order and paginate
        stmt = stmt.order_by(desc(getattr(audit_table, config.performed_at_field)))
        stmt = stmt.limit(limit).offset(offset)

        # Execute query
        result = await self.session.execute(stmt)
        audits = result.scalars().all()

        # Convert to dictionaries
        return [self._audit_to_dict(audit, config) for audit in audits]

    async def get_user_activity(
        self,
        user_id: UUID,
        entity_types: Optional[List[str]] = None,
        action_types: Optional[List[str]] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get audit records for a specific user across entity types.

        Args:
            user_id: User UUID
            entity_types: Optional list of entity types to include
            action_types: Optional list of action types to filter
            start_date: Optional start date filter
            end_date: Optional end date filter
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            List of audit record dictionaries from all specified entity types

        Raises:
            ValueError: If any entity type not registered
        """
        # Default to all registered entity types
        if entity_types is None:
            entity_types = self.registry.get_registered_types()

        all_audits = []

        for entity_type in entity_types:
            if not self.registry.is_registered(entity_type):
                raise ValueError(
                    f"Entity type '{entity_type}' not registered in audit table registry"
                )

            config = self.registry.get_config(entity_type)
            audit_table = config.audit_table_class

            # Build query
            stmt = select(audit_table).where(
                getattr(audit_table, config.performed_by_field) == user_id
            )

            # Apply filters
            if action_types:
                stmt = stmt.where(audit_table.action.in_(action_types))
            if start_date:
                stmt = stmt.where(
                    getattr(audit_table, config.performed_at_field) >= start_date
                )
            if end_date:
                stmt = stmt.where(
                    getattr(audit_table, config.performed_at_field) <= end_date
                )

            # Order by date
            stmt = stmt.order_by(desc(getattr(audit_table, config.performed_at_field)))
            stmt = stmt.limit(limit)

            # Execute query
            result = await self.session.execute(stmt)
            audits = result.scalars().all()

            # Convert to dictionaries with entity type
            for audit in audits:
                audit_dict = self._audit_to_dict(audit, config)
                audit_dict["entity_type"] = entity_type
                all_audits.append(audit_dict)

        # Sort all audits by performed_at and apply pagination
        all_audits.sort(
            key=lambda x: x.get("performed_at") or "",
            reverse=True
        )

        return all_audits[offset:offset + limit]

    async def count_entity_history(
        self,
        entity_type: str,
        entity_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> int:
        """
        Count audit records for an entity.

        Args:
            entity_type: Type of entity
            entity_id: Entity UUID
            start_date: Optional start date filter
            end_date: Optional end date filter

        Returns:
            Count of matching audit records

        Raises:
            ValueError: If entity type not registered
        """
        if not self.registry.is_registered(entity_type):
            raise ValueError(
                f"Entity type '{entity_type}' not registered in audit table registry"
            )

        config = self.registry.get_config(entity_type)
        audit_table = config.audit_table_class

        # Build count query
        stmt = select(audit_table).where(
            getattr(audit_table, config.entity_id_field) == entity_id
        )

        if start_date:
            stmt = stmt.where(
                getattr(audit_table, config.performed_at_field) >= start_date
            )
        if end_date:
            stmt = stmt.where(
                getattr(audit_table, config.performed_at_field) <= end_date
            )

        result = await self.session.execute(stmt)
        audits = result.scalars().all()
        return len(audits)

    async def get_audits_by_entity_type(
        self,
        entity_type: str,
        action_types: Optional[List[str]] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get audit records for a specific entity type with optional action filtering.

        Useful for domain-specific audit queries (e.g., financial audits).

        Args:
            entity_type: Type of entity
            action_types: Optional list of action types to filter
            start_date: Optional start date filter
            end_date: Optional end date filter
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            List of audit record dictionaries

        Raises:
            ValueError: If entity type not registered
        """
        if not self.registry.is_registered(entity_type):
            raise ValueError(
                f"Entity type '{entity_type}' not registered in audit table registry"
            )

        config = self.registry.get_config(entity_type)
        audit_table = config.audit_table_class

        # Build query
        stmt = select(audit_table)

        # Apply action types filter
        if action_types:
            stmt = stmt.where(audit_table.action.in_(action_types))

        # Apply date filters
        if start_date:
            stmt = stmt.where(
                getattr(audit_table, config.performed_at_field) >= start_date
            )
        if end_date:
            stmt = stmt.where(
                getattr(audit_table, config.performed_at_field) <= end_date
            )

        # Order and paginate
        stmt = stmt.order_by(desc(getattr(audit_table, config.performed_at_field)))
        stmt = stmt.limit(limit).offset(offset)

        # Execute query
        result = await self.session.execute(stmt)
        audits = result.scalars().all()

        # Convert to dictionaries
        return [self._audit_to_dict(audit, config) for audit in audits]

    def _audit_to_dict(self, audit: Any, config: AuditTableConfig) -> Dict[str, Any]:
        """
        Convert audit record to dictionary.

        Args:
            audit: Audit record object
            config: Audit table configuration

        Returns:
            Dictionary representation of audit record
        """
        record = {
            "action": audit.action,
            "performed_at": audit.performed_at.isoformat() if audit.performed_at else None,
            "performed_by": str(audit.performed_by) if audit.performed_by else None,
            "old_values": audit.old_values,
            "new_values": audit.new_values,
            "changed_fields": audit.changed_fields,
            "reason": audit.reason,
        }

        # Add optional fields based on configuration
        if config.has_checksum:
            record["checksum"] = getattr(audit, "checksum", None)
        if config.has_security_event:
            record["is_security_event"] = getattr(audit, "is_security_event", False)

        return record
