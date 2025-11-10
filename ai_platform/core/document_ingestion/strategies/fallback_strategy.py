from __future__ import annotations

import base64

from fastapi import UploadFile

from ..models import DocumentType, ExtractionMethod
from .base import ExtractionResult, ExtractionStrategy


class Base64FallbackStrategy(ExtractionStrategy):
    def extract(self, file: UploadFile, content_bytes: bytes) -> ExtractionResult:
        encoded = base64.b64encode(content_bytes or b"").decode("ascii")
        return ExtractionResult(
            text=encoded,
            extraction_method=ExtractionMethod.BASE64_FALLBACK,
            document_type=DocumentType.ENCODED_BINARY,
        )
