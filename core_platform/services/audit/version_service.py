"""
Version Service

Provides version history abstraction on top of entity audit tables.
Versions = ordered audit rows per entity (version_id = audit row id, version_number = 1-based rank by performed_at ASC).
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class VersionService(BaseService):
    """Service for listing, fetching, and comparing entity versions from audit data."""

    def get_service_name(self) -> str:
        """Return service name for logging."""
        return "VersionService"

    async def list_versions(
        self,
        entity_type: str,
        entity_id: UUID,
        account_id: UUID,
        limit: int = 100,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List versions for an entity (oldest first), with version_number 1-based.

        Returns:
            versions: list of { version_id, version_number, performed_at, performed_by, action }
            total: total count
        """
        try:
            from core_platform.repositories.audit import AuditRepository

            audit_repo = AuditRepository(self.session)
            rows = await audit_repo.get_entity_history_asc(
                entity_type=entity_type,
                entity_id=entity_id,
                limit=limit,
                offset=offset
            )

            versions = []
            for i, row in enumerate(rows):
                version_number = offset + i + 1
                versions.append({
                    "version_id": row.get("id"),
                    "version_number": version_number,
                    "performed_at": row.get("performed_at"),
                    "performed_by": row.get("performed_by"),
                    "action": row.get("action"),
                })

            total = len(rows)
            if limit > 0 and (len(rows) == limit or offset > 0):
                total = await audit_repo.count_entity_history(
                    entity_type=entity_type,
                    entity_id=entity_id
                )

            return ServiceResult.success_result(
                data={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "versions": versions,
                    "total": total,
                },
                message=f"Found {len(versions)} versions"
            )

        except ValueError as e:
            logger.warning(f"Version list invalid entity type: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["INVALID_ENTITY_TYPE"]
            )
        except Exception as e:
            logger.error(f"Error listing versions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list versions",
                errors=[str(e)]
            )

    async def list_entities_with_versions(
        self,
        entity_type: str,
        account_id: Optional[UUID],
        limit: int = 50,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """
        List entities that have version history, with latest version info per entity.
        For list-by-entity-type UX: one row per entity with display_name, version_count, latest_*.
        """
        try:
            from core_platform.repositories.audit import AuditRepository

            audit_repo = AuditRepository(self.session)
            items = await audit_repo.get_entities_with_latest_version(
                entity_type=entity_type,
                account_id=account_id,
                limit=limit,
                offset=offset
            )
            total = await audit_repo.count_entities_with_versions(
                entity_type=entity_type,
                account_id=account_id
            )
            return ServiceResult.success_result(
                data={
                    "entity_type": entity_type,
                    "items": items,
                    "total": total,
                },
                message=f"Found {len(items)} entities with versions"
            )
        except ValueError as e:
            logger.warning(f"List entities with versions invalid entity type: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=["INVALID_ENTITY_TYPE"]
            )
        except Exception as e:
            logger.error(f"Error listing entities with versions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list entities with versions",
                errors=[str(e)]
            )

    async def get_version_snapshot(
        self,
        entity_type: str,
        entity_id: UUID,
        version_id: Optional[UUID] = None,
        version_number: Optional[int] = None,
        account_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get the snapshot (new_values + metadata) for a specific version.

        Specify either version_id (audit row id) or version_number (1-based).
        """
        if version_id is None and version_number is None:
            return ServiceResult.error_result(
                message="Either version_id or version_number must be provided",
                errors=["MISSING_VERSION_REF"]
            )

        try:
            from core_platform.repositories.audit import AuditRepository

            audit_repo = AuditRepository(self.session)

            if version_id is not None:
                row = await audit_repo.get_audit_row_by_version_id(
                    entity_type=entity_type,
                    entity_id=entity_id,
                    version_id=version_id
                )
                if row is None:
                    return ServiceResult.error_result(
                        message="Version not found",
                        errors=["NOT_FOUND"]
                    )
                return ServiceResult.success_result(
                    data={
                        "version_id": row.get("id"),
                        "version_number": None,  # optional to compute if needed
                        "performed_at": row.get("performed_at"),
                        "performed_by": row.get("performed_by"),
                        "action": row.get("action"),
                        "snapshot": row.get("new_values"),
                    },
                    message="Version snapshot"
                )

            # Resolve version_number to audit row
            rows = await audit_repo.get_entity_history_asc(
                entity_type=entity_type,
                entity_id=entity_id,
                limit=max(1, version_number),
                offset=0
            )
            if version_number is None or version_number < 1 or version_number > len(rows):
                return ServiceResult.error_result(
                    message="Version number out of range",
                    errors=["NOT_FOUND"]
                )
            row = rows[version_number - 1]
            return ServiceResult.success_result(
                data={
                    "version_id": row.get("id"),
                    "version_number": version_number,
                    "performed_at": row.get("performed_at"),
                    "performed_by": row.get("performed_by"),
                    "action": row.get("action"),
                    "snapshot": row.get("new_values"),
                },
                message="Version snapshot"
            )

        except ValueError as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["INVALID_ENTITY_TYPE"]
            )
        except Exception as e:
            logger.error(f"Error getting version snapshot: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get version snapshot",
                errors=[str(e)]
            )

    async def compare_versions(
        self,
        entity_type: str,
        entity_id: UUID,
        version_a: int,
        version_b: int,
        account_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Compare two versions by version_number (1-based).
        Returns field-level diff: list of { field, old_value, new_value }.
        version_a = older, version_b = newer (old_value from A, new_value from B).
        """
        if version_a == version_b:
            return ServiceResult.error_result(
                message="Version A and B must differ",
                errors=["BAD_REQUEST"]
            )

        try:
            from core_platform.repositories.audit import AuditRepository

            audit_repo = AuditRepository(self.session)
            rows = await audit_repo.get_entity_history_asc(
                entity_type=entity_type,
                entity_id=entity_id,
                limit=max(version_a, version_b),
                offset=0
            )

            idx_a = version_a - 1
            idx_b = version_b - 1
            if idx_a < 0 or idx_a >= len(rows) or idx_b < 0 or idx_b >= len(rows):
                return ServiceResult.error_result(
                    message="Version number out of range",
                    errors=["NOT_FOUND"]
                )

            row_a = rows[idx_a]
            row_b = rows[idx_b]
            snapshot_a = row_a.get("new_values") or {}
            snapshot_b = row_b.get("new_values") or {}

            # Ensure we treat version_a as "old" and version_b as "new"
            if version_a > version_b:
                snapshot_a, snapshot_b = snapshot_b, snapshot_a
                version_a, version_b = version_b, version_a

            all_keys = set(snapshot_a.keys()) | set(snapshot_b.keys())
            diff = []
            for key in sorted(all_keys):
                val_a = snapshot_a.get(key)
                val_b = snapshot_b.get(key)
                if val_a != val_b:
                    diff.append({
                        "field": key,
                        "old_value": val_a,
                        "new_value": val_b,
                    })

            return ServiceResult.success_result(
                data={
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "version_a": version_a,
                    "version_b": version_b,
                    "version_id_a": row_a.get("id"),
                    "version_id_b": row_b.get("id"),
                    "performed_at_a": row_a.get("performed_at"),
                    "performed_at_b": row_b.get("performed_at"),
                    "diff": diff,
                },
                message="Version comparison"
            )

        except ValueError as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=["INVALID_ENTITY_TYPE"]
            )
        except Exception as e:
            logger.error(f"Error comparing versions: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to compare versions",
                errors=[str(e)]
            )
