"""
CapEx Autofill Service (adapter around ai_platform AutofillAgent)
"""

import logging
from typing import Any, Dict, List, Optional

from ai_platform.llm_gateway.client import LLMClient, create_llm_client
from core_platform.services.finance.capex.llm.registry import CapExPromptRegistry, CapExChainRegistry

from ai_platform.autofill.agent import AutofillAgent
from ai_platform.autofill.ports import AutofillResult
from ai_platform.core.document_ingestion import DocumentPayload
from core_platform.services.finance.capex.autofill_config import load_autofill_field_config

logger = logging.getLogger(__name__)


class CapExAutofillService:
    """Thin facade that delegates to the shared AutofillAgent and maps results."""

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
    ) -> None:
        if llm_client is None:
            try:
                llm_client = create_llm_client(
                    enable_routing=True,
                    enable_cache=True,
                    preset="production",
                    prompt_registry=CapExPromptRegistry(),
                    chain_registry=CapExChainRegistry(),
                )
                logger.info("✅ Initialized LLM client for CapExAutofillService")
            except Exception as exc:
                logger.error("Failed to initialize LLM client: %s", exc)
                raise
        field_config = load_autofill_field_config()
        self._agent = AutofillAgent(llm_client=llm_client, field_config=field_config)

    async def autofill_with_confidence(
        self,
        documents: List[DocumentPayload],
        existing_data: Optional[Dict[str, Any]] = None,
        target_fields: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        result = await self._agent.run(
            documents=documents,
            existing_data=existing_data,
            target_fields=target_fields,
        )
        return self._map_result(result)

    def _map_result(self, result: AutofillResult) -> Dict[str, Any]:
        fields = {
            field_name: {
                "value": field.value,
                "confidence": field.confidence,
                "confidence_level": field.confidence_level,
                "source": field.source,
                "reasoning": field.reasoning,
                "requires_review": field.requires_review,
                **({"alternatives": field.alternatives} if field.alternatives else {}),
            }
            for field_name, field in result.fields.items()
        }

        metadata = result.metadata
        metadata_dict = {
            "overall_confidence": metadata.overall_confidence,
            "confidence_level": metadata.confidence_level,
            "fields_requiring_review": metadata.fields_requiring_review,
            "high_confidence_fields": metadata.high_confidence_fields,
            "low_confidence_fields": metadata.low_confidence_fields,
            "extraction_timestamp": metadata.extraction_timestamp.isoformat(),
            "documents_processed": metadata.documents_processed,
            "source_documents": metadata.source_documents,
        }

        suggestions = [suggestion.model_dump() for suggestion in result.suggestions]

        return {
            "fields": fields,
            "metadata": metadata_dict,
            "suggestions": suggestions,
        }
