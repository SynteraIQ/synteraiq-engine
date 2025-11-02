"""
Proposal Management Services

CRUD operations, autofill, and attachments for CapEx proposals.
"""

from .proposal_service import CapExProposalService
from .autofill_service import CapExAutofillService
from .attachment_service import AttachmentService

__all__ = [
    "CapExProposalService",
    "CapExAutofillService",
    "AttachmentService",
]

