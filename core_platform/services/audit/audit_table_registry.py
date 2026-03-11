"""
Audit Table Registry

Centralized registry for mapping entity types to their audit tables.
Replaces hardcoded entity type checks in audit query service.
"""

from typing import Dict, Any, Optional, Type
from dataclasses import dataclass

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class AuditTableConfig:
    """
    Configuration for an entity's audit table.

    Contains all information needed to query audit history for an entity type.
    """

    entity_type: str
    """Entity type identifier (e.g., 'capex_proposal', 'user')"""

    audit_table_class: Type[Any]
    """SQLAlchemy audit table class"""

    entity_id_field: str
    """Name of the foreign key field pointing to the entity (e.g., 'proposal_id', 'user_id')"""

    performed_at_field: str = "performed_at"
    """Name of the timestamp field (default: 'performed_at')"""

    performed_by_field: str = "performed_by"
    """Name of the user field (default: 'performed_by')"""

    has_checksum: bool = False
    """Whether this audit table has a checksum field"""

    has_security_event: bool = False
    """Whether this audit table has an is_security_event field"""


class AuditTableRegistry:
    """
    Registry for entity audit table configurations.

    Replaces hardcoded entity type checks with configuration-based approach.

    Example:
        registry = get_audit_table_registry()

        # Get audit table config
        config = registry.get_config("capex_proposal")

        # Build query
        stmt = select(config.audit_table_class).where(
            getattr(config.audit_table_class, config.entity_id_field) == entity_id
        )
    """

    def __init__(self):
        """Initialize empty registry."""
        self._configs: Dict[str, AuditTableConfig] = {}

    def register(self, config: AuditTableConfig) -> None:
        """
        Register audit table configuration.

        Args:
            config: AuditTableConfig instance

        Raises:
            TypeError: If config is not AuditTableConfig
        """
        if not isinstance(config, AuditTableConfig):
            raise TypeError(
                f"{config} must be an instance of AuditTableConfig"
            )

        self._configs[config.entity_type] = config

    def get_config(self, entity_type: str) -> AuditTableConfig:
        """
        Get audit table configuration for entity type.

        Args:
            entity_type: Entity type identifier

        Returns:
            AuditTableConfig instance

        Raises:
            ValueError: If entity type not registered
        """
        if entity_type not in self._configs:
            raise ValueError(
                f"No audit table configuration registered for entity type: '{entity_type}'. "
                f"Registered types: {list(self._configs.keys())}"
            )

        return self._configs[entity_type]

    def is_registered(self, entity_type: str) -> bool:
        """
        Check if entity type is registered.

        Args:
            entity_type: Entity type identifier

        Returns:
            True if registered
        """
        return entity_type in self._configs

    def get_registered_types(self) -> list:
        """
        Get list of registered entity types.

        Returns:
            List of entity type identifiers
        """
        return list(self._configs.keys())


# Global singleton registry
_global_registry: Optional[AuditTableRegistry] = None


def get_audit_table_registry() -> AuditTableRegistry:
    """
    Get global audit table registry singleton.

    Returns:
        Global AuditTableRegistry instance

    Example:
        from core_platform.services.audit.audit_table_registry import get_audit_table_registry

        registry = get_audit_table_registry()
        config = registry.get_config('capex_proposal')
    """
    global _global_registry

    if _global_registry is None:
        reg = AuditTableRegistry()
        try:
            _register_default_configs(reg)
        except Exception as e:
            logger.error("Failed to register audit table configs: %s", e, exc_info=True)
            raise
        _global_registry = reg

    return _global_registry


def _register_default_configs(registry: AuditTableRegistry) -> None:
    """
    Register default audit table configurations.

    Args:
        registry: AuditTableRegistry to register configs in
    """
    # Import from specific modules so we don't pull in approval_threshold (deprecated)
    from core_platform.entities.audit.finance.capex.capex_proposal import CapExProposalAudit
    from core_platform.entities.audit.finance.capex.aop_project import AOPProjectAudit
    from core_platform.entities.audit.finance.budget_allocation import BudgetAllocationAudit
    from core_platform.entities.audit.core import (
        UserAuditLog,
        AccountAuditLog,
        WorkspaceAuditLog,
        DepartmentAuditLog,
    )
    from core_platform.entities.audit.rbac import RoleAuditLog

    # Register CapEx Proposal audit table
    registry.register(AuditTableConfig(
        entity_type="capex_proposal",
        audit_table_class=CapExProposalAudit,
        entity_id_field="proposal_id",
        has_checksum=True,
        has_security_event=False
    ))

    # Register AOP Project audit table (AOPProjectAudit uses entity_id from BaseAuditLog)
    registry.register(AuditTableConfig(
        entity_type="aop_project",
        audit_table_class=AOPProjectAudit,
        entity_id_field="entity_id",
        has_checksum=False,
        has_security_event=False
    ))

    # Register User audit table (UserAuditLog uses entity_id from BaseAuditLog)
    registry.register(AuditTableConfig(
        entity_type="user",
        audit_table_class=UserAuditLog,
        entity_id_field="entity_id",
        has_checksum=False,
        has_security_event=True
    ))

    # Register Role audit table (RoleAuditLog has role_id for the audited role)
    registry.register(AuditTableConfig(
        entity_type="role",
        audit_table_class=RoleAuditLog,
        entity_id_field="role_id",
        has_checksum=False,
        has_security_event=False
    ))

    # Register Account audit table (AccountAuditLog uses entity_id from BaseAuditLog)
    registry.register(AuditTableConfig(
        entity_type="account",
        audit_table_class=AccountAuditLog,
        entity_id_field="entity_id",
        has_checksum=False,
        has_security_event=False
    ))

    # Register Workspace audit table
    registry.register(AuditTableConfig(
        entity_type="workspace",
        audit_table_class=WorkspaceAuditLog,
        entity_id_field="entity_id",
        has_checksum=False,
        has_security_event=False
    ))

    # Register Department audit table
    registry.register(AuditTableConfig(
        entity_type="department",
        audit_table_class=DepartmentAuditLog,
        entity_id_field="entity_id",
        has_checksum=False,
        has_security_event=False
    ))

    # Register Budget Allocation audit table (BudgetAllocationAudit)
    registry.register(AuditTableConfig(
        entity_type="budget_allocation",
        audit_table_class=BudgetAllocationAudit,
        entity_id_field="entity_id",
        has_checksum=False,
        has_security_event=False
    ))
