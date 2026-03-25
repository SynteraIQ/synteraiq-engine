"""
Account- vs workspace-scoped knowledge (CapEx-style).

Lives at core_platform root (not under services.knowledge) to avoid circular imports:
ask_iq -> knowledge_scope must not load knowledge/__init__.py (which imports KnowledgeIQ).

When workspace_id is None, storage and vector namespaces use account-level paths
so uploads and RAG work without X-Workspace-Id or any workspace row.
"""

from __future__ import annotations

from typing import Optional
from uuid import UUID

# Second path segment under {account_id}/… in S3 and local storage
ACCOUNT_LEVEL_STORAGE_SEGMENT = "account"


def knowledge_storage_scope_segment(workspace_id: Optional[UUID]) -> str:
    """Path segment under the account prefix (workspace UUID or literal 'account')."""
    return str(workspace_id) if workspace_id is not None else ACCOUNT_LEVEL_STORAGE_SEGMENT


def pinecone_namespace_for_knowledge(
    workspace_id: Optional[UUID],
    account_id: Optional[UUID],
) -> str:
    """
    Pinecone namespace and vector-id prefix for a knowledge item or query scope.

    Workspace-scoped items use str(workspace_id). Account-level items use
    'account-{account_id}' so they never collide with UUID namespaces.
    """
    if workspace_id is not None:
        return str(workspace_id)
    if account_id is None:
        raise ValueError("account_id is required when workspace_id is None for knowledge vectors")
    return f"account-{account_id}"
