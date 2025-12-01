"""Lightweight templating utilities for MCP Gateway."""

from __future__ import annotations

from typing import Any, Dict


def render_template(template: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    """
    Render a simple dict template by formatting string values with context.

    Non-string values are passed through unchanged.
    """
    rendered: Dict[str, Any] = {}
    for key, value in template.items():
        if isinstance(value, str):
            rendered[key] = value.format(**context)
        elif isinstance(value, dict):
            rendered[key] = render_template(value, context)
        else:
            rendered[key] = value
    return rendered


def extract_path(data: Any, path: str) -> Any:
    """
    Extract a nested value from dict using dot-separated path.
    Returns None if any part is missing.
    """
    parts = path.split(".")
    current = data
    for part in parts:
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current
