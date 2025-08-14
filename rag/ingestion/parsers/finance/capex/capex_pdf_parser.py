# rag/ingestion/parsers/capex_pdf_parser.py
"""
Enhanced CapEx Domain-Aware PDF Parser

Composes the generic PDFParser and adds CapEx-specific extraction
with confidence scoring, multi-currency support, LLM fallback, and validation.
"""

from __future__ import annotations
import logging
import re
import json
import hashlib
import asyncio
from dataclasses import dataclass, asdict, field
from typing import Any, Dict, List, Optional, Tuple, Union, Callable
from pathlib import Path
from datetime import datetime
from decimal import Decimal
from enum import Enum
from collections import defaultdict

# Import the base PDF parser
from .base.pdf_parser import PDFParser, ParsedBlock, BlockType, PDFMetadata

logger = logging.getLogger(__name__)


class CapExDocumentType(Enum):
    """Types of CapEx documents"""
    PROPOSAL = "proposal"
    INVOICE = "invoice"
    QUOTE = "quote"
    PURCHASE_ORDER = "purchase_order"
    BUSINESS_CASE = "business_case"
    BUDGET_REQUEST = "budget_request"
    ROI_ANALYSIS = "roi_analysis"
    TECHNICAL_SPEC = "technical_spec"
    CONTRACT = "contract"
    APPROVAL_FORM = "approval_form"
    UNKNOWN = "unknown"


@dataclass
class ExtractionResult:
    """Wrapper for extracted values with confidence"""
    value: Any
    confidence: float
    source: str  # Which pattern/method extracted it
    context: str  # Surrounding text for validation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "value": str(self.value) if isinstance(self.value, (Decimal, datetime)) else self.value,
            "confidence": self.confidence,
            "source": self.source,
            "context": self.context[:100] if self.context else None
        }


@dataclass
class CapExBudget:
    """Structured budget information with multi-currency support"""
    total_budget: Optional[Decimal] = None
    capital_expense: Optional[Decimal] = None
    operational_expense: Optional[Decimal] = None
    contingency: Optional[Decimal] = None
    currency: str = "USD"
    fiscal_year: Optional[int] = None
    budget_category: Optional[str] = None
    cost_center: Optional[str] = None
    approved_budget: Optional[Decimal] = None
    budget_variance: Optional[Decimal] = None
    extraction_confidence: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data = {k: str(v) if isinstance(v, Decimal) else v
                for k, v in asdict(self).items()}
        data['extraction_confidence'] = self.extraction_confidence
        return data

    def validate(self) -> List[str]:
        """Validate budget data"""
        issues = []

        # Check if components add up to total
        if self.total_budget and self.capital_expense and self.operational_expense:
            component_sum = self.capital_expense + self.operational_expense
            if self.contingency:
                component_sum += self.contingency

            variance = abs(component_sum - self.total_budget)
            if variance > Decimal('1.00'):
                issues.append(f"Budget components don't add up: {component_sum} != {self.total_budget}")

        # Check for negative values
        for field in ['total_budget', 'capital_expense', 'operational_expense']:
            value = getattr(self, field)
            if value and value < 0:
                issues.append(f"Negative {field}: {value}")

        return issues


@dataclass
class CapExROI:
    """Return on Investment metrics with validation"""
    roi_percentage: Optional[float] = None
    payback_period_months: Optional[int] = None
    npv: Optional[Decimal] = None  # Net Present Value
    irr: Optional[float] = None  # Internal Rate of Return
    break_even_months: Optional[int] = None
    total_savings: Optional[Decimal] = None
    cost_avoidance: Optional[Decimal] = None
    discount_rate: Optional[float] = None
    confidence_level: Optional[float] = None
    extraction_confidence: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data = {k: str(v) if isinstance(v, Decimal) else v
                for k, v in asdict(self).items()}
        data['extraction_confidence'] = self.extraction_confidence
        return data

    def validate(self) -> List[str]:
        """Validate ROI metrics"""
        issues = []

        # Check ROI percentage range
        if self.roi_percentage:
            if self.roi_percentage > 1000:
                issues.append(f"Unusually high ROI: {self.roi_percentage}%")
            elif self.roi_percentage < -100:
                issues.append(f"ROI below -100%: {self.roi_percentage}%")

        # Check payback period
        if self.payback_period_months and self.payback_period_months > 120:
            issues.append(f"Very long payback period: {self.payback_period_months} months")

        # Check IRR
        if self.irr and (self.irr < -50 or self.irr > 200):
            issues.append(f"Unusual IRR: {self.irr}%")

        return issues


@dataclass
class CapExTimeline:
    """Project timeline information with validation"""
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    duration_months: Optional[int] = None
    key_milestones: List[Dict[str, Any]] = field(default_factory=list)
    phases: List[Dict[str, Any]] = field(default_factory=list)
    critical_dates: Dict[str, datetime] = field(default_factory=dict)
    extraction_confidence: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        if self.start_date:
            data['start_date'] = self.start_date.isoformat()
        if self.end_date:
            data['end_date'] = self.end_date.isoformat()
        for key, date in self.critical_dates.items():
            data['critical_dates'][key] = date.isoformat()
        data['extraction_confidence'] = self.extraction_confidence
        return data

    def validate(self) -> List[str]:
        """Validate timeline data"""
        issues = []

        # Check date consistency
        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                issues.append("End date is before start date")

            # Check duration consistency
            calculated_months = (self.end_date.year - self.start_date.year) * 12 + \
                              (self.end_date.month - self.start_date.month)

            if self.duration_months:
                if abs(calculated_months - self.duration_months) > 2:
                    issues.append(f"Duration mismatch: calculated {calculated_months} != stated {self.duration_months}")

        return issues


