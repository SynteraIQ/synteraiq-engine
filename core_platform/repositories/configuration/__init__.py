"""
Configuration Repositories

Data access layer for configuration entities.
"""

from .feature_flag_repository import FeatureFlagRepository

__all__ = [
    "FeatureFlagRepository",
]

