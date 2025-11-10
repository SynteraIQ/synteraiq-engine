"""
Table Builder for Dynamic Components

Provides utilities for building dynamic components that can be rendered
"""

from typing import List, Dict, Any


def build_dynamic_component(
    component_type: str,
    data: List[Dict[str, Any]],
    **config
) -> Dict[str, Any]:
  
    return {
        "type": component_type,
        "props": {
            "data": data,
            **config
        }
    }
