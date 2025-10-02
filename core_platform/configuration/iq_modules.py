"""
IQ Modules Configuration

Defines available IQ modules and their metadata for the SynteraIQ platform.
"""

from typing import List, Dict, Any
from enum import Enum


class IQModuleID(str, Enum):
    """IQ Module identifiers"""
    KNOWLEDGE = "knowledge"
    CAPEX = "capex"
    FIELD = "field"


# IQ Modules metadata configuration
IQ_MODULES_CONFIG: List[Dict[str, Any]] = [
    {
        "id": IQModuleID.KNOWLEDGE,
        "name": "KnowledgeIQ",
        "description": "Transform organizational documents into searchable knowledge with AI-powered insights",
        "category": "Foundation",
        "is_foundation": True,
        "dependencies": [],
        "features": [
            "Document ingestion and processing",
            "AI-powered semantic search",
            "Knowledge graph visualization",
            "SME review workflows",
            "Auto-categorization and tagging",
            "Multi-format support (PDF, Word, Excel, etc.)"
        ],
        "pricing_tier": "standard",
        "monthly_price": 5000,
        "status": "available",
        "icon": "book-open",
        "color": "#4F46E5"  # Indigo
    },
    {
        "id": IQModuleID.CAPEX,
        "name": "CapExIQ",
        "description": "Streamline capital expenditure planning, approvals, and tracking with intelligent workflows",
        "category": "Finance",
        "is_foundation": False,
        "dependencies": [IQModuleID.KNOWLEDGE],
        "features": [
            "Multi-level approval workflows",
            "Budget tracking and forecasting",
            "ROI analysis and reporting",
            "Project milestone tracking",
            "Vendor management",
            "Compliance and audit trails"
        ],
        "pricing_tier": "professional",
        "monthly_price": 10000,
        "status": "available",
        "icon": "currency-dollar",
        "color": "#059669"  # Green
    },
    {
        "id": IQModuleID.FIELD,
        "name": "FieldIQ",
        "description": "Optimize field operations with real-time data collection and intelligent routing",
        "category": "Operations",
        "is_foundation": False,
        "dependencies": [IQModuleID.KNOWLEDGE],
        "features": [
            "Mobile data collection",
            "Offline mode support",
            "GPS tracking and geofencing",
            "Smart task assignment",
            "Real-time status updates",
            "Equipment and asset tracking"
        ],
        "pricing_tier": "professional",
        "monthly_price": 8000,
        "status": "available",
        "icon": "map",
        "color": "#DC2626"  # Red
    }
]


def get_iq_modules() -> List[Dict[str, Any]]:
    """Get all available IQ modules"""
    return IQ_MODULES_CONFIG


def get_iq_module_by_id(module_id: str) -> Dict[str, Any]:
    """Get a specific IQ module by ID"""
    for module in IQ_MODULES_CONFIG:
        if module["id"] == module_id:
            return module
    return None


def get_available_module_ids() -> List[str]:
    """Get list of available module IDs"""
    return [module["id"] for module in IQ_MODULES_CONFIG if module["status"] == "available"]


def validate_iq_modules(module_ids: List[str]) -> tuple[bool, List[str]]:
    """
    Validate a list of IQ module IDs

    Returns:
        Tuple of (is_valid, invalid_ids)
    """
    available_ids = get_available_module_ids()
    invalid_ids = [module_id for module_id in module_ids if module_id not in available_ids]
    return len(invalid_ids) == 0, invalid_ids