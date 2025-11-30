"""
Deprecated shim: core_ai has been removed.

Extraction implementations must live under ai_platform/core; this shim now
blocks import to avoid silent breakage.
"""

raise ImportError(
    "core_ai extraction was removed. Reintroduce extraction implementations under ai_platform/core before importing."
)
