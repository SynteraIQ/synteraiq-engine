from enum import Enum
from typing import Any, Dict, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    PDF = "pdf"
    DOCX = "docx"
    XLSX = "xlsx"
    PPTX = "pptx"
    TEXT = "text"
    ENCODED_BINARY = "encoded_binary"
    CONTEXT = "context"
    UNKNOWN = "unknown"


class ExtractionMethod(str, Enum):
    PDF_EXTRACTOR = "pdf_extractor"
    DOCX_PARSER = "docx_parser"
    EXCEL_PARSER = "excel_parser"
    POWERPOINT_PARSER = "powerpoint_parser"
    UTF8_TEXT = "utf8_text"
    BASE64_FALLBACK = "base64_fallback"
    DIRECT_MATCH = "direct_match"
    MOCK = "mock"


class DocumentMetadata(BaseModel):
    size_bytes: Optional[int] = Field(default=None)
    original_content_type: Optional[str] = Field(default=None)
    strategy_metadata: Dict[str, Any] = Field(default_factory=dict)


class DocumentPayload(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    filename: str
    content_type: str
    raw_text: str
    extraction_method: ExtractionMethod
    document_type: DocumentType
    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)

    def to_autofill_document(self) -> Dict[str, Any]:
        return {
            "id": str(self.id),
            "content": self.raw_text,
            "filename": self.filename,
            "content_type": self.content_type,
            "extraction_method": self.extraction_method.value,
            "type": self.document_type.value,
            "metadata": self.metadata.dict(exclude_none=True),
        }
