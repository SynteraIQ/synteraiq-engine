from __future__ import annotations

import base64
import logging
from typing import List, Optional, Sequence

from fastapi import UploadFile

from .ingestion_port import DocumentIngestionPort
from .models import DocumentMetadata, DocumentPayload, DocumentType, ExtractionMethod
from .strategies.base import ExtractionStrategy
from .strategies.pdf_strategy import PdfExtractionStrategy
from .strategies.docx_strategy import DocxExtractionStrategy
from .strategies.excel_strategy import ExcelExtractionStrategy
from .strategies.powerpoint_strategy import PowerPointExtractionStrategy
from .strategies.text_strategy import TextExtractionStrategy

logger = logging.getLogger(__name__)


class DocumentIngestionService(DocumentIngestionPort):
    def __init__(
        self,
        strategies: Optional[List[ExtractionStrategy]] = None,
    ) -> None:
        self._strategies = strategies or [
            ExcelExtractionStrategy(),
            PowerPointExtractionStrategy(),
            PdfExtractionStrategy(),
            DocxExtractionStrategy(),
            TextExtractionStrategy(),
        ]

    async def normalize(
        self,
        files: Sequence[UploadFile],
        additional_context: Optional[str] = None,
    ) -> List[DocumentPayload]:
        """
        Normalize documents by extracting structure from supported formats.

        This enforces the "structure first, then intent" principle:
        1. Structure extraction must succeed (valid text extracted)
        2. Only structured text proceeds to intent phase
        3. Unsupported files are rejected early with clear error messages

        Raises:
            ValueError: If file type is unsupported or structure extraction fails
        """
        documents: List[DocumentPayload] = []

        for index, file in enumerate(files):
            filename = file.filename or f"document_{index + 1}"
            content_bytes = await file.read()
            await file.seek(0)

            # Try each extraction strategy in order
            extraction_result = None
            for strategy in self._strategies:
                result = strategy.extract(file, content_bytes)
                if result and result.text:
                    extraction_result = result
                    break

            # REJECT if structure extraction failed (no fallback to base64)
            if extraction_result is None:
                supported_formats = "PDF, DOCX, XLSX, PPTX, TXT"
                raise ValueError(
                    f"Unsupported file type: {filename}. "
                    f"Supported formats: {supported_formats}. "
                    f"Please convert your file to one of these formats."
                )

            # VALIDATE structure extraction quality
            if not self._validate_extracted_text(extraction_result.text, filename):
                raise ValueError(
                    f"Failed to extract meaningful text from {filename}. "
                    f"File may be corrupted, password-protected, or in an unsupported format. "
                    f"Please verify the file and try again."
                )

            # REJECT if extraction method indicates failure (e.g., base64 fallback)
            if extraction_result.extraction_method == ExtractionMethod.BASE64_FALLBACK:
                raise ValueError(
                    f"Structure extraction failed for {filename}. "
                    f"This file format is not supported. Supported formats: PDF, DOCX, XLSX, PPTX, TXT"
                )

            # REJECT if document type is encoded binary
            if extraction_result.document_type == DocumentType.ENCODED_BINARY:
                raise ValueError(
                    f"Binary file encoding detected for {filename}. "
                    f"This indicates structure extraction failed. Supported formats: PDF, DOCX, XLSX, PPTX, TXT"
                )

            metadata = DocumentMetadata(
                size_bytes=len(content_bytes),
                original_content_type=file.content_type or "application/octet-stream",
                strategy_metadata=getattr(extraction_result, "strategy_metadata", {}),
            )

            documents.append(
                DocumentPayload(
                    filename=filename,
                    content_type=file.content_type or "application/octet-stream",
                    raw_text=extraction_result.text,
                    extraction_method=extraction_result.extraction_method,
                    document_type=extraction_result.document_type,
                    metadata=metadata,
                )
            )

            logger.info(
                f"✅ Structure extraction succeeded for {filename}",
                extra={
                    "file_name": filename,
                    "extraction_method": extraction_result.extraction_method.value,
                    "document_type": extraction_result.document_type.value,
                    "text_length": len(extraction_result.text),
                }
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

    def _validate_extracted_text(self, text: str, filename: str) -> bool:
        """
        Validate that extracted text is meaningful and suitable for LLM processing.

        This enforces structure quality before proceeding to intent phase.

        Args:
            text: Extracted text to validate
            filename: Filename for logging purposes

        Returns:
            True if text is valid, False otherwise
        """
        # Reject empty or whitespace-only text
        if not text or not text.strip():
            logger.warning(f"Empty text extracted from {filename}")
            return False

        # Reject if text is too short (likely incomplete extraction)
        if len(text.strip()) < 10:
            logger.warning(f"Text too short ({len(text)} chars) from {filename}")
            return False

        # Reject if text appears to be base64-encoded binary
        if self._is_base64_encoded(text[:200]):
            logger.warning(f"Base64-encoded binary detected in {filename}")
            return False

        # Require minimum meaningful content (not just special chars/whitespace)
        words = text.split()
        if len(words) < 5:
            logger.warning(f"Insufficient word count ({len(words)} words) from {filename}")
            return False

        # Check printable character ratio (reject if too many non-printable)
        printable_chars = sum(1 for c in text[:1000] if c.isprintable() or c.isspace())
        total_chars = min(len(text), 1000)
        if total_chars > 0:
            printable_ratio = printable_chars / total_chars
            if printable_ratio < 0.7:
                logger.warning(
                    f"Low printable character ratio ({printable_ratio:.2f}) in {filename}"
                )
                return False

        return True

    def _is_base64_encoded(self, text: str) -> bool:
        """
        Check if text appears to be base64-encoded binary data.

        Args:
            text: Text sample to check (first 200 chars is sufficient)

        Returns:
            True if text appears to be base64-encoded binary
        """
        if not text or len(text) < 20:
            return False

        # Base64 strings are typically alphanumeric with +, /, = padding
        base64_chars = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=")
        sample = text[:200].replace("\n", "").replace(" ", "")

        # Check if sample is mostly base64 characters
        base64_ratio = sum(1 for c in sample if c in base64_chars) / len(sample) if sample else 0
        if base64_ratio < 0.9:
            return False

        # Try to decode and check if result is mostly non-printable (binary)
        try:
            decoded = base64.b64decode(sample[:100], validate=True)
            if len(decoded) == 0:
                return False

            # Check if decoded bytes are mostly non-printable (indicates binary)
            printable_bytes = sum(1 for b in decoded if 32 <= b <= 126 or b in (9, 10, 13))
            printable_ratio = printable_bytes / len(decoded) if decoded else 0

            # If less than 30% are printable, it's likely binary
            if printable_ratio < 0.3:
                return True
        except Exception:
            # Not valid base64, so it's not base64-encoded binary
            return False

        return False
