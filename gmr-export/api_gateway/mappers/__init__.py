"""
API Gateway Mappers package.

Exports key mapper classes while avoiding eager imports that can cause
cycles (e.g., BaseDisplayMapper importing other modules inside this
package). Use lazy attribute access to load modules only when needed.
"""

__all__ = ["BaseDisplayMapper"]


def __getattr__(name: str):
    if name == "BaseDisplayMapper":
        from .base_display_mapper import BaseDisplayMapper  # Lazy import

        return BaseDisplayMapper
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
