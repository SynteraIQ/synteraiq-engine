from __future__ import annotations

import logging
import json
import asyncio
import os
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from ai_platform.llm_gateway.simple_client import SimpleLLMClient
from ai_platform.llm_gateway.types import LLMRequest, LLMResponse
from ai_platform.llm_gateway.prompts.finops_adapter import (
    CapExExtractor,
    InvoiceExtractor,
    DocumentExtractor,
)

from ai_platform.autofill.ports import (
    AutofillAgentPort,
    AutofillResult,
    AutofillMetadata,
    AutofillFieldResult,
    AutofillSuggestion,
)
from ai_platform.core.autofill_documents import DocumentPayload, DocumentType, ExtractionMethod

logger = logging.getLogger(__name__)


class ConfidenceLevel(Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


@dataclass
class FieldExtraction:
    value: Any
    confidence: float
    source: str
    reasoning: str
    alternatives: Optional[List[Dict[str, Any]]] = None
    requires_review: bool = False


class FieldConfidenceCalculator:
    @staticmethod
    def calculate_field_confidence(
        field_name: str,
        value: Any,
        extraction_context: Dict[str, Any]
    ) -> FieldExtraction:
        extraction_method = extraction_context.get("method", "unknown")
        source_doc = extraction_context.get("source", "unknown")

        base_confidence = 0.5
        reasoning: List[str] = []

        if extraction_method == "direct_match":
            base_confidence = 0.95
            reasoning.append("Direct field match in document")
        elif extraction_method == "llm_extraction":
            base_confidence = 0.80
            reasoning.append("LLM-based extraction")
        elif extraction_method == "narrative_summary":
            base_confidence = 0.78
            reasoning.append("Narrative enrichment summary")
        elif extraction_method == "pdf_extractor":
            base_confidence = 0.85
            reasoning.append("Extracted from PDF text")
        elif extraction_method == "inference":
            base_confidence = 0.60
            reasoning.append("Inferred from context")
        elif extraction_method == "default":
            base_confidence = 0.30
            reasoning.append("Default value applied")

        confidence = base_confidence

        if field_name == "budget_requested":
            confidence = FieldConfidenceCalculator._calculate_budget_confidence(
                value, extraction_context, base_confidence
            )
        elif field_name == "vendor_name":
            confidence = FieldConfidenceCalculator._calculate_vendor_confidence(
                value, extraction_context, base_confidence
            )
        elif field_name == "payback_roi":
            confidence = FieldConfidenceCalculator._calculate_roi_confidence(
                value, extraction_context, base_confidence
            )
        elif field_name in ["name", "description"]:
            confidence = FieldConfidenceCalculator._calculate_text_confidence(
                value, extraction_context, base_confidence
            )

        requires_review = confidence < 0.7 or extraction_context.get("ambiguous", False)

        return FieldExtraction(
            value=value,
            confidence=confidence,
            source=source_doc,
            reasoning=" | ".join(reasoning),
            alternatives=extraction_context.get("alternatives"),
            requires_review=requires_review
        )

    @staticmethod
    def _calculate_budget_confidence(value: Any, context: Dict[str, Any], base: float) -> float:
        confidence = base
        if context.get("multiple_amounts"):
            confidence *= 0.8
        if context.get("currency_explicit"):
            confidence *= 1.1
        else:
            confidence *= 0.9
        if context.get("is_total"):
            confidence *= 1.15
        try:
            amount = float(value)
            if amount <= 0 or amount > 100000000:
                confidence *= 0.7
            elif 1000 <= amount <= 10000000:
                confidence *= 1.05
        except Exception:
            confidence *= 0.5
        return min(1.0, confidence)

    @staticmethod
    def _calculate_vendor_confidence(value: Any, context: Dict[str, Any], base: float) -> float:
        confidence = base
        if context.get("in_header"):
            confidence *= 1.2
        if value and any(suffix in str(value) for suffix in ["Inc", "LLC", "Corp", "Ltd"]):
            confidence *= 1.1
        if context.get("known_vendor"):
            confidence *= 1.3
        return min(1.0, confidence)

    @staticmethod
    def _calculate_roi_confidence(value: Any, context: Dict[str, Any], base: float) -> float:
        confidence = base
        if context.get("calculation_shown"):
            confidence *= 1.2
        if context.get("metrics_consistent"):
            confidence *= 1.15
        try:
            if "%" in str(value):
                roi_value = float(str(value).replace("%", ""))
                if not 0 <= roi_value <= 200:
                    confidence *= 0.8
        except Exception:
            pass
        return min(1.0, confidence)

    @staticmethod
    def _calculate_text_confidence(value: Any, context: Dict[str, Any], base: float) -> float:
        confidence = base
        if value and len(str(value)) > 10:
            confidence *= 1.05
        if context.get("from_title"):
            confidence *= 1.25
        if context.get("keyword_match"):
            confidence *= 1.1
        if context.get("method") == "narrative_summary":
            confidence *= 1.12
        if context.get("narrative_fields"):
            confidence *= 1.05
        return min(1.0, confidence)


class AutofillAgent(AutofillAgentPort):
    def __init__(self, llm_client: SimpleLLMClient, field_config: List[Dict[str, Any]]) -> None:
        if llm_client is None:
            raise ValueError("AutofillAgent requires an initialized LLM client")
        self.llm_client = llm_client
        self.field_config = field_config or []
        self.field_config_map = {cfg["field_id"]: cfg for cfg in self.field_config}
        self.structured_field_ids = [cfg["field_id"] for cfg in self.field_config if cfg.get("source", "structured") in ("structured", "both")]
        self.narrative_field_ids = [cfg["field_id"] for cfg in self.field_config if cfg.get("source", "structured") in ("narrative", "both")]
        self.struct_paths = {cfg["field_id"]: cfg.get("structured_paths", []) for cfg in self.field_config}
        self.narrative_keys = {cfg["field_id"]: cfg.get("narrative_key", cfg["field_id"]) for cfg in self.field_config}
        self.field_types = {cfg["field_id"]: cfg.get("type", "string") for cfg in self.field_config}
        self.confidence_thresholds = {cfg["field_id"]: cfg.get("confidence_threshold", 0.0) for cfg in self.field_config}
        self.legacy_fields = [
            "justification",
            "budget_requested",
            "currency",
            "cost_breakdown",
            "vendor_name",
            "vendor_details",
            "payback_roi",
            "payback_period",
            "timeline",
            "priority",
            "department",
            "expected_completion_date",
            "risks",
            "proposal_number",
        ]

        self.capex_extractor = CapExExtractor()
        self.invoice_extractor = InvoiceExtractor()
        self.document_extractor = DocumentExtractor()
        self.confidence_calculator = FieldConfidenceCalculator()
        # Chunking thresholds for large documents (LLM-friendly)
        self.chunk_size = 3000  # fallback character chunks
        self.max_chunks = 50    # soft cap for large docs
        self.chunk_concurrency = 5  # limit parallel LLM calls per document
        # Process at most this many chunks per document (evenly spaced sample). Keeps
        # wall time predictable for sync autofill (~60s client timeout); set higher for fuller extraction.
        self.max_chunks_to_process = max(1, int(os.getenv("AUTOFILL_MAX_CHUNKS_TO_PROCESS", "12")))
        # Narrative enrichment sends one prompt; cap size to avoid provider latency/timeouts.
        self.narrative_max_chars = max(2000, int(os.getenv("AUTOFILL_NARRATIVE_MAX_CHARS", "14000")))
        # Documents are processed concurrently (bounded) so multi-file autofill does not stack
        # serially after chunk LLM waves (was: file2 only starts after file1 fully finishes).
        self.max_concurrent_docs = max(1, int(os.getenv("AUTOFILL_MAX_CONCURRENT_DOCS", "2")))
        # Extra narrative pass after structured extract (another OpenAI call per doc when triggered).
        self.skip_narrative_enrichment = os.getenv(
            "AUTOFILL_SKIP_NARRATIVE_ENRICHMENT", ""
        ).lower() in ("1", "true", "yes")

    def _schema_for_field(self, field_config: Dict[str, Any]) -> Dict[str, Any]:
        field_type = (field_config or {}).get("type", "string")
        if field_type == "number":
            return {"type": ["number", "string", "null"]}
        if field_type == "list":
            return {"type": ["array", "null"], "items": {"type": ["string", "null"]}}
        if field_type == "date":
            return {"type": ["string", "null"], "format": "date"}
        return {"type": ["string", "null"]}

    def _build_schema_for_fields(self, field_ids: List[str], use_narrative_keys: bool = False) -> Dict[str, Any]:
        """
        Build JSON schema with strict validation.

        Enforces schema strictness: required fields and no additional properties
        to ensure structure matches expected format.
        """
        properties: Dict[str, Any] = {}
        required: List[str] = []

        for field_id in field_ids:
            config = self.field_config_map.get(field_id, {})
            key = self.narrative_keys.get(field_id, field_id) if use_narrative_keys else field_id

            field_schema = self._schema_for_field(config)
            properties[key] = field_schema

            # Mark high-priority fields as required for schema validation
            if config.get("priority") == "high":
                required.append(key)

        schema = {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "type": "object",
            "properties": properties,
            "required": required if required else None,  # Only include if non-empty
            "additionalProperties": False,  # Reject unknown fields to enforce structure
        }

        # Remove None values to keep schema clean
        schema = {k: v for k, v in schema.items() if v is not None}

        return schema

    def _extract_parsed_result(self, response: LLMResponse, filename: str) -> Dict[str, Any]:
        """
        Extract parsed result from LLM response.
        Supports function calling (preferred) and JSON mode as fallback.
        """
        # Preferred: function calling arguments
        if response.function_call and response.function_call.arguments:
            if not isinstance(response.function_call.arguments, dict):
                raise RuntimeError(f"Function call arguments for {filename} are not an object")
            return response.function_call.arguments

        raw = response.content or ""
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                try:
                    parsed = json.loads(self._clean_llm_json(raw))
                except Exception as exc:
                    raise RuntimeError(f"Failed to parse LLM response for {filename}") from exc
        else:
            parsed = {}

        if not isinstance(parsed, dict):
            raise RuntimeError(f"Parsed LLM response for {filename} is not an object")
        return parsed

    async def run(
        self,
        documents: List[DocumentPayload],
        existing_data: Optional[Dict[str, Any]] = None,
        target_fields: Optional[List[str]] = None,
    ) -> AutofillResult:
        if target_fields:
            fields_to_extract = target_fields
        else:
            combined = self.structured_field_ids + self.legacy_fields
            fields_to_extract = list(dict.fromkeys(combined))

        structured_schema = self._build_schema_for_fields(fields_to_extract)

        doc_sem = asyncio.Semaphore(self.max_concurrent_docs)

        async def _extract_one_doc(payload: DocumentPayload) -> Optional[Dict[str, Any]]:
            async with doc_sem:
                logger.info("📄 Processing payload %s", payload.filename)
                doc_dict = {
                    "content": payload.raw_text,
                    "type": payload.document_type.value,
                    "filename": payload.filename,
                    "content_type": payload.content_type,
                    "extraction_method": payload.extraction_method.value,
                    "metadata": payload.metadata.model_dump(exclude_none=True),
                }
                return await self._extract_with_context(doc_dict, structured_schema)

        logger.info(
            "Autofill run: %d document(s), up to %d concurrent extraction stage(s)",
            len(documents),
            self.max_concurrent_docs,
        )
        doc_results = await asyncio.gather(*[_extract_one_doc(p) for p in documents])
        extracted_data = [ctx for ctx in doc_results if ctx]

        field_extractions: Dict[str, Dict[str, Any]] = {}
        for field in fields_to_extract:
            value, context = self._extract_field_from_data(field, extracted_data)
            if value is not None and value != "NOT_FOUND":
                extraction = self.confidence_calculator.calculate_field_confidence(field, value, context)
                field_extractions[field] = {
                    "value": extraction.value,
                    "confidence": round(extraction.confidence, 3),
                    "confidence_level": self._get_confidence_level(extraction.confidence),
                    "source": extraction.source,
                    "reasoning": extraction.reasoning,
                    "requires_review": extraction.requires_review,
                }
                threshold = self.confidence_thresholds.get(field)
                if threshold is not None and field_extractions[field]["confidence"] < threshold:
                    field_extractions[field]["requires_review"] = True
                if extraction.alternatives:
                    field_extractions[field]["alternatives"] = extraction.alternatives

        if existing_data:
            field_extractions = self._merge_with_existing(field_extractions, existing_data)

        metadata = self._build_metadata(field_extractions, documents)
        suggestions = self._generate_suggestions(field_extractions)

        fields = {
            key: AutofillFieldResult(**value)
            for key, value in field_extractions.items()
        }

        return AutofillResult(fields=fields, metadata=metadata, suggestions=suggestions)

    async def _extract_with_context(self, document: Dict[str, Any], schema: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract fields from document with context validation.

        Enforces structure→intent boundary: only processes documents that have
        successfully passed structure extraction phase.
        """
        content = document.get("content", "")
        filename = document.get("filename", "")
        content_type = document.get("content_type", "")
        doc_type = document.get("type", "unknown")
        extraction_method_override = document.get("extraction_method")

        logger.info("🔍 _extract_with_context for %s", filename)

        # REJECT if structure extraction didn't succeed
        if extraction_method_override == ExtractionMethod.BASE64_FALLBACK.value:
            logger.error(
                f"Received base64-encoded binary for {filename} - structure extraction failed"
            )
            raise ValueError(
                f"Document structure extraction failed for {filename}. "
                f"Unsupported format. Supported formats: PDF, DOCX, XLSX, PPTX, TXT"
            )

        if doc_type == DocumentType.ENCODED_BINARY.value:
            logger.error(f"Received encoded binary document: {filename}")
            raise ValueError(
                f"Unsupported document type for {filename}. "
                f"Structure extraction must succeed before intent processing."
            )

        # VALIDATE extracted text quality before LLM processing
        if not content:
            logger.warning("⚠️ No content found in %s", filename)
            return None

        if not self._validate_text_for_llm(content, filename):
            logger.warning(f"Text quality too low for LLM processing: {filename}")
            return None

        extraction_context = {
            "source": filename,
            "doc_type": doc_type,
            "extraction_method": extraction_method_override or "llm_extraction",
        }

        if filename == "additional_context.txt":
            extraction_context["extraction_method"] = "direct_match"
            extraction_context["user_provided"] = True
            return {
                "data": {
                    "additional_context": document.get("content")
                },
                "context": extraction_context
            }

        if self.llm_client is None:
            raise RuntimeError("LLM client is not initialized")

        try:
            extracted_data = await self._call_llm(content, filename, schema)
        except Exception as exc:
            logger.error("LLM extraction failed for %s: %s", filename, exc, exc_info=True)
            raise

        if (
            not self.skip_narrative_enrichment
            and self._needs_narrative_enrichment(extracted_data)
        ):
            logger.info("📝 Running narrative enrichment for %s", filename)
            narrative_schema = self._build_schema_for_fields(self.narrative_field_ids, use_narrative_keys=True)
            await self._enrich_with_narrative_summary(content, extracted_data, extraction_context, filename, narrative_schema)
        elif self.skip_narrative_enrichment and self._needs_narrative_enrichment(extracted_data):
            logger.info("Skipping narrative enrichment for %s (AUTOFILL_SKIP_NARRATIVE_ENRICHMENT)", filename)

        return {
            "data": extracted_data,
            "context": extraction_context
        }

    def _validate_text_for_llm(self, text: str, filename: str) -> bool:
        """
        Validate text quality before sending to LLM.

        This ensures only meaningful, structured text reaches the intent phase.

        Args:
            text: Text to validate
            filename: Filename for logging

        Returns:
            True if text is suitable for LLM processing, False otherwise
        """
        if not text or not text.strip():
            logger.warning(f"Empty text for LLM: {filename}")
            return False

        # Require minimum length for meaningful extraction
        if len(text.strip()) < 50:
            logger.warning(f"Text too short for LLM ({len(text)} chars): {filename}")
            return False

        # Require minimum word count for meaningful content
        words = text.split()
        if len(words) < 10:
            logger.warning(f"Insufficient words for LLM ({len(words)} words): {filename}")
            return False

        return True

    def _needs_narrative_enrichment(self, data: Dict[str, Any]) -> bool:
        for field_id in self.narrative_field_ids:
            paths = self.struct_paths.get(field_id, [])
            value = None
            for mapped_path in paths:
                value = self._get_nested_value(data, mapped_path)
                if not self._is_missing_value(value):
                    break
            if self._is_missing_value(value):
                return True
        return False

    async def _enrich_with_narrative_summary(self, content: str, data: Dict[str, Any], context: Dict[str, Any], filename: str, schema: Dict[str, Any]) -> None:
        try:
            summary = await self._call_llm_narrative(content, filename, schema)
        except Exception as exc:
            logger.warning("Narrative enrichment failed for %s: %s", filename, exc)
            return
        if not summary:
            return

        narrative_fields = context.setdefault("narrative_fields", [])
        for field_id in self.narrative_field_ids:
            summary_key = self.narrative_keys.get(field_id, field_id)
            value = summary.get(summary_key)
            value = self._coerce_type(field_id, value)
            if self._is_missing_value(value):
                continue

            paths = self.struct_paths.get(field_id, [])
            if paths:
                # Ensure paths is a list and get first path
                if isinstance(paths, list) and len(paths) > 0:
                    path_str = paths[0]
                    if isinstance(path_str, str):
                        self._set_nested_value(data, path_str, value)
                    else:
                        logger.warning(
                            "Cannot set nested value: path is not a string",
                            extra={
                                "field_id": field_id,
                                "path": path_str,
                                "path_type": type(path_str).__name__,
                            }
                        )
                        # Fallback to direct assignment
                        data[field_id] = value
                elif isinstance(paths, str):
                    # paths is a string, use it directly
                    self._set_nested_value(data, paths, value)
                else:
                    # Invalid paths format, fallback to direct assignment
                    logger.warning(
                        "Invalid paths format for field",
                        extra={
                            "field_id": field_id,
                            "paths": paths,
                            "paths_type": type(paths).__name__,
                        }
                    )
                    data[field_id] = value
            else:
                data[field_id] = value

            if field_id not in narrative_fields:
                narrative_fields.append(field_id)

    async def _call_llm_narrative(self, content: str, filename: str, schema: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Summarize narrative into proposal details using function calling (guarantees valid JSON).
        Migrated from JSON mode to function calling for reliability.
        """
        if not self.narrative_field_ids:
            return None

        instructions = []
        for field_id in self.narrative_field_ids:
            key = self.narrative_keys.get(field_id, field_id)
            field_type = self.field_types.get(field_id, 'string')
            instructions.append(f'  - "{key}": {self._describe_type(field_type)}')
        instruction_text = "\n".join(instructions)

        content_for_prompt = self._truncate_for_narrative_llm(content)

        prompt = f"""You are assisting with CapEx proposal preparation.
Summarize the following narrative into key proposal details.
Extract the following fields:
{instruction_text}
If a value cannot be determined, use null.
Return a JSON object with only these fields.

Narrative:
{content_for_prompt}
"""

        extraction_function = {
            "name": "extract_narrative_fields",
            "description": "Extract proposal fields from narrative content",
            "parameters": schema,
        }

        llm_request = LLMRequest(
            prompt=prompt,
            functions=[extraction_function],
            temperature=0.2,
            max_tokens=800,
            response_format={"type": "json_object"},
        )

        response = await self.llm_client.complete(llm_request)
        parsed = self._extract_parsed_result(response, filename)
        logger.info("🧩 Narrative summary for %s: %s", filename, parsed)
        return parsed
    async def _call_llm(self, content: str, filename: str, schema: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Extract proposal fields from document using function calling (guarantees valid JSON).
        Migrated from JSON mode to function calling for reliability.
        """
        extraction_prompt = self.capex_extractor.extraction_template

        chunks: List[str] = self._split_into_chunks(content)
        total_split_chunks = len(chunks)
        chunks = self._sample_chunks_for_budget(chunks)
        if len(chunks) < total_split_chunks:
            logger.info(
                "📉 Using %d of %d text chunks for %s (AUTOFILL_MAX_CHUNKS_TO_PROCESS=%d)",
                len(chunks),
                total_split_chunks,
                filename,
                self.max_chunks_to_process,
            )

        merged: Dict[str, Any] = {}
        conflicts: set[str] = set()

        # Process chunks in parallel with bounded concurrency
        sem = asyncio.Semaphore(self.chunk_concurrency)

        async def _process_chunk(idx: int, chunk: str) -> Dict[str, Any]:
            async with sem:
                formatted_prompt = extraction_prompt.template.format(document_content=chunk)
                formatted_prompt = "Return a JSON object with only the extracted fields.\n\n" + formatted_prompt
                extraction_function = {
                    "name": "extract_proposal_fields",
                    "description": "Extract CapEx proposal fields from document content",
                    "parameters": schema,
                }
                llm_request = LLMRequest(
                    prompt=formatted_prompt,
                    functions=[extraction_function],
                    temperature=extraction_prompt.temperature or 0.1,
                    max_tokens=4000,
                    response_format={"type": "json_object"},
                    metadata={"chunk_index": idx},
                )
                response = await self.llm_client.complete(llm_request)
                return self._extract_parsed_result(response, filename)

        tasks = [asyncio.create_task(_process_chunk(idx, chunk)) for idx, chunk in enumerate(chunks)]
        chunk_results = await asyncio.gather(*tasks, return_exceptions=True)
        logger.info(
            "Chunk LLM wave finished for %s (%d chunk call(s)); merging",
            filename,
            len(chunks),
        )
        for idx, parsed in enumerate(chunk_results):
            if isinstance(parsed, Exception):
                logger.warning(f"Chunk {idx} failed for {filename}: {parsed}")
                parsed = {}
            merged, new_conflicts = self._merge_extractions(merged, parsed)
            conflicts.update(new_conflicts)

        if conflicts:
            merged.setdefault("_conflicts", list(conflicts))

        logger.info("🧩 Raw LLM payload for %s (merged across %d chunk(s))", filename, len(chunks))
        return merged

    def _clean_llm_json(self, result: str) -> str:
        """
        DEPRECATED: Legacy JSON cleaning method.
        This should no longer be needed with function calling.
        Kept for backward compatibility with legacy responses.
        """
        import re
        json_str = result
        if "```json" in result:
            json_str = result.split("```json")[1].split("```")[0].strip()
        elif "```" in result:
            json_str = result.split("```")[1].split("```")[0].strip()
        elif "{" in result:
            start_idx = result.index("{")
            end_idx = result.rindex("}") + 1
            json_str = result[start_idx:end_idx]
        json_str = json_str.replace('\"', '"')
        json_str = json_str.replace('""', '"')
        json_str = re.sub(r',\s*}', '}', json_str)
        json_str = re.sub(r',\s*]', ']', json_str)
        return json_str

    def _split_into_chunks(self, content: str) -> List[str]:
        """
        Split content into LLM-friendly chunks.
        - If page markers exist (e.g., 'Page x'), use them.
        - Otherwise fall back to fixed-size character chunks.
        """
        chunks: List[str] = []
        # Simple heuristic: split on page markers if present
        page_tokens = [seg.strip() for seg in content.split("\f") if seg.strip()]
        if len(page_tokens) > 1:
            for page in page_tokens:
                if not page:
                    continue
                # Further split long pages
                if len(page) > self.chunk_size:
                    remaining = page
                    while remaining:
                        chunk = remaining[: self.chunk_size]
                        remaining = remaining[self.chunk_size :]
                        chunks.append(chunk)
                else:
                    chunks.append(page)
        else:
            # Fallback: fixed-size chunks
            remaining = content
            while remaining and len(chunks) < self.max_chunks:
                chunk = remaining[: self.chunk_size]
                remaining = remaining[self.chunk_size :]
                chunks.append(chunk)
            if remaining:
                chunks[-1] += "\n\n[... document truncated for processing ...]"

        # Respect max_chunks cap
        if len(chunks) > self.max_chunks:
            chunks = chunks[: self.max_chunks]
            chunks[-1] += "\n\n[... further pages truncated ...]"

        return chunks

    def _sample_chunks_for_budget(self, chunks: List[str]) -> List[str]:
        """When split count exceeds max_chunks_to_process, keep an evenly spaced sample (head/mid/tail)."""
        n = len(chunks)
        limit = self.max_chunks_to_process
        if n <= limit:
            return chunks
        if limit == 1:
            return [chunks[0]]
        indices = sorted({int(round(i * (n - 1) / (limit - 1))) for i in range(limit)})
        return [chunks[i] for i in indices]

    def _truncate_for_narrative_llm(self, content: str) -> str:
        """Single-shot narrative prompt; avoid megabyte documents dominating latency/timeouts."""
        cap = self.narrative_max_chars
        if len(content) <= cap:
            return content
        overlap = 120
        half = max(500, (cap - overlap) // 2)
        return (
            content[:half]
            + "\n\n[... middle of document omitted for extraction speed ...]\n\n"
            + content[-half:]
        )

    def _merge_extractions(self, base: Dict[str, Any], incoming: Dict[str, Any]) -> Tuple[Dict[str, Any], set]:
        """Shallow merge two extraction dicts; flag conflicts."""
        merged = dict(base)
        conflicts: set[str] = set()
        for key, value in (incoming or {}).items():
            if key == "_conflicts":
                continue
            if self._is_missing_value(value):
                continue
            if key not in merged or self._is_missing_value(merged.get(key)):
                merged[key] = value
                continue
            if merged[key] != value:
                conflicts.add(key)
                # Keep existing but record conflict; caller can mark requires_review per field
        return merged, conflicts

    def _merge_with_existing(self, new_fields: Dict[str, Any], existing_data: Dict[str, Any]) -> Dict[str, Any]:
        merged = dict(new_fields)
        for field, value in existing_data.items():
            if field not in merged and value:
                merged[field] = {
                    "value": value,
                    "confidence": 1.0,
                    "confidence_level": ConfidenceLevel.HIGH.value,
                    "source": "user_provided",
                    "reasoning": "Provided by user",
                    "requires_review": False,
                }
        return merged

    def _build_metadata(self, field_extractions: Dict[str, Any], documents: List[DocumentPayload]) -> AutofillMetadata:
        overall_confidence = self._calculate_overall_confidence(field_extractions)
        fields_requiring_review = [field for field, data in field_extractions.items() if data.get("requires_review")]
        high_confidence = [field for field, data in field_extractions.items() if data.get("confidence", 0) >= 0.8]
        low_confidence = [field for field, data in field_extractions.items() if data.get("confidence", 0) < 0.5]

        return AutofillMetadata(
            overall_confidence=round(overall_confidence, 3),
            confidence_level=self._get_confidence_level(overall_confidence),
            fields_requiring_review=fields_requiring_review,
            high_confidence_fields=high_confidence,
            low_confidence_fields=low_confidence,
            extraction_timestamp=datetime.utcnow(),
            documents_processed=len(documents),
            source_documents=[doc.filename for doc in documents],
        )

    def _calculate_overall_confidence(self, field_extractions: Dict[str, Any]) -> float:
        if not field_extractions:
            return 0.0
        field_weights = {
            "name": 2.0,
            "budget_requested": 2.0,
            "description": 1.5,
            "justification": 1.5,
            "vendor_name": 1.0,
            "payback_roi": 1.0,
            "timeline": 0.8,
            "department": 0.8,
        }
        weighted_sum = 0.0
        total_weight = 0.0
        for field, data in field_extractions.items():
            weight = field_weights.get(field, 0.5)
            confidence = data.get("confidence", 0)
            weighted_sum += confidence * weight
            total_weight += weight
        return weighted_sum / total_weight if total_weight > 0 else 0.0

    def _get_confidence_level(self, confidence: float) -> str:
        if confidence >= 0.8:
            return ConfidenceLevel.HIGH.value
        if confidence >= 0.5:
            return ConfidenceLevel.MEDIUM.value
        if confidence >= 0.2:
            return ConfidenceLevel.LOW.value
        return ConfidenceLevel.NONE.value

    def _generate_suggestions(self, field_extractions: Dict[str, Any]) -> List[AutofillSuggestion]:
        suggestions: List[AutofillSuggestion] = []
        high_priority_fields = [cfg['field_id'] for cfg in self.field_config if cfg.get('priority', 'medium') == 'high']

        for field_id in high_priority_fields:
            data = field_extractions.get(field_id)
            threshold = self.confidence_thresholds.get(field_id, 0.7)
            if data is None or data.get("confidence", 0) < threshold:
                suggestions.append(AutofillSuggestion(
                    type="missing_field",
                    field=field_id,
                    message=f"Critical field '{field_id}' is missing or has low confidence",
                    action=f"Please review and provide {field_id}",
                    priority="high",
                ))

        for field_id, data in field_extractions.items():
            if data.get("requires_review"):
                suggestions.append(AutofillSuggestion(
                    type="review_required",
                    field=field_id,
                    message=f"Please verify {field_id}",
                    current_value=data.get("value"),
                    confidence=data.get("confidence"),
                    priority="medium",
                ))

        budget = field_extractions.get("budget_requested", {}).get("value")
        if budget and isinstance(budget, (int, float)) and budget > 500000:
            suggestions.append(AutofillSuggestion(
                type="business_rule",
                field="approval_level",
                message="Budget exceeds ₹5 Lakhs - executive approval required",
                action="Ensure executive sponsor is identified",
                priority="high",
            ))

        return suggestions

    def _extract_field_from_data(self, field_name: str, extracted_data: List[Dict[str, Any]]) -> Tuple[Any, Dict[str, Any]]:
        fallback_paths = {
            "name": ["project_info.name", "project_name"],
            "project_name": ["project_info.name", "name"],
            "description": ["project_info.description", "justification.business_need"],
            "justification": ["justification"],
            "budget_requested": ["financial.total_cost", "amount", "estimated_cost"],
            "estimated_cost": ["financial.total_cost", "amount", "budget_requested"],
            "currency": ["financial.currency", "currency"],
            "cost_breakdown": ["financial.cost_breakdown"],
            "vendor_name": ["vendor_name", "vendor"],
            "vendor_details": ["vendor_details"],
            "payback_roi": ["justification.roi_estimate", "roi_percentage"],
            "roi_percentage": ["justification.roi_estimate", "payback_roi"],
            "payback_period": ["justification.payback_period", "payback_months"],
            "payback_months": ["justification.payback_period"],
            "timeline": ["project_info.timeline", "timeline"],
            "priority": ["priority"],
            "department": ["project_info.department", "department"],
            "expected_completion_date": ["expected_completion_date"],
            "risks": ["risks_dependencies.risks"],
            "proposal_number": ["proposal_number"],
            "start_date": ["project_info.start_date"],
            "end_date": ["project_info.end_date"],
            "project_manager": ["project_info.project_manager"],
            "business_need": ["justification.business_need"],
            "expected_benefits": ["justification.benefits"],
            "total_cost": ["financial.total_cost"],
        }

        paths = self.struct_paths.get(field_name, []) or fallback_paths.get(field_name, [])

        for data in extracted_data:
            doc_data = data.get("data", {})
            context = data.get("context", {})

            if field_name in doc_data:
                value = doc_data[field_name]
                if not self._is_missing_value(value):
                    context["field"] = field_name
                    context.setdefault("method", context.get("extraction_method", "llm_extraction"))
                    if field_name in context.get("narrative_fields", []):
                        context["method"] = "narrative_summary"
                    if field_name in context.get("conflicts", []):
                        context["requires_review"] = True
                    coerced, valid = self._coerce_field(field_name, value)
                    if not valid:
                        context["requires_review"] = True
                    return coerced, context

            for mapped_path in paths:
                value = self._get_nested_value(doc_data, mapped_path)
                if not self._is_missing_value(value):
                    context["field"] = field_name
                    context.setdefault("method", context.get("extraction_method", "llm_extraction"))
                    if field_name in context.get("narrative_fields", []):
                        context["method"] = "narrative_summary"
                    context["mapped_from"] = mapped_path
                    coerced, valid = self._coerce_field(field_name, value)
                    if not valid:
                        context["requires_review"] = True
                    return coerced, context

        return None, {"method": "not_found"}

    def _get_nested_value(self, data: Dict[str, Any], path: str) -> Any:
        value = data
        for key in path.split('.'):
            if isinstance(value, dict):
                value = value.get(key)
                if value is None:
                    return None
            else:
                return None
        return value

    def _set_nested_value(self, data: Dict[str, Any], path: str, value: Any) -> None:
        """
        Set a nested value in a dictionary using dot notation path.
        If intermediate path segments exist as non-dict values, they are skipped.
        """
        # Validate path is a string
        if not isinstance(path, str):
            logger.warning(
                "Cannot set nested value: path is not a string",
                extra={
                    "path": path,
                    "path_type": type(path).__name__,
                }
            )
            return
        
        if not path:
            return
        parts = path.split('.')
        target = data
        for part in parts[:-1]:
            # Check if the key exists and is a dict
            if part in target:
                if isinstance(target[part], dict):
                    target = target[part]
                else:
                    # Path conflict: intermediate part is not a dict
                    # Skip setting nested value to avoid overwriting existing data
                    logger.warning(
                        "Cannot set nested value: intermediate path segment is not a dict",
                        extra={
                            "path": path,
                            "conflicting_part": part,
                            "existing_value_type": type(target[part]).__name__,
                            "existing_value_preview": str(target[part])[:100] if isinstance(target[part], str) else None
                        }
                    )
                    return
            else:
                # Key doesn't exist, create a new dict
                target[part] = {}
                target = target[part]
        # Set the final value
        target[parts[-1]] = value

    def _is_missing_value(self, value: Any) -> bool:
        if value in (None, '', 'NOT_FOUND'):
            return True
        if isinstance(value, (list, tuple, set)) and len(value) == 0:
            return True
        if isinstance(value, dict) and not value:
            return True
        if value == -1:
            return True
        return False

    def _coerce_field(self, field_id: str, value: Any) -> Tuple[Any, bool]:
        """Coerce value to expected type; return (coerced, is_valid)."""
        expected_type = self.field_types.get(field_id, "string")
        if self._is_missing_value(value):
            return None, False
        try:
            if expected_type == "number":
                coerced = float(str(value).replace(",", ""))
                if coerced != coerced:  # NaN
                    return None, False
                return coerced, True
            if expected_type == "date":
                text = str(value).strip()
                if len(text) < 6:
                    return None, False
                return text, True
            if expected_type == "list":
                if isinstance(value, list):
                    return value, True
                return [str(value)], True
            return str(value), True
        except Exception:
            return None, False

    def _coerce_type(self, field_id: str, value: Any) -> Any:
        if self._is_missing_value(value):
            return None
        field_type = self.field_types.get(field_id, 'string')
        if field_type == 'list':
            if isinstance(value, str):
                items = [item.strip() for item in value.split(',') if item.strip()]
                return items if items else None
            if isinstance(value, (tuple, set)):
                return list(value)
            return value if isinstance(value, list) else [value]
        if field_type == 'number':
            try:
                return float(value)
            except Exception:
                return value
        if field_type == 'date':
            return str(value).strip() if value else None
        return value

    def _describe_type(self, field_type: str) -> str:
        mapping = {
            'string': 'string or null',
            'number': 'number (e.g., 12345.67) or null',
            'list': 'array of strings or null',
            'date': 'date string (ISO 8601) or null',
        }
        return mapping.get(field_type, 'string or null')
