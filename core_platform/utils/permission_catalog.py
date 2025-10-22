"""
Permission Catalog Utilities

Loads and validates permissions from the JSON catalog.
Provides auto-create functionality for permissions.
"""

import json
import os
from typing import Dict, Any, Optional
from pathlib import Path

# Load permissions catalog
PERMISSIONS_FILE = Path(__file__).parent.parent / "configuration" / "permissions.json"

_catalog_cache: Optional[Dict[str, Any]] = None


def load_permissions_catalog() -> Dict[str, Any]:
    """
    Load permissions catalog from JSON file.

    Returns:
        Dict with permissions indexed by key
    """
    global _catalog_cache

    if _catalog_cache is not None:
        return _catalog_cache

    with open(PERMISSIONS_FILE, 'r') as f:
        catalog_data = json.load(f)

    # Index permissions by key for fast lookup
    permissions_by_key = {}
    for perm in catalog_data.get('permissions', []):
        permissions_by_key[perm['key']] = perm

    _catalog_cache = {
        'version': catalog_data.get('version'),
        'permissions': permissions_by_key,
        'categories': {cat['key']: cat for cat in catalog_data.get('categories', [])}
    }

    return _catalog_cache


def is_valid_permission(permission_key: str) -> bool:
    """
    Check if a permission key exists in the catalog.

    Args:
        permission_key: Permission key to validate

    Returns:
        True if permission exists in catalog
    """
    catalog = load_permissions_catalog()
    return permission_key in catalog['permissions']


def get_permission_metadata(permission_key: str) -> Optional[Dict[str, Any]]:
    """
    Get metadata for a permission from the catalog.

    Args:
        permission_key: Permission key

    Returns:
        Permission metadata (name, description, category) or None
    """
    catalog = load_permissions_catalog()
    return catalog['permissions'].get(permission_key)


def get_all_permission_keys() -> list[str]:
    """
    Get all valid permission keys from the catalog.

    Returns:
        List of all permission keys
    """
    catalog = load_permissions_catalog()
    return list(catalog['permissions'].keys())

