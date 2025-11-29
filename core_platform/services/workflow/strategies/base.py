"""
Approval Chain Strategy - Base Interface

Abstract base class for all approval chain expansion strategies.
Follows Strategy pattern for dynamic step expansion.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from uuid import UUID

from core_platform.entities.workflow.steps import ApprovalStep


@dataclass
class StrategyContext:
    """
    Context passed to strategy for expansion.

    Contains all runtime information needed to expand the approval chain:
    - Triggering entity reference (entity_id, entity_type) - strategies load entity directly
    - Workflow run context (with cross_util data, runtime calculations, etc.)
    - Step configuration (strategy-specific config from approval_chain step)
    - Database session for entity/data access

    ENTITY-AWARE PATTERN:
    Strategies load the triggering entity directly using entity_id/entity_type,
    then extract approval matrix attributes from entity fields (no path configuration needed).

    Example:
        context = StrategyContext(
            workflow_context={
                'cross_util': {
                    'donor_departments': [
                        {'id': 'dept-1', 'code': 'HR', 'name': 'Human Resources'},
                        {'id': 'dept-2', 'code': 'IT', 'name': 'Information Technology'}
                    ],
                    'workflow_type': 'cross_utilization'
                }
            },
            step_config={
                'strategy': 'approval_matrix',
                'config': {}
            },
            entity_id=proposal_id,
            entity_type='CapExProposal',
            workspace_id=workspace_id,
            account_id=account_id,
            session=db_session
        )

        # Strategy usage:
        # 1. Load entity: proposal = await proposal_repo.get_by_id(context.entity_id)
        # 2. Extract attributes: amount = proposal.amount, is_budgeted = (proposal.category == 'budgeted')
        # 3. Query approval matrix: matrix = await matrix_repo.find_matching_matrix(amount=amount, ...)
        # 4. Generate approval steps from matrix.approval_levels
    """

    # Workflow run context (flattened - contains cross_util, entity data, etc.)
    workflow_context: Dict[str, Any]

    # Approval chain step configuration
    step_config: Dict[str, Any]

    # Entity information (required - no defaults)
    entity_id: UUID
    entity_type: str
    workspace_id: UUID

    # Approval chain step definition (for accessing metadata like matrix_id)
    # Optional fields with defaults must come after required fields
    approval_chain_step: Optional[Any] = None  # ApprovalChainStep object
    tenant_id: Optional[UUID] = None
    account_id: Optional[UUID] = None

    # Database session for lookups
    session: Any = None

    def get_context_value(self, path: str, default: Any = None) -> Any:
        """
        Get value from workflow context using dot notation path.

        Supports nested paths like 'cross_util.final_amount'.

        Args:
            path: Dot-separated path (e.g., 'cross_util.final_amount')
            default: Default value if path not found

        Returns:
            Value at path or default

        Example:
            amount = context.get_context_value('cross_util.final_amount', 0)
            departments = context.get_context_value('cross_util.donor_departments', [])
        """
        keys = path.split('.')
        value = self.workflow_context

        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default

        return value


class ApprovalChainStrategy(ABC):
    """
    Abstract base class for approval chain expansion strategies.

    Concrete strategies implement the expand() method to generate
    approval steps based on runtime context.

    Strategy Pattern:
    - Each strategy encapsulates a specific expansion logic
    - Strategies are stateless (context passed to expand())
    - Strategies return list of typed ApprovalStepConfig objects

    Example Implementation:
        class DoPMatrixStrategy(ApprovalChainStrategy):
            def expand(self, context: StrategyContext) -> List[ApprovalStepConfig]:
                # Get amount from context
                amount = context.get_context_value(
                    context.step_config['amount_path']
                )

                # Determine approvers based on amount
                approvers = self._get_approvers_for_amount(amount)

                # Create approval steps
                return [
                    ApprovalStep(
                        id=f"dop_{approver.role_code.lower()}",
                        name=f"{approver.role_code} Approval",
                        type="approval",
                        assignment=BusinessRoleAssignment(
                            role_code=approver.role_code,
                            role_id=approver.id,
                            role_name=approver.name
                        ),
                        level=level,
                        level_order=1
                    )
                    for level, approver in enumerate(approvers, start=1)
                ]
    """

    @abstractmethod
    async def expand(self, context: StrategyContext) -> List[ApprovalStep]:
        """
        Expand approval chain into concrete approval steps.

        This is the core strategy method that must be implemented by all strategies.

        Args:
            context: Runtime context with workflow data, step config, entity info

        Returns:
            List of typed ApprovalStep objects ready for execution

        Raises:
            ValueError: If required context values are missing
            ValidationError: If generated steps are invalid

        Example:
            strategy = DoPMatrixStrategy()
            steps = await strategy.expand(context)
            # Returns: [VP approval, EVP approval, DyCEO approval, CEO approval]
        """
        pass

    async def validate_context(self, context: StrategyContext) -> None:
        """
        Validate that context contains all required values for this strategy.

        Override this to add strategy-specific validation.

        Args:
            context: Strategy context to validate

        Raises:
            ValueError: If required context values are missing or invalid

        Example:
            async def validate_context(self, context: StrategyContext) -> None:
                amount_path = context.step_config.get('amount_path')
                if not amount_path:
                    raise ValueError("amount_path required for dop_matrix strategy")

                amount = context.get_context_value(amount_path)
                if amount is None:
                    raise ValueError(f"Amount not found at path: {amount_path}")
        """
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """
        Strategy name (must match step config 'strategy' field).

        Returns:
            Strategy identifier (e.g., 'dop_matrix', 'multi_hod')
        """
        pass

    @property
    def description(self) -> str:
        """
        Human-readable strategy description.

        Override to provide custom description.

        Returns:
            Strategy description for UI/logging
        """
        return f"Approval chain expansion using {self.name} strategy"
