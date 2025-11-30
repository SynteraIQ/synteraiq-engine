"""
Deprecated shim: core_ai has been removed.

Chunking implementations must live under ai_platform/core; this shim now
blocks import to avoid silent breakage.
"""

raise ImportError(
    "core_ai chunkers were removed. Reintroduce chunking implementations under ai_platform/core before importing."
)
