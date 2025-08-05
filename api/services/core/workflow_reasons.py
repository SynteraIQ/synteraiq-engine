"""
Workflow Action Reason Utilities

This module provides utilities for working with workflow action reasons,
including validation and mapping between action types and their valid reasons.
"""

from typing import Optional, List, Dict, Type
from enum import Enum

from api.entities.core.workflow import (
    ActionType, HoldReason, RejectReason, EscalateReason,
    CancelReason, ReturnReason, SkipReason
)


class WorkflowReasonValidator:
    """Validates action reasons based on action type"""
    
    # Map action types to their corresponding reason enums
    REASON_MAPPING: Dict[ActionType, Type[Enum]] = {
        ActionType.HOLD: HoldReason,
        ActionType.REJECTED: RejectReason,
        ActionType.ESCALATED: EscalateReason,
        ActionType.CANCELLED: CancelReason,
        ActionType.RETURNED: ReturnReason,
        ActionType.SKIPPED: SkipReason,
    }
    
    @classmethod
    def validate_reason(cls, action_type: ActionType, reason: Optional[str]) -> bool:
        """
        Validate that a reason is valid for the given action type
        
        Args:
            action_type: The type of action being taken
            reason: The reason string to validate
            
        Returns:
            True if valid, False otherwise
        """
        if action_type not in cls.REASON_MAPPING:
            # Action type doesn't support reasons
            return reason is None
            
        if reason is None:
            # Reason required for this action type
            return False
            
        reason_enum = cls.REASON_MAPPING[action_type]
        valid_reasons = [r.value for r in reason_enum]
        
        return reason in valid_reasons
    
    @classmethod
    def get_valid_reasons(cls, action_type: ActionType) -> Optional[List[str]]:
        """
        Get list of valid reasons for an action type
        
        Args:
            action_type: The type of action
            
        Returns:
            List of valid reason values, or None if action doesn't support reasons
        """
        if action_type not in cls.REASON_MAPPING:
            return None
            
        reason_enum = cls.REASON_MAPPING[action_type]
        return [r.value for r in reason_enum]
    
    @classmethod
    def requires_reason(cls, action_type: ActionType) -> bool:
        """Check if an action type requires a reason"""
        return action_type in cls.REASON_MAPPING
    
    @classmethod
    def get_reason_display_name(cls, action_type: ActionType, reason: str) -> str:
        """
        Get human-readable display name for a reason
        
        Args:
            action_type: The type of action
            reason: The reason value
            
        Returns:
            Human-readable reason name
        """
        if action_type not in cls.REASON_MAPPING:
            return reason
            
        # Convert enum value to display name
        # SCHEDULE_MEETING -> Schedule Meeting
        return reason.replace('_', ' ').title()


class WorkflowReasonStats:
    """Utilities for analyzing workflow action reasons"""
    
    @staticmethod
    def get_reason_counts(db_session, action_type: Optional[ActionType] = None):
        """
        Get counts of each reason used
        
        Args:
            db_session: Database session
            action_type: Optional filter by action type
            
        Returns:
            Dictionary of reason -> count
        """
        from sqlalchemy import func
        from api.entities.core.workflow import StepAction
        
        query = db_session.query(
            StepAction.action_reason,
            func.count(StepAction.id).label('count')
        ).filter(
            StepAction.action_reason.isnot(None)
        )
        
        if action_type:
            query = query.filter(StepAction.action_type == action_type)
            
        return dict(query.group_by(StepAction.action_reason).all())
    
    @staticmethod
    def get_top_rejection_reasons(db_session, limit: int = 5):
        """Get the most common rejection reasons"""
        from sqlalchemy import func
        from api.entities.core.workflow import StepAction
        
        results = db_session.query(
            StepAction.action_reason,
            func.count(StepAction.id).label('count')
        ).filter(
            StepAction.action_type == ActionType.REJECTED,
            StepAction.action_reason.isnot(None)
        ).group_by(
            StepAction.action_reason
        ).order_by(
            func.count(StepAction.id).desc()
        ).limit(limit).all()
        
        return [(reason, count) for reason, count in results]
    
    @staticmethod
    def get_hold_duration_by_reason(db_session):
        """Get average hold duration by hold reason"""
        from sqlalchemy import func
        from api.entities.core.workflow import StepAction, Step, Workflow
        
        # This would require tracking when holds are resumed
        # Implementation depends on your specific needs
        pass


# Helper functions for common operations

def create_hold_action(step_id: str, user, reason: HoldReason, 
                      comments: str = None, expected_resume_date: str = None) -> 'StepAction':
    """Create a hold action with validation"""
    from api.entities.core.workflow import StepAction
    
    return StepAction(
        step_id=step_id,
        action_type=ActionType.HOLD,
        actor_id=user.id,
        actor_name=f"{user.first_name} {user.last_name}",
        actor_email=user.email,
        action_reason=reason.value,
        comments=comments,
        data={
            "expected_resume_date": expected_resume_date
        } if expected_resume_date else None
    )


def create_rejection_action(step_id: str, user, reason: RejectReason,
                           comments: str, suggestions: List[str] = None) -> 'StepAction':
    """Create a rejection action with validation"""
    from api.entities.core.workflow import StepAction
    
    data = {}
    if suggestions:
        data["suggestions"] = suggestions
        
    return StepAction(
        step_id=step_id,
        action_type=ActionType.REJECTED,
        actor_id=user.id,
        actor_name=f"{user.first_name} {user.last_name}",
        actor_email=user.email,
        action_reason=reason.value,
        comments=comments,
        data=data if data else None
    )


# Constants for frontend/API use
REASON_CHOICES = {
    "HOLD": [
        {"value": r.value, "label": r.value.replace('_', ' ').title()}
        for r in HoldReason
    ],
    "REJECTED": [
        {"value": r.value, "label": r.value.replace('_', ' ').title()}
        for r in RejectReason
    ],
    "ESCALATED": [
        {"value": r.value, "label": r.value.replace('_', ' ').title()}
        for r in EscalateReason
    ],
    "CANCELLED": [
        {"value": r.value, "label": r.value.replace('_', ' ').title()}
        for r in CancelReason
    ],
    "RETURNED": [
        {"value": r.value, "label": r.value.replace('_', ' ').title()}
        for r in ReturnReason
    ],
    "SKIPPED": [
        {"value": r.value, "label": r.value.replace('_', ' ').title()}
        for r in SkipReason
    ],
}