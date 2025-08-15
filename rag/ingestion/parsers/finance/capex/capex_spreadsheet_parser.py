# rag/ingestion/parsers/finance/capex/capex_spreadsheet_parser.py
"""
CapEx Domain-Aware Spreadsheet Parser

Extends the base SpreadsheetParser to extract CapEx-specific structured data
from Excel and CSV files with validation and confidence scoring.
"""

from __future__ import annotations
import logging
import re
import json
from typing import List, Optional, Tuple, Union, Dict, Any
from pathlib import Path
from datetime import datetime
from decimal import Decimal

# Import base spreadsheet parser
from ...base.spreadsheet_parser import SpreadsheetParser, ParsedBlock, BlockType

# Import CapEx data structures
from .capex_pdf_parser import (
    CapExDocumentType,
    CapExBudget,
    CapExROI,
    CapExTimeline,
    CapExRisk,
    CapExVendor,
    CapExMetadata
)

logger = logging.getLogger(__name__)


class CapexSpreadsheetParser:
    """
    Domain-aware CapEx spreadsheet parser that extends SpreadsheetParser
    with CapEx-specific extraction and validation.
    
    Features:
    - Extracts budget breakdowns from structured tables
    - Identifies ROI calculation sheets
    - Parses timeline Gantt charts
    - Detects vendor comparison matrices
    - Validates financial formulas
    - Multiple currency support
    - Confidence scoring throughout
    """
    
    # Column patterns for CapEx data
    COLUMN_PATTERNS = {
        'budget': [
            r'budget', r'cost', r'expense', r'capex', r'opex',
            r'total', r'amount', r'investment', r'capital'
        ],
        'roi': [
            r'roi', r'return', r'npv', r'irr', r'payback',
            r'savings', r'benefit', r'profit'
        ],
        'timeline': [
            r'date', r'start', r'end', r'duration', r'milestone',
            r'phase', r'quarter', r'month', r'year'
        ],
        'vendor': [
            r'vendor', r'supplier', r'provider', r'company',
            r'contact', r'email', r'phone', r'quote'
        ],
        'risk': [
            r'risk', r'impact', r'probability', r'mitigation',
            r'severity', r'likelihood', r'assessment'
        ]
    }
    
    def __init__(self, base_parser: Optional[SpreadsheetParser] = None):
        """
        Initialize CapEx spreadsheet parser.
        
        Args:
            base_parser: Optional base SpreadsheetParser instance
        """
        # Initialize or create base parser with optimal settings
        self.base_parser = base_parser or SpreadsheetParser(
            extract_formulas=True,  # Important for ROI calculations
            extract_formatting=True,
            extract_named_ranges=True,  # Often used for budget categories
            infer_headers=True,
            detect_financial_data=True,
            max_empty_rows=10,
            partial_extraction_on_error=True,
            min_confidence=0.7
        )
        
        logger.info("CapEx Spreadsheet Parser initialized")
    
    def parse(self,
              file_path: Union[str, Path],
              *,
              doc_id: Optional[str] = None,
              sheet_name: Optional[Union[str, int, List]] = None) -> Tuple[List[ParsedBlock], CapExMetadata]:
        """
        Parse spreadsheet and extract CapEx-specific structured data.
        
        Args:
            file_path: Path to spreadsheet file
            doc_id: Optional document identifier
            sheet_name: Specific sheet(s) to parse
            
        Returns:
            Tuple of (parsed blocks, CapEx metadata)
        """
        file_path = Path(file_path)
        
        # Use base parser for generic extraction
        blocks = self.base_parser.parse(file_path, doc_id=doc_id, sheet_name=sheet_name)
        
        # Generate doc ID if not provided
        if doc_id is None:
            doc_id = self._generate_doc_id(file_path)
        
        # Initialize CapEx metadata
        capex_metadata = CapExMetadata()
        capex_metadata.document_id = doc_id
        
        # Analyze spreadsheet structure
        sheet_analysis = self._analyze_sheet_structure(blocks)
        
        # Extract CapEx-specific data based on sheet analysis
        if sheet_analysis['budget_sheets']:
            capex_metadata.budget = self._extract_budget_from_sheets(blocks, sheet_analysis['budget_sheets'])
        
        if sheet_analysis['roi_sheets']:
            capex_metadata.roi = self._extract_roi_from_sheets(blocks, sheet_analysis['roi_sheets'])
        
        if sheet_analysis['timeline_sheets']:
            capex_metadata.timeline = self._extract_timeline_from_sheets(blocks, sheet_analysis['timeline_sheets'])
        
        if sheet_analysis['vendor_sheets']:
            capex_metadata.vendor = self._extract_vendor_from_sheets(blocks, sheet_analysis['vendor_sheets'])
        
        if sheet_analysis['risk_sheets']:
            capex_metadata.risks = self._extract_risks_from_sheets(blocks, sheet_analysis['risk_sheets'])
        
        # Extract project information from all sheets
        capex_metadata = self._extract_project_info(blocks, capex_metadata)
        
        # Detect document type
        capex_metadata.document_type = self._detect_document_type(blocks, sheet_analysis)
        
        # Validate extracted data
        capex_metadata = self._validate_metadata(capex_metadata)
        
        # Calculate extraction confidence
        capex_metadata.extraction_confidence = self._calculate_confidence(capex_metadata, sheet_analysis)
        
        # Add extraction method
        capex_metadata.extraction_method = "spreadsheet"
        
        # Add CapEx metadata as a special block
        metadata_block = ParsedBlock(
            type=BlockType.METADATA,
            content=json.dumps(capex_metadata.to_dict(), indent=2, default=str),
            confidence=capex_metadata.extraction_confidence,
            metadata={
                "doc_id": capex_metadata.document_id,
                "source": str(file_path),
                "capex_metadata": capex_metadata.to_dict(),
                "rag_document": capex_metadata.to_rag_document(),
                "extraction_stats": self.base_parser.extraction_stats,
                "sheet_analysis": sheet_analysis
            }
        )
        blocks.append(metadata_block)
        
        logger.info(f"Extracted CapEx metadata with confidence: {capex_metadata.extraction_confidence:.2%}")
        
        return blocks, capex_metadata
    
    def _analyze_sheet_structure(self, blocks: List[ParsedBlock]) -> Dict[str, Any]:
        """Analyze spreadsheet structure to identify CapEx-related sheets"""
        analysis = {
            'budget_sheets': [],
            'roi_sheets': [],
            'timeline_sheets': [],
            'vendor_sheets': [],
            'risk_sheets': [],
            'total_sheets': 0,
            'financial_tables': 0
        }
        
        for block in blocks:
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                sheet_name = block.metadata.get('sheet_name', 'Unknown')
                headers = block.metadata.get('headers', [])
                
                analysis['total_sheets'] += 1
                
                if block.type == BlockType.FINANCIAL_TABLE:
                    analysis['financial_tables'] += 1
                
                # Analyze headers to categorize sheet
                headers_text = ' '.join(str(h).lower() for h in headers)
                
                # Check for budget-related columns
                if any(pattern in headers_text for patterns in [self.COLUMN_PATTERNS['budget']] 
                      for pattern in patterns):
                    analysis['budget_sheets'].append(sheet_name)
                
                # Check for ROI-related columns
                if any(pattern in headers_text for patterns in [self.COLUMN_PATTERNS['roi']] 
                      for pattern in patterns):
                    analysis['roi_sheets'].append(sheet_name)
                
                # Check for timeline-related columns
                if any(pattern in headers_text for patterns in [self.COLUMN_PATTERNS['timeline']] 
                      for pattern in patterns):
                    analysis['timeline_sheets'].append(sheet_name)
                
                # Check for vendor-related columns
                if any(pattern in headers_text for patterns in [self.COLUMN_PATTERNS['vendor']] 
                      for pattern in patterns):
                    analysis['vendor_sheets'].append(sheet_name)
                
                # Check for risk-related columns
                if any(pattern in headers_text for patterns in [self.COLUMN_PATTERNS['risk']] 
                      for pattern in patterns):
                    analysis['risk_sheets'].append(sheet_name)
        
        return analysis
    
    def _extract_budget_from_sheets(self, blocks: List[ParsedBlock], budget_sheets: List[str]) -> CapExBudget:
        """Extract budget information from identified budget sheets"""
        budget = CapExBudget()
        
        for block in blocks:
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                sheet_name = block.metadata.get('sheet_name', '')
                
                if sheet_name not in budget_sheets:
                    continue
                
                # Parse JSON data
                try:
                    json_data = json.loads(block.metadata.get('json', '[]'))
                    
                    for row in json_data:
                        # Look for budget-related rows
                        for key, value in row.items():
                            key_lower = str(key).lower()
                            
                            # Total budget
                            if 'total' in key_lower and 'budget' in key_lower:
                                budget.total_budget = self._parse_currency_value(value)
                                budget.extraction_confidence['total_budget'] = 0.95
                            
                            # Capital expense
                            elif 'capex' in key_lower or 'capital' in key_lower:
                                budget.capital_expense = self._parse_currency_value(value)
                                budget.extraction_confidence['capital_expense'] = 0.95
                            
                            # Operational expense
                            elif 'opex' in key_lower or 'operational' in key_lower:
                                budget.operational_expense = self._parse_currency_value(value)
                                budget.extraction_confidence['operational_expense'] = 0.95
                            
                            # Contingency
                            elif 'contingency' in key_lower:
                                budget.contingency = self._parse_currency_value(value)
                                budget.extraction_confidence['contingency'] = 0.9
                            
                            # Fiscal year
                            elif 'fiscal' in key_lower and 'year' in key_lower:
                                try:
                                    budget.fiscal_year = int(str(value)[:4])
                                except:
                                    pass
                    
                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse JSON from sheet: {sheet_name}")
        
        # If components exist but no total, calculate it
        if not budget.total_budget and (budget.capital_expense or budget.operational_expense):
            total = Decimal('0')
            if budget.capital_expense:
                total += budget.capital_expense
            if budget.operational_expense:
                total += budget.operational_expense
            if budget.contingency:
                total += budget.contingency
            budget.total_budget = total
            budget.extraction_confidence['total_budget'] = 0.85
        
        return budget
    
    def _extract_roi_from_sheets(self, blocks: List[ParsedBlock], roi_sheets: List[str]) -> CapExROI:
        """Extract ROI information from identified ROI sheets"""
        roi = CapExROI()
        
        for block in blocks:
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                sheet_name = block.metadata.get('sheet_name', '')
                
                if sheet_name not in roi_sheets:
                    continue
                
                # Check for formulas (often used in ROI calculations)
                has_formulas = block.metadata.get('has_formulas', False)
                confidence_boost = 1.05 if has_formulas else 1.0
                
                # Parse JSON data
                try:
                    json_data = json.loads(block.metadata.get('json', '[]'))
                    
                    for row in json_data:
                        for key, value in row.items():
                            key_lower = str(key).lower()
                            
                            # ROI percentage
                            if 'roi' in key_lower and '%' in str(value):
                                roi.roi_percentage = self._parse_percentage(value)
                                roi.extraction_confidence['roi_percentage'] = min(1.0, 0.9 * confidence_boost)
                            
                            # NPV
                            elif 'npv' in key_lower or 'net present value' in key_lower:
                                roi.npv = self._parse_currency_value(value)
                                roi.extraction_confidence['npv'] = min(1.0, 0.9 * confidence_boost)
                            
                            # IRR
                            elif 'irr' in key_lower or 'internal rate' in key_lower:
                                roi.irr = self._parse_percentage(value)
                                roi.extraction_confidence['irr'] = min(1.0, 0.9 * confidence_boost)
                            
                            # Payback period
                            elif 'payback' in key_lower:
                                roi.payback_period_months = self._parse_duration(value)
                                roi.extraction_confidence['payback_period'] = 0.85
                            
                            # Total savings
                            elif 'savings' in key_lower or 'benefit' in key_lower:
                                roi.total_savings = self._parse_currency_value(value)
                                roi.extraction_confidence['total_savings'] = 0.85
                    
                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse JSON from sheet: {sheet_name}")
        
        return roi
    
    def _extract_timeline_from_sheets(self, blocks: List[ParsedBlock], timeline_sheets: List[str]) -> CapExTimeline:
        """Extract timeline information from identified timeline sheets"""
        timeline = CapExTimeline()
        
        for block in blocks:
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                sheet_name = block.metadata.get('sheet_name', '')
                
                if sheet_name not in timeline_sheets:
                    continue
                
                # Parse JSON data
                try:
                    json_data = json.loads(block.metadata.get('json', '[]'))
                    
                    milestones = []
                    for row in json_data:
                        milestone_data = {}
                        
                        for key, value in row.items():
                            key_lower = str(key).lower()
                            
                            # Start date
                            if 'start' in key_lower and 'date' in key_lower:
                                date = self._parse_date(value)
                                if date and not timeline.start_date:
                                    timeline.start_date = date
                                    timeline.extraction_confidence['start_date'] = 0.9
                                milestone_data['start_date'] = date
                            
                            # End date
                            elif 'end' in key_lower and 'date' in key_lower:
                                date = self._parse_date(value)
                                if date and not timeline.end_date:
                                    timeline.end_date = date
                                    timeline.extraction_confidence['end_date'] = 0.9
                                milestone_data['end_date'] = date
                            
                            # Duration
                            elif 'duration' in key_lower:
                                timeline.duration_months = self._parse_duration(value)
                                timeline.extraction_confidence['duration'] = 0.85
                            
                            # Milestone name
                            elif 'milestone' in key_lower or 'phase' in key_lower or 'task' in key_lower:
                                milestone_data['name'] = str(value)
                        
                        if milestone_data.get('name'):
                            milestones.append(milestone_data)
                    
                    # Add milestones
                    if milestones:
                        timeline.key_milestones = milestones[:10]  # Limit to 10
                    
                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse JSON from sheet: {sheet_name}")
        
        # Calculate duration if we have start and end dates
        if timeline.start_date and timeline.end_date and not timeline.duration_months:
            months = (timeline.end_date.year - timeline.start_date.year) * 12
            months += timeline.end_date.month - timeline.start_date.month
            timeline.duration_months = max(1, months)
            timeline.extraction_confidence['duration'] = 0.8
        
        return timeline
    
    def _extract_vendor_from_sheets(self, blocks: List[ParsedBlock], vendor_sheets: List[str]) -> CapExVendor:
        """Extract vendor information from identified vendor sheets"""
        vendor = CapExVendor()
        
        for block in blocks:
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                sheet_name = block.metadata.get('sheet_name', '')
                
                if sheet_name not in vendor_sheets:
                    continue
                
                # Parse JSON data
                try:
                    json_data = json.loads(block.metadata.get('json', '[]'))
                    
                    # Look for vendor information in first few rows
                    for row in json_data[:5]:
                        for key, value in row.items():
                            key_lower = str(key).lower()
                            value_str = str(value).strip()
                            
                            # Vendor name
                            if ('vendor' in key_lower or 'supplier' in key_lower or 
                                'company' in key_lower) and value_str and not vendor.vendor_name:
                                vendor.vendor_name = value_str
                            
                            # Contact name
                            elif 'contact' in key_lower and 'name' in key_lower:
                                vendor.contact_name = value_str
                            
                            # Email
                            elif 'email' in key_lower or '@' in value_str:
                                if '@' in value_str:
                                    vendor.contact_email = value_str
                            
                            # Phone
                            elif 'phone' in key_lower or 'tel' in key_lower:
                                vendor.contact_phone = value_str
                            
                            # Payment terms
                            elif 'payment' in key_lower or 'terms' in key_lower:
                                vendor.payment_terms = value_str
                    
                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse JSON from sheet: {sheet_name}")
        
        return vendor
    
    def _extract_risks_from_sheets(self, blocks: List[ParsedBlock], risk_sheets: List[str]) -> List[CapExRisk]:
        """Extract risk information from identified risk sheets"""
        risks = []
        
        for block in blocks:
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                sheet_name = block.metadata.get('sheet_name', '')
                
                if sheet_name not in risk_sheets:
                    continue
                
                # Parse JSON data
                try:
                    json_data = json.loads(block.metadata.get('json', '[]'))
                    
                    for row in json_data[:10]:  # Limit to 10 risks
                        risk_data = {}
                        
                        for key, value in row.items():
                            key_lower = str(key).lower()
                            value_str = str(value).strip().lower()
                            
                            # Risk level
                            if 'level' in key_lower or 'severity' in key_lower:
                                if value_str in ['high', 'medium', 'low', 'critical']:
                                    risk_data['level'] = value_str
                            
                            # Risk type
                            elif 'type' in key_lower or 'category' in key_lower:
                                risk_data['type'] = str(value).strip()
                            
                            # Description
                            elif 'description' in key_lower or 'risk' in key_lower:
                                risk_data['description'] = str(value).strip()
                            
                            # Impact score
                            elif 'impact' in key_lower and not 'description' in key_lower:
                                try:
                                    risk_data['impact'] = int(float(str(value)))
                                except:
                                    pass
                            
                            # Probability score
                            elif 'probability' in key_lower or 'likelihood' in key_lower:
                                try:
                                    risk_data['probability'] = int(float(str(value)))
                                except:
                                    pass
                            
                            # Mitigation
                            elif 'mitigation' in key_lower:
                                risk_data['mitigation'] = str(value).strip()
                        
                        # Create risk if we have minimum required fields
                        if risk_data.get('description') or (risk_data.get('level') and risk_data.get('type')):
                            risk = CapExRisk(
                                risk_level=risk_data.get('level', 'medium'),
                                risk_type=risk_data.get('type', 'operational'),
                                description=risk_data.get('description', 'Risk identified in spreadsheet'),
                                mitigation_strategy=risk_data.get('mitigation'),
                                impact_score=risk_data.get('impact'),
                                probability_score=risk_data.get('probability')
                            )
                            risks.append(risk)
                    
                except json.JSONDecodeError:
                    logger.warning(f"Failed to parse JSON from sheet: {sheet_name}")
        
        return risks
    
    def _extract_project_info(self, blocks: List[ParsedBlock], metadata: CapExMetadata) -> CapExMetadata:
        """Extract project information from all sheets"""
        # Look for project information in all tables
        for block in blocks:
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                try:
                    json_data = json.loads(block.metadata.get('json', '[]'))
                    
                    for row in json_data[:10]:  # Check first 10 rows
                        for key, value in row.items():
                            key_lower = str(key).lower()
                            value_str = str(value).strip()
                            
                            # Project name
                            if 'project' in key_lower and 'name' in key_lower and not metadata.project_name:
                                metadata.project_name = value_str
                            
                            # Department
                            elif 'department' in key_lower and not metadata.department:
                                metadata.department = value_str
                            
                            # Requester
                            elif 'requester' in key_lower or 'requested by' in key_lower:
                                metadata.requester = value_str
                            
                            # Project manager
                            elif 'project manager' in key_lower or 'pm' in key_lower:
                                metadata.project_manager = value_str
                    
                except json.JSONDecodeError:
                    pass
        
        return metadata
    
    def _detect_document_type(self, blocks: List[ParsedBlock], sheet_analysis: Dict[str, Any]) -> CapExDocumentType:
        """Detect the type of CapEx document based on sheet structure"""
        # Spreadsheets are typically used for specific purposes
        if sheet_analysis['budget_sheets'] and sheet_analysis['roi_sheets']:
            return CapExDocumentType.BUSINESS_CASE
        elif sheet_analysis['vendor_sheets'] and len(sheet_analysis['vendor_sheets']) > 1:
            return CapExDocumentType.QUOTE  # Multiple vendor comparison
        elif sheet_analysis['budget_sheets']:
            return CapExDocumentType.BUDGET_REQUEST
        elif sheet_analysis['roi_sheets']:
            return CapExDocumentType.ROI_ANALYSIS
        else:
            return CapExDocumentType.UNKNOWN
    
    def _validate_metadata(self, metadata: CapExMetadata) -> CapExMetadata:
        """Validate extracted metadata"""
        metadata.validation_issues = []
        
        # Validate budget
        if metadata.budget:
            issues = metadata.budget.validate()
            metadata.validation_issues.extend(issues)
        
        # Validate ROI
        if metadata.roi:
            issues = metadata.roi.validate()
            metadata.validation_issues.extend(issues)
        
        # Validate timeline
        if metadata.timeline:
            issues = metadata.timeline.validate()
            metadata.validation_issues.extend(issues)
        
        # Validate risks
        for risk in metadata.risks:
            issues = risk.validate()
            metadata.validation_issues.extend(issues)
        
        return metadata
    
    def _calculate_confidence(self, metadata: CapExMetadata, sheet_analysis: Dict[str, Any]) -> float:
        """Calculate overall extraction confidence"""
        confidence_scores = []
        
        # Base confidence from extraction stats
        if self.base_parser.extraction_stats['total_sheets'] > 0:
            base_confidence = self.base_parser.extraction_stats['successful_sheets'] / \
                            self.base_parser.extraction_stats['total_sheets']
            confidence_scores.append(base_confidence)
        
        # Confidence from extracted fields
        if metadata.budget.extraction_confidence:
            confidence_scores.extend(metadata.budget.extraction_confidence.values())
        
        if metadata.roi.extraction_confidence:
            confidence_scores.extend(metadata.roi.extraction_confidence.values())
        
        if metadata.timeline.extraction_confidence:
            confidence_scores.extend(metadata.timeline.extraction_confidence.values())
        
        # Boost for financial tables
        if sheet_analysis['financial_tables'] > 0:
            confidence_scores.append(0.9)
        
        # Boost for identified specialized sheets
        if any([sheet_analysis['budget_sheets'], sheet_analysis['roi_sheets'],
                sheet_analysis['timeline_sheets']]):
            confidence_scores.append(0.85)
        
        # Calculate average
        if confidence_scores:
            return sum(confidence_scores) / len(confidence_scores)
        
        return 0.3  # Low confidence if nothing extracted
    
    def _parse_currency_value(self, value: Any) -> Optional[Decimal]:
        """Parse currency value from cell"""
        if value is None:
            return None
        
        # Handle formula cells
        if isinstance(value, dict):
            value = value.get('value', value)
        
        value_str = str(value)
        
        # Remove currency symbols and whitespace
        value_str = re.sub(r'[$€£¥₹,\s]', '', value_str)
        
        # Handle parentheses for negative numbers
        if '(' in value_str and ')' in value_str:
            value_str = '-' + value_str.replace('(', '').replace(')', '')
        
        try:
            return Decimal(value_str)
        except:
            return None
    
    def _parse_percentage(self, value: Any) -> Optional[float]:
        """Parse percentage value from cell"""
        if value is None:
            return None
        
        # Handle formula cells
        if isinstance(value, dict):
            value = value.get('value', value)
        
        value_str = str(value).replace('%', '').strip()
        
        try:
            return float(value_str)
        except:
            return None
    
    def _parse_duration(self, value: Any) -> Optional[int]:
        """Parse duration in months from cell"""
        if value is None:
            return None
        
        value_str = str(value).lower()
        
        # Extract number
        match = re.search(r'(\d+(?:\.\d+)?)', value_str)
        if match:
            number = float(match.group(1))
            
            # Convert to months based on unit
            if 'year' in value_str:
                return int(number * 12)
            elif 'month' in value_str:
                return int(number)
            elif 'week' in value_str:
                return max(1, int(number / 4))
            elif 'day' in value_str:
                return max(1, int(number / 30))
            else:
                # Assume months if no unit
                return int(number)
        
        return None
    
    def _parse_date(self, value: Any) -> Optional[datetime]:
        """Parse date from cell value"""
        if value is None:
            return None
        
        # Handle datetime objects
        if isinstance(value, datetime):
            return value
        
        # Handle Excel date numbers
        if isinstance(value, (int, float)):
            # Excel date epoch is 1900-01-01
            try:
                from datetime import timedelta
                excel_epoch = datetime(1900, 1, 1)
                return excel_epoch + timedelta(days=int(value) - 2)  # Excel has a leap year bug
            except:
                pass
        
        # Try string parsing
        value_str = str(value)
        date_formats = [
            '%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y',
            '%Y/%m/%d', '%d-%m-%Y', '%m-%d-%Y',
            '%B %d, %Y', '%b %d, %Y', '%d %B %Y'
        ]
        
        for fmt in date_formats:
            try:
                return datetime.strptime(value_str, fmt)
            except ValueError:
                continue
        
        return None
    
    def _generate_doc_id(self, file_path: Path) -> str:
        """Generate unique document ID"""
        import uuid
        return f"capex_spreadsheet_{file_path.stem}_{uuid.uuid4().hex[:8]}"


