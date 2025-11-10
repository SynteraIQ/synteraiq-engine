from __future__ import annotations

from typing import List, Optional, Sequence

from fastapi import UploadFile

from .ingestion_port import DocumentIngestionPort
from .models import DocumentMetadata, DocumentPayload, DocumentType, ExtractionMethod
from .strategies.base import ExtractionStrategy
from .strategies.pdf_strategy import PdfExtractionStrategy
from .strategies.docx_strategy import DocxExtractionStrategy
from .strategies.text_strategy import TextExtractionStrategy
from .strategies.fallback_strategy import Base64FallbackStrategy


class DocumentIngestionService(DocumentIngestionPort):
    def __init__(
        self,
        strategies: Optional[List[ExtractionStrategy]] = None,
    ) -> None:
        self._strategies = strategies or [
            PdfExtractionStrategy(),
            DocxExtractionStrategy(),
            TextExtractionStrategy(),
            Base64FallbackStrategy(),
        ]

    async def normalize(
        self,
        files: Sequence[UploadFile],
        additional_context: Optional[str] = None,
    ) -> List[DocumentPayload]:
        documents: List[DocumentPayload] = []

        for index, file in enumerate(files):
            content_bytes = await file.read()
            await file.seek(0)

            extraction_result = None
            for strategy in self._strategies:
                result = strategy.extract(file, content_bytes)
                if result and result.text:
                    extraction_result = result
                    break

            if extraction_result is None:
                # Fallback strategy should always return a result
                fallback = Base64FallbackStrategy()
                extraction_result = fallback.extract(file, content_bytes)

            metadata = DocumentMetadata(
                size_bytes=len(content_bytes),
                original_content_type=file.content_type or "application/octet-stream",
                strategy_metadata=getattr(extraction_result, "strategy_metadata", {}),
            )

            documents.append(
                DocumentPayload(
                    filename=file.filename or f"document_{index + 1}",
                    content_type=file.content_type or "application/octet-stream",
                    raw_text=extraction_result.text or "",
                    extraction_method=extraction_result.extraction_method,
                    document_type=extraction_result.document_type,
                    metadata=metadata,
                )
            )

        if additional_context:
            documents.append(
                DocumentPayload(
                    filename="additional_context.txt",
                    content_type="text/plain",
                    raw_text=f"User provided context:\n{additional_context}",
                    extraction_method=ExtractionMethod.DIRECT_MATCH,
                    document_type=DocumentType.CONTEXT,
                )
            )

        return documents
