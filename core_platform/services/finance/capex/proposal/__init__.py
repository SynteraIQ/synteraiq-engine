"""
Proposal Management Services

CRUD operations, autofill, attachments, and authorization for CapEx proposals.
"""

from .proposal_service import CapExProposalService
from .authorized_proposal_service import AuthorizedCapExProposalService
from .autofill_service import CapExAutofillService
from .attachment_service import AttachmentService

__all__ = [
    "CapExProposalService",
    "AuthorizedCapExProposalService",
    "CapExAutofillService",
    "AttachmentService",
]

