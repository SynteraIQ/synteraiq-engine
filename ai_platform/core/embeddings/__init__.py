"""
Deprecated shim: core_ai has been removed.

Embedder implementations must live under ai_platform/core; this shim now
blocks import to avoid silent breakage.
"""

raise ImportError(
    "core_ai embeddings were removed. Reintroduce embeddings under ai_platform/core before importing."
)
