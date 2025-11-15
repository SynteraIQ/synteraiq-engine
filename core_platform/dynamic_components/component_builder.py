"""
Table Builder for Dynamic Components

Provides utilities for building dynamic components that can be rendered
"""

from typing import Any, Dict, Optional


def build_dynamic_component(
    component_type: str,
    data: Optional[Any] = None,
    *,
    status: Optional[Dict[str, Any]] = None,
    **config
) -> Dict[str, Any]:
    """
    Build a dynamic component payload understood by the admin UI.

    Args:
        component_type: Registry key (e.g., 'department-budget-summary')
        data: Optional shortcut to populate props['data']
        status: Optional status metadata for loading/empty/error display
        config: Additional props forwarded verbatim
    """

    props = {**config}
    if data is not None:
        props["data"] = data

    component: Dict[str, Any] = {
        "type": component_type,
        "props": props,
    }

    if status is not None:
        component["status"] = status

    return component
