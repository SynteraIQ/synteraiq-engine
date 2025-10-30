# api_gateway/routers/finance/capex/__init__.py
"""
CapEx Router Module - Consolidated Version

Single unified router for all Capital Expenditure endpoints:
- Proposals: CRUD operations for CapEx proposals
- AOP: Annual Operating Plan integration
- Autofill: AI-powered document extraction
- Approvals: Multi-level approval workflows
- Attachments: File serving for proposal attachments
- Dashboard: Summary metrics and analytics
"""

from fastapi import APIRouter
from .proposal import router as proposal_router
from .aop import router as aop_router
from .autofill import router as autofill_router
from .approval import router as approval_router
from .attachment import router as attachment_serve_router
from .dashboard import router as dashboard_router

# Create main CapEx router
capex_router = APIRouter(prefix="/capex", tags=["capex"])

# Include sub-routers
capex_router.include_router(proposal_router)
# NOTE: aop_router is registered separately in main.py with path-based routing
# Route: /playbooks/{playbook_slug}/aop (not under /capex)
capex_router.include_router(autofill_router)
capex_router.include_router(approval_router)
capex_router.include_router(attachment_serve_router)
capex_router.include_router(dashboard_router)

# Export both capex_router and aop_router for main.py registration
__all__ = ["capex_router", "aop_router"]