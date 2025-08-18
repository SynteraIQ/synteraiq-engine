"""
CapEx Related Entities

This module contains all CapEx-related database entities including:
- AOP Project entities
- CapEx Proposal entities
- CapEx Attachment entities
"""

from .aop_project import (
    AOPProject,
    AOPProjectYear,
    ProjectPriority  # Only keeping ProjectPriority as enum
)

from .capex_proposal import (
    CapExProposal,
    ProposalStatus,
    ProposalCategory
)

from .capex_attachment import (
    CapExAttachment,
    AttachmentType,
    AttachmentStatus
)

from .approval_threshold import ApprovalThreshold
from .aop_upload_history import AOPUploadHistory

__all__ = [
    # AOP Project entities
    "AOPProject",
    "AOPProjectYear",
    "ProjectPriority",  # Only keeping ProjectPriority as enum
    
    # CapEx Proposal entities
    "CapExProposal",
    "ProposalStatus",
    "ProposalCategory",
    
    # CapEx Attachment entities
    "CapExAttachment",
    "AttachmentType",
    "AttachmentStatus",
    
    # CapEx Approval
    "ApprovalThreshold",
    
    # Upload History
    "AOPUploadHistory",
]