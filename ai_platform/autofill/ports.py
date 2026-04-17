from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from ai_platform.core.autofill_documents import DocumentPayload


class AutofillSuggestion(BaseModel):
    type: str
    field: Optional[str] = None
    message: str
    action: Optional[str] = None
    priority: Optional[str] = None
    current_value: Optional[Any] = None
    confidence: Optional[float] = None


class AutofillFieldResult(BaseModel):
    value: Any
    confidence: float
    confidence_level: str
    source: str
    reasoning: str
    requires_review: bool = False
    alternatives: Optional[List[Dict[str, Any]]] = None


class AutofillMetadata(BaseModel):
    overall_confidence: float
    confidence_level: str
    fields_requiring_review: List[str] = Field(default_factory=list)
    high_confidence_fields: List[str] = Field(default_factory=list)
    low_confidence_fields: List[str] = Field(default_factory=list)
    extraction_timestamp: datetime
    documents_processed: int
    source_documents: List[str] = Field(default_factory=list)


class AutofillResult(BaseModel):
    fields: Dict[str, AutofillFieldResult] = Field(default_factory=dict)
    metadata: AutofillMetadata
    suggestions: List[AutofillSuggestion] = Field(default_factory=list)


class AutofillAgentPort(ABC):
    @abstractmethod
    async def run(
        self,
        documents: List[DocumentPayload],
        existing_data: Optional[Dict[str, Any]] = None,
        target_fields: Optional[List[str]] = None,
    ) -> AutofillResult:
        """Execute autofill logic and return structured result."""
        raise NotImplementedError
