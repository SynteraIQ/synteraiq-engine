from .ingestion_port import DocumentIngestionPort
from .models import DocumentPayload, DocumentMetadata, DocumentType, ExtractionMethod
from .service import AutofillDocumentService

# Backward-compatible alias
DocumentIngestionService = AutofillDocumentService

__all__ = [
    "DocumentIngestionPort",
    "AutofillDocumentService",
    "DocumentIngestionService",
    "DocumentPayload",
    "DocumentMetadata",
    "DocumentType",
    "ExtractionMethod",
]
