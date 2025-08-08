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
    ProjectType,
    ProjectNature,
    ProjectPriority,
    ProjectStatus
)

from .capex_proposal import (
    CapExProposal,
    ProposalStatus,
    ProposalCategory
)

from .capex_proposal_attachment import CapExProposalAttachment, AttachmentType

__all__ = [
    # AOP Project entities
    "AOPProject",
    "AOPProjectYear",
    "ProjectType",
    "ProjectNature",
    "ProjectPriority",
    "ProjectStatus",
    
    # CapEx Proposal entities
    "CapExProposal",
    "ProposalStatus",
    "ProposalCategory",
    
    # CapEx Attachments
    "CapExProposalAttachment",
    "AttachmentType",
]