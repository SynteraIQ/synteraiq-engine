"""
KnowledgeIQ Repository layer - Data access for knowledge entities.

Provides repositories for all KnowledgeIQ entities:
- KnowledgeItem: Root knowledge items
- ContentBlob: Content versions and storage
- Chunk: Text segments with embeddings
- Citation: Source references and anchors
- Review: SME approval workflows
- Telemetry: Query tracking and analytics
"""

from .knowledge_item_repository import KnowledgeItemRepository
from .content_blob_repository import ContentBlobRepository
from .chunk_repository import ChunkRepository
from .citation_repository import CitationRepository
from .review_repository import ReviewRepository
from .telemetry_repository import TelemetryRepository
from .graph_repository import KnowledgeGraphRepository, KbGraphEntityRepository, KbGraphRelationRepository

__all__ = [
    "KnowledgeItemRepository",
    "ContentBlobRepository", 
    "ChunkRepository",
    "CitationRepository",
    "ReviewRepository",
    "TelemetryRepository",
    "KnowledgeGraphRepository",
    "KbGraphEntityRepository",
    "KbGraphRelationRepository",
]
