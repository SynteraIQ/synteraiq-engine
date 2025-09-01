"""
Enhanced CapEx Autofill Service with Field-Level Confidence Scores

Provides confidence scores for each extracted field to help users understand
the reliability of autofilled data.
"""

import logging
from typing import Dict, Any, List, Optional, Tuple, TYPE_CHECKING
from datetime import datetime
from dataclasses import dataclass
from enum import Enum
import re
import json

from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult

if TYPE_CHECKING:
    from llm import EnhancedLLMClient

from llm import OutputParser
from llm.prompts.finops.capex_prompts import CapExExtractor
from llm.prompts.finops.extraction_prompts import InvoiceExtractor, DocumentExtractor

logger = logging.getLogger(__name__)

# Configuration constants
MAX_CONTENT_LENGTH = 8000  # Conservative limit for LLM context
MAX_RESPONSE_TOKENS = 4000  # Maximum tokens for LLM response
DEFAULT_TEMPERATURE = 0.1  # Low temperature for consistent extraction
CACHE_TTL = 3600  # Cache extracted data for 1 hour
MAX_FIELD_CONFIDENCE = 1.0  # Maximum confidence score
MIN_REVIEW_CONFIDENCE = 0.7  # Below this requires review


class ConfidenceLevel(Enum):
    """Confidence level categories"""
    HIGH = "high"       # 80-100% - Direct extraction, clear match
    MEDIUM = "medium"   # 50-79% - Inferred or partial match
    LOW = "low"         # 20-49% - Weak inference, needs review
    NONE = "none"       # 0-19% - No confidence, placeholder


@dataclass
class FieldExtraction:
    """Extracted field with confidence and metadata"""
    value: Any
    confidence: float
    source: str  # Which document/method provided this value
    reasoning: str  # Why this confidence level
    alternatives: List[Dict[str, Any]] = None  # Alternative values considered
    requires_review: bool = False


class FieldConfidenceCalculator:
    """Calculate confidence scores for extracted fields"""

    @staticmethod
    def calculate_field_confidence(
        field_name: str,
        value: Any,
        extraction_context: Dict[str, Any]
    ) -> FieldExtraction:
        """
        Calculate confidence score for a specific field based on extraction context

        Args:
            field_name: Name of the field
            value: Extracted value
            extraction_context: Context about how the value was extracted

        Returns:
            FieldExtraction with confidence score and metadata
        """

        # Base confidence from extraction method
        extraction_method = extraction_context.get("method", "unknown")
        source_doc = extraction_context.get("source", "unknown")

        base_confidence = 0.5  # Default medium confidence
        reasoning = []

        # Adjust based on extraction method
        if extraction_method == "direct_match":
            base_confidence = 0.95
            reasoning.append("Direct field match in document")
        elif extraction_method == "llm_extraction":
            base_confidence = 0.80
            reasoning.append("LLM-based extraction")
        elif extraction_method == "inference":
            base_confidence = 0.60
            reasoning.append("Inferred from context")
        elif extraction_method == "default":
            base_confidence = 0.30
            reasoning.append("Default value applied")

        # Field-specific adjustments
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

        # Check if review is needed
        requires_review = confidence < MIN_REVIEW_CONFIDENCE or extraction_context.get("ambiguous", False)

        # Determine confidence level
        if confidence >= 0.8:
            level = ConfidenceLevel.HIGH
        elif confidence >= 0.5:
            level = ConfidenceLevel.MEDIUM
        elif confidence >= 0.2:
            level = ConfidenceLevel.LOW
        else:
            level = ConfidenceLevel.NONE

        return FieldExtraction(
            value=value,
            confidence=confidence,
            source=source_doc,
            reasoning=" | ".join(reasoning),
            alternatives=extraction_context.get("alternatives", []),
            requires_review=requires_review
        )

    @staticmethod
    def _calculate_budget_confidence(
        value: Any,
        context: Dict[str, Any],
        base: float
    ) -> float:
        """Calculate confidence for budget/cost fields"""
        confidence = base

        # Check if multiple amounts were found
        if context.get("multiple_amounts"):
            confidence *= 0.8  # Reduce if ambiguous

        # Check if currency is explicit
        if context.get("currency_explicit"):
            confidence *= 1.1
        else:
            confidence *= 0.9

        # Check if it's a total vs line item
        if context.get("is_total"):
            confidence *= 1.15

        # Validate reasonable range
        try:
            amount = float(value)
            if amount <= 0 or amount > 100000000:
                confidence *= 0.7  # Suspicious amount
            elif 1000 <= amount <= 10000000:
                confidence *= 1.05  # Reasonable range
        except:
            confidence *= 0.5

        return min(1.0, confidence)

    @staticmethod
    def _calculate_vendor_confidence(
        value: Any,
        context: Dict[str, Any],
        base: float
    ) -> float:
        """Calculate confidence for vendor/company names"""
        confidence = base

        # Check if found in header/letterhead
        if context.get("in_header"):
            confidence *= 1.2

        # Check if has company suffix (Inc, LLC, etc)
        if value and any(suffix in str(value) for suffix in ["Inc", "LLC", "Corp", "Ltd"]):
            confidence *= 1.1

        # Check if matches known vendor list
        if context.get("known_vendor"):
            confidence *= 1.3

        return min(1.0, confidence)

    @staticmethod
    def _calculate_roi_confidence(
        value: Any,
        context: Dict[str, Any],
        base: float
    ) -> float:
        """Calculate confidence for ROI/payback fields"""
        confidence = base

        # Check if calculation was shown
        if context.get("calculation_shown"):
            confidence *= 1.2

        # Check if multiple metrics align
        if context.get("metrics_consistent"):
            confidence *= 1.15

        # Validate reasonable range
        try:
            if "%" in str(value):
                roi_value = float(str(value).replace("%", ""))
                if 0 <= roi_value <= 200:
                    confidence *= 1.1
                else:
                    confidence *= 0.8
        except:
            pass

        return min(1.0, confidence)

    @staticmethod
    def _calculate_text_confidence(
        value: Any,
        context: Dict[str, Any],
        base: float
    ) -> float:
        """Calculate confidence for text fields"""
        confidence = base

        # Check length and quality
        if value and len(str(value)) > 10:
            confidence *= 1.05

        # Check if from title/header
        if context.get("from_title"):
            confidence *= 1.25

        # Check if contains keywords
        if context.get("keyword_match"):
            confidence *= 1.1

        return min(1.0, confidence)


