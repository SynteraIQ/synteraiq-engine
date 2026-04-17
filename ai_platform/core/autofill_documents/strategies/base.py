from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from fastapi import UploadFile

from ..models import DocumentType, ExtractionMethod


@dataclass
class ExtractionResult:
    text: Optional[str]
    extraction_method: ExtractionMethod
    document_type: DocumentType
    strategy_metadata: Dict[str, Any] = field(default_factory=dict)


class ExtractionStrategy(ABC):
    @abstractmethod
    def extract(self, file: UploadFile, content_bytes: bytes) -> Optional[ExtractionResult]:
        """Attempt to extract text from the given file."""
        raise NotImplementedError
