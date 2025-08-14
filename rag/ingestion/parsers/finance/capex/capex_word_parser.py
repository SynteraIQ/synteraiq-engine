# rag/ingestion/parsers/finance/capex/capex_word_parser.py
"""
CapEx Domain-Aware Word Document Parser

Extends the base WordParser to extract CapEx-specific structured data
from Word documents with the same patterns and validation as the PDF parser.
"""

from __future__ import annotations
import logging
import re
import json
from typing import List, Optional, Tuple, Union
from pathlib import Path
from datetime import datetime
from decimal import Decimal

# Import base Word parser
from ...base.doc_parser import WordParser, ParsedBlock, BlockType

# Import CapEx data structures from PDF parser
from .capex_pdf_parser import (
    CapExDocumentType,
    CapExBudget,
    CapExROI,
    CapExTimeline,
    CapExRisk,
    CapExVendor,
    CapExMetadata,
    ExtractionResult
)

logger = logging.getLogger(__name__)


class CapexWordParser:
    """
    Domain-aware CapEx Word parser that extends WordParser
    with CapEx-specific extraction and validation.
    
    Features:
    - Reuses pattern library from CapEx PDF parser
    - Extracts same structured CapEx metadata
    - Validates financial data consistency
    - Provides confidence scoring
    - Multiple export formats (RAG, proposal, JSON)
    """
    
    # Reuse patterns from CapEx PDF parser
    CAPEX_PATTERNS = {
        # Budget patterns
        'total_budget': [
            r'(?:Total Budget|Budget Total|Total Investment)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
            r'(?:Capital Budget|CapEx Budget)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
            r'(?:Requested Amount|Budget Request)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
        ],
        'capital_expense': [
            r'(?:Capital Expense|CapEx|CAPEX)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
            r'(?:Capital Cost|Investment Cost)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
        ],
        'operational_expense': [
            r'(?:Operating Expense|OpEx|OPEX)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
            r'(?:Operational Cost|Running Cost)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
        ],
        
        # ROI patterns
        'roi_percentage': [
            r'(?:ROI|Return on Investment)[\s:]*([0-9]+(?:\.\d+)?)\s*%',
            r'(?:Expected Return|Projected ROI)[\s:]*([0-9]+(?:\.\d+)?)\s*%',
        ],
        'payback_period': [
            r'(?:Payback Period|Payback)[\s:]*([0-9]+(?:\.\d+)?)\s*(?:months|years)',
            r'(?:Recovery Period)[\s:]*([0-9]+(?:\.\d+)?)\s*(?:months|years)',
        ],
        'npv': [
            r'(?:NPV|Net Present Value)[\s:]*\$?\s*([0-9,]+(?:\.\d{2})?)',
        ],
        'irr': [
            r'(?:IRR|Internal Rate of Return)[\s:]*([0-9]+(?:\.\d+)?)\s*%',
        ],
        
        # Timeline patterns
        'project_duration': [
            r'(?:Project Duration|Timeline|Duration)[\s:]*([0-9]+)\s*(?:months|weeks|days)',
            r'(?:Implementation Period|Execution Time)[\s:]*([0-9]+)\s*(?:months|weeks|days)',
        ],
        'start_date': [
            r'(?:Start Date|Begin Date|Commencement)[\s:]*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
            r'(?:Project Start|Kick-off)[\s:]*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
        ],
        'end_date': [
            r'(?:End Date|Completion Date|Target Date)[\s:]*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
            r'(?:Go Live|Delivery Date)[\s:]*(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
        ],
        
        # Risk patterns
        'risk_level': [
            r'(?:Risk Level|Risk Rating)[\s:]*(?i)(high|medium|low|critical)',
            r'(?:Overall Risk)[\s:]*(?i)(high|medium|low|critical)',
        ],
        
        # Vendor patterns
        'vendor_name': [
            r'(?:Vendor|Supplier|Provider)[\s:]*([A-Za-z0-9\s&,.\-]{3,50})',
            r'(?:Company Name|Contractor)[\s:]*([A-Za-z0-9\s&,.\-]{3,50})',
        ],
        
        # Project patterns
        'project_name': [
            r'(?:Project Name|Project Title)[\s:]*([A-Za-z0-9\s\-_]+)',
            r'(?:Initiative|Program Name)[\s:]*([A-Za-z0-9\s\-_]+)',
        ],
        'department': [
            r'(?:Department|Division|Unit)[\s:]*([A-Za-z\s&]+)',
            r'(?:Cost Center|Business Unit)[\s:]*([A-Za-z0-9\s\-]+)',
        ],
    }
    
    def __init__(self, base_parser: Optional[WordParser] = None):
        """
        Initialize CapEx Word parser.
        
        Args:
            base_parser: Optional base WordParser instance
        """
        # Initialize or create base parser with optimal settings
        self.base_parser = base_parser or WordParser(
            extract_tables=True,
            extract_comments=False,  # Not fully implemented
            extract_headers_footers=True,
            extract_styles=True,
            extract_properties=True,
            partial_extraction_on_error=True,
            min_confidence=0.7
        )
        
        logger.info("CapEx Word Parser initialized")
    
    def parse(self,
              file_path: Union[str, Path],
              *,
              doc_id: Optional[str] = None) -> Tuple[List[ParsedBlock], CapExMetadata]:
        """
        Parse Word document and extract CapEx-specific structured data.
        
        Args:
            file_path: Path to Word document
            doc_id: Optional document identifier
            
        Returns:
            Tuple of (parsed blocks, CapEx metadata)
        """
        file_path = Path(file_path)
        
        # Use base parser for generic extraction
        blocks = self.base_parser.parse(file_path, doc_id=doc_id)
        
        # Generate doc ID if not provided
        if doc_id is None:
            doc_id = self._generate_doc_id(file_path)
        
        # Initialize CapEx metadata
        capex_metadata = CapExMetadata()
        capex_metadata.document_id = doc_id
        
        # Extract CapEx-specific patterns from blocks
        capex_metadata = self._extract_capex_data(blocks, capex_metadata)
        
        # Detect document type
        capex_metadata.document_type = self._detect_document_type(blocks)
        
        # Extract structured data from tables
        capex_metadata = self._extract_from_tables(blocks, capex_metadata)
        
        # Validate extracted data
        capex_metadata = self._validate_metadata(capex_metadata)
        
        # Calculate extraction confidence
        capex_metadata.extraction_confidence = self._calculate_confidence(capex_metadata)
        
        # Add extraction method
        capex_metadata.extraction_method = "pattern"
        
        # Add CapEx metadata as a special block for RAG indexing
        metadata_block = ParsedBlock(
            type=BlockType.METADATA,
            content=json.dumps(capex_metadata.to_dict(), indent=2, default=str),
            confidence=capex_metadata.extraction_confidence,
            metadata={
                "doc_id": capex_metadata.document_id,
                "source": str(file_path),
                "capex_metadata": capex_metadata.to_dict(),
                "rag_document": capex_metadata.to_rag_document(),
                "extraction_stats": self.base_parser.extraction_stats
            }
        )
        blocks.append(metadata_block)
        
        logger.info(f"Extracted CapEx metadata with confidence: {capex_metadata.extraction_confidence:.2%}")
        
        return blocks, capex_metadata
    
    def _extract_capex_data(self, blocks: List[ParsedBlock], 
                           metadata: CapExMetadata) -> CapExMetadata:
        """Extract CapEx patterns from text blocks"""
        # Combine text from all text blocks
        text_content = []
        for block in blocks:
            if block.type in [BlockType.TEXT, BlockType.HEADER, BlockType.LIST]:
                text_content.append(block.content)
        
        full_text = '\n'.join(text_content)
        
        # Extract budget information
        metadata.budget = self._extract_budget(full_text)
        
        # Extract ROI metrics
        metadata.roi = self._extract_roi(full_text)
        
        # Extract timeline
        metadata.timeline = self._extract_timeline(full_text)
        
        # Extract risks
        metadata.risks = self._extract_risks(full_text)
        
        # Extract vendor information
        metadata.vendor = self._extract_vendor(full_text)
        
        # Extract project information
        metadata = self._extract_project_info(full_text, metadata)
        
        return metadata
    
    def _extract_budget(self, text: str) -> CapExBudget:
        """Extract budget information with confidence tracking"""
        budget = CapExBudget()
        
        # Total budget
        for pattern in self.CAPEX_PATTERNS['total_budget']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    budget.total_budget = Decimal(match.group(1).replace(',', ''))
                    budget.extraction_confidence['total_budget'] = 0.95
                    break
                except:
                    pass
        
        # Capital expense
        for pattern in self.CAPEX_PATTERNS['capital_expense']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    budget.capital_expense = Decimal(match.group(1).replace(',', ''))
                    budget.extraction_confidence['capital_expense'] = 0.95
                    break
                except:
                    pass
        
        # Operational expense
        for pattern in self.CAPEX_PATTERNS['operational_expense']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    budget.operational_expense = Decimal(match.group(1).replace(',', ''))
                    budget.extraction_confidence['operational_expense'] = 0.95
                    break
                except:
                    pass
        
        # Detect currency
        currency_match = re.search(r'(USD|EUR|GBP|INR|JPY|CNY|AUD|CAD)', text)
        if currency_match:
            budget.currency = currency_match.group(1)
        
        # Extract fiscal year
        fy_match = re.search(r'(?:FY|Fiscal Year)[\s]*(\d{4})', text, re.IGNORECASE)
        if fy_match:
            budget.fiscal_year = int(fy_match.group(1))
        
        return budget
    
    def _extract_roi(self, text: str) -> CapExROI:
        """Extract ROI metrics with confidence tracking"""
        roi = CapExROI()
        
        # ROI percentage
        for pattern in self.CAPEX_PATTERNS['roi_percentage']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    roi.roi_percentage = float(match.group(1))
                    roi.extraction_confidence['roi_percentage'] = 0.95
                    break
                except:
                    pass
        
        # Payback period
        for pattern in self.CAPEX_PATTERNS['payback_period']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    value = float(match.group(1))
                    # Convert years to months if needed
                    if 'year' in match.group(0).lower():
                        value = value * 12
                    roi.payback_period_months = int(value)
                    roi.extraction_confidence['payback_period'] = 0.95
                    break
                except:
                    pass
        
        # NPV
        for pattern in self.CAPEX_PATTERNS['npv']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    roi.npv = Decimal(match.group(1).replace(',', ''))
                    roi.extraction_confidence['npv'] = 0.95
                    break
                except:
                    pass
        
        # IRR
        for pattern in self.CAPEX_PATTERNS['irr']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    roi.irr = float(match.group(1))
                    roi.extraction_confidence['irr'] = 0.95
                    break
                except:
                    pass
        
        return roi
    
    def _extract_timeline(self, text: str) -> CapExTimeline:
        """Extract timeline information"""
        timeline = CapExTimeline()
        
        # Project duration
        for pattern in self.CAPEX_PATTERNS['project_duration']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    value = int(match.group(1))
                    unit = match.group(0).lower()
                    
                    if 'month' in unit:
                        timeline.duration_months = value
                    elif 'week' in unit:
                        timeline.duration_months = max(1, value // 4)
                    elif 'day' in unit:
                        timeline.duration_months = max(1, value // 30)
                    
                    timeline.extraction_confidence['duration'] = 0.9
                    break
                except:
                    pass
        
        # Start date
        for pattern in self.CAPEX_PATTERNS['start_date']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                timeline.start_date = self._parse_date(match.group(1))
                if timeline.start_date:
                    timeline.extraction_confidence['start_date'] = 0.9
                    break
        
        # End date
        for pattern in self.CAPEX_PATTERNS['end_date']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                timeline.end_date = self._parse_date(match.group(1))
                if timeline.end_date:
                    timeline.extraction_confidence['end_date'] = 0.9
                    break
        
        # Extract milestones (simplified)
        milestone_pattern = r'(?:Milestone|Phase|Deliverable)[\s:]*([A-Za-z0-9\s]+)'
        milestone_matches = re.findall(milestone_pattern, text, re.IGNORECASE)
        for match in milestone_matches[:5]:  # Limit to 5 milestones
            timeline.key_milestones.append({
                "name": match.strip(),
                "status": "planned"
            })
        
        return timeline
    
    def _extract_risks(self, text: str) -> List[CapExRisk]:
        """Extract risk information"""
        risks = []
        
        # Look for risk sections
        risk_section = re.search(
            r'(?:Risks?|Risk Assessment|Risk Analysis)(.*?)(?:Mitigation|Recommendation|Conclusion|\Z)',
            text, re.IGNORECASE | re.DOTALL
        )
        
        if risk_section:
            risk_text = risk_section.group(1)[:1000]  # Limit text
            
            # Extract risk levels
            risk_level_matches = re.findall(
                r'(?i)(high|medium|low|critical)\s+risk',
                risk_text
            )
            
            for level in risk_level_matches[:3]:  # Limit to 3 risks
                risk = CapExRisk(
                    risk_level=level.lower(),
                    risk_type="general",
                    description=f"{level} risk identified in document"
                )
                risks.append(risk)
        
        # Also check for specific risk patterns
        for pattern in self.CAPEX_PATTERNS['risk_level']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match and not risks:  # Only if no risks found yet
                risk = CapExRisk(
                    risk_level=match.group(1).lower(),
                    risk_type="overall",
                    description="Overall project risk assessment"
                )
                risks.append(risk)
                break
        
        return risks
    
    def _extract_vendor(self, text: str) -> CapExVendor:
        """Extract vendor information"""
        vendor = CapExVendor()
        
        # Vendor name
        for pattern in self.CAPEX_PATTERNS['vendor_name']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                vendor.vendor_name = match.group(1).strip()
                break
        
        # Payment terms
        payment_match = re.search(
            r'(?:Payment Terms?|Terms?)[\s:]*([A-Za-z0-9\s]+)',
            text, re.IGNORECASE
        )
        if payment_match:
            vendor.payment_terms = payment_match.group(1).strip()[:50]
        
        # Contact email
        email_match = re.search(
            r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',
            text
        )
        if email_match:
            vendor.contact_email = email_match.group(0)
        
        return vendor
    
    def _extract_project_info(self, text: str, metadata: CapExMetadata) -> CapExMetadata:
        """Extract project information"""
        # Project name
        for pattern in self.CAPEX_PATTERNS['project_name']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                metadata.project_name = match.group(1).strip()
                break
        
        # Department
        for pattern in self.CAPEX_PATTERNS['department']:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                metadata.department = match.group(1).strip()
                break
        
        # Business justification (look for section)
        just_match = re.search(
            r'(?:Business Justification|Justification|Business Case)(.*?)(?:\n\n|\Z)',
            text, re.IGNORECASE | re.DOTALL
        )
        if just_match:
            metadata.business_justification = just_match.group(1).strip()[:500]
        
        # Project description
        desc_match = re.search(
            r'(?:Project Description|Description|Overview|Executive Summary)(.*?)(?:\n\n|\Z)',
            text, re.IGNORECASE | re.DOTALL
        )
        if desc_match:
            metadata.project_description = desc_match.group(1).strip()[:500]
        
        return metadata
    
    def _extract_from_tables(self, blocks: List[ParsedBlock], 
                            metadata: CapExMetadata) -> CapExMetadata:
        """Extract structured data from tables"""
        for block in blocks:
            if block.type not in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                continue
            
            # Try to parse table content
            table_content = block.content
            
            # Look for budget tables
            if 'budget' in table_content.lower() or 'cost' in table_content.lower():
                # Try to extract total from table
                total_match = re.search(r'total.*?([0-9,]+(?:\.\d{2})?)', table_content, re.IGNORECASE)
                if total_match and not metadata.budget.total_budget:
                    try:
                        metadata.budget.total_budget = Decimal(total_match.group(1).replace(',', ''))
                        metadata.budget.extraction_confidence['total_budget'] = 0.85
                    except:
                        pass
            
            # Look for ROI tables
            if 'roi' in table_content.lower() or 'return' in table_content.lower():
                roi_match = re.search(r'([0-9]+(?:\.\d+)?)\s*%', table_content)
                if roi_match and not metadata.roi.roi_percentage:
                    try:
                        metadata.roi.roi_percentage = float(roi_match.group(1))
                        metadata.roi.extraction_confidence['roi_percentage'] = 0.85
                    except:
                        pass
        
        return metadata
    
    def _detect_document_type(self, blocks: List[ParsedBlock]) -> CapExDocumentType:
        """Detect the type of CapEx document"""
        # Combine text from first few blocks
        text_sample = ' '.join(
            block.content[:500] for block in blocks[:10] 
            if block.type in [BlockType.TEXT, BlockType.HEADER]
        ).lower()
        
        # Check for document type indicators
        if 'proposal' in text_sample or 'proposed' in text_sample:
            return CapExDocumentType.PROPOSAL
        elif 'invoice' in text_sample or 'bill' in text_sample:
            return CapExDocumentType.INVOICE
        elif 'quote' in text_sample or 'quotation' in text_sample:
            return CapExDocumentType.QUOTE
        elif 'purchase order' in text_sample or 'p.o.' in text_sample:
            return CapExDocumentType.PURCHASE_ORDER
        elif 'business case' in text_sample:
            return CapExDocumentType.BUSINESS_CASE
        elif 'roi analysis' in text_sample or 'return on investment' in text_sample:
            return CapExDocumentType.ROI_ANALYSIS
        elif 'technical' in text_sample and 'specification' in text_sample:
            return CapExDocumentType.TECHNICAL_SPEC
        elif 'approval' in text_sample and 'form' in text_sample:
            return CapExDocumentType.APPROVAL_FORM
        else:
            return CapExDocumentType.UNKNOWN
    
    def _validate_metadata(self, metadata: CapExMetadata) -> CapExMetadata:
        """Validate extracted metadata and add issues"""
        metadata.validation_issues = []
        
        # Validate budget
        budget_issues = metadata.budget.validate()
        metadata.validation_issues.extend(budget_issues)
        
        # Validate ROI
        roi_issues = metadata.roi.validate()
        metadata.validation_issues.extend(roi_issues)
        
        # Validate timeline
        timeline_issues = metadata.timeline.validate()
        metadata.validation_issues.extend(timeline_issues)
        
        # Validate risks
        for risk in metadata.risks:
            risk_issues = risk.validate()
            metadata.validation_issues.extend(risk_issues)
        
        # Validate vendor
        vendor_issues = metadata.vendor.validate()
        metadata.validation_issues.extend(vendor_issues)
        
        return metadata
    
    def _calculate_confidence(self, metadata: CapExMetadata) -> float:
        """Calculate overall extraction confidence"""
        confidence_scores = []
        
        # Check budget confidence
        if metadata.budget.extraction_confidence:
            confidence_scores.extend(metadata.budget.extraction_confidence.values())
        
        # Check ROI confidence
        if metadata.roi.extraction_confidence:
            confidence_scores.extend(metadata.roi.extraction_confidence.values())
        
        # Check timeline confidence
        if metadata.timeline.extraction_confidence:
            confidence_scores.extend(metadata.timeline.extraction_confidence.values())
        
        # Add base confidence for found fields
        if metadata.project_name:
            confidence_scores.append(0.9)
        if metadata.department:
            confidence_scores.append(0.85)
        if metadata.vendor.vendor_name:
            confidence_scores.append(0.85)
        
        # Calculate average confidence
        if confidence_scores:
            return sum(confidence_scores) / len(confidence_scores)
        
        # Default low confidence if no fields extracted
        return 0.3
    
    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse date string to datetime"""
        date_formats = [
            '%m/%d/%Y', '%d/%m/%Y', '%Y-%m-%d',
            '%m-%d-%Y', '%d-%m-%Y',
            '%B %d, %Y', '%b %d, %Y'
        ]
        
        for fmt in date_formats:
            try:
                return datetime.strptime(date_str, fmt)
            except ValueError:
                continue
        
        return None
    
    def _generate_doc_id(self, file_path: Path) -> str:
        """Generate unique document ID"""
        import uuid
        return f"capex_word_{file_path.stem}_{uuid.uuid4().hex[:8]}"


# Example usage
if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(level=logging.INFO)
    
    # Initialize parser
    parser = CapexWordParser()
    
    # Example: Parse a CapEx Word document
    test_file = Path("sample_capex_proposal.docx")
    if test_file.exists():
        blocks, metadata = parser.parse(test_file)
        
        print("\n" + "="*60)
        print("📄 CAPEX WORD DOCUMENT ANALYSIS")
        print("="*60)
        
        print(f"\n📊 EXTRACTION RESULTS")
        print("-"*40)
        print(f"Document Type: {metadata.document_type.value}")
        print(f"Extraction Confidence: {metadata.extraction_confidence:.2%}")
        print(f"Total Blocks: {len(blocks)}")
        
        if parser.base_parser.extraction_stats:
            stats = parser.base_parser.extraction_stats
            print(f"Tables Extracted: {stats.get('tables_extracted', 0)}")
            print(f"Paragraphs Extracted: {stats.get('paragraphs_extracted', 0)}")
        
        print(f"\n💰 FINANCIAL DATA")
        print("-"*40)
        print(f"Project: {metadata.project_name or 'Not found'}")
        print(f"Department: {metadata.department or 'Not found'}")
        print(f"Total Budget: {metadata.budget.currency} {metadata.budget.total_budget or 'Not found'}")
        
        if metadata.budget.capital_expense:
            print(f"  - CapEx: {metadata.budget.currency} {metadata.budget.capital_expense}")
        if metadata.budget.operational_expense:
            print(f"  - OpEx: {metadata.budget.currency} {metadata.budget.operational_expense}")
        
        print(f"\nROI: {metadata.roi.roi_percentage or 'Not found'}%")
        print(f"Payback Period: {metadata.roi.payback_period_months or 'Not found'} months")
        
        print(f"\n📅 TIMELINE")
        print("-"*40)
        print(f"Duration: {metadata.timeline.duration_months or 'Not found'} months")
        if metadata.timeline.start_date:
            print(f"Start: {metadata.timeline.start_date.strftime('%Y-%m-%d')}")
        if metadata.timeline.end_date:
            print(f"End: {metadata.timeline.end_date.strftime('%Y-%m-%d')}")
        
        if metadata.risks:
            print(f"\n⚠️ RISKS")
            print("-"*40)
            for risk in metadata.risks[:3]:
                print(f"- [{risk.risk_level.upper()}] {risk.description}")
        
        if metadata.validation_issues:
            print(f"\n❌ VALIDATION ISSUES")
            print("-"*40)
            for issue in metadata.validation_issues:
                print(f"  - {issue}")
        
        # Show confidence details
        print(f"\n📊 CONFIDENCE BREAKDOWN")
        print("-"*40)
        if metadata.budget.extraction_confidence:
            for field, conf in metadata.budget.extraction_confidence.items():
                print(f"  Budget.{field}: {conf:.2%}")
        if metadata.roi.extraction_confidence:
            for field, conf in metadata.roi.extraction_confidence.items():
                print(f"  ROI.{field}: {conf:.2%}")