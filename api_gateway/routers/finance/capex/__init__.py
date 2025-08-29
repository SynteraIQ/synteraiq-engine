# api_gateway/routers/finance/capex/__init__.py
"""
CapEx Router Module - Consolidated Version

Single unified router for all Capital Expenditure endpoints:
- Proposals: CRUD operations for CapEx proposals
- AOP: Annual Operating Plan integration  
- Autofill: AI-powered document extraction
- Approvals: Multi-level approval workflows
- Demo: RBAC-based demo data creation for testing
- RBAC Setup: Roles, permissions, and user management setup
"""

from fastapi import APIRouter
from .proposal import router as proposal_router
from .aop import router as aop_router
from .autofill import router as autofill_router
from .approval import router as approval_router
from .demo import router as demo_router
from .rbac_setup import router as rbac_router
from .attachment import router as attachment_serve_router

# Create main CapEx router
capex_router = APIRouter(prefix="/capex", tags=["capex"])

# Include sub-routers
capex_router.include_router(proposal_router)
capex_router.include_router(aop_router)
capex_router.include_router(autofill_router)
capex_router.include_router(approval_router)
capex_router.include_router(demo_router)
capex_router.include_router(rbac_router)
capex_router.include_router(attachment_serve_router)

__all__ = ["capex_router"]