@dataclass
class CapExRisk:
    """Risk assessment information with scoring"""
    risk_level: str  # high, medium, low, critical
    risk_type: str  # financial, technical, operational, compliance
    description: str
    mitigation_strategy: Optional[str] = None
    impact_score: Optional[int] = None  # 1-10
    probability_score: Optional[int] = None  # 1-10
    owner: Optional[str] = None
    mitigation_cost: Optional[Decimal] = None

    @property
    def risk_score(self) -> Optional[int]:
        if self.impact_score and self.probability_score:
            return self.impact_score * self.probability_score
        return None

    def validate(self) -> List[str]:
        """Validate risk data"""
        issues = []

        if self.impact_score and not (1 <= self.impact_score <= 10):
            issues.append(f"Invalid impact score: {self.impact_score}")

        if self.probability_score and not (1 <= self.probability_score <= 10):
            issues.append(f"Invalid probability score: {self.probability_score}")

        if self.risk_level not in ['high', 'medium', 'low', 'critical']:
            issues.append(f"Invalid risk level: {self.risk_level}")

        return issues


@dataclass
class CapExVendor:
    """Vendor information with validation"""
    vendor_name: Optional[str] = None
    vendor_id: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None
    tax_id: Optional[str] = None
    payment_terms: Optional[str] = None
    vendor_score: Optional[float] = None
    preferred_vendor: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def validate(self) -> List[str]:
        """Validate vendor data"""
        issues = []

        # Validate email format
        if self.contact_email:
            email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            if not re.match(email_pattern, self.contact_email):
                issues.append(f"Invalid email format: {self.contact_email}")

        return issues


@dataclass
class CapExMetadata:
    """Comprehensive CapEx document metadata with validation"""
    # Document identification
    document_type: CapExDocumentType = CapExDocumentType.UNKNOWN
    document_id: Optional[str] = None
    document_date: Optional[datetime] = None

    # Project information
    project_name: Optional[str] = None
    project_description: Optional[str] = None
    business_justification: Optional[str] = None
    department: Optional[str] = None
    requester: Optional[str] = None
    project_manager: Optional[str] = None

    # Financial data
    budget: CapExBudget = field(default_factory=CapExBudget)
    roi: CapExROI = field(default_factory=CapExROI)

    # Timeline
    timeline: CapExTimeline = field(default_factory=CapExTimeline)

    # Risks
    risks: List[CapExRisk] = field(default_factory=list)

    # Vendor information
    vendor: CapExVendor = field(default_factory=CapExVendor)

    # Additional structured data
    approval_status: Optional[str] = None
    approval_chain: List[str] = field(default_factory=list)
    attachments: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)

    # Quality metrics
    extraction_confidence: float = 0.0
    extraction_timestamp: datetime = field(default_factory=datetime.utcnow)
    validation_issues: List[str] = field(default_factory=list)
    extraction_method: str = "pattern"  # pattern, table, llm

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "document_type": self.document_type.value,
            "document_id": self.document_id,
            "document_date": self.document_date.isoformat() if self.document_date else None,
            "project_name": self.project_name,
            "project_description": self.project_description,
            "business_justification": self.business_justification,
            "department": self.department,
            "requester": self.requester,
            "project_manager": self.project_manager,
            "budget": self.budget.to_dict(),
            "roi": self.roi.to_dict(),
            "timeline": self.timeline.to_dict(),
            "risks": [asdict(r) for r in self.risks],
            "vendor": self.vendor.to_dict(),
            "approval_status": self.approval_status,
            "approval_chain": self.approval_chain,
            "attachments": self.attachments,
            "tags": self.tags,
            "extraction_confidence": self.extraction_confidence,
            "extraction_timestamp": self.extraction_timestamp.isoformat(),
            "validation_issues": self.validation_issues,
            "extraction_method": self.extraction_method
        }

    def to_rag_document(self) -> Dict[str, Any]:
        """Format for RAG indexing with searchable fields"""
        return {
            "id": self.document_id,
            "type": self.document_type.value,
            "content": self.project_description or "",
            "metadata": {
                "project_name": self.project_name,
                "department": self.department,
                "total_budget": str(self.budget.total_budget) if self.budget.total_budget else None,
                "currency": self.budget.currency,
                "roi_percentage": self.roi.roi_percentage,
                "payback_months": self.roi.payback_period_months,
                "timeline_months": self.timeline.duration_months,
                "risk_level": self.risks[0].risk_level if self.risks else None,
                "vendor": self.vendor.vendor_name,
                "tags": self.tags,
                "confidence": self.extraction_confidence
            },
            "embedding_text": self._generate_embedding_text()
        }

    def _generate_embedding_text(self) -> str:
        """Generate text for embedding that captures key CapEx information"""
        parts = []

        if self.project_name:
            parts.append(f"Project: {self.project_name}")

        if self.project_description:
            parts.append(f"Description: {self.project_description}")

        if self.business_justification:
            parts.append(f"Justification: {self.business_justification}")

        if self.budget.total_budget:
            parts.append(f"Budget: {self.budget.currency} {self.budget.total_budget}")

        if self.roi.roi_percentage:
            parts.append(f"ROI: {self.roi.roi_percentage}%")

        if self.roi.npv:
            parts.append(f"NPV: {self.budget.currency} {self.roi.npv}")

        if self.timeline.duration_months:
            parts.append(f"Timeline: {self.timeline.duration_months} months")

        if self.vendor.vendor_name:
            parts.append(f"Vendor: {self.vendor.vendor_name}")

        for risk in self.risks[:3]:  # Top 3 risks
            parts.append(f"Risk: {risk.risk_level} - {risk.description[:50]}")

        return " | ".join(parts)

    def validate(self) -> List[str]:
        """Validate all metadata"""
        issues = []

        # Validate sub-components
        issues.extend(self.budget.validate())
        issues.extend(self.roi.validate())
        issues.extend(self.timeline.validate())
        issues.extend(self.vendor.validate())

        for risk in self.risks:
            issues.extend(risk.validate())

        # Cross-field validation
        if self.roi.payback_period_months and self.timeline.duration_months:
            if self.roi.payback_period_months > self.timeline.duration_months * 2:
                issues.append("Payback period exceeds twice the project duration")

        self.validation_issues = issues
        return issues

    def export_to_proposal_format(self) -> Dict[str, Any]:
        """Export to standard proposal format for systems integration"""
        return {
            "proposalId": self.document_id,
            "documentType": self.document_type.value,
            "projectInfo": {
                "name": self.project_name,
                "description": self.project_description,
                "department": self.department,
                "requester": self.requester,
                "projectManager": self.project_manager,
                "businessJustification": self.business_justification
            },
            "financials": {
                "totalBudget": {
                    "amount": str(self.budget.total_budget) if self.budget.total_budget else None,
                    "currency": self.budget.currency
                },
                "breakdown": {
                    "capex": str(self.budget.capital_expense) if self.budget.capital_expense else None,
                    "opex": str(self.budget.operational_expense) if self.budget.operational_expense else None,
                    "contingency": str(self.budget.contingency) if self.budget.contingency else None
                },
                "fiscalYear": self.budget.fiscal_year,
                "costCenter": self.budget.cost_center
            },
            "roi": {
                "percentage": self.roi.roi_percentage,
                "paybackMonths": self.roi.payback_period_months,
                "npv": str(self.roi.npv) if self.roi.npv else None,
                "irr": self.roi.irr,
                "breakEvenMonths": self.roi.break_even_months,
                "totalSavings": str(self.roi.total_savings) if self.roi.total_savings else None
            },
            "timeline": {
                "startDate": self.timeline.start_date.isoformat() if self.timeline.start_date else None,
                "endDate": self.timeline.end_date.isoformat() if self.timeline.end_date else None,
                "durationMonths": self.timeline.duration_months,
                "milestones": self.timeline.key_milestones,
                "phases": self.timeline.phases
            },
            "risks": [
                {
                    "level": risk.risk_level,
                    "type": risk.risk_type,
                    "description": risk.description,
                    "mitigation": risk.mitigation_strategy,
                    "score": risk.risk_score,
                    "owner": risk.owner
                } for risk in self.risks
            ],
            "vendor": self.vendor.to_dict() if self.vendor.vendor_name else None,
            "approval": {
                "status": self.approval_status,
                "chain": self.approval_chain
            },
            "metadata": {
                "extractionConfidence": self.extraction_confidence,
                "extractedAt": self.extraction_timestamp.isoformat(),
                "extractionMethod": self.extraction_method,
                "validationIssues": self.validation_issues,
                "tags": self.tags
            }
        }


