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
    ProposalCategory,
    AttachmentType
)

from .approval_threshold import ApprovalThreshold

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
    "AttachmentType",
    
    # CapEx Approval
    "ApprovalThreshold",
]