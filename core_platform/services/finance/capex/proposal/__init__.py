"""
Proposal Management Services

CRUD operations, autofill, and attachments for CapEx proposals.
"""

from .proposal_service import CapExProposalService
from .autofill_service import CapExAutofillService
from .attachment_service import AttachmentService
from .capex_workflow_lifecycle_handler import CapExProposalWorkflowLifecycleHandler

__all__ = [
    "CapExProposalService",
    "CapExAutofillService",
    "AttachmentService",
    "CapExProposalWorkflowLifecycleHandler",
]

