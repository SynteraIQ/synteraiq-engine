from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional, Sequence

from fastapi import UploadFile

from .models import DocumentPayload


class DocumentIngestionPort(ABC):
    @abstractmethod
    async def normalize(
        self,
        files: Sequence[UploadFile],
        additional_context: Optional[str] = None,
    ) -> List[DocumentPayload]:
        """Normalize uploaded files into document payloads."""
        raise NotImplementedError