# Example usage
if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(level=logging.INFO)
    
    # Initialize parser
    parser = CapexSpreadsheetParser()
    
    # Example: Parse a CapEx spreadsheet
    test_file = Path("capex_budget_analysis.xlsx")
    if test_file.exists():
        blocks, metadata = parser.parse(test_file)
        
        print("\n" + "="*60)
        print("📊 CAPEX SPREADSHEET ANALYSIS")
        print("="*60)
        
        print(f"\n📈 EXTRACTION RESULTS")
        print("-"*40)
        print(f"Document Type: {metadata.document_type.value}")
        print(f"Extraction Confidence: {metadata.extraction_confidence:.2%}")
        print(f"Total Blocks: {len(blocks)}")
        
        if parser.base_parser.extraction_stats:
            stats = parser.base_parser.extraction_stats
            print(f"Sheets Processed: {stats.get('total_sheets', 0)}")
            print(f"Financial Tables: {stats.get('financial_tables', 0)}")
            print(f"Formulas Extracted: {stats.get('formulas_extracted', 0)}")
        
        print(f"\n💰 FINANCIAL DATA")
        print("-"*40)
        print(f"Total Budget: {metadata.budget.currency} {metadata.budget.total_budget or 'Not found'}")
        
        if metadata.budget.capital_expense:
            print(f"  - CapEx: {metadata.budget.currency} {metadata.budget.capital_expense}")
        if metadata.budget.operational_expense:
            print(f"  - OpEx: {metadata.budget.currency} {metadata.budget.operational_expense}")
        
        print(f"\nROI: {metadata.roi.roi_percentage or 'Not found'}%")
        print(f"NPV: {metadata.budget.currency} {metadata.roi.npv or 'Not found'}")
        print(f"IRR: {metadata.roi.irr or 'Not found'}%")
        print(f"Payback: {metadata.roi.payback_period_months or 'Not found'} months")
        
        if metadata.timeline.duration_months:
            print(f"\n📅 TIMELINE")
            print("-"*40)
            print(f"Duration: {metadata.timeline.duration_months} months")
            if metadata.timeline.key_milestones:
                print(f"Milestones: {len(metadata.timeline.key_milestones)} identified")
        
        if metadata.risks:
            print(f"\n⚠️ RISKS")
            print("-"*40)
            for risk in metadata.risks[:3]:
                print(f"- [{risk.risk_level.upper()}] {risk.description[:60]}...")
        
        if metadata.validation_issues:
            print(f"\n❌ VALIDATION ISSUES")
            print("-"*40)
            for issue in metadata.validation_issues:
                print(f"  - {issue}")