# api_gateway/routers/finance/capex/__init__.py
"""
CapEx Router Module - Slug-Based Routing

All CapEx routers now use path-based (slug) routing:
- Proposals: /playbooks/{playbook_slug}/proposals
- AOP: /playbooks/{playbook_slug}/aop
- Autofill: /playbooks/{playbook_slug}/autofill
- Approvals: /playbooks/{playbook_slug}/approvals
- Attachments: /playbooks/{playbook_slug}/attachments
- Dashboard: /playbooks/{playbook_slug}/dashboard

Each router is registered separately in main.py with prefix=API_V1_STR
"""

from .proposal import router as proposal_router
from .aop import router as aop_router
from .autofill import router as autofill_router
from .approval import router as approval_router
from .attachment import router as attachment_router
# REMOVED: dashboard router (316 lines) - analytics should be on frontend or dedicated service
from .budget import router as capex_budget_router

# Export all routers for main.py registration
__all__ = [
    "proposal_router",
    "aop_router",
    "autofill_router",
    "approval_router",
    "attachment_router",
    # "dashboard_router",  # REMOVED
    "capex_budget_router"
]