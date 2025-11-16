"""
Approval Chain Executor

Service for expanding approval_chain composite steps into concrete approval steps.
Integrates with workflow execution to dynamically create approval steps at runtime.
"""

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
        approval_chain_step_run: StepRun,
        workflow_context: Dict[str, Any]
    ) -> List[StepRun]:
        """
        Expand approval_chain step and create step_run entities for expanded steps.

        Args:
            workflow_run_id: ID of the workflow run
            approval_chain_step_run: The approval_chain step_run to expand
            workflow_context: Current workflow context (flattened)

        Returns:
            List of created step_run entities for expanded approval steps

        Raises:
            ValueError: If step is not approval_chain type or strategy unknown
        """
        # Validate step type
        if approval_chain_step_run.step_type != "approval_chain":
            raise ValueError(
                f"Step {approval_chain_step_run.id} is not an approval_chain step "
                f"(type: {approval_chain_step_run.step_type})"
            )

        # Get step configuration
        try:
            step_config: ApprovalChainStep = approval_chain_step_run.get_config()
        except Exception as e:
            raise ValueError(
                f"Failed to parse approval_chain step config for step {approval_chain_step_run.id}: {e}"
            ) from e

        # Get workflow run for entity info
        workflow_run = await self.workflow_run_repo.get_by_id(workflow_run_id)
        if not workflow_run:
            raise ValueError(f"Workflow run {workflow_run_id} not found")

        # Build strategy context (simplified - entity-aware)
        strategy_context = StrategyContext(
            workflow_context=workflow_context,
            step_config={
                'strategy': step_config.strategy,
                'config': step_config.config,
                'level_offset': step_config.level - 1 if step_config.level else 0
            },
            entity_id=workflow_run.entity_id,
            entity_type=workflow_run.entity_type,
            workspace_id=workflow_run.workspace_id,
            tenant_id=approval_chain_step_run.tenant_id,
            account_id=workflow_run.account_id,
            session=self.session
        )

        # Resolve strategy
        strategy_name = step_config.strategy
        try:
            strategy = self.strategy_resolver.resolve(strategy_name)
        except ValueError as e:
            raise ValueError(
                f"Unknown strategy '{strategy_name}' for approval_chain step {approval_chain_step_run.id}"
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
        base_sequence = approval_chain_step_run.sequence

        for idx, approval_config in enumerate(expanded_configs):
            # Create step context (flattened structure - no config/data wrappers)
            step_context = {
                **approval_config.dict(),  # Spread all fields directly
                'resolved_assignees': [],  # Will be resolved later by assignment resolver
                'expanded_from': str(approval_chain_step_run.id),  # Track parent approval_chain
                'expansion_index': idx,
                'expansion_strategy': strategy_name
            }

            # Create step_run
            step_run = StepRun(
                workflow_run_id=workflow_run_id,
                step_definition_id=f"{approval_chain_step_run.step_definition_id}_expanded_{approval_config.id}",
                step_name=approval_config.name,
                step_type="approval",
                status="pending",
                sequence=base_sequence + idx + 1,  # Increment sequence for each expanded step
                context=step_context,
                workspace_id=approval_chain_step_run.workspace_id,
                tenant_id=approval_chain_step_run.tenant_id
            )

            # Save to database
            created_step_run = await self.step_run_repo.create(step_run)
            expanded_step_runs.append(created_step_run)

        return expanded_step_runs

    async def is_approval_chain_step(self, step_run: StepRun) -> bool:
        """
        Check if a step_run is an approval_chain step.

        Args:
            step_run: Step run to check

        Returns:
            True if step is approval_chain type
        """
        return step_run.step_type == "approval_chain"

    async def mark_chain_as_expanding(self, step_run: StepRun) -> None:
        """
        Mark approval_chain step as 'expanding' status.

        Args:
            step_run: Approval chain step to update
        """
        step_run.status = "expanding"
        await self.step_run_repo.update(step_run)
        await self.session.commit()

    async def mark_chain_as_completed(self, step_run: StepRun) -> None:
        """
        Mark approval_chain step as 'completed' after all expanded steps complete.

        Args:
            step_run: Approval chain step to update
        """
        step_run.status = "completed"
        await self.step_run_repo.update(step_run)
        await self.session.commit()

    async def mark_chain_as_failed(
        self,
        step_run: StepRun,
        error_message: str
    ) -> None:
        """
        Mark approval_chain step as 'failed' if expansion or execution fails.

        Args:
            step_run: Approval chain step to update
            error_message: Error description
        """
        step_run.status = "failed"
        step_run.error_message = error_message
        await self.step_run_repo.update(step_run)
        await self.session.commit()