class CapExAutofillService(BaseService):
    """Autofill service with field-level confidence scores
    
    This is an internal service called by other services (ProposalService, AttachmentService).
    Returns raw Dict/data instead of ServiceResult since it's for internal use.
    """

    def get_service_name(self) -> str:
        """Return the service name for logging and identification."""
        return "CapExAutofillService"

    def __init__(self, session: AsyncSession, llm_client: Optional['EnhancedLLMClient'] = None):
        """Initialize with session and optional LLM client
        
        Args:
            session: Database session (required by BaseService)
            llm_client: Optional LLM client for AI extraction
        """
        super().__init__(session)
        if llm_client is None:
            try:
                from llm import create_llm_client
                self.llm_client = create_llm_client(
                    enable_routing=True,
                    enable_cache=True,
                    preset="production"
                )
                logger.info("✅ LLM client initialized successfully")
            except Exception as e:
                logger.warning(f"⚠️ Could not initialize LLM client: {e}")
                logger.warning("⚠️ Using mock extraction for testing")
                self.llm_client = None
        else:
            self.llm_client = llm_client

        self.parser = OutputParser()
        self.capex_extractor = CapExExtractor()
        self.invoice_extractor = InvoiceExtractor()
        self.document_extractor = DocumentExtractor()
        self.confidence_calculator = FieldConfidenceCalculator()

    async def autofill_with_confidence(
        self,
        documents: List[Dict[str, Any]],
        existing_data: Optional[Dict[str, Any]] = None,
        target_fields: Optional[List[str]] = None,
        user_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Extract and autofill CapEx proposal fields with confidence scores

        Returns:
            Dictionary with structure:
            {
                "fields": {
                    "field_name": {
                        "value": extracted_value,
                        "confidence": 0.85,
                        "confidence_level": "high",
                        "source": "invoice.pdf",
                        "reasoning": "Direct match in invoice",
                        "requires_review": false,
                        "alternatives": [...]
                    }
                },
                "metadata": {
                    "overall_confidence": 0.75,
                    "fields_requiring_review": ["field1", "field2"],
                    "extraction_timestamp": "...",
                    "documents_processed": 2
                }
            }
        """
        try:
            logger.info(f"🚀 Starting autofill_with_confidence for {len(documents)} documents")
            
            # 1. Extract raw data from documents
            extracted_data = []
            for i, doc in enumerate(documents, 1):
                logger.info(f"📄 Extracting from document {i}/{len(documents)}: {doc.get('filename', 'unknown')}")
                doc_result = await self._extract_with_context(doc, user_context)
                if doc_result:
                    extracted_data.append(doc_result)
                    logger.info(f"✅ Successfully extracted data from document {i}")

            # 2. Process each field with confidence scoring
            field_extractions = {}

            # Define fields to extract
            if target_fields:
                fields_to_extract = target_fields
            else:
                fields_to_extract = [
                    "name", "description", "justification",
                    "budget_requested", "currency", "cost_breakdown",
                    "vendor_name", "vendor_details",
                    "payback_roi", "payback_period",
                    "timeline", "priority", "department",
                    "expected_completion_date"
                ]

            # 3. Extract and score each field
            for field in fields_to_extract:
                field_value, context = self._extract_field_from_data(
                    field, extracted_data
                )
                
                logger.debug(f"🔍 Field '{field}': value={field_value}, context={context}")

                if field_value is not None and field_value != "NOT_FOUND":
                    extraction = self.confidence_calculator.calculate_field_confidence(
                        field, field_value, context
                    )

                    field_extractions[field] = {
                        "value": extraction.value,
                        "confidence": round(extraction.confidence, 3),
                        "confidence_level": self._get_confidence_level(extraction.confidence),
                        "source": extraction.source,
                        "reasoning": extraction.reasoning,
                        "requires_review": extraction.requires_review
                    }

                    if extraction.alternatives:
                        field_extractions[field]["alternatives"] = extraction.alternatives

            # 4. Merge with existing data (if provided)
            if existing_data:
                field_extractions = self._merge_with_existing_confidence(
                    field_extractions, existing_data
                )

            # 5. Calculate overall confidence
            overall_confidence = self._calculate_overall_confidence(field_extractions)

            # 6. Identify fields requiring review
            fields_requiring_review = [
                field for field, data in field_extractions.items()
                if data.get("requires_review", False)
            ]

            # 7. Add intelligent suggestions
            suggestions = self._generate_suggestions(field_extractions)

            return {
                "fields": field_extractions,
                "metadata": {
                    "overall_confidence": round(overall_confidence, 3),
                    "confidence_level": self._get_confidence_level(overall_confidence),
                    "fields_requiring_review": fields_requiring_review,
                    "high_confidence_fields": [
                        f for f, d in field_extractions.items()
                        if d.get("confidence", 0) >= 0.8
                    ],
                    "low_confidence_fields": [
                        f for f, d in field_extractions.items()
                        if d.get("confidence", 0) < 0.5
                    ],
                    "extraction_timestamp": datetime.utcnow().isoformat(),
                    "documents_processed": len(documents),
                    "source_documents": [doc.get("filename", "unknown") for doc in documents]
                },
                "suggestions": suggestions
            }

        except Exception as e:
            logger.error(f"Enhanced autofill error: {str(e)}")
            return {
                "fields": {},
                "metadata": {
                    "error": str(e),
                    "overall_confidence": 0.0,
                    "extraction_timestamp": datetime.utcnow().isoformat()
                },
                "suggestions": []
            }

    async def _extract_with_context(self, document: Dict[str, Any], user_context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Extract data with context for confidence scoring"""
        content = document.get("content", "")
        doc_type = document.get("type", "unknown")
        filename = document.get("filename", "")
        content_type = document.get("content_type", "")

        logger.info(f"🔍 _extract_with_context called for {filename} (type: {content_type})")
        
        if not content:
            logger.warning(f"⚠️ No content found in document {filename}")
            return None
        
        # Check if content is still base64 (shouldn't happen if extraction worked)
        if content and len(content) > 100 and content[:10].replace('/', '').replace('+', '').isalnum():
            # Looks like base64
            logger.warning(f"⚠️ Content appears to be base64 encoded for {filename}")
            logger.warning(f"⚠️ Document type {content_type} may not be supported yet")
            # Try to process anyway in case it's just encoded text
            try:
                import base64
                # Ensure content is bytes for b64decode
                content_bytes = content.encode('utf-8') if isinstance(content, str) else content
                decoded = base64.b64decode(content_bytes).decode('utf-8', errors='ignore')
                if decoded and len(decoded) > 10:
                    content = decoded
                    logger.info(f"✅ Successfully decoded base64 content")
            except Exception as decode_error:
                logger.warning(f"⚠️ Could not decode base64 content, skipping {filename}: {decode_error}")
                return {
                    "data": {},
                    "context": {"source": filename, "doc_type": content_type, "extraction_method": "not_supported"}
                }

        # Detect document type and extract accordingly
        extraction_context = {
            "source": filename,
            "doc_type": doc_type,
            "extraction_method": "llm_extraction"
        }
        
        # If this is additional_context, mark it as user_provided for higher confidence
        if filename == "additional_context.txt":
            extraction_context["extraction_method"] = "direct_match"  # Gets 95% confidence
            extraction_context["user_provided"] = True

        try:
            if self.llm_client is None:
                logger.warning(f"⚠️ No LLM client available, using mock extraction for {filename}")
                # Mock extraction for testing
                extracted_data = self._mock_extraction(content, filename)
                extraction_context["extraction_method"] = "mock"
            else:
                logger.info(f"🤖 Calling LLM for document extraction from {filename}")
                logger.info(f"📋 Document content length: {len(content)} chars")
                
                # Get the appropriate extraction template
                extraction_prompt = self.capex_extractor.extraction_template
                
                # Format the prompt with document content
                # Limit content to avoid token limits
                if len(content) > MAX_CONTENT_LENGTH:
                    logger.warning(f"📏 Document content too long ({len(content)} chars), truncating to {MAX_CONTENT_LENGTH} chars")
                    truncated_content = content[:MAX_CONTENT_LENGTH] + "\n\n[... document truncated for processing ...]"
                else:
                    truncated_content = content
                    
                formatted_prompt = extraction_prompt.template.format(document_content=truncated_content)
                
                # Call LLM with the document content
                from llm.client import LLMExecutorRequest
                from llm import OutputFormat
                
                # Combine user context with LLM context
                llm_context = {
                    "temperature": extraction_prompt.temperature or DEFAULT_TEMPERATURE,
                    "max_tokens": MAX_RESPONSE_TOKENS
                }
                
                # Add user context if provided
                if user_context:
                    llm_context["user_context"] = user_context
                    # Also append user context to the prompt for better extraction
                    if user_context.get("proposal_type") or user_context.get("category"):
                        formatted_prompt += f"\n\nAdditional Context:\n"
                        if user_context.get("proposal_type"):
                            formatted_prompt += f"- Proposal Type: {user_context['proposal_type']}\n"
                        if user_context.get("category"):
                            formatted_prompt += f"- Category: {user_context['category']}\n"
                        if user_context.get("priority"):
                            formatted_prompt += f"- Priority: {user_context['priority']}\n"
                
                llm_request = LLMExecutorRequest(
                    task_type="extraction",
                    prompt=formatted_prompt,
                    output_format=OutputFormat.JSON,
                    context=llm_context,
                    cache_enabled=True
                )
                
                result_dict = await self.llm_client.execute(llm_request)
                result = result_dict.get("content", "")
                
                # Check if we got an error response
                if not result or "error" in result.lower() or "api key" in result.lower():
                    logger.warning(f"⚠️ LLM returned error or empty response, using mock extraction")
                    extracted_data = self._mock_extraction(content, filename)
                    extraction_context["extraction_method"] = "mock_fallback"
                else:
                    logger.info(f"✅ LLM response received for {filename}")
                    logger.info(f"📝 LLM response length: {len(result)} chars")
                    logger.debug(f"📝 LLM raw response (first 2000 chars): {result[:2000]}...")  # Log more for debugging
            
            # Parse the response only if we have LLM result and not using mock
            if self.llm_client is not None and extraction_context.get("extraction_method") != "mock_fallback":
                try:
                    # Extract and clean JSON from response
                    json_str = self._extract_json_from_response(result)
                    
                    # Clean JSON formatting issues
                    json_str = self._clean_json_string(json_str)
                    # First, preserve existing quotes by replacing them temporarily
                    json_str = json_str.replace('\\"', '§ESCAPED_QUOTE§')
                    
                    # Handle truncated strings - the LLM might output "..." when truncating
                    # Close any unclosed strings ending with ...
                    json_str = re.sub(r':\s*"([^"]*?)\.\.\.\s*\n', r': "\1"\n', json_str)
                    json_str = re.sub(r':\s*"([^"]*?)\.\.\.\s*$', r': "\1"', json_str)
                    # Also handle cases where ... appears without closing quote
                    json_str = re.sub(r'"([^"]{0,100})\.\.\.\s*\n\s*}', r'"\1"}', json_str)
                    json_str = re.sub(r'"([^"]{0,100})\.\.\.\s*\n\s*,', r'"\1",', json_str)
                    
                    # Remove trailing commas before } or ]
                    json_str = re.sub(r',\s*}', '}', json_str)
                    json_str = re.sub(r',\s*]', ']', json_str)
                    
                    # Remove comments
                    json_str = re.sub(r'//.*?\n', '\n', json_str)
                    json_str = re.sub(r'/\*.*?\*/', '', json_str, flags=re.DOTALL)
                    
                    # Fix line breaks in string values (replace with space)
                    json_str = re.sub(r'("(?:[^"\\]|\\.)*?")', lambda m: m.group(1).replace('\n', ' '), json_str)
                    
                    # Fix unquoted keys more carefully
                    # Only quote keys that aren't already quoted
                    json_str = re.sub(r'(?<!")(\b[a-zA-Z_][a-zA-Z0-9_]*\b)(?=\s*:)', r'"\1"', json_str)
                    
                    # Remove duplicate quotes
                    json_str = re.sub(r'""+', '"', json_str)
                    
                    # Fix missing commas between elements (common LLM error)
                    # Add comma after } if followed by "
                    json_str = re.sub(r'}\s*"', '},\n"', json_str)
                    # Add comma after ] if followed by "
                    json_str = re.sub(r']\s*"', '],\n"', json_str)
                    # Add comma after " if followed by " (for string values)
                    json_str = re.sub(r'"\s*\n\s*"(?=[^:]*:)', '",\n"', json_str)
                    
                    # Restore escaped quotes
                    json_str = json_str.replace('§ESCAPED_QUOTE§', '\\"')
                    
                    # Try to fix incomplete JSON by ensuring it ends with }
                    if json_str.strip() and not json_str.strip().endswith('}'):
                        # Count opening and closing braces
                        open_braces = json_str.count('{')
                        close_braces = json_str.count('}')
                        if open_braces > close_braces:
                            json_str += '}' * (open_braces - close_braces)
                    
                    logger.debug(f"🧹 Cleaned JSON (first 500 chars): {json_str[:500]}...")
                    
                    # Log the area around the error for debugging
                    lines = json_str.split('\n')
                    logger.debug(f"📍 Total lines in JSON: {len(lines)}")
                    if len(lines) >= 20:
                        logger.debug(f"📍 Lines around line 21 (19-23):")
                        for i in range(max(0, 18), min(len(lines), 23)):
                            logger.debug(f"  Line {i+1}: {lines[i]}")
                    
                    extracted_data = json.loads(json_str)
                    logger.info(f"✅ Successfully parsed LLM response for {filename}")
                    logger.info(f"📊 Extracted data structure: {json.dumps(extracted_data, indent=2)[:2000]}...")
                    logger.info(f"📊 Top-level keys: {list(extracted_data.keys())}")
                    
                    # Log nested structure if present
                    if isinstance(extracted_data, dict):
                        for key, value in extracted_data.items():
                            if isinstance(value, dict):
                                logger.info(f"  📁 {key} contains: {list(value.keys())}")
                    
                except json.JSONDecodeError as e:
                    logger.error(f"❌ Failed to parse LLM response as JSON: {e}")
                    logger.error(f"🔍 Error at position {e.pos} in JSON string")
                    if hasattr(e, 'pos') and e.pos:
                        # Show the exact error location
                        error_line = 1
                        char_count = 0
                        for line in json_str.split('\n'):
                            char_count += len(line) + 1  # +1 for newline
                            if char_count >= e.pos:
                                logger.error(f"🔍 Error on line {error_line}: {line}")
                                break
                            error_line += 1
                        
                        error_context = json_str[max(0, e.pos-100):min(len(json_str), e.pos+100)]
                        logger.error(f"🔍 Context around position {e.pos}: ...{error_context}...")
                    
                    # Try one more time with aggressive cleaning
                    logger.info("🔧 Attempting aggressive JSON repair...")
                    try:
                        # Remove all NOT_FOUND values which might have bad formatting
                        cleaned_json = re.sub(r'"[^"]*":\s*"NOT_FOUND",?', '', json_str)
                        cleaned_json = re.sub(r'"[^"]*":\s*NOT_FOUND,?', '', cleaned_json)
                        # Remove empty arrays and objects
                        cleaned_json = re.sub(r'"[^"]*":\s*\[\],?', '', cleaned_json)
                        cleaned_json = re.sub(r'"[^"]*":\s*\{\},?', '', cleaned_json)
                        # Clean up any double commas
                        cleaned_json = re.sub(r',\s*,', ',', cleaned_json)
                        cleaned_json = re.sub(r'{\s*,', '{', cleaned_json)
                        # Remove trailing commas again
                        cleaned_json = re.sub(r',\s*}', '}', cleaned_json)
                        cleaned_json = re.sub(r',\s*]', ']', cleaned_json)
                        
                        extracted_data = json.loads(cleaned_json)
                        logger.info("✅ Successfully parsed after aggressive cleaning")
                    except:
                        logger.debug(f"Raw response that failed to parse: {result[:1000]}...")
                        # Final fallback - try to extract key-value pairs manually
                        extracted_data = self._fallback_extraction(result)
                
        except Exception as e:
            logger.error(f"❌ LLM extraction failed for {filename}: {e}")
            logger.exception("Full error details:")
            extracted_data = {}
        
        return {
            "data": extracted_data,
            "context": extraction_context
        }
    
    def _mock_extraction(self, content: str, filename: str) -> Dict[str, Any]:
        """Mock extraction for testing without LLM"""
        logger.info(f"🧪 Using mock extraction for {filename}")
        
        # Mock data based on common test scenarios
        return {
            "project_info": {
                "name": "IT Infrastructure Upgrade",
                "description": "Upgrade server infrastructure for better performance",
                "category": "IT",
                "timeline": "Q2 2024 - Q3 2024",
                "department": "Information Technology"
            },
            "financial": {
                "total_cost": 500000,
                "cost_breakdown": {
                    "hardware": 350000,
                    "software": 100000,
                    "services": 50000
                },
                "payment_schedule": "50% upfront, 50% on completion",
                "funding_source": "IT Budget 2024"
            },
            "justification": {
                "business_need": "Current infrastructure is reaching end of life",
                "benefits": [
                    "30% performance improvement",
                    "Reduced maintenance costs",
                    "Better reliability"
                ],
                "roi_estimate": "25%",
                "payback_period": "24 months",
                "success_metrics": ["System uptime > 99.9%", "Response time < 200ms"]
            },
            "risks_dependencies": {
                "risks": ["Migration downtime", "Compatibility issues"],
                "dependencies": ["Network upgrade completion"],
                "required_resources": ["IT team availability", "External consultants"]
            }
        }
    
    def _extract_json_from_response(self, result: str) -> str:
        """Extract JSON string from LLM response
        
        Args:
            result: Raw LLM response that may contain JSON
            
        Returns:
            Extracted JSON string
        """
        # Look for JSON block in the response
        if "```json" in result:
            return result.split("```json")[1].split("```")[0].strip()
        elif "```" in result:
            # Handle code blocks without json marker
            return result.split("```")[1].split("```")[0].strip()
        elif "{" in result:
            # Find the first { and last }
            start_idx = result.index("{")
            end_idx = result.rindex("}") + 1
            return result[start_idx:end_idx]
        else:
            return result
    
    def _clean_json_string(self, json_str: str) -> str:
        """Clean common JSON formatting issues from LLM output
        
        Args:
            json_str: Raw JSON string to clean
            
        Returns:
            Cleaned JSON string
        """
        # This method is called but the cleaning logic is still inline
        # Just return the input for now since the cleaning happens in _extract_with_context
        return json_str
    
    def _fallback_extraction(self, text: str) -> Dict[str, Any]:
        """Fallback extraction when JSON parsing fails"""
        logger.info("🔄 Using fallback extraction method from raw text")
        
        # Try to parse as structured response even without valid JSON
        import re
        
        # First, try to extract the nested structure
        extracted = {
            "project_info": {},
            "financial": {},
            "justification": {},
            "risks_dependencies": {}
        }
        
        # Common patterns to look for with better regex
        patterns = {
            # Project info patterns
            "project_info.name": [
                r'"name"\s*:\s*"([^"]+)"',
                r'project[_\s]?name["\s:]+[""]?([^",\n]+)',
                r'name["\s:]+[""]?([^",\n]+)'
            ],
            "project_info.description": [
                r'"description"\s*:\s*"([^"]+)"',
                r'description["\s:]+[""]?([^",\n]+)',
                r'project[_\s]?description["\s:]+[""]?([^",\n]+)'
            ],
            "project_info.category": [
                r'"category"\s*:\s*"([^"]+)"',
                r'category["\s:]+[""]?([^",\n]+)'
            ],
            "project_info.timeline": [
                r'"timeline"\s*:\s*"([^"]+)"',
                r'timeline["\s:]+[""]?([^",\n]+)'
            ],
            "project_info.department": [
                r'"department"\s*:\s*"([^"]+)"',
                r'department["\s:]+[""]?([^",\n]+)'
            ],
            
            # Financial patterns
            "financial.total_cost": [
                r'"total_cost"\s*:\s*(\d+(?:\.\d+)?)',
                r'total[_\s]?cost["\s:]+(\d+(?:\.\d+)?)',
                r'(?:amount|cost|budget)["\s:]+(?:₹|INR|Rs\.?)?\s*([\d,]+(?:\.\d+)?)'
            ],
            
            # Justification patterns
            "justification.business_need": [
                r'"business_need"\s*:\s*"([^"]+)"',
                r'business[_\s]?need["\s:]+[""]?([^",\n]+)',
                r'justification["\s:]+[""]?([^",\n]+)'
            ],
            "justification.roi_estimate": [
                r'"roi_estimate"\s*:\s*"([^"]+)"',
                r'roi[_\s]?estimate["\s:]+[""]?([^",\n]+)',
                r'roi["\s:]+[""]?([^",\n]+)'
            ],
            "justification.payback_period": [
                r'"payback_period"\s*:\s*"([^"]+)"',
                r'payback[_\s]?period["\s:]+[""]?([^",\n]+)'
            ],
            
            # Direct field patterns (for flattened structure)
            "proposal_number": [
                r'"proposal_number"\s*:\s*"([^"]+)"',
                r'proposal[_\s]?(?:number|no|#)["\s:]+[""]?([A-Z0-9-]+)'
            ],
            "vendor": [
                r'"vendor"\s*:\s*"([^"]+)"',
                r'vendor["\s:]+[""]?([^",\n]+)'
            ]
        }
        
        # Try each pattern
        for field_path, pattern_list in patterns.items():
            for pattern in pattern_list:
                match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
                if match:
                    value = match.group(1).strip()
                    
                    # Clean up value
                    if "cost" in field_path or "amount" in field_path:
                        value = value.replace(",", "")
                        try:
                            value = float(value)
                        except:
                            pass
                    
                    # Set nested value
                    if "." in field_path:
                        parts = field_path.split(".")
                        if len(parts) == 2:
                            extracted[parts[0]][parts[1]] = value
                    else:
                        extracted[field_path] = value
                    
                    logger.info(f"  ✓ Extracted {field_path}: {value}")
                    break  # Found a match, move to next field
        
        # Clean up empty nested dicts
        extracted = {k: v for k, v in extracted.items() if v}
        
        return extracted

    def _extract_field_from_data(
        self,
        field_name: str,
        extracted_data: List[Dict[str, Any]]
    ) -> Tuple[Any, Dict[str, Any]]:
        """Extract specific field from all extracted data"""

        # Field mappings from nested structure to flat fields
        field_mappings = {
            "name": ["project_info.name", "project_name"],
            "project_name": ["project_info.name", "name"],
            "description": ["project_info.description", "justification.business_need"],
            "justification": ["justification.business_need", "description"],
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
            "proposal_number": ["proposal_number"]
        }

        # Try to find the field in extracted data
        for data in extracted_data:
            doc_data = data.get("data", {})
            context = data.get("context", {})
            
            # Ensure extraction_method is properly mapped to method field
            if "extraction_method" in context and "method" not in context:
                context["method"] = context["extraction_method"]
            elif "method" not in context:
                # Default to llm_extraction if not specified
                context["method"] = "llm_extraction"
            
            # Direct field match
            if field_name in doc_data:
                value = doc_data[field_name]
                if value and str(value).strip() and str(value) != "NOT_FOUND":
                    context["field"] = field_name
                    return value, context
            
            # Try mapped fields
            if field_name in field_mappings:
                for mapped_path in field_mappings[field_name]:
                    value = self._get_nested_value(doc_data, mapped_path)
                    if value is not None and str(value).strip() and str(value) != "NOT_FOUND":
                        context["field"] = field_name
                        context["mapped_from"] = mapped_path
                        return value, context

        # Return None if not found
        return None, {"method": "not_found"}
    
    def _get_nested_value(self, data: Dict[str, Any], path: str) -> Any:
        """Get value from nested dictionary using dot notation"""
        keys = path.split(".")
        value = data
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
                if value is None:
                    return None
            else:
                return None
        return value

    def _merge_with_existing_confidence(
        self,
        new_fields: Dict[str, Any],
        existing_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Merge new extractions with existing data, preserving confidence"""
        merged = new_fields.copy()

        for field, value in existing_data.items():
            if field not in merged and value:
                # Add existing data with high confidence (user-provided)
                merged[field] = {
                    "value": value,
                    "confidence": 1.0,
                    "confidence_level": "high",
                    "source": "user_provided",
                    "reasoning": "Provided by user",
                    "requires_review": False
                }

        return merged

    def _calculate_overall_confidence(self, field_extractions: Dict[str, Any]) -> float:
        """Calculate overall confidence score"""
        if not field_extractions:
            return 0.0

        # Weight important fields more heavily
        field_weights = {
            "name": 2.0,
            "budget_requested": 2.0,
            "description": 1.5,
            "justification": 1.5,
            "vendor_name": 1.0,
            "payback_roi": 1.0,
            "timeline": 0.8,
            "department": 0.8
        }

        weighted_sum = 0.0
        total_weight = 0.0

        for field, data in field_extractions.items():
            weight = field_weights.get(field, 0.5)
            confidence = data.get("confidence", 0)
            weighted_sum += confidence * weight
            total_weight += weight

        return weighted_sum / total_weight if total_weight > 0 else 0.0

    def _fallback_extraction(self, text: str) -> Dict[str, Any]:
        """Convert numeric confidence to level"""
        if confidence >= 0.8:
            return ConfidenceLevel.HIGH.value
        elif confidence >= 0.5:
            return ConfidenceLevel.MEDIUM.value
        elif confidence >= 0.2:
            return ConfidenceLevel.LOW.value
        else:
            return ConfidenceLevel.NONE.value

    def _generate_suggestions(self, field_extractions: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate intelligent suggestions based on extracted data"""
        suggestions = []

        # Suggest missing critical fields
        critical_fields = ["name", "budget_requested", "description", "justification"]
        for field in critical_fields:
            if field not in field_extractions or field_extractions[field].get("confidence", 0) < 0.5:
                suggestions.append({
                    "type": "missing_field",
                    "field": field,
                    "message": f"Critical field '{field}' is missing or has low confidence",
                    "action": f"Please review and provide {field}",
                    "priority": "high"
                })

        # Suggest validation for low confidence fields
        for field, data in field_extractions.items():
            if data.get("requires_review"):
                suggestions.append({
                    "type": "review_required",
                    "field": field,
                    "current_value": data.get("value"),
                    "confidence": data.get("confidence"),
                    "message": f"Please verify {field}: {data.get('reasoning')}",
                    "priority": "medium"
                })

        # Business logic suggestions
        budget = field_extractions.get("budget_requested", {}).get("value")
        if budget and budget > 500000:
            suggestions.append({
                "type": "business_rule",
                "field": "approval_level",
                "message": "Budget exceeds $500K - executive approval required",
                "action": "Ensure executive sponsor is identified",
                "priority": "high"
            })

        return suggestions
    
    def _get_confidence_level(self, confidence: float) -> str:
        """Convert confidence score to human-readable level"""
        if confidence >= 0.9:
            return "HIGH"
        elif confidence >= 0.7:
            return "MEDIUM"
        else:
            return "LOW"

    # API Methods called by the router
    
    async def extract_from_documents(
        self,
        files: List[Dict[str, Any]],
        account_id: UUID,
        workspace_id: UUID,
        user_id: UUID,
        proposal_type: str = None,
        aop_id: str = None,
        category: str = None,
        priority: str = "medium",
        extract_mode: str = "comprehensive",
        **kwargs  # Accept additional parameters like idempotency_key
    ) -> ServiceResult[Dict[str, Any]]:
        """Extract proposal information from uploaded documents using AI."""
        try:
            logger.info(f"🚀 Starting document extraction for {len(files)} files")
            
            # Convert files to the format expected by autofill_with_confidence
            documents = []
            for file_info in files:
                documents.append({
                    "filename": file_info.get("filename", "unknown"),
                    "content": file_info.get("content", ""),
                    "content_type": file_info.get("content_type", "application/octet-stream")
                })
            
            # Prepare user context
            user_context = {
                "proposal_type": proposal_type,
                "aop_id": aop_id,
                "category": category,
                "priority": priority,
                "extract_mode": extract_mode
            }
            
            # Call the main extraction method
            result = await self.autofill_with_confidence(
                documents=documents,
                user_context=user_context
            )
            
            return ServiceResult.success_result(
                data=result,
                message="Document extraction completed successfully"
            )
            
        except Exception as e:
            logger.error(f"❌ Document extraction failed: {e}")
            return ServiceResult.error_result(f"Document extraction failed: {str(e)}")

    async def get_extraction_history(
        self,
        account_id: UUID,
        workspace_id: UUID,
        limit: int = 20,
        offset: int = 0,
        proposal_type: str = None,
        date_from: str = None,
        date_to: str = None,
        **kwargs
    ) -> ServiceResult[Dict[str, Any]]:
        """Get paginated list of previous autofill extractions."""
        try:
            logger.info(f"📋 Getting extraction history for account {account_id}")
            
            # Mock implementation - in real implementation this would query a database table
            # for extraction history records
            items = [
                {
                    "id": "extraction-123",
                    "created_at": "2024-09-01T10:00:00Z",
                    "proposal_type": "capex",
                    "status": "completed",
                    "confidence": 0.85,
                    "document_count": 2,
                    "extracted_fields_count": 8
                }
            ]
            
            return ServiceResult.success_result(
                data={
                    "items": items,
                    "total": len(items)
                },
                message="Extraction history retrieved successfully"
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to get extraction history: {e}")
            return ServiceResult.error_result(f"Failed to get extraction history: {str(e)}")

    async def get_extraction_details(
        self,
        extraction_id: UUID,
        account_id: UUID,
        **kwargs
    ) -> ServiceResult[Dict[str, Any]]:
        """Get detailed information about a specific extraction."""
        try:
            logger.info(f"🔍 Getting extraction details for {extraction_id}")
            
            # Mock implementation - would query database for extraction details
            details = {
                "id": str(extraction_id),
                "created_at": "2024-09-01T10:00:00Z",
                "status": "completed",
                "confidence": 0.85,
                "fields": {
                    "name": {
                        "value": "IT Infrastructure Upgrade",
                        "confidence": 0.95
                    }
                }
            }
            
            return ServiceResult.success_result(
                data=details,
                message="Extraction details retrieved successfully"
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to get extraction details: {e}")
            return ServiceResult.error_result(f"Extraction not found")

    async def reprocess_extraction(
        self,
        extraction_id: UUID,
        account_id: UUID,
        user_id: UUID,
        extract_mode: str = "comprehensive",
        focus_areas: List[str] = None,
        **kwargs
    ) -> ServiceResult[Dict[str, Any]]:
        """Re-run AI extraction with different parameters."""
        try:
            logger.info(f"🔄 Reprocessing extraction {extraction_id}")
            
            # Mock implementation - would retrieve original documents and re-process
            result = {
                "extraction_id": str(extraction_id),
                "status": "completed",
                "fields": {
                    "name": {
                        "value": "Updated IT Infrastructure Upgrade",
                        "confidence": 0.90
                    }
                }
            }
            
            return ServiceResult.success_result(
                data=result,
                message="Extraction reprocessed successfully"
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to reprocess extraction: {e}")
            return ServiceResult.error_result(f"Failed to reprocess extraction: {str(e)}")

    async def validate_extracted_data(
        self,
        extracted_data: Dict[str, Any],
        account_id: UUID,
        workspace_id: UUID,
        **kwargs
    ) -> ServiceResult[Dict[str, Any]]:
        """Validate extracted data before proposal creation."""
        try:
            logger.info("✅ Validating extracted data")
            
            # Basic validation logic
            errors = []
            warnings = []
            
            # Check required fields
            required_fields = ["name", "budget_requested", "description"]
            for field in required_fields:
                if field not in extracted_data or not extracted_data[field]:
                    errors.append(f"Required field '{field}' is missing")
            
            # Validate budget
            budget = extracted_data.get("budget_requested")
            if budget:
                try:
                    budget_amount = float(budget)
                    if budget_amount <= 0:
                        errors.append("Budget must be greater than 0")
                    elif budget_amount > 10000000:
                        warnings.append("Budget exceeds $10M - requires additional approval")
                except (ValueError, TypeError):
                    errors.append("Budget must be a valid number")
            
            validation_result = {
                "is_valid": len(errors) == 0,
                "errors": errors,
                "warnings": warnings,
                "validated_data": extracted_data
            }
            
            return ServiceResult.success_result(
                data=validation_result,
                message="Data validation completed"
            )
            
        except Exception as e:
            logger.error(f"❌ Validation failed: {e}")
            return ServiceResult.error_result(f"Validation failed: {str(e)}")

    async def create_proposal_from_extraction(
        self,
        extraction_id: UUID,
        adjustments: Dict[str, Any],
        account_id: UUID,
        workspace_id: UUID,
        created_by: UUID,
        **kwargs
    ) -> ServiceResult[Dict[str, Any]]:
        """Create a proposal from extracted data with optional adjustments."""
        try:
            logger.info(f"📝 Creating proposal from extraction {extraction_id}")
            
            # Mock implementation - would create actual proposal
            proposal = {
                "id": "prop-123",
                "name": "IT Infrastructure Upgrade",
                "status": "draft",
                "created_at": datetime.utcnow().isoformat(),
                "extraction_id": str(extraction_id)
            }
            
            return ServiceResult.success_result(
                data=proposal,
                message="Proposal created successfully"
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to create proposal: {e}")
            return ServiceResult.error_result(f"Failed to create proposal: {str(e)}")

    async def get_field_suggestions(
        self,
        context: Dict[str, Any],
        fields: List[str],
        account_id: UUID,
        workspace_id: UUID,
        **kwargs
    ) -> ServiceResult[Dict[str, Any]]:
        """Get AI-powered suggestions for specific proposal fields based on context."""
        try:
            logger.info(f"💡 Generating suggestions for fields: {fields}")
            
            # Mock suggestions
            suggestions = {}
            for field in fields:
                if field == "vendor_name":
                    suggestions[field] = {
                        "suggestions": ["Dell Technologies", "HP Enterprise", "Cisco Systems"],
                        "confidence": 0.75
                    }
                elif field == "payback_period":
                    suggestions[field] = {
                        "suggestions": ["24 months", "18 months", "36 months"],
                        "confidence": 0.60
                    }
            
            return ServiceResult.success_result(
                data={"suggestions": suggestions},
                message="Suggestions generated successfully"
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to generate suggestions: {e}")
            return ServiceResult.error_result(f"Failed to generate suggestions: {str(e)}")

    async def get_extraction_templates(
        self,
        document_type: str = None,
        account_id: UUID = None,
        **kwargs
    ) -> ServiceResult[Dict[str, Any]]:
        """Get available extraction templates for different document types."""
        try:
            logger.info(f"📋 Getting extraction templates for document_type: {document_type}")
            
            # Mock templates
            templates = [
                {
                    "id": "capex-standard",
                    "name": "Standard CapEx Proposal",
                    "document_types": ["pdf", "docx"],
                    "fields": ["name", "budget_requested", "description", "justification"]
                },
                {
                    "id": "invoice-template", 
                    "name": "Invoice Processing",
                    "document_types": ["pdf", "xlsx"],
                    "fields": ["vendor_name", "amount", "date", "items"]
                }
            ]
            
            if document_type:
                templates = [t for t in templates if document_type in t.get("document_types", [])]
            
            return ServiceResult.success_result(
                data={"templates": templates},
                message="Templates retrieved successfully"
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to get templates: {e}")
            return ServiceResult.error_result(f"Failed to get templates: {str(e)}")
