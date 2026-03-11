"""
Audit Repository

Generic repository for querying audit logs across all entity types.
Uses AuditTableRegistry to support any registered entity type.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from sqlalchemy import select, desc, asc, func, text
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.repositories.base_repository import BaseRepository
from core_platform.services.audit.audit_table_registry import get_audit_table_registry, AuditTableConfig
from core_platform.entities.audit.base import BaseAuditLog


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
        super().__init__(BaseAuditLog, session)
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

    async def get_entity_history_asc(
        self,
        entity_type: str,
        entity_id: UUID,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        Get audit history for a specific entity ordered by performed_at ASC.

        Used for version history: version 1 = first change, version N = N-th change.
        Each record includes audit row id as version_id.

        Args:
            entity_type: Type of entity (capex_proposal, aop_project, user, role)
            entity_id: Entity UUID
            start_date: Optional start date filter
            end_date: Optional end date filter
            limit: Maximum records to return
            offset: Pagination offset

        Returns:
            List of audit record dictionaries with id (version_id), ordered oldest first
        """
        if not self.registry.is_registered(entity_type):
            raise ValueError(
                f"Entity type '{entity_type}' not registered in audit table registry. "
                f"Registered types: {self.registry.get_registered_types()}"
            )

        config = self.registry.get_config(entity_type)
        audit_table = config.audit_table_class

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

        stmt = stmt.order_by(asc(getattr(audit_table, config.performed_at_field)))
        stmt = stmt.limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        audits = result.scalars().all()
        return [self._audit_to_dict(audit, config) for audit in audits]

    async def get_audit_row_by_version_id(
        self,
        entity_type: str,
        entity_id: UUID,
        version_id: UUID
    ) -> Optional[Dict[str, Any]]:
        """
        Get a single audit row by entity type, entity id, and version id (audit row id).

        Returns None if not found. Used for version snapshot and compare.
        """
        if not self.registry.is_registered(entity_type):
            raise ValueError(
                f"Entity type '{entity_type}' not registered in audit table registry. "
                f"Registered types: {self.registry.get_registered_types()}"
            )

        config = self.registry.get_config(entity_type)
        audit_table = config.audit_table_class

        stmt = select(audit_table).where(
            getattr(audit_table, config.entity_id_field) == entity_id,
            audit_table.id == version_id
        )
        result = await self.session.execute(stmt)
        audit = result.scalar_one_or_none()
        if audit is None:
            return None
        return self._audit_to_dict(audit, config)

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
            "id": str(audit.id) if getattr(audit, "id", None) else None,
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

    def _display_name_from_audit(self, audit: Any, entity_type: str) -> str:
        """Derive display name from audit row when available (denormalized fields)."""
        if entity_type == "capex_proposal":
            return (getattr(audit, "proposal_no", None) or "") or ""
        if entity_type == "aop_project":
            return (getattr(audit, "project_no", None) or getattr(audit, "project_name", None) or "") or ""
        if entity_type == "user":
            return (getattr(audit, "affected_email", None) or "") or ""
        if entity_type == "role":
            return (getattr(audit, "role_name", None) or "") or ""
        if entity_type == "account":
            return (getattr(audit, "account_name", None) or getattr(audit, "account_slug", None) or "") or ""
        if entity_type == "workspace":
            return (getattr(audit, "workspace_name", None) or getattr(audit, "workspace_slug", None) or "") or ""
        if entity_type == "department":
            return (getattr(audit, "department_name", None) or getattr(audit, "department_code", None) or "") or ""
        if entity_type == "budget_allocation":
            return (getattr(audit, "budget_display", None) or "") or ""
        return ""

    async def get_entities_with_latest_version(
        self,
        entity_type: str,
        account_id: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        List entities that have at least one audit record, with latest version info.
        One row per entity: entity_id, display_name, version_count, latest_version_id,
        latest_performed_at, latest_performed_by, latest_action.
        """
        if not self.registry.is_registered(entity_type):
            raise ValueError(
                f"Entity type '{entity_type}' not registered in audit table registry. "
                f"Registered types: {self.registry.get_registered_types()}"
            )

        config = self.registry.get_config(entity_type)
        audit_table = config.audit_table_class
        id_col = getattr(audit_table, config.entity_id_field)
        at_col = getattr(audit_table, config.performed_at_field)
        if entity_type == "role":
            try:
                return await self._get_entities_with_latest_version_impl(
                    entity_type, config, audit_table, id_col, at_col, account_id, limit, offset
                )
            except Exception as e:
                err_msg = str(e).lower()
                if "role_id" in err_msg and ("does not exist" in err_msg or "undefinedcolumn" in err_msg):
                    return await self._get_entities_with_latest_version_role_legacy(limit, offset)
                raise
        return await self._get_entities_with_latest_version_impl(
            entity_type, config, audit_table, id_col, at_col, account_id, limit, offset
        )

    async def _get_entities_with_latest_version_impl(
        self,
        entity_type: str,
        config: AuditTableConfig,
        audit_table: Any,
        id_col: Any,
        at_col: Any,
        account_id: Optional[UUID],
        limit: int,
        offset: int,
    ) -> List[Dict[str, Any]]:
        # Subquery: one row per entity (latest by performed_at), with row_number
        row_num = func.row_number().over(
            partition_by=id_col,
            order_by=desc(at_col)
        ).label("rn")
        subq = select(
            audit_table,
            row_num
        ).select_from(audit_table)
        if account_id is not None and hasattr(audit_table, "account_id"):
            subq = subq.where(audit_table.account_id == account_id)
        subq = subq.subquery()

        # Count per entity (for version_count)
        count_stmt = select(
            id_col,
            func.count().label("version_count")
        ).select_from(audit_table)
        if account_id is not None and hasattr(audit_table, "account_id"):
            count_stmt = count_stmt.where(audit_table.account_id == account_id)
        count_stmt = count_stmt.group_by(id_col)
        count_subq = count_stmt.subquery()

        # From subq select where rn == 1, join counts
        inner = select(subq).where(subq.c.rn == 1).subquery()
        id_inner = getattr(inner.c, config.entity_id_field)
        id_count = getattr(count_subq.c, config.entity_id_field)
        stmt = select(
            id_inner.label("entity_id"),
            inner.c.id.label("latest_version_id"),
            inner.c.performed_at.label("latest_performed_at"),
            inner.c.performed_by.label("latest_performed_by"),
            inner.c.action.label("latest_action"),
            count_subq.c.version_count,
        ).select_from(
            inner.join(count_subq, id_inner == id_count)
        ).order_by(
            desc(inner.c.performed_at)
        ).limit(limit).offset(offset)

        # count_subq has columns: entity_id_field (same name as in audit_table), version_count
        # So we need to join on the right column name. count_subq columns are named by the attribute - for proposal_id it's proposal_id.
        # Let me fix the join: count_subq has id_col under its original name. So count_subq.c.proposal_id for capex, etc.
        # Actually in count_stmt we have id_col which is audit_table.proposal_id (or entity_id, role_id). So count_subq will have that column with the same name. So getattr(count_subq.c, config.entity_id_field) should work.
        result = await self.session.execute(stmt)
        rows = result.all()

        out = []
        for row in rows:
            # Re-fetch the audit row to get display name (we have latest_version_id)
            # Avoid N+1: we already have entity_id, latest_*; display_name we can get from new_values or a single batch
            # For now add display_name by doing a quick lookup - we need the audit row. Actually we don't have the full audit row in the select. So we need to either select display columns in the subquery or do a second query. Easiest: include in the subquery the display column. So the "latest" subquery should also select proposal_no, project_no, etc. That means the subquery selects audit_table + row_num, and when we select from inner we can select getattr(inner.c, 'proposal_no', None) etc. But the inner subquery columns come from audit_table - so inner has proposal_no for capex, project_no for aop, etc. So we can add to stmt: inner.c.proposal_no if entity_type == 'capex_proposal' else null(), but that's messy. Simpler: after we get the list of (entity_id, latest_version_id, ...), do one batch query to get display names. We have latest_version_id list; we could fetch those audit rows and get display name. So: for each row in rows, we have entity_id, latest_version_id. To get display_name we need to fetch the audit row by latest_version_id. That's N+1. Better: in the first query, select from the "latest" subquery also the display column. So the subquery is "select audit_table.*, row_number()...". Then inner has all audit columns. So we can select inner.c.proposal_no (but that column might not exist for aop). So we need a union of optional columns or we select a coalesce of display columns. In raw SQL we could do: SELECT entity_id, id, performed_at, ..., COALESCE(proposal_no, project_no, project_name, affected_email, role_name, '') AS display_name. But in SQLAlchemy each table has different columns. So the clean approach: after getting rows, do one more query that fetches the audit rows by id (latest_version_id) to get display names. So we have list of version_ids, then select * from audit_table where id in (...). Then build a map version_id -> display_name. So two queries total, no N+1.
            out.append({
                "entity_id": str(row.entity_id),
                "latest_version_id": str(row.latest_version_id),
                "latest_performed_at": row.latest_performed_at.isoformat() if row.latest_performed_at else None,
                "latest_performed_by": str(row.latest_performed_by) if row.latest_performed_by else None,
                "latest_action": row.latest_action,
                "version_count": row.version_count,
                "display_name": None,  # filled below
            })

        if not out:
            return out

        version_ids = [UUID(r["latest_version_id"]) for r in out]
        # Batch fetch audit rows by id to get display names (audit table varies by entity_type)
        fetch_stmt = select(audit_table).where(audit_table.id.in_(version_ids))
        fetch_result = await self.session.execute(fetch_stmt)
        audits = {a.id: a for a in fetch_result.scalars().all()}
        for r in out:
            aid = UUID(r["latest_version_id"])
            audit = audits.get(aid)
            r["display_name"] = self._display_name_from_audit(audit, entity_type) if audit else (r["entity_id"][:8] + "…")

        return out

    async def count_entities_with_versions(
        self,
        entity_type: str,
        account_id: Optional[UUID] = None
    ) -> int:
        """Count distinct entities that have at least one audit record."""
        if not self.registry.is_registered(entity_type):
            raise ValueError(
                f"Entity type '{entity_type}' not registered in audit table registry. "
                f"Registered types: {self.registry.get_registered_types()}"
            )
        config = self.registry.get_config(entity_type)
        audit_table = config.audit_table_class
        id_col = getattr(audit_table, config.entity_id_field)
        if entity_type == "role":
            try:
                stmt = select(func.count(func.distinct(id_col))).select_from(audit_table)
                if account_id is not None and hasattr(audit_table, "account_id"):
                    stmt = stmt.where(audit_table.account_id == account_id)
                result = await self.session.execute(stmt)
                return result.scalar() or 0
            except Exception as e:
                err_msg = str(e).lower()
                if "role_id" in err_msg and ("does not exist" in err_msg or "undefinedcolumn" in err_msg):
                    result = await self.session.execute(text("SELECT count(DISTINCT entity_id) FROM role_audit_logs"))
                    return result.scalar() or 0
                raise
        stmt = select(func.count(func.distinct(id_col))).select_from(audit_table)
        if account_id is not None and hasattr(audit_table, "account_id"):
            stmt = stmt.where(audit_table.account_id == account_id)
        result = await self.session.execute(stmt)
        return result.scalar() or 0
