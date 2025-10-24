"""
CapEx Approval History Entity

Tracks the complete approval chain and decision history for CapEx proposals.
"""

from datetime import datetime, timezone
from typing import Any, List, Optional
from sqlalchemy import (
    Column, String, ForeignKey, JSON,
    DateTime, Integer, DECIMAL, Index, CheckConstraint, Boolean
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship, validates

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins import StandardEntityMixin
from core_platform.constants import (
    APPROVAL_ACTION_APPROVE,
    APPROVAL_ACTION_REJECT,
    APPROVAL_ACTION_HOLD,
    ApprovalAction,
    REJECT_REASON_BUDGET,
    REJECT_REASON_NOT_ALIGNED,
    REJECT_REASON_DUPLICATE,
    REJECT_REASON_INCOMPLETE,
    REJECT_REASON_OTHER,
    RejectReason,
    validate_value
)

# Additional approval-specific constants
APPROVAL_ACTION_AUTO_APPROVE = "auto_approve"
APPROVAL_ACTION_SKIP = "skip"

# Additional reject reasons
REJECT_REASON_OVER_BUDGET = "over_budget"
REJECT_REASON_NOT_JUSTIFIED = "not_justified"
REJECT_REASON_INCORRECT_CATEGORY = "incorrect_category"
REJECT_REASON_MISSING_DOCUMENTATION = "missing_documentation"

# Hold reasons (not in central constants yet)
HOLD_REASON_REQUEST_MEETING = "request_meeting"
HOLD_REASON_ASK_QUESTION = "ask_question"
HOLD_REASON_NEED_MORE_INFO = "need_more_info"
HOLD_REASON_PENDING_REVIEW = "pending_review"
HOLD_REASON_AWAITING_DOCUMENTS = "awaiting_documents"
HOLD_REASON_CLARIFICATION_NEEDED = "clarification_needed"


class CapExApprovalHistory(BaseEntity, StandardEntityMixin):
    """
    Tracks every approval action taken on a CapEx proposal.

    Creates an immutable audit trail of the approval workflow including:
    - Who approved/rejected at each step
    - Notes and justifications
    - Required role vs actual approver

    This is a pure audit entity - workflow logic is handled by the workflow engine.
    """

    __tablename__ = "capex_approval_history"
    __table_args__ = (
        Index('ix_capex_approval_proposal', 'proposal_id'),
        Index('ix_capex_approval_action', 'action'),
        Index('ix_capex_approval_step', 'proposal_id', 'step_sequence'),
        Index('ix_capex_approval_actor', 'action_by'),
        Index('ix_capex_approval_timestamp', 'action_at'),
        CheckConstraint("step_sequence > 0", name="ck_approval_positive_step"),
        CheckConstraint("amount_approved IS NULL OR amount_approved <= amount_reviewed",
                       name="ck_approval_amount_valid"),
    )

    # ========== Proposal Link ==========
    proposal_id = Column(
        UUID(as_uuid=True),
        ForeignKey('capex_proposals.id', ondelete='CASCADE'),
        nullable=False,
        comment="Link to the CapEx proposal"
    )

    # Playbook reference (denormalized from proposal for queries)
    playbook_id = Column(
        UUID(as_uuid=True),
        ForeignKey('playbooks.id', ondelete='CASCADE'),
        nullable=False,
        comment="Playbook reference (denormalized from proposal)"
    )

    # ========== Step Information ==========
    step_sequence = Column(
        Integer,
        nullable=False,
        comment="Order in the approval chain (1, 2, 3, etc.)"
    )

    step_name = Column(
        String(255),
        nullable=False,
        comment="Name of this approval step"
    )

    # ========== Action Details ==========
    action = Column(
        String(50),
        nullable=False,
        comment="Primary action taken: approve, reject, hold, etc."
    )

    action_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who took the action"
    )

    action_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="When the action was taken"
    )

    # Action context - stores subtype and additional data based on action
    # For REJECT: {"reason": "over_budget", "details": "Exceeds Q4 budget by 20%"}
    # For HOLD: {"reason": "request_meeting", "meeting_date": "2024-01-15", "agenda": "..."}
    # For HOLD: {"reason": "ask_question", "questions": ["Q1", "Q2"], "response_needed_by": "2024-01-10"}
    action_context = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Structured context for the action (reason, details, questions, etc.)"
    )

    # ========== Role Information ==========
    role_required = Column(
        String(100),
        nullable=False,
        comment="Role that was required for this approval"
    )

    # ========== Notes and Justification ==========
    # Structured notes for different purposes
    # {"approval_notes": "Good ROI", "conditions": ["Monthly reporting required"],
    #  "private_notes": "Internal comment", "follow_up_actions": ["Review in Q2"]}
    notes = Column(
        JSON,
        nullable=False,
        default=dict,
        comment="Structured notes: approval_notes, conditions, private_notes, follow_up_actions"
    )

    # ========== Amount Information ==========
    amount_reviewed = Column(
        DECIMAL(15, 2),
        nullable=False,
        comment="Amount that was reviewed at this step (in account's base currency)"
    )

    amount_approved = Column(
        DECIMAL(15, 2),
        nullable=True,
        comment="Amount approved - may be less than requested (in account's base currency)"
    )

    # ========== System Fields ==========
    is_auto_approved = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Whether this was auto-approved by the system"
    )

    # ========== Relationships ==========
    proposal = relationship(
        "CapExProposal",
        backref="approval_history"
    )

    approver = relationship(
        "User",
        foreign_keys=[action_by],
        backref="approval_actions"
    )

    # ========== Validations ==========
    @validates('action')
    def validate_action(self, key, value):
        """Validate action is from allowed set"""
        allowed_actions = [a.value for a in ApprovalAction]
        if value and value not in allowed_actions:
            raise ValueError(f"Invalid action: {value}")
        return value

    @validates('action_context')
    def validate_action_context(self, key, value):
        """Validate action context structure based on action type"""
        if not value:
            return {}

        # Note: During validation, self.action might not be set yet
        # This validation is best done at the service layer
        # Here we just ensure the structure is valid if provided

        if 'reason' in value:
            # Validate reason is from known enums
            all_reasons = [r.value for r in RejectReason] + [h.value for h in HoldReason]
            if value['reason'] not in all_reasons:
                raise ValueError(f"Invalid reason: {value['reason']}")

            # Validate specific fields for certain reasons
            if value['reason'] == HoldReason.REQUEST_MEETING.value:
                if 'meeting_date' not in value:
                    raise ValueError("REQUEST_MEETING must include 'meeting_date'")
            elif value['reason'] == HoldReason.ASK_QUESTION.value:
                if 'questions' not in value or not value['questions']:
                    raise ValueError("ASK_QUESTION must include 'questions' list")

        return value

    @validates('step_sequence')
    def validate_step_sequence(self, key, value):
        """Ensure step sequence is positive"""
        if value is not None and value <= 0:
            raise ValueError("Step sequence must be positive")
        return value

    @validates('amount_approved', 'amount_reviewed')
    def validate_amounts(self, key, value):
        """Ensure amounts are non-negative"""
        if value is not None and value < 0:
            raise ValueError(f"{key} must be non-negative")
        return value

    # ========== Properties ==========
    @property
    def is_approval(self) -> bool:
        """Check if this was an approval action"""
        if not isinstance(self.action, str):
            return False
        return bool(self.action in [ApprovalAction.APPROVE.value, ApprovalAction.AUTO_APPROVE.value])

    @property
    def is_rejection(self) -> bool:
        """Check if this was a rejection"""
        if not isinstance(self.action, str):
            return False
        return bool(self.action == ApprovalAction.REJECT.value)

    @property
    def requires_follow_up(self) -> bool:
        """Check if this action requires follow-up"""
        if not isinstance(self.action, str):
            return False
        return bool(self.action == ApprovalAction.HOLD.value)

    @property
    def action_reason(self) -> Optional[str]:
        """Get the action reason from context"""
        if isinstance(self.action_context, dict):
            return self.action_context.get('reason')
        return None

    @property
    def is_meeting_request(self) -> bool:
        """Check if this is a meeting request"""
        if not isinstance(self.action, str):
            return False
        return bool(
            self.action == ApprovalAction.HOLD.value and
            self.action_reason == HoldReason.REQUEST_MEETING.value
        )

    @property
    def has_questions(self) -> bool:
        """Check if this has questions that need answering"""
        if not isinstance(self.action, str):
            return False
        return bool(
            self.action == ApprovalAction.HOLD.value and
            self.action_reason == HoldReason.ASK_QUESTION.value
        )

    @property
    def approval_conditions(self) -> List[str]:
        """Get approval conditions from notes"""
        if isinstance(self.notes, dict):
            return self.notes.get('conditions', [])
        return []

    @property
    def action_display(self) -> str:
        """Get human-readable action description"""
        if not isinstance(self.action, str):
            return "Unknown"

        # Format the base action
        action_text = self.action.replace('_', ' ').title()

        # Add reason details if available
        reason = self.action_reason
        if reason:
            reason_text = reason.replace('_', ' ').title()

            if self.action == ApprovalAction.REJECT.value:
                return f"Rejected: {reason_text}"
            elif self.action == ApprovalAction.HOLD.value:
                return f"On Hold: {reason_text}"

        # Return formatted action (works for all actions including APPROVE, AUTO_APPROVE, SKIP)
        return action_text

    def __repr__(self):
        action_str = str(self.action) if self.action else "None"
        reason = self.action_reason
        if reason:
            action_str += f"/{reason}"
        return f"<CapExApprovalHistory(step={self.step_sequence}, action={action_str}, by={self.action_by})>"
