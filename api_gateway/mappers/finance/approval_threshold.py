"""
Approval Threshold Mapper

Maps ApprovalThreshold entities to API contracts.
"""

from api_gateway.contracts.v1.finance.approval_threshold import ApprovalThresholdResponse
from core_platform.entities.finance.capex.approval_threshold import ApprovalThreshold


class ApprovalThresholdMapper:
    """Mapper for ApprovalThreshold entity to response contract."""

    @staticmethod
    def to_response(threshold: ApprovalThreshold) -> ApprovalThresholdResponse:
        """
        Convert ApprovalThreshold entity to response model.

        Args:
            threshold: ApprovalThreshold entity

        Returns:
            ApprovalThresholdResponse contract
        """
        return ApprovalThresholdResponse(
            id=threshold.id,
            account_id=threshold.account_id,
            workspace_id=threshold.workspace_id,
            playbook_id=threshold.playbook_id,
            min_amount=threshold.min_amount,
            max_amount=threshold.max_amount,
            approval_role=threshold.approval_role,
            approval_level=threshold.approval_level,
            approval_title=threshold.approval_title,
            description=threshold.description,
            auto_approve_below=threshold.auto_approve_below,
            skip_if_budgeted=threshold.skip_if_budgeted,
            skip_if_recurring=threshold.skip_if_recurring,
            is_active=threshold.is_active,
            created_at=threshold.created_at.isoformat(),
            updated_at=threshold.updated_at.isoformat(),
            amount_range_display=threshold.amount_range_display,
        )

    @staticmethod
    def to_list_response(thresholds: list[ApprovalThreshold]) -> list[ApprovalThresholdResponse]:
        """
        Convert list of ApprovalThreshold entities to response models.

        Args:
            thresholds: List of ApprovalThreshold entities

        Returns:
            List of ApprovalThresholdResponse contracts
        """
        return [ApprovalThresholdMapper.to_response(t) for t in thresholds]

