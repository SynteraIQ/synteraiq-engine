"""
Common contracts shared across multiple domains.

Provides reusable models for consistent API design.
"""

from .settings import (
    Settings,
    AccountSettings,
    WorkspaceSettings,
    FeatureFlags
)

__all__ = [
    'Settings',
    'AccountSettings', 
    'WorkspaceSettings',
    'FeatureFlags'
]