from __future__ import annotations

from typing import Optional

from fastapi import UploadFile

from ..models import DocumentType, ExtractionMethod
from .base import ExtractionResult, ExtractionStrategy


class TextExtractionStrategy(ExtractionStrategy):
    def extract(self, file: UploadFile, content_bytes: bytes) -> Optional[ExtractionResult]:
        if not content_bytes:
            return None

        try:
            decoded = content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return None

        if not decoded:
            return None

        return ExtractionResult(
            text=decoded,
            extraction_method=ExtractionMethod.UTF8_TEXT,
            document_type=DocumentType.TEXT,
        )