class CurrencyParser:
    """Enhanced currency parsing with multi-currency support"""

    CURRENCY_SYMBOLS = {
        '$': 'USD', '€': 'EUR', '£': 'GBP', '¥': 'JPY',
        '₹': 'INR', 'C$': 'CAD', 'A$': 'AUD', 'S$': 'SGD',
        'CHF': 'CHF', 'kr': 'SEK', 'R$': 'BRL'
    }

    CURRENCY_FORMATS = {
        'USD': {'decimal': '.', 'thousand': ','},
        'EUR': {'decimal': ',', 'thousand': '.'},
        'GBP': {'decimal': '.', 'thousand': ','},
        'JPY': {'decimal': '', 'thousand': ','},
        'INR': {'decimal': '.', 'thousand': ','},
    }

    def parse_amount(self, text: str) -> Tuple[Optional[Decimal], str]:
        """Parse amount with currency detection"""
        if not text:
            return None, 'USD'

        # Detect currency
        currency = self._detect_currency(text)

        # Clean amount string
        amount_str = text
        for symbol in self.CURRENCY_SYMBOLS:
            amount_str = amount_str.replace(symbol, '')

        # Remove common words
        amount_str = re.sub(r'\b(million|mil|m|billion|bn|b|thousand|k)\b', '', amount_str, flags=re.IGNORECASE)
        amount_str = amount_str.strip()

        # Parse based on currency format
        format_info = self.CURRENCY_FORMATS.get(currency, self.CURRENCY_FORMATS['USD'])

        try:
            # Handle format-specific parsing
            if format_info['decimal'] == ',':
                amount_str = amount_str.replace('.', '').replace(',', '.')
            else:
                amount_str = amount_str.replace(',', '')

            # Handle multipliers
            multiplier = 1
            if 'million' in text.lower() or 'mil' in text.lower():
                multiplier = 1000000
            elif 'billion' in text.lower() or 'bn' in text.lower():
                multiplier = 1000000000
            elif 'k' in text.lower() and not 'kr' in text.lower():
                multiplier = 1000

            amount = Decimal(amount_str) * multiplier
            return amount, currency
        except:
            return None, currency

    def _detect_currency(self, text: str) -> str:
        """Detect currency from text"""
        # Check for currency symbols
        for symbol, currency in self.CURRENCY_SYMBOLS.items():
            if symbol in text:
                return currency

        # Check for currency codes
        currency_codes = ['USD', 'EUR', 'GBP', 'JPY', 'INR', 'CAD', 'AUD']
        for code in currency_codes:
            if code in text.upper():
                return code

        return 'USD'  # Default


