from __future__ import annotations

from typing import Optional

from fastapi import UploadFile
import fitz

from ..models import DocumentType, ExtractionMethod
from .base import ExtractionResult, ExtractionStrategy


class PdfExtractionStrategy(ExtractionStrategy):
    def extract(self, file: UploadFile, content_bytes: bytes) -> Optional[ExtractionResult]:
        filename = (file.filename or "").lower()
        content_type = (file.content_type or "").lower()

        if "pdf" not in content_type and not filename.endswith(".pdf"):
            return None

        if not content_bytes:
            return None

        try:
            with fitz.open(stream=content_bytes, filetype="pdf") as doc:
                if doc.page_count == 0:
                    return None
                text_parts = []
                for page in doc:
                    page_text = page.get_text()
                    if page_text.strip():
                        text_parts.append(page_text)

        except Exception:
            return None

        if not text_parts:
            return None

        return ExtractionResult(
            # Preserve page boundaries so downstream chunking can split on form-feed
            text="\f".join(text_parts),
            extraction_method=ExtractionMethod.PDF_EXTRACTOR,
            document_type=DocumentType.PDF,
        )
