"""
Finance Routers

API endpoints for finance domain:
- aop_router: Annual Operating Plan functionality
- capex_router: Capital Expenditure functionality
- approval_router: Approval workflow functionality
"""

# Import routers from this directory
from .aop_router import router as aop_router
from .capex_router import router as capex_router
from .approval_router import router as approval_router

__all__ = [
    "aop_router",
    "capex_router",
    "approval_router"
]