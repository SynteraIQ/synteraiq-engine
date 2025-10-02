"""
IQ Framework - Modular Intelligence Services

Base IQ services that can be composed into complex intelligence workflows.

Architecture:
- Base IQ Services: Core intelligence operations (Ingest, Ask, Search, Publish, Train)
- Components: Reusable processing components (parsing, chunking, embedding, etc.)
- Composition: Services can be combined to create domain-specific IQ services

Example:
    KnowledgeIQ = IngestIQ + AskIQ + SearchIQ + PublishIQ + TrainIQ
    FinanceIQ = IngestIQ + AskIQ + SearchIQ + PublishIQ
    WorkflowIQ = AskIQ + SearchIQ + PublishIQ
"""

from .base.base_iq_service import BaseIQService
from .base.iq_service_protocols import IQServiceProtocol, IQResult, IQStatus
from .base.iq_composition_mixin import IQCompositionMixin

from .core.ingest_iq import IngestIQ
from .core.ask_iq import AskIQ
from .core.search_iq import SearchIQ
from .core.publish_iq import PublishIQ
from .core.train_iq import TrainIQ

__all__ = [
    # Base classes
    "BaseIQService",
    "IQServiceProtocol", 
    "IQResult",
    "IQStatus",
    "IQCompositionMixin",
    
    # Core IQ services
    "IngestIQ",
    "AskIQ", 
    "SearchIQ",
    "PublishIQ",
    "TrainIQ",
]
