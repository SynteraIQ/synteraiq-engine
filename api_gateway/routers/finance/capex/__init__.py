# api_gateway/routers/finance/capex/__init__.py
"""
CapEx Router Module

Handles all Capital Expenditure related endpoints:
- Proposals: CRUD operations for CapEx proposals
- AOP: Annual Operating Plan integration
- Autofill: AI-powered document extraction and form filling
- Approvals: Multi-level approval workflows
"""

from .proposal import router as proposal_router
from .aop import router as aop_router
from .autofill import router as autofill_router
from .approval import router as approval_router

__all__ = [
    "proposal_router",
    "aop_router",
    "autofill_router", 
    "approval_router"
]