class CapExPDFParser:
    """
    Enhanced CapEx PDF parser with confidence scoring, validation,
    and multi-stage extraction strategy.
    """

    # Enhanced extraction patterns with confidence weights
    CAPEX_PATTERNS = {
        'total_budget': {
            'patterns': [
                (r'(?:Total Budget|Budget Total|Total Investment)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)\s*(?:million|mil|m)?', 0.95),
                (r'(?:Capital Budget|CapEx Budget)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)\s*(?:million|mil|m)?', 0.90),
                (r'(?:Requested Amount|Budget Request)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)\s*(?:million|mil|m)?', 0.85),
                (r'(?:Total Cost|Project Cost)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)\s*(?:million|mil|m)?', 0.80),
            ]
        },
        'roi_percentage': {
            'patterns': [
                (r'(?:ROI|Return on Investment)[\s:]*([0-9]+(?:\.\d+)?)\s*%', 0.95),
                (r'(?:Expected Return|Projected ROI)[\s:]*([0-9]+(?:\.\d+)?)\s*%', 0.90),
                (r'(?:Return|ROI).*?([0-9]+(?:\.\d+)?)\s*%', 0.75),
            ]
        },
        'payback_period': {
            'patterns': [
                (r'(?:Payback Period|Payback)[\s:]*([0-9]+(?:\.\d+)?)\s*(?:months|years)', 0.95),
                (r'(?:Recovery Period)[\s:]*([0-9]+(?:\.\d+)?)\s*(?:months|years)', 0.90),
                (r'(?:Break.?even).*?([0-9]+(?:\.\d+)?)\s*(?:months|years)', 0.85),
            ]
        },
        'project_duration': {
            'patterns': [
                (r'(?:Project Duration|Timeline|Duration)[\s:]*([0-9]+)\s*(?:months|weeks|days)', 0.95),
                (r'(?:Implementation Period|Execution Time)[\s:]*([0-9]+)\s*(?:months|weeks|days)', 0.90),
                (r'(?:Schedule|Timeframe)[\s:]*([0-9]+)\s*(?:months|weeks|days)', 0.85),
            ]
        },
    }

    def __init__(self,
                 base_parser: Optional[PDFParser] = None,
                 use_llm: bool = False,
                 llm_client: Optional[Any] = None,
                 cache_enabled: bool = True):
        """
        Initialize enhanced CapEx parser.

        Args:
            base_parser: Instance of generic PDFParser
            use_llm: Whether to use LLM for complex extraction
            llm_client: LLM client for enhanced extraction
            cache_enabled: Enable caching for repeated documents
        """
        self.base_parser = base_parser or PDFParser()
        self.use_llm = use_llm
        self.llm_client = llm_client
        self.currency_parser = CurrencyParser()

        # Caching
        self.cache_enabled = cache_enabled
        self._cache = {} if cache_enabled else None
        self._pattern_cache = {}

        # Pre-compile patterns
        self._compile_patterns()

        logger.info("Enhanced CapEx PDF Parser initialized")

    def _compile_patterns(self):
        """Pre-compile regex patterns for performance"""
        for category, pattern_data in self.CAPEX_PATTERNS.items():
            self._pattern_cache[category] = [
                (re.compile(pattern, re.IGNORECASE), confidence)
                for pattern, confidence in pattern_data['patterns']
            ]

    def parse(self,
              file_path: Union[str, Path],
              *,
              doc_id: Optional[str] = None,
              max_pages: Optional[int] = None,
              extract_tables: bool = True) -> Tuple[List[ParsedBlock], CapExMetadata]:
        """
        Parse PDF with multi-stage extraction strategy.

        Returns:
            Tuple of (parsed blocks, CapEx metadata with confidence scores)
        """
        file_path = Path(file_path)

        # Check cache
        if self.cache_enabled:
            file_hash = self._calculate_file_hash(file_path)
            if file_hash in self._cache:
                logger.info(f"Using cached extraction for {file_path}")
                return self._cache[file_hash]

        # Stage 1: Base PDF parsing
        blocks = self.base_parser.parse(
            file_path,
            doc_id=doc_id,
            max_pages=max_pages
        )

        # Initialize metadata
        metadata = CapExMetadata()
        metadata.document_id = doc_id or self._generate_doc_id(file_path)

        # Stage 2: Pattern-based extraction with confidence
        metadata = self._extract_with_confidence(blocks, metadata)

        # Stage 3: Table extraction
        if extract_tables:
            metadata = self._extract_from_tables_advanced(blocks, metadata)

        # Stage 4: Document type detection
        metadata.document_type = self._detect_document_type(blocks)

        # Stage 5: LLM fallback for missing fields
        if self.use_llm and self._has_missing_critical_fields(metadata):
            metadata = asyncio.run(self._extract_with_llm(blocks, metadata))
            metadata.extraction_method = "llm"

        # Stage 6: Validation
        validation_issues = metadata.validate()
        metadata.validation_issues = validation_issues

        # Stage 7: Calculate final confidence
        metadata.extraction_confidence = self._calculate_detailed_confidence(metadata)

        # Stage 8: Add enriched metadata block
        metadata_block = ParsedBlock(
            type=BlockType.METADATA,
            content=json.dumps(metadata.to_dict(), indent=2),
            metadata={
                "doc_id": metadata.document_id,
                "source": str(file_path),
                "capex_metadata": metadata.to_dict(),
                "rag_document": metadata.to_rag_document(),
                "proposal_format": metadata.export_to_proposal_format()
            }
        )
        blocks.append(metadata_block)

        # Cache result
        if self.cache_enabled:
            self._cache[file_hash] = (blocks, metadata)

        return blocks, metadata

    def _extract_with_confidence(self, blocks: List[ParsedBlock],
                                 metadata: CapExMetadata) -> CapExMetadata:
        """Extract with confidence scoring for each field"""
        # Combine text content
        text_content = self._get_text_content(blocks)

        # Extract budget with confidence
        budget_results = self._extract_field_with_confidence(
            text_content, 'total_budget', self._parse_amount
        )
        if budget_results:
            best_result = max(budget_results, key=lambda r: r.confidence)
            metadata.budget.total_budget = best_result.value[0]
            metadata.budget.currency = best_result.value[1]
            metadata.budget.extraction_confidence['total_budget'] = best_result.confidence

        # Extract ROI with confidence
        roi_results = self._extract_field_with_confidence(
            text_content, 'roi_percentage', lambda m: float(m.group(1))
        )
        if roi_results:
            best_result = max(roi_results, key=lambda r: r.confidence)
            metadata.roi.roi_percentage = best_result.value
            metadata.roi.extraction_confidence['roi_percentage'] = best_result.confidence

        # Extract payback period with confidence
        payback_results = self._extract_field_with_confidence(
            text_content, 'payback_period', self._parse_payback
        )
        if payback_results:
            best_result = max(payback_results, key=lambda r: r.confidence)
            metadata.roi.payback_period_months = best_result.value
            metadata.roi.extraction_confidence['payback_period'] = best_result.confidence

        # Extract timeline with confidence
        duration_results = self._extract_field_with_confidence(
            text_content, 'project_duration', self._parse_duration
        )
        if duration_results:
            best_result = max(duration_results, key=lambda r: r.confidence)
            metadata.timeline.duration_months = best_result.value
            metadata.timeline.extraction_confidence['duration'] = best_result.confidence

        # Extract other fields
        metadata = self._extract_additional_fields(text_content, metadata)

        return metadata

    def _extract_field_with_confidence(self, text: str, field_name: str,
                                      extractor_func: Callable) -> List[ExtractionResult]:
        """Extract field with confidence scoring"""
        results = []

        if field_name not in self._pattern_cache:
            return results

        for pattern, base_confidence in self._pattern_cache[field_name]:
            matches = pattern.finditer(text)
            for match in matches:
                # Get context
                start = max(0, match.start() - 100)
                end = min(len(text), match.end() + 100)
                context = text[start:end]

                # Calculate adjusted confidence
                confidence = self._calculate_pattern_confidence(
                    match, context, base_confidence
                )

                try:
                    value = extractor_func(match)
                    results.append(ExtractionResult(
                        value=value,
                        confidence=confidence,
                        source=pattern.pattern,
                        context=context
                    ))
                except Exception as e:
                    logger.debug(f"Failed to extract {field_name}: {e}")

        return results

    def _calculate_pattern_confidence(self, match, context: str,
                                     base_confidence: float) -> float:
        """Calculate adjusted confidence based on context"""
        confidence = base_confidence

        # Boost confidence if in a table or structured section
        if '|' in context or '\t' in context:
            confidence *= 1.1

        # Boost if near related keywords
        keywords = ['budget', 'cost', 'investment', 'roi', 'return', 'payback']
        keyword_count = sum(1 for kw in keywords if kw in context.lower())
        confidence *= (1 + keyword_count * 0.05)

        # Reduce if in parentheses or notes
        if '(' in context[:20] or 'note' in context.lower()[:20]:
            confidence *= 0.9

        return min(confidence, 1.0)

    def _extract_from_tables_advanced(self, blocks: List[ParsedBlock],
                                     metadata: CapExMetadata) -> CapExMetadata:
        """Enhanced table extraction with structure understanding"""
        for block in blocks:
            if block.type != BlockType.TABLE:
                continue

            # Parse table as structured data
            if 'json' in block.metadata:
                try:
                    table_data = json.loads(block.metadata['json'])

                    if not table_data:
                        continue

                    # Detect table type by headers
                    headers = list(table_data[0].keys()) if table_data else []

                    if self._is_budget_table(headers):
                        metadata = self._parse_budget_table(table_data, metadata)
                    elif self._is_milestone_table(headers):
                        metadata.timeline.key_milestones = self._parse_milestone_table(table_data)
                    elif self._is_risk_matrix(headers):
                        risks = self._parse_risk_matrix(table_data)
                        metadata.risks.extend(risks)
                    elif self._is_cost_breakdown(headers):
                        metadata = self._parse_cost_breakdown(table_data, metadata)
                except Exception as e:
                    logger.debug(f"Failed to parse table: {e}")

        return metadata

    def _is_budget_table(self, headers: List[str]) -> bool:
        """Check if table contains budget information"""
        budget_keywords = ['cost', 'amount', 'budget', 'expense', 'total', 'subtotal', 'price']
        header_text = ' '.join(headers).lower()
        return sum(1 for kw in budget_keywords if kw in header_text) >= 2

    def _is_milestone_table(self, headers: List[str]) -> bool:
        """Check if table contains milestone information"""
        milestone_keywords = ['milestone', 'deliverable', 'phase', 'date', 'timeline']
        header_text = ' '.join(headers).lower()
        return sum(1 for kw in milestone_keywords if kw in header_text) >= 2

    def _is_risk_matrix(self, headers: List[str]) -> bool:
        """Check if table is a risk matrix"""
        risk_keywords = ['risk', 'impact', 'probability', 'mitigation', 'severity']
        header_text = ' '.join(headers).lower()
        return sum(1 for kw in risk_keywords if kw in header_text) >= 2

    def _is_cost_breakdown(self, headers: List[str]) -> bool:
        """Check if table is a cost breakdown"""
        cost_keywords = ['category', 'item', 'quantity', 'unit', 'price', 'total']
        header_text = ' '.join(headers).lower()
        return sum(1 for kw in cost_keywords if kw in header_text) >= 3

    def _parse_budget_table(self, table_data: List[Dict],
                           metadata: CapExMetadata) -> CapExMetadata:
        """Parse budget information from table"""
        for row in table_data:
            for key, value in row.items():
                if not value:
                    continue

                key_lower = key.lower()

                # Look for total budget
                if 'total' in key_lower and 'budget' in key_lower:
                    amount, currency = self.currency_parser.parse_amount(str(value))
                    if amount and not metadata.budget.total_budget:
                        metadata.budget.total_budget = amount
                        metadata.budget.currency = currency
                        metadata.budget.extraction_confidence['total_budget'] = 0.9

                # Look for CapEx
                elif 'capex' in key_lower or 'capital' in key_lower:
                    amount, _ = self.currency_parser.parse_amount(str(value))
                    if amount and not metadata.budget.capital_expense:
                        metadata.budget.capital_expense = amount
                        metadata.budget.extraction_confidence['capital_expense'] = 0.9

                # Look for OpEx
                elif 'opex' in key_lower or 'operational' in key_lower:
                    amount, _ = self.currency_parser.parse_amount(str(value))
                    if amount and not metadata.budget.operational_expense:
                        metadata.budget.operational_expense = amount
                        metadata.budget.extraction_confidence['operational_expense'] = 0.9

        return metadata

    def _parse_milestone_table(self, table_data: List[Dict]) -> List[Dict[str, Any]]:
        """Parse milestone information from table"""
        milestones = []

        for row in table_data:
            milestone = {}

            for key, value in row.items():
                if not value:
                    continue

                key_lower = key.lower()

                if 'milestone' in key_lower or 'deliverable' in key_lower or 'phase' in key_lower:
                    milestone['name'] = str(value)
                elif 'date' in key_lower:
                    milestone['date'] = str(value)
                elif 'status' in key_lower:
                    milestone['status'] = str(value)
                elif 'owner' in key_lower or 'responsible' in key_lower:
                    milestone['owner'] = str(value)

            if milestone.get('name'):
                milestones.append(milestone)

        return milestones

    def _parse_risk_matrix(self, table_data: List[Dict]) -> List[CapExRisk]:
        """Parse risk information from table"""
        risks = []

        for row in table_data:
            risk_desc = None
            risk_level = None
            impact = None
            probability = None
            mitigation = None

            for key, value in row.items():
                if not value:
                    continue

                key_lower = key.lower()
                value_str = str(value)

                if 'risk' in key_lower and 'level' not in key_lower:
                    risk_desc = value_str
                elif 'level' in key_lower or 'severity' in key_lower:
                    risk_level = value_str.lower()
                elif 'impact' in key_lower:
                    try:
                        impact = int(re.search(r'\d+', value_str).group())
                    except:
                        pass
                elif 'probability' in key_lower or 'likelihood' in key_lower:
                    try:
                        probability = int(re.search(r'\d+', value_str).group())
                    except:
                        pass
                elif 'mitigation' in key_lower or 'action' in key_lower:
                    mitigation = value_str

            if risk_desc:
                risk = CapExRisk(
                    risk_level=risk_level or 'medium',
                    risk_type='operational',
                    description=risk_desc,
                    mitigation_strategy=mitigation,
                    impact_score=impact,
                    probability_score=probability
                )
                risks.append(risk)

        return risks

    def _parse_cost_breakdown(self, table_data: List[Dict],
                             metadata: CapExMetadata) -> CapExMetadata:
        """Parse cost breakdown from table"""
        total = Decimal('0')

        for row in table_data:
            for key, value in row.items():
                if not value:
                    continue

                key_lower = key.lower()

                if 'total' in key_lower or 'amount' in key_lower or 'cost' in key_lower:
                    amount, currency = self.currency_parser.parse_amount(str(value))
                    if amount:
                        total += amount
                        if not metadata.budget.currency:
                            metadata.budget.currency = currency

        if total > 0 and not metadata.budget.total_budget:
            metadata.budget.total_budget = total
            metadata.budget.extraction_confidence['total_budget'] = 0.85

        return metadata

    async def _extract_with_llm(self, blocks: List[ParsedBlock],
                               metadata: CapExMetadata) -> CapExMetadata:
        """Use LLM for complex extraction when patterns fail"""
        if not self.llm_client:
            return metadata

        # Identify missing critical fields
        missing_fields = self._identify_missing_fields(metadata)

        if not missing_fields:
            return metadata

        # Prepare context
        text_content = self._get_text_content(blocks)[:3000]

        prompt = f"""
        Extract the following CapEx information from this document:
        Missing fields: {', '.join(missing_fields)}

        Document excerpt:
        {text_content}

        Return ONLY a JSON object with the requested fields. Example:
        {{
            "project_name": "...",
            "total_budget": "number only",
            "roi_percentage": "number only",
            "timeline_months": "number only"
        }}
        """

        try:
            response = await self.llm_client.complete(prompt)
            extracted = json.loads(response)

            # Merge LLM extractions
            if 'project_name' in extracted and not metadata.project_name:
                metadata.project_name = extracted['project_name']

            if 'total_budget' in extracted and not metadata.budget.total_budget:
                metadata.budget.total_budget = Decimal(str(extracted['total_budget']))
                metadata.budget.extraction_confidence['total_budget'] = 0.7

            if 'roi_percentage' in extracted and not metadata.roi.roi_percentage:
                metadata.roi.roi_percentage = float(extracted['roi_percentage'])
                metadata.roi.extraction_confidence['roi_percentage'] = 0.7

            if 'timeline_months' in extracted and not metadata.timeline.duration_months:
                metadata.timeline.duration_months = int(extracted['timeline_months'])
                metadata.timeline.extraction_confidence['duration'] = 0.7

        except Exception as e:
            logger.warning(f"LLM extraction failed: {e}")

        return metadata

    def _extract_additional_fields(self, text: str, metadata: CapExMetadata) -> CapExMetadata:
        """Extract additional CapEx fields"""
        # Project name
        project_match = re.search(
            r'(?:Project Name|Project Title|Initiative)[\s:]*([A-Za-z0-9\s\-_]{3,100})',
            text, re.IGNORECASE
        )
        if project_match and not metadata.project_name:
            metadata.project_name = project_match.group(1).strip()

        # Department
        dept_match = re.search(
            r'(?:Department|Division|Unit|Business Unit)[\s:]*([A-Za-z\s&]{3,50})',
            text, re.IGNORECASE
        )
        if dept_match and not metadata.department:
            metadata.department = dept_match.group(1).strip()

        # Vendor
        vendor_match = re.search(
            r'(?:Vendor|Supplier|Provider|Contractor)[\s:]*([A-Za-z0-9\s&,.\-]{3,50})',
            text, re.IGNORECASE
        )
        if vendor_match and not metadata.vendor.vendor_name:
            metadata.vendor.vendor_name = vendor_match.group(1).strip()

        # NPV
        npv_match = re.search(
            r'(?:NPV|Net Present Value)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
            text, re.IGNORECASE
        )
        if npv_match and not metadata.roi.npv:
            try:
                metadata.roi.npv = Decimal(npv_match.group(1).replace(',', ''))
                metadata.roi.extraction_confidence['npv'] = 0.85
            except:
                pass

        # IRR
        irr_match = re.search(
            r'(?:IRR|Internal Rate of Return)[\s:]*([0-9]+(?:\.\d+)?)\s*%',
            text, re.IGNORECASE
        )
        if irr_match and not metadata.roi.irr:
            try:
                metadata.roi.irr = float(irr_match.group(1))
                metadata.roi.extraction_confidence['irr'] = 0.85
            except:
                pass

        # Extract risks
        metadata.risks = self._extract_risks(text)

        return metadata

    def _extract_risks(self, text: str) -> List[CapExRisk]:
        """Extract risk information"""
        risks = []

        # Look for risk sections
        risk_section = re.search(
            r'(?:Risks?|Risk Assessment|Risk Analysis|Risk Matrix)(.*?)(?:Mitigation|Conclusion|Benefits|\Z)',
            text, re.IGNORECASE | re.DOTALL
        )

        if risk_section:
            risk_text = risk_section.group(1)[:2000]

            # Extract individual risks
            risk_patterns = [
                r'(?:•|\*|-|\d+\.)\s*([^•\*\-\n]{20,200})',
                r'(?:High|Medium|Low|Critical)\s+(?:Risk|Priority):\s*([^\n]{20,200})'
            ]

            for pattern in risk_patterns:
                risk_matches = re.findall(pattern, risk_text, re.IGNORECASE)

                for match in risk_matches[:5]:  # Limit to 5 risks
                    # Determine risk level
                    risk_level = 'medium'
                    if 'high' in match.lower():
                        risk_level = 'high'
                    elif 'critical' in match.lower():
                        risk_level = 'critical'
                    elif 'low' in match.lower():
                        risk_level = 'low'

                    risk = CapExRisk(
                        risk_level=risk_level,
                        risk_type=self._classify_risk_type(match),
                        description=match.strip()
                    )
                    risks.append(risk)

        return risks

    def _classify_risk_type(self, risk_text: str) -> str:
        """Classify risk type based on text"""
        risk_text_lower = risk_text.lower()

        if any(word in risk_text_lower for word in ['cost', 'budget', 'financial', 'expense']):
            return 'financial'
        elif any(word in risk_text_lower for word in ['technical', 'technology', 'system', 'integration']):
            return 'technical'
        elif any(word in risk_text_lower for word in ['compliance', 'regulatory', 'legal', 'audit']):
            return 'compliance'
        elif any(word in risk_text_lower for word in ['schedule', 'timeline', 'delay', 'deadline']):
            return 'schedule'
        else:
            return 'operational'

    def _detect_document_type(self, blocks: List[ParsedBlock]) -> CapExDocumentType:
        """Enhanced document type detection"""
        # Combine text from first few blocks
        text_sample = ' '.join(
            block.content[:500] for block in blocks[:10]
            if block.type in [BlockType.TEXT, BlockType.HEADER]
        ).lower()

        # Document type patterns with confidence
        type_patterns = {
            CapExDocumentType.PROPOSAL: ['proposal', 'proposed', 'request for approval'],
            CapExDocumentType.INVOICE: ['invoice', 'bill', 'payment due', 'remittance'],
            CapExDocumentType.QUOTE: ['quotation', 'quote', 'estimate', 'pricing'],
            CapExDocumentType.PURCHASE_ORDER: ['purchase order', 'p.o.', 'po number'],
            CapExDocumentType.BUSINESS_CASE: ['business case', 'justification', 'cost benefit'],
            CapExDocumentType.ROI_ANALYSIS: ['roi analysis', 'return on investment', 'financial analysis'],
            CapExDocumentType.TECHNICAL_SPEC: ['technical specification', 'requirements', 'architecture'],
            CapExDocumentType.CONTRACT: ['contract', 'agreement', 'terms and conditions'],
            CapExDocumentType.APPROVAL_FORM: ['approval form', 'authorization', 'sign-off'],
        }

        # Score each document type
        scores = defaultdict(int)
        for doc_type, keywords in type_patterns.items():
            for keyword in keywords:
                if keyword in text_sample:
                    scores[doc_type] += 1

        # Return highest scoring type
        if scores:
            return max(scores.items(), key=lambda x: x[1])[0]

        return CapExDocumentType.UNKNOWN

    def _calculate_detailed_confidence(self, metadata: CapExMetadata) -> float:
        """Calculate overall extraction confidence"""
        scores = []
        weights = []

        # Critical fields with weights
        field_weights = {
            'project_name': 1.0,
            'total_budget': 2.0,
            'roi_percentage': 1.5,
            'timeline': 1.0,
            'vendor': 0.5,
        }

        # Check project name
        if metadata.project_name:
            scores.append(1.0)
        else:
            scores.append(0.0)
        weights.append(field_weights['project_name'])

        # Check budget with confidence
        if metadata.budget.total_budget:
            conf = metadata.budget.extraction_confidence.get('total_budget', 0.5)
            scores.append(conf)
        else:
            scores.append(0.0)
        weights.append(field_weights['total_budget'])

        # Check ROI with confidence
        if metadata.roi.roi_percentage:
            conf = metadata.roi.extraction_confidence.get('roi_percentage', 0.5)
            scores.append(conf)
        else:
            scores.append(0.0)
        weights.append(field_weights['roi_percentage'])

        # Check timeline
        if metadata.timeline.duration_months or metadata.timeline.start_date:
            conf = metadata.timeline.extraction_confidence.get('duration', 0.5)
            scores.append(conf)
        else:
            scores.append(0.0)
        weights.append(field_weights['timeline'])

        # Check vendor
        if metadata.vendor.vendor_name:
            scores.append(1.0)
        else:
            scores.append(0.0)
        weights.append(field_weights['vendor'])

        # Penalize for validation issues
        validation_penalty = len(metadata.validation_issues) * 0.05

        # Calculate weighted average
        if weights:
            weighted_sum = sum(s * w for s, w in zip(scores, weights))
            total_weight = sum(weights)
            confidence = (weighted_sum / total_weight) - validation_penalty
            return max(0.0, min(1.0, confidence))

        return 0.0

    def _identify_missing_fields(self, metadata: CapExMetadata) -> List[str]:
        """Identify missing critical fields"""
        missing = []

        if not metadata.project_name:
            missing.append('project_name')

        if not metadata.budget.total_budget:
            missing.append('total_budget')

        if not metadata.roi.roi_percentage and not metadata.roi.npv:
            missing.append('roi_percentage')

        if not metadata.timeline.duration_months and not metadata.timeline.start_date:
            missing.append('timeline_months')

        return missing

    def _has_missing_critical_fields(self, metadata: CapExMetadata) -> bool:
        """Check if critical fields are missing"""
        return len(self._identify_missing_fields(metadata)) > 0

    def _get_text_content(self, blocks: List[ParsedBlock]) -> str:
        """Extract text content from blocks"""
        text_parts = []
        for block in blocks:
            if block.type in [BlockType.TEXT, BlockType.HEADER, BlockType.LIST]:
                text_parts.append(block.content)
        return '\n'.join(text_parts)

    def _parse_amount(self, match) -> Tuple[Decimal, str]:
        """Parse amount from regex match"""
        amount_str = match.group(1)
        full_text = match.group(0)
        return self.currency_parser.parse_amount(full_text)

    def _parse_payback(self, match) -> int:
        """Parse payback period to months"""
        value = float(match.group(1))
        unit = match.group(0).lower()

        if 'year' in unit:
            return int(value * 12)
        return int(value)

    def _parse_duration(self, match) -> int:
        """Parse duration to months"""
        value = int(match.group(1))
        unit = match.group(0).lower()

        if 'month' in unit:
            return value
        elif 'week' in unit:
            return max(1, value // 4)
        elif 'day' in unit:
            return max(1, value // 30)
        return value

    def _calculate_file_hash(self, file_path: Path) -> str:
        """Calculate file hash for caching"""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def _generate_doc_id(self, file_path: Path) -> str:
        """Generate unique document ID"""
        import uuid
        return f"capex_{file_path.stem}_{uuid.uuid4().hex[:8]}"


if __name__ == "__main__":
    # Example usage
    import logging
    logging.basicConfig(level=logging.INFO)

    # Initialize parser
    parser = CapExPDFParser(
        use_llm=False,  # Set to True if you have an LLM client
        cache_enabled=True
    )

    # Parse a sample file
    test_file = Path("sample_capex_proposal.pdf")
    if test_file.exists():
        blocks, metadata = parser.parse(test_file)

        print("\n" + "="*60)
        print("CAPEX DOCUMENT ANALYSIS")
        print("="*60)

        print(f"\nDocument Type: {metadata.document_type.value}")
        print(f"Extraction Confidence: {metadata.extraction_confidence:.2%}")
        print(f"Extraction Method: {metadata.extraction_method}")

        print("\n📋 PROJECT INFORMATION")
        print("-"*40)
        print(f"Project Name: {metadata.project_name or 'Not found'}")
        print(f"Department: {metadata.department or 'Not found'}")
        print(f"Description: {(metadata.project_description or 'Not found')[:100]}...")

        print("\n💰 FINANCIAL METRICS")
        print("-"*40)
        print(f"Total Budget: {metadata.budget.currency} {metadata.budget.total_budget or 'Not found'}")
        if metadata.budget.capital_expense:
            print(f"  - CapEx: {metadata.budget.currency} {metadata.budget.capital_expense}")
        if metadata.budget.operational_expense:
            print(f"  - OpEx: {metadata.budget.currency} {metadata.budget.operational_expense}")

        print(f"\nROI: {metadata.roi.roi_percentage or 'Not found'}%")
        print(f"Payback Period: {metadata.roi.payback_period_months or 'Not found'} months")
        if metadata.roi.npv:
            print(f"NPV: {metadata.budget.currency} {metadata.roi.npv}")
        if metadata.roi.irr:
            print(f"IRR: {metadata.roi.irr}%")

        print("\n📅 TIMELINE")
        print("-"*40)
        print(f"Duration: {metadata.timeline.duration_months or 'Not found'} months")
        if metadata.timeline.start_date:
            print(f"Start Date: {metadata.timeline.start_date.strftime('%Y-%m-%d')}")
        if metadata.timeline.end_date:
            print(f"End Date: {metadata.timeline.end_date.strftime('%Y-%m-%d')}")
        if metadata.timeline.key_milestones:
            print(f"Milestones: {len(metadata.timeline.key_milestones)} identified")

        print("\n⚠️ RISKS")
        print("-"*40)
        if metadata.risks:
            for i, risk in enumerate(metadata.risks[:3], 1):
                print(f"{i}. [{risk.risk_level.upper()}] {risk.risk_type}: {risk.description[:60]}...")
                if risk.risk_score:
                    print(f"   Risk Score: {risk.risk_score}")
        else:
            print("No risks identified")

        print("\n🏢 VENDOR")
        print("-"*40)
        print(f"Vendor: {metadata.vendor.vendor_name or 'Not found'}")
        if metadata.vendor.contact_email:
            print(f"Contact: {metadata.vendor.contact_email}")

        if metadata.validation_issues:
            print("\n❌ VALIDATION ISSUES")
            print("-"*40)
            for issue in metadata.validation_issues:
                print(f"  - {issue}")

        print("\n📊 EXTRACTION CONFIDENCE DETAILS")
        print("-"*40)
        if metadata.budget.extraction_confidence:
            for field, conf in metadata.budget.extraction_confidence.items():
                print(f"  Budget.{field}: {conf:.2%}")
        if metadata.roi.extraction_confidence:
            for field, conf in metadata.roi.extraction_confidence.items():
                print(f"  ROI.{field}: {conf:.2%}")

        # Export formats
        print("\n📤 EXPORT FORMATS")
        print("-"*40)
        print("✓ RAG Document format generated")
        print("✓ Proposal format generated")
        print("✓ JSON metadata generated")

        # Save outputs
        output_dir = Path("output")
        output_dir.mkdir(exist_ok=True)

        # Save RAG document
        with open(output_dir / "rag_document.json", "w") as f:
            json.dump(metadata.to_rag_document(), f, indent=2)

        # Save proposal format
        with open(output_dir / "proposal_format.json", "w") as f:
            json.dump(metadata.export_to_proposal_format(), f, indent=2, default=str)

        print(f"\n✅ Outputs saved to {output_dir}/")
