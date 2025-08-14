"""
CapEx-Specific Parser Module

Domain-aware parsers for Capital Expenditure documents including
proposals, invoices, quotes, and technical specifications.

Supports both PDF and Word document formats with unified metadata extraction.
"""

from .capex_pdf_parser import (
    CapexPDFParser,
    CapExDocumentType,
    CapExBudget,
    CapExROI,
    CapExTimeline,
    CapExRisk,
    CapExVendor,
    CapExMetadata,
    ExtractionResult
)

from .capex_word_parser import CapexWordParser
from .capex_spreadsheet_parser import CapexSpreadsheetParser

__all__ = [
    # PDF Parser
    'CapexPDFParser',
    
    # Word Parser
    'CapexWordParser',
    
    # Spreadsheet Parser
    'CapexSpreadsheetParser',
    
    # Data Structures
    'CapExDocumentType',
    'CapExBudget',
    'CapExROI',
    'CapExTimeline',
    'CapExRisk',
    'CapExVendor',
    'CapExMetadata',
    'ExtractionResult'
]