"""
Finance Routers

API endpoints for finance domain organized by subdomain:
- aop: Annual Operating Plan functionality
- capex: Capital Expenditure functionality
"""

# Re-export subdomain routers for backward compatibility
from .aop import aop_project_router, aop_upload_router
from .capex import capex_router, capex_proposal_router, capex_workflow_router

__all__ = [
    # AOP routers
    "aop_project_router",
    "aop_upload_router",
    # CapEx routers
    "capex_router",
    "capex_proposal_router",
    "capex_workflow_router"
]