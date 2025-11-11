"""
Table Builder for Dynamic Components

Provides utilities for building dynamic components that can be rendered
"""

from typing import Any, Dict, Optional


def build_dynamic_component(
    component_type: str,
    data: Optional[Any] = None,
    **config
) -> Dict[str, Any]:

    props = {**config}
    if data is not None:
        props["data"] = data

    return {
        "type": component_type,
        "props": props
    }
