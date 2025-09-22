"""
Permission Registry - Centralized permission management

Maintains a registry of all available permissions in the system,
supporting dynamic discovery, registration, and validation.
Loads permissions from JSON configuration file.
"""

from typing import Dict, List, Set, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import re
import json
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.utils.logging import get_logger
from core_platform.exceptions.business import ValidationException

logger = get_logger(__name__)


class PermissionLevel(Enum):
    """Permission hierarchy levels."""
    SYSTEM = "system"      # Platform-level permissions
    PLATFORM = "platform"  # Cross-domain permissions
    DOMAIN = "domain"      # Domain-specific permissions
    CUSTOM = "custom"      # Account-specific permissions


@dataclass
class PermissionDefinition:
    """
    Definition of a permission in the registry.

    Attributes:
        key: Unique permission key (e.g., "proposal.approve")
        name: Human-readable name
        description: Detailed description
        level: Permission level
        category: Category for grouping
        dependencies: Other permissions this depends on
        implies: Permissions this automatically grants
        requires_context: Required context (workspace, resource)
        metadata: Additional metadata
    """
    key: str
    name: str
    description: str
    level: PermissionLevel
    category: str
    dependencies: List[str] = field(default_factory=list)
    implies: List[str] = field(default_factory=list)
    requires_context: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class PermissionRegistry(BaseService):
    """
    Central registry for all system permissions.

    Maintains a complete catalog of available permissions,
    their relationships, and validation rules.
    """

    # Singleton instance
    _instance: Optional['PermissionRegistry'] = None
    _initialized: bool = False

    def __new__(cls, session: Optional[AsyncSession] = None):
        """Ensure singleton instance."""
        if not cls._instance:
            cls._instance = super().__new__(cls)
            # Initialize instance attributes
            cls._instance._permissions = {}
            cls._instance._categories = {}
            cls._instance._dependencies = {}
            cls._instance._implications = {}
        return cls._instance

    def __init__(self, session: Optional[AsyncSession] = None):
        """Initialize registry (only once)."""
        if not self.__class__._initialized:
            super().__init__(session)
            # Initialize instance storage if not already done
            if not hasattr(self, '_permissions'):
                self._permissions = {}
                self._categories = {}
                self._dependencies = {}
                self._implications = {}
            self._initialize_registry()
            self.__class__._initialized = True

    def get_service_name(self) -> str:
        """Get service name for logging."""
        return "PermissionRegistry"

    def _initialize_registry(self):
        """Initialize by loading permissions from JSON configuration."""
        self._load_from_json()
        logger.info(f"Permission registry initialized with {len(self._permissions)} permissions")

    def get_all(self) -> Dict[str, PermissionDefinition]:
        """Get all registered permissions."""
        return self._permissions.copy()

    def _load_from_json(self):
        """Load permissions from JSON configuration file."""
        # Get the path to the permissions.json file
        config_path = Path(__file__).parent.parent.parent / "configuration" / "permissions.json"

        if not config_path.exists():
            logger.error(f"Permissions configuration file not found: {config_path}")
            raise FileNotFoundError(f"Permissions configuration file not found: {config_path}")

        try:
            with open(config_path, 'r') as f:
                config = json.load(f)

            # Load each permission from the configuration
            for perm_data in config.get('permissions', []):
                # Map JSON fields to PermissionDefinition
                perm = PermissionDefinition(
                    key=perm_data['key'],
                    name=perm_data.get('name', perm_data['key']),
                    description=perm_data.get('description', ''),
                    level=PermissionLevel(perm_data.get('level', 'domain')),
                    category=perm_data.get('category', 'general'),
                    dependencies=perm_data.get('dependencies', []),
                    implies=perm_data.get('implies', []),
                    requires_context=perm_data.get('requires_context', []),
                    metadata={
                        'ui_visible': perm_data.get('ui_visible', True),
                        'ui_display_name': perm_data.get('ui_display_name', perm_data.get('name', perm_data['key'])),
                        'icon': perm_data.get('icon'),
                        'order': perm_data.get('order', 999)
                    }
                )
                self.register(perm)

            logger.info(f"Loaded {len(self._permissions)} permissions from configuration")

        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in permissions configuration: {e}")
            raise ValidationException(f"Invalid permissions configuration: {e}")
        except Exception as e:
            logger.error(f"Error loading permissions configuration: {e}")
            raise

    # ---------- Registration Methods ----------

    def register(self, definition: PermissionDefinition) -> None:
        """
        Register a permission in the registry.

        Args:
            definition: Permission definition to register
        """
        if definition.key in self._permissions:
            logger.warning(f"Permission {definition.key} already registered, updating")

        self._permissions[definition.key] = definition

        # Update category index
        if definition.category not in self._categories:
            self._categories[definition.category] = []
        if definition.key not in self._categories[definition.category]:
            self._categories[definition.category].append(definition.key)

        # Update dependency graph
        if definition.dependencies:
            self._dependencies[definition.key] = set(definition.dependencies)

        # Update implication graph
        if definition.implies:
            self._implications[definition.key] = set(definition.implies)

    def register_batch(self, definitions: List[PermissionDefinition]) -> None:
        """
        Register multiple permissions at once.

        Args:
            definitions: List of permission definitions
        """
        for definition in definitions:
            self.register(definition)

    # ---------- Query Methods ----------

    def get(self, key: str) -> Optional[PermissionDefinition]:
        """
        Get a permission by key.

        Args:
            key: Permission key

        Returns:
            Permission definition or None
        """
        return self._permissions.get(key)

    def exists(self, key: str) -> bool:
        """
        Check if a permission exists.

        Args:
            key: Permission key

        Returns:
            True if permission exists
        """
        return key in self._permissions

    def list_by_category(self, category: str) -> List[PermissionDefinition]:
        """
        List all permissions in a category.

        Args:
            category: Category name

        Returns:
            List of permission definitions
        """
        keys = self._categories.get(category, [])
        return [self._permissions[key] for key in keys if key in self._permissions]

    def list_by_level(self, level: PermissionLevel) -> List[str]:
        """
        List all permission keys by level.

        Args:
            level: Permission level to filter by

        Returns:
            List of permission keys for that level
        """
        return [perm.key for perm in self._permissions.values() if perm.level == level]

    def list_categories(self) -> List[str]:
        """
        List all permission categories.

        Returns:
            List of category names
        """
        return list(self._categories.keys())

    def list_all(self) -> List[PermissionDefinition]:
        """
        List all registered permissions.

        Returns:
            List of all permission definitions
        """
        return list(self._permissions.values())

    def get_grouped(self) -> Dict[str, List[PermissionDefinition]]:
        """
        Get permissions grouped by category.

        Returns:
            Dictionary of category to permission list
        """
        grouped = {}
        for category in self._categories:
            grouped[category] = self.list_by_category(category)
        return grouped

    # ---------- Relationship Methods ----------

    def get_dependencies(self, key: str, recursive: bool = True) -> Set[str]:
        """
        Get all dependencies for a permission.

        Args:
            key: Permission key
            recursive: Include transitive dependencies

        Returns:
            Set of permission keys
        """
        if key not in self._permissions:
            return set()

        deps = self._dependencies.get(key, set()).copy()

        if recursive:
            to_process = list(deps)
            while to_process:
                current = to_process.pop()
                current_deps = self._dependencies.get(current, set())
                new_deps = current_deps - deps
                deps.update(new_deps)
                to_process.extend(new_deps)

        return deps

    def get_implications(self, key: str, recursive: bool = True) -> Set[str]:
        """
        Get all permissions implied by this permission.

        Args:
            key: Permission key
            recursive: Include transitive implications

        Returns:
            Set of permission keys
        """
        if key not in self._permissions:
            return set()

        implies = self._implications.get(key, set()).copy()

        if recursive:
            to_process = list(implies)
            while to_process:
                current = to_process.pop()
                current_implies = self._implications.get(current, set())
                new_implies = current_implies - implies
                implies.update(new_implies)
                to_process.extend(new_implies)

        return implies

    def get_required_context(self, key: str) -> List[str]:
        """
        Get required context for a permission.

        Args:
            key: Permission key

        Returns:
            List of required context types
        """
        perm = self.get(key)
        return perm.requires_context if perm else []

    # ---------- Validation Methods ----------

    def validate_key(self, key: str) -> bool:
        """
        Validate permission key format.

        Args:
            key: Permission key to validate

        Returns:
            True if valid
        """
        # Key must be lowercase with dots separating namespaces
        pattern = r'^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$'
        return bool(re.match(pattern, key))

    def validate_dependencies(self, key: str) -> List[str]:
        """
        Validate dependencies exist for a permission.

        Args:
            key: Permission key

        Returns:
            List of missing dependencies
        """
        perm = self.get(key)
        if not perm:
            return []

        missing = []
        for dep in perm.dependencies:
            if not self.exists(dep):
                missing.append(dep)

        return missing

    def validate_implications(self, key: str) -> List[str]:
        """
        Validate implied permissions exist.

        Args:
            key: Permission key

        Returns:
            List of missing implied permissions
        """
        perm = self.get(key)
        if not perm:
            return []

        missing = []
        for implied in perm.implies:
            if not self.exists(implied):
                missing.append(implied)

        return missing

    def check_circular_dependencies(self, key: str) -> bool:
        """
        Check for circular dependencies.

        Args:
            key: Permission key

        Returns:
            True if circular dependency detected
        """
        visited = set()
        stack = set()

        def has_cycle(perm_key: str) -> bool:
            if perm_key in stack:
                return True
            if perm_key in visited:
                return False

            visited.add(perm_key)
            stack.add(perm_key)

            for dep in self._dependencies.get(perm_key, []):
                if has_cycle(dep):
                    return True

            stack.remove(perm_key)
            return False

        return has_cycle(key)

    # ---------- Search Methods ----------

    def search(self,
               query: Optional[str] = None,
               category: Optional[str] = None,
               level: Optional[PermissionLevel] = None,
               has_dependencies: Optional[bool] = None) -> List[PermissionDefinition]:
        """
        Search permissions with filters.

        Args:
            query: Text to search in key, name, or description
            category: Filter by category
            level: Filter by permission level
            has_dependencies: Filter by presence of dependencies

        Returns:
            List of matching permissions
        """
        results = []

        for perm in self._permissions.values():
            # Category filter
            if category and perm.category != category:
                continue

            # Level filter
            if level and perm.level != level:
                continue

            # Dependency filter
            if has_dependencies is not None:
                if has_dependencies and not perm.dependencies:
                    continue
                if not has_dependencies and perm.dependencies:
                    continue

            # Text search
            if query:
                query_lower = query.lower()
                if not any([
                    query_lower in perm.key.lower(),
                    query_lower in perm.name.lower(),
                    query_lower in perm.description.lower()
                ]):
                    continue

            results.append(perm)

        return results

    # ---------- Analysis Methods ----------

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get registry statistics.

        Returns:
            Dictionary with registry stats
        """
        stats = {
            'total_permissions': len(self._permissions),
            'total_categories': len(self._categories),
            'permissions_with_dependencies': sum(
                1 for p in self._permissions.values() if p.dependencies
            ),
            'permissions_with_implications': sum(
                1 for p in self._permissions.values() if p.implies
            ),
            'permissions_by_level': {},
            'permissions_by_category': {}
        }

        # Count by level
        for level in PermissionLevel:
            count = sum(1 for p in self._permissions.values() if p.level == level)
            stats['permissions_by_level'][level.value] = count

        # Count by category
        for category, keys in self._categories.items():
            stats['permissions_by_category'][category] = len(keys)

        return stats


# Global registry instance
registry = PermissionRegistry()