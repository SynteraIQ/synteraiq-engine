"""
Document Parser Module

Hierarchical organization of document parsers:
- base/: Generic parsers for all domains
- finance/capex/: CapEx-specific parsers
"""

# Base parsers
from .base import (
    PDFParser,
    ParsedBlock,
    BlockType,
    PDFMetadata
)

# Finance parsers
from .finance import (
    CapexPDFParser,
    CapExDocumentType,
    CapExBudget,
    CapExROI,
    CapExTimeline,
    CapExRisk,
    CapExVendor,
    CapExMetadata
)

__all__ = [
    # Base
    'PDFParser',
    'ParsedBlock',
    'BlockType',
    'PDFMetadata',
    # Finance
    'CapexPDFParser',
    'CapExDocumentType',
    'CapExBudget',
    'CapExROI',
    'CapExTimeline',
    'CapExRisk',
    'CapExVendor',
    'CapExMetadata'
]