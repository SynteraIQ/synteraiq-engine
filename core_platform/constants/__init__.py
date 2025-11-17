"""
Constants package for core platform.

This package contains shared constants used across the application,
including currency configurations, locale settings, and other
application-wide constant values.

IMPORTANT: This package re-exports all constants from the legacy constants.py
file to maintain backward compatibility. New currency-specific constants are
added in the currency module.
"""

# Re-export everything from legacy constants.py file
# This maintains backward compatibility for existing imports like:
# from core_platform.constants import ACCOUNT_TYPE_BUSINESS
import sys
from pathlib import Path

# Add parent directory to path to import constants.py
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))

# Import from the constants.py file (not the package)
# We need to use a different import strategy to avoid circular import
import importlib.util
spec = importlib.util.spec_from_file_location(
    "legacy_constants",
    parent_dir / "constants.py"
)
legacy_constants = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy_constants)

# Re-export all constants from legacy module
for name in dir(legacy_constants):
    if not name.startswith('_'):
        globals()[name] = getattr(legacy_constants, name)

# Import currency-specific constants from new module
from core_platform.constants.currency import (
    CURRENCY_CONFIG,
    DEFAULT_CURRENCY,
    get_currency_symbol,
    get_currency_locale,
    get_currency_name,
    is_supported_currency,
    get_number_format,
    get_currency_unit,
)

# Explicit __all__ for currency exports (legacy constants exported via globals())
__all__ = [
    "CURRENCY_CONFIG",
    "DEFAULT_CURRENCY",
    "get_currency_symbol",
    "get_currency_locale",
    "get_currency_name",
    "is_supported_currency",
    "get_number_format",
    "get_currency_unit",
]
