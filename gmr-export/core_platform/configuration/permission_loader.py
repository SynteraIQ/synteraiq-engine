"""
Simple Permission Loader - KISS Approach

Reads permissions directly from permissions.json.
No database, no sync, no complexity - just read the file.
"""

import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from functools import lru_cache

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

# Path to permissions configuration
PERMISSIONS_JSON_PATH = Path(__file__).parent / "permissions.json"


@lru_cache(maxsize=1)
def load_permissions_config() -> Dict[str, Any]:
    """
    Load permissions configuration from JSON file.

    Uses LRU cache to avoid reading file multiple times.
    Cache is cleared when process restarts.

    Returns:
        Dictionary with categories and permissions
    """
    try:
        with open(PERMISSIONS_JSON_PATH, 'r', encoding='utf-8') as f:
            config = json.load(f)
            logger.info(f"✅ Loaded {len(config.get('permissions', []))} permissions from JSON")
            return config
    except FileNotFoundError:
        logger.error(f"❌ permissions.json not found at {PERMISSIONS_JSON_PATH}")
        return {"categories": [], "permissions": []}
    except json.JSONDecodeError as e:
        logger.error(f"❌ Invalid JSON in permissions.json: {e}")
        return {"categories": [], "permissions": []}
    except Exception as e:
        logger.error(f"❌ Error loading permissions.json: {e}")
        return {"categories": [], "permissions": []}


def get_all_permissions() -> List[Dict[str, Any]]:
    """
    Get all permissions from configuration.

    Returns:
        List of permission dictionaries
    """
    config = load_permissions_config()
    return config.get('permissions', [])


def get_permission_categories() -> List[Dict[str, Any]]:
    """
    Get all permission categories.

    Returns:
        List of category dictionaries
    """
    config = load_permissions_config()
    return config.get('categories', [])


def get_permissions_by_category(category_key: str) -> List[Dict[str, Any]]:
    """
    Get permissions for a specific category.

    Args:
        category_key: Category key (e.g., 'account', 'capex')

    Returns:
        List of permissions in that category
    """
    all_perms = get_all_permissions()
    return [p for p in all_perms if p.get('category') == category_key]


def get_permission_by_key(key: str) -> Optional[Dict[str, Any]]:
    """
    Get a specific permission by its key.

    Args:
        key: Permission key (e.g., 'capex.approve')

    Returns:
        Permission dictionary or None if not found
    """
    all_perms = get_all_permissions()
    for perm in all_perms:
        if perm.get('key') == key:
            return perm
    return None


def get_permissions_grouped() -> Dict[str, Dict[str, Any]]:
    """
    Get permissions grouped by category with metadata.

    Returns:
        Dictionary with category as key and permissions list as value
    """
    categories = {cat['key']: cat for cat in get_permission_categories()}
    all_perms = get_all_permissions()

    grouped = {}
    for perm in all_perms:
        cat_key = perm.get('category', 'other')

        if cat_key not in grouped:
            cat_info = categories.get(cat_key, {
                'key': cat_key,
                'name': cat_key.title(),
                'description': f'{cat_key} permissions',
                'ui_order': 999
            })
            grouped[cat_key] = {
                'key': cat_key,
                'name': cat_info.get('name', cat_key.title()),
                'description': cat_info.get('description', ''),
                'ui_order': cat_info.get('ui_order', 999),
                'permissions': []
            }

        grouped[cat_key]['permissions'].append(perm)

    return grouped


def validate_permission_keys(keys: List[str]) -> List[str]:
    """
    Validate that permission keys exist in the configuration.

    Args:
        keys: List of permission keys to validate

    Returns:
        List of valid permission keys (filters out invalid ones)
    """
    all_keys = {p['key'] for p in get_all_permissions()}
    valid_keys = [k for k in keys if k in all_keys]

    invalid_keys = set(keys) - set(valid_keys)
    if invalid_keys:
        logger.warning(f"⚠️ Invalid permission keys: {invalid_keys}")

    return valid_keys


def reload_permissions():
    """
    Clear the cache and reload permissions.

    Useful for development or when permissions.json is updated.
    """
    load_permissions_config.cache_clear()
    logger.info("🔄 Permissions cache cleared - will reload on next access")

