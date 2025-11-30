"""
Deprecated shim: core_ai has been removed.

Vector DB implementations must live under ai_platform/core; this shim now
blocks import to avoid silent breakage.
"""

raise ImportError(
    "core_ai vectordb was removed. Reintroduce vectordb implementations under ai_platform/core before importing."
)
