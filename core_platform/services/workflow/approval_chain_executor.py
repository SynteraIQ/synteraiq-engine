"""
Approval Chain Executor

Service for expanding approval_chain composite steps into concrete approval steps.
Integrates with workflow execution to dynamically create approval steps at runtime.
"""

import json
from typing import List, Dict, Any, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow import StepRun, WorkflowRun
from core_platform.entities.workflow.steps import ApprovalStep, ApprovalChainStep
from core_platform.repositories.workflow.step_run import StepRunRepository
from core_platform.repositories.workflow.run import WorkflowRunRepository
from .strategies import get_strategy_resolver, StrategyContext


class ApprovalChainExecutor:
    """
    Executor for approval_chain composite steps.

    Responsibilities:
    1. Detect approval_chain steps during workflow execution
    2. Resolve and call the appropriate expansion strategy
    3. Create step_run entities for each expanded approval step
    4. Return expanded steps for execution

    Example:
        executor = ApprovalChainExecutor(session)

        # Expand an approval_chain step
        expanded_steps = await executor.expand_and_create_steps(
            workflow_run_id=workflow_run.id,
            approval_chain_step_run=step_run,
            workflow_context=workflow_context
        )

        # Returns: [StepRun(VP), StepRun(EVP), StepRun(DyCEO), StepRun(CEO)]
    """

    def __init__(self, session: AsyncSession):
        """
        Initialize executor with database session.

        Args:
            session: SQLAlchemy async session
        """
        self.session = session
        self.step_run_repo = StepRunRepository(session)
        self.workflow_run_repo = WorkflowRunRepository(session)
        self.strategy_resolver = get_strategy_resolver()

    async def expand_and_create_steps(
        self,
        workflow_run_id: UUID,
        approval_chain_step_definition: ApprovalChainStep,
        workflow_context: Dict[str, Any],
        entity_type: str,
        entity_id: UUID,
        workspace_id: UUID,
        account_id: UUID
    ) -> List[StepRun]:
        """
        Expand approval_chain step group and create step_run entities for child approval steps.

        NOTE: approval_chain is a dynamic step group - it has NO step_run itself.
        This method creates step_runs for the child approval steps (GM, VP, HOD, etc.).

        Args:
            workflow_run_id: ID of the workflow run
            approval_chain_step_definition: The approval_chain step definition from workflow definition
            workflow_context: Current workflow context (flattened)
            entity_type: Entity type (e.g., 'CapExProposal')
            entity_id: Entity UUID
            workspace_id: Workspace UUID
            account_id: Account UUID

        Returns:
            List of created step_run entities for expanded approval steps

        Raises:
            ValueError: If step is not approval_chain type or strategy unknown
        """
        # Validate step type
        if approval_chain_step_definition.type != "approval_chain":
            raise ValueError(
                f"Step {approval_chain_step_definition.id} is not an approval_chain step "
                f"(type: {approval_chain_step_definition.type})"
            )

        # Build strategy context (simplified - entity-aware)
        # ApprovalChainStep now stores all config in its fields directly (assignment, resolver, sla_hours, etc.)
        strategy_context = StrategyContext(
            workflow_context=workflow_context,
            step_config={
                'strategy': approval_chain_step_definition.strategy,
                'resolver': approval_chain_step_definition.resolver,
                'level_offset': approval_chain_step_definition.level - 1 if approval_chain_step_definition.level else 0
            },
            approval_chain_step=approval_chain_step_definition,  # Pass the full step definition for metadata access
            entity_id=entity_id,
            entity_type=entity_type,
            workspace_id=workspace_id,
            tenant_id=None,  # Will be set from entity context
            account_id=account_id,
            session=self.session
        )

        # Resolve strategy
        strategy_name = approval_chain_step_definition.strategy
        try:
            strategy = self.strategy_resolver.resolve(strategy_name)
        except ValueError as e:
            raise ValueError(
                f"Unknown strategy '{strategy_name}' for approval_chain step {approval_chain_step_definition.id}"
            ) from e

        # Validate context
        await strategy.validate_context(strategy_context)

        # Expand into approval steps
        expanded_configs: List[ApprovalStep] = await strategy.expand(strategy_context)

        if not expanded_configs:
            # Strategy returned no steps (e.g., amount below threshold)
            return []

        # Create step_run entities for each expanded step
        expanded_step_runs = []
        # ✅ Child steps get incremental sequences starting from parent's sequence
        # This ensures they appear right after the parent when ordered by sequence
        parent_sequence = approval_chain_step_definition.sequence if approval_chain_step_definition.sequence else 2

        for idx, approval_config in enumerate(expanded_configs):
            # Create step context (flattened structure - no config/data wrappers)
            # Convert to dict, excluding computed properties and None values
            base_context = approval_config.model_dump(
                mode='json',
                exclude_none=True,
                exclude_unset=True,
                by_alias=False
            )

            # Extra safety: serialize and deserialize to catch any remaining non-JSON types
            # default=str handles any edge cases (UUIDs, dates, etc.)
            step_context = json.loads(json.dumps(base_context, default=str))

            # CRITICAL: For approval steps, ensure 'level' and 'level_order' are set (optional fields but provide defaults for better UX)
            if isinstance(approval_config, ApprovalStep):
                if 'level' not in step_context or step_context.get('level') is None:
                    step_context['level'] = approval_config.level if hasattr(approval_config, 'level') else (idx + 1)
                if 'level_order' not in step_context or step_context.get('level_order') is None:
                    step_context['level_order'] = approval_config.level_order if hasattr(approval_config, 'level_order') else 1

            # Add expansion metadata
            step_context.update({
                'resolved_assignees': [],  # Will be resolved later by assignment resolver
                'expanded_from': approval_chain_step_definition.id,  # Track parent approval_chain group
                'expansion_index': idx,
                'expansion_strategy': strategy_name
            })

            # Create step_run with parent_group_id for hierarchical tracking
            # ✅ Child steps use same sequence as parent, rely on parent_group_id ordering
            # Ordering: sequence first, then nullsfirst(parent_group_id), then created_at
            # This ensures: all steps with sequence 3 (parent + children) are grouped together,
            # with top-level (NULL parent_group_id) appearing first, then children grouped by parent
            step_run = StepRun(
                workflow_run_id=workflow_run_id,
                step_definition_id=f"{approval_chain_step_definition.id}_expanded_{approval_config.id}",
                step_name=approval_config.name,
                step_type="approval",
                status="pending",
                sequence=parent_sequence,  # Same sequence as parent - ordering handled by parent_group_id
                context=step_context,
                workspace_id=workspace_id,
                account_id=account_id,  # Required NOT NULL field
                parent_group_id=approval_chain_step_definition.id  # Link to parent approval_chain group
            )

            # Save to database
            created_step_run = await self.step_run_repo.create_entity(step_run)
            expanded_step_runs.append(created_step_run)

        return expanded_step_runs
