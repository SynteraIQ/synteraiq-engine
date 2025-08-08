"""
CapEx (Capital Expenditure) Routers

This module contains all API routers related to CapEx functionality:
- Proposal management (CRUD operations)
- Workflow integration for approvals
- Models and schemas
"""

from .capex_router import router as capex_router
from .capex_proposal_router import router as capex_proposal_router
from .capex_proposal_workflow_router import router as capex_workflow_router

__all__ = [
    "capex_router",
    "capex_proposal_router", 
    "capex_workflow_router"
]