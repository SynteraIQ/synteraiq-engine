"""
Table Builder for Dynamic Components

Provides utilities for building dynamic components that can be rendered
"""

from typing import Any, Dict, Optional


def build_dynamic_component(
    component_type: str,
    data: Optional[Any] = None,
    *,
    component_status: Optional[Dict[str, Any]] = None,
    **config
) -> Dict[str, Any]:
    """
    Build a dynamic component payload understood by the admin UI.

    Args:
        component_type: Registry key (e.g., 'department-budget-summary')
        data: Optional shortcut to populate props['data']
        component_status: Optional status metadata for loading/empty/error display
                         (renamed from 'status' to avoid conflict with props.status)
        config: Additional props forwarded verbatim (including 'status' for component data)
    """

    props = {**config}
    if data is not None:
        props["data"] = data

    component: Dict[str, Any] = {
        "type": component_type,
        "props": props,
    }

    if component_status is not None:
        component["componentStatus"] = component_status

    return component
