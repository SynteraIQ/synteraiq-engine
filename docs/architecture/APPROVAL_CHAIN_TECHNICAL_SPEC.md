# Approval Chain Step Type - Technical Specification

**Version**: 1.0
**Date**: 2025-01-14
**Status**: Implementation Ready
**Related**: [APPROVAL_CHAIN_DESIGN.md](./APPROVAL_CHAIN_DESIGN.md)

---

## Table of Contents

1. [Pydantic Models](#pydantic-models)
2. [Strategy Interface](#strategy-interface)
3. [Strategy Implementations](#strategy-implementations)
4. [Executor Implementation](#executor-implementation)
5. [Integration Points](#integration-points)
6. [Context Schema](#context-schema)
7. [API Contracts](#api-contracts)
8. [Error Handling](#error-handling)
9. [Edge Cases](#edge-cases)
10. [Testing](#testing)

---

## Pydantic Models

### File Structure

```
core_platform/entities/workflow/steps/
├── __init__.py           # Export StepConfig union
├── base.py               # BaseStepConfig
├── trigger.py            # TriggerStepConfig
├── approval.py           # ApprovalStepConfig
├── approval_chain.py     # ← NEW: ApprovalChainStepConfig
└── ...
```

### 1. ApprovalChainConfig

**File**: `core_platform/entities/workflow/steps/approval_chain.py`

```python
"""
Approval Chain Step Configuration.

Defines a composite step that expands into multiple approval steps at runtime.
"""

from pydantic import BaseModel, Field, validator
from typing import Literal, Optional, Dict, Any, List


class ApprovalChainConfig(BaseModel):
    """
    Configuration for approval chain expansion strategy.

    Attributes:
        strategy: Name of expansion strategy (dop_matrix, multi_hod, etc.)
        amount_path: JSONPath to amount in context (for amount-based strategies)
        matrix_id_path: JSONPath to approval matrix ID
        departments_path: JSONPath to departments list (for multi-HOD strategy)
        org_unit_path: JSONPath to organizational unit
        parallel: Whether expanded steps run in parallel
        metadata: Additional strategy-specific configuration
    """

    strategy: str = Field(
        ...,
        description="Expansion strategy name",
        examples=["dop_matrix", "multi_hod", "budget_based"]
    )

    # Context paths (dot notation)
    amount_path: Optional[str] = Field(
        None,
        description="Path to amount in workflow context",
        examples=["cross_util.final_amount", "capex.adjusted_amount"]
    )

    matrix_id_path: Optional[str] = Field(
        None,
        description="Path to approval matrix ID",
        examples=["capex.matched_matrix_id"]
    )

    departments_path: Optional[str] = Field(
        None,
        description="Path to departments list",
        examples=["cross_util.donor_departments"]
    )

    org_unit_path: Optional[str] = Field(
        None,
        description="Path to organizational unit ID",
        examples=["capex.department_id", "cross_util.requesting_department"]
    )

    # Execution options
    parallel: bool = Field(
        default=False,
        description="Whether expanded steps execute in parallel"
    )

    # Additional metadata
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Strategy-specific configuration"
    )

    @validator('strategy')
    def validate_strategy(cls, v):
        """Ensure strategy is not empty."""
        if not v or not v.strip():
            raise ValueError("Strategy name cannot be empty")
        return v.strip().lower()

    class Config:
        json_schema_extra = {
            "examples": [
                {
                    "strategy": "dop_matrix",
                    "amount_path": "cross_util.final_amount",
                    "matrix_id_path": "capex.matched_matrix_id"
                },
                {
                    "strategy": "multi_hod",
                    "departments_path": "cross_util.donor_departments",
                    "parallel": True
                }
            ]
        }
```

### 2. ApprovalChainStepConfig

```python
from .base import BaseStepConfig
from core_platform.constants import STEP_TYPE_APPROVAL_CHAIN


class ApprovalChainStepConfig(BaseStepConfig):
    """
    Composite approval step that expands at runtime.

    This step acts as a placeholder in the workflow definition.
    When executed, it dynamically generates multiple approval steps
    based on the configured strategy and runtime context.

    Attributes:
        type: Always "approval_chain"
        config: Expansion configuration
    """

    type: Literal["approval_chain"] = STEP_TYPE_APPROVAL_CHAIN
    config: ApprovalChainConfig

    def is_composite(self) -> bool:
        """
        Indicate this is a composite/macro step.

        Composite steps don't execute directly - they expand into
        concrete steps at runtime.
        """
        return True

    def get_strategy_name(self) -> str:
        """Get the expansion strategy name."""
        return self.config.strategy

    def requires_amount(self) -> bool:
        """Check if this chain requires amount from context."""
        return self.config.amount_path is not None

    def requires_departments(self) -> bool:
        """Check if this chain requires departments from context."""
        return self.config.departments_path is not None

    class Config:
        json_schema_extra = {
            "examples": [
                {
                    "id": "dop_approval_chain",
                    "type": "approval_chain",
                    "name": "Director of Planning Approvals",
                    "description": "Dynamic approval chain based on final amount",
                    "config": {
                        "strategy": "dop_matrix",
                        "amount_path": "cross_util.final_amount"
                    }
                }
            ]
        }
```

### 3. Update Step Config Union

**File**: `core_platform/entities/workflow/steps/__init__.py`

```python
from typing import Union
from .trigger import TriggerStepConfig
from .approval import ApprovalStepConfig
from .approval_chain import ApprovalChainStepConfig  # ← ADD
from .condition import ConditionStepConfig
# ... other step types

# Union of all step types
StepConfig = Union[
    TriggerStepConfig,
    ApprovalStepConfig,
    ApprovalChainStepConfig,  # ← ADD
    ConditionStepConfig,
    # ... other types
]

__all__ = [
    "StepConfig",
    "TriggerStepConfig",
    "ApprovalStepConfig",
    "ApprovalChainStepConfig",  # ← ADD
    # ... other exports
]
```

### 4. Add Constant

**File**: `core_platform/constants.py`

```python
# Step Types
STEP_TYPE_TRIGGER = "trigger"
STEP_TYPE_APPROVAL = "approval"
STEP_TYPE_APPROVAL_CHAIN = "approval_chain"  # ← ADD
STEP_TYPE_CONDITION = "condition"
# ... other types

StepType = Literal[
    "trigger",
    "approval",
    "approval_chain",  # ← ADD
    "condition",
    # ... other types
]
```

---

## Strategy Interface

### File Structure

```
core_platform/services/workflow/strategies/
├── __init__.py
├── approval_chain_strategy.py      # ← Base interface
├── dop_matrix_strategy.py          # ← DoP implementation
├── multi_hod_strategy.py           # ← Multi-HOD implementation
└── strategy_resolver.py            # ← Factory
```

### Base Strategy

**File**: `core_platform/services/workflow/strategies/approval_chain_strategy.py`

```python
"""
Approval Chain Strategy Interface.

Defines the contract for approval chain expansion strategies.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from decimal import Decimal
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow.steps.approval_chain import ApprovalChainConfig
from core_platform.utils.logging import get_logger


logger = get_logger(__name__)


class ApprovalChainStrategy(ABC):
    """
    Abstract base class for approval chain expansion strategies.

    Strategies implement specific logic for expanding a placeholder
    approval_chain step into concrete approval steps.

    Examples:
        - DoPMatrixStrategy: Expands based on amount (VP/EVP/DyCEO/CEO)
        - MultiHoDStrategy: Expands to N parallel HOD approvals
        - BudgetBasedStrategy: Expands based on budget thresholds
    """

    @abstractmethod
    async def resolve_steps(
        self,
        config: ApprovalChainConfig,
        context: Dict[str, Any],
        session: AsyncSession
    ) -> List[Dict[str, Any]]:
        """
        Generate concrete approval steps based on runtime context.

        This is the main method that each strategy must implement.
        It receives the chain configuration and workflow context,
        and returns a list of approval step dictionaries.

        Args:
            config: Approval chain configuration from workflow definition
            context: Workflow run context (contains dynamic values)
            session: Database session for lookups

        Returns:
            List of approval step dictionaries, each containing:
                - id: Unique step identifier
                - type: Always "approval"
                - name: Human-readable step name
                - level: Approval level number
                - assignment: Assignment configuration
                - metadata: Additional step metadata
                - parent_chain_id: ID of parent approval_chain step

        Raises:
            ValueError: If required context values are missing
            InvalidStrategyConfig: If configuration is invalid
        """
        pass

    def extract_value(
        self,
        context: Dict[str, Any],
        path: str
    ) -> Optional[Any]:
        """
        Extract value from context using dot notation path.

        Supports nested dictionary access:
            extract_value(context, "cross_util.final_amount")
            → context["cross_util"]["final_amount"]

        Args:
            context: Workflow run context dictionary
            path: Dot-separated path (e.g., "a.b.c")

        Returns:
            Value at path, or None if path doesn't exist

        Examples:
            >>> context = {"cross_util": {"final_amount": 15000000}}
            >>> extract_value(context, "cross_util.final_amount")
            15000000

            >>> extract_value(context, "missing.path")
            None
        """
        if not path:
            return None

        keys = path.split(".")
        value = context

        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
                if value is None:
                    return None
            else:
                return None

        return value

    def validate_required_paths(
        self,
        config: ApprovalChainConfig,
        context: Dict[str, Any],
        required_paths: List[str]
    ) -> None:
        """
        Validate that all required context paths exist.

        Args:
            config: Strategy configuration
            context: Workflow context
            required_paths: List of required path names (from config)

        Raises:
            ValueError: If required path is missing or value is None

        Example:
            self.validate_required_paths(
                config,
                context,
                ["amount_path", "matrix_id_path"]
            )
        """
        for path_name in required_paths:
            path = getattr(config, path_name, None)
            if not path:
                raise ValueError(
                    f"Strategy requires {path_name} but it is not configured"
                )

            value = self.extract_value(context, path)
            if value is None:
                raise ValueError(
                    f"Required path '{path}' not found in context"
                )

    def create_step_dict(
        self,
        step_id: str,
        name: str,
        level: int,
        role_code: str,
        parent_chain_id: str,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Create a standard approval step dictionary.

        Args:
            step_id: Unique step identifier
            name: Human-readable step name
            level: Approval level number
            role_code: Business role code (VP, EVP, etc.)
            parent_chain_id: ID of parent approval_chain step
            **kwargs: Additional fields (assignment, metadata, etc.)

        Returns:
            Approval step dictionary ready to be converted to StepRun
        """
        step = {
            "id": step_id,
            "type": "approval",
            "name": name,
            "level": level,
            "assignment": {
                "type": "business_role",
                "role_code": role_code
            },
            "metadata": {
                "parent_chain_id": parent_chain_id,
                "generated_by_strategy": self.__class__.__name__
            }
        }

        # Merge additional fields
        step.update(kwargs)

        return step
```

---

## Strategy Implementations

### 1. DoP Matrix Strategy

**File**: `core_platform/services/workflow/strategies/dop_matrix_strategy.py`

```python
"""
Director of Planning (DoP) Matrix Strategy.

Expands approval chain based on amount thresholds:
- > 5L ≤ 10L: VP
- > 10L ≤ 15L: VP → EVP
- > 15L ≤ 20L: VP → EVP → Dy. CEO
- > 20L: VP → EVP → Dy. CEO → CEO
"""

from decimal import Decimal
from typing import List, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession

from .approval_chain_strategy import ApprovalChainStrategy
from core_platform.entities.workflow.steps.approval_chain import ApprovalChainConfig
from core_platform.utils.logging import get_logger


logger = get_logger(__name__)


class DoPMatrixStrategy(ApprovalChainStrategy):
    """
    Expands approval chain based on DoP amount thresholds.

    Required config:
        - amount_path: Path to final amount in context

    Optional config:
        - matrix_id_path: Path to approval matrix (for validation)
        - org_unit_path: Path to org unit (for future rules)
    """

    # Amount thresholds (in lakhs)
    THRESHOLD_VP = Decimal('500000')      # 5L
    THRESHOLD_EVP = Decimal('1000000')    # 10L
    THRESHOLD_DYCEO = Decimal('1500000')  # 15L
    THRESHOLD_CEO = Decimal('2000000')    # 20L

    async def resolve_steps(
        self,
        config: ApprovalChainConfig,
        context: Dict[str, Any],
        session: AsyncSession
    ) -> List[Dict[str, Any]]:
        """
        Generate DoP approval steps based on amount.

        Process:
        1. Extract amount from context
        2. Determine required approval levels
        3. Generate step dictionaries
        4. Return sequential approval steps

        Args:
            config: Must have amount_path
            context: Must contain amount at specified path
            session: Database session (not used currently)

        Returns:
            List of approval steps (VP, EVP, DyCEO, CEO as needed)

        Raises:
            ValueError: If amount_path missing or amount not in context
        """
        # Validate required configuration
        self.validate_required_paths(config, context, ["amount_path"])

        # Extract amount
        amount_str = self.extract_value(context, config.amount_path)
        if amount_str is None:
            raise ValueError(
                f"Amount not found at path: {config.amount_path}"
            )

        try:
            amount = Decimal(str(amount_str))
        except (ValueError, TypeError) as e:
            raise ValueError(
                f"Invalid amount format at {config.amount_path}: {amount_str}"
            ) from e

        logger.info(
            f"DoPMatrixStrategy: Resolving approval chain for amount {amount}"
        )

        # Determine required approval levels
        steps = []
        level = 1

        if amount > self.THRESHOLD_VP:
            steps.append(
                self.create_step_dict(
                    step_id="dop_vp",
                    name="Vice President Approval",
                    level=level,
                    role_code="VP",
                    parent_chain_id=config.metadata.get("parent_chain_id", "dop_chain"),
                    metadata={
                        "amount": float(amount),
                        "threshold": float(self.THRESHOLD_VP),
                        "sla_hours": 48
                    }
                )
            )
            level += 1

        if amount > self.THRESHOLD_EVP:
            steps.append(
                self.create_step_dict(
                    step_id="dop_evp",
                    name="Executive Vice President Approval",
                    level=level,
                    role_code="EVP",
                    parent_chain_id=config.metadata.get("parent_chain_id", "dop_chain"),
                    metadata={
                        "amount": float(amount),
                        "threshold": float(self.THRESHOLD_EVP),
                        "sla_hours": 72
                    }
                )
            )
            level += 1

        if amount > self.THRESHOLD_DYCEO:
            steps.append(
                self.create_step_dict(
                    step_id="dop_dy_ceo",
                    name="Deputy CEO Approval",
                    level=level,
                    role_code="DyCEO",
                    parent_chain_id=config.metadata.get("parent_chain_id", "dop_chain"),
                    metadata={
                        "amount": float(amount),
                        "threshold": float(self.THRESHOLD_DYCEO),
                        "sla_hours": 72
                    }
                )
            )
            level += 1

        if amount > self.THRESHOLD_CEO:
            steps.append(
                self.create_step_dict(
                    step_id="dop_ceo",
                    name="CEO Approval",
                    level=level,
                    role_code="CEO",
                    parent_chain_id=config.metadata.get("parent_chain_id", "dop_chain"),
                    metadata={
                        "amount": float(amount),
                        "threshold": float(self.THRESHOLD_CEO),
                        "sla_hours": 96
                    }
                )
            )

        logger.info(
            f"DoPMatrixStrategy: Generated {len(steps)} approval steps"
        )

        return steps
```

### 2. Multi-HOD Strategy

**File**: `core_platform/services/workflow/strategies/multi_hod_strategy.py`

```python
"""
Multi-HOD Strategy.

Expands approval chain to N parallel HOD approvals,
one for each specified department.
"""

from typing import List, Dict, Any
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from .approval_chain_strategy import ApprovalChainStrategy
from core_platform.entities.workflow.steps.approval_chain import ApprovalChainConfig
from core_platform.repositories.organization.department import DepartmentRepository
from core_platform.utils.logging import get_logger


logger = get_logger(__name__)


class MultiHoDStrategy(ApprovalChainStrategy):
    """
    Expands approval chain to multiple parallel HOD approvals.

    Required config:
        - departments_path: Path to departments list in context

    Optional config:
        - parallel: Whether HODs approve in parallel (default: True)
    """

    async def resolve_steps(
        self,
        config: ApprovalChainConfig,
        context: Dict[str, Any],
        session: AsyncSession
    ) -> List[Dict[str, Any]]:
        """
        Generate parallel HOD approval steps.

        Process:
        1. Extract departments list from context
        2. Fetch department details
        3. Generate one approval step per department
        4. Mark as parallel if configured

        Args:
            config: Must have departments_path
            context: Must contain departments list at specified path
            session: Database session for department lookups

        Returns:
            List of parallel HOD approval steps

        Raises:
            ValueError: If departments_path missing or empty
        """
        # Validate required configuration
        self.validate_required_paths(config, context, ["departments_path"])

        # Extract departments
        departments = self.extract_value(context, config.departments_path)
        if not departments:
            logger.warning(
                f"No departments found at path: {config.departments_path}"
            )
            return []

        if not isinstance(departments, list):
            raise ValueError(
                f"Expected list at {config.departments_path}, got {type(departments)}"
            )

        logger.info(
            f"MultiHoDStrategy: Generating HOD approvals for {len(departments)} departments"
        )

        # Fetch department details
        dept_repo = DepartmentRepository(session)
        steps = []

        for idx, dept_id in enumerate(departments, start=1):
            try:
                dept_uuid = UUID(str(dept_id))
                department = await dept_repo.get_by_id(dept_uuid)

                if not department:
                    logger.warning(f"Department not found: {dept_id}")
                    continue

                step = self.create_step_dict(
                    step_id=f"donor_hod_{department.code}",
                    name=f"{department.name} HOD Approval",
                    level=idx,
                    role_code="HOD",
                    parent_chain_id=config.metadata.get(
                        "parent_chain_id",
                        "donor_hod_chain"
                    ),
                    assignment={
                        "type": "business_role",
                        "role_code": "HOD",
                        "department_id": str(dept_uuid),
                        "department_name": department.name
                    },
                    metadata={
                        "department_id": str(dept_uuid),
                        "department_name": department.name,
                        "department_code": department.code,
                        "parallel": config.parallel,
                        "sla_hours": 48
                    }
                )

                steps.append(step)

            except (ValueError, TypeError) as e:
                logger.error(
                    f"Invalid department ID: {dept_id}",
                    exc_info=e
                )
                continue

        logger.info(
            f"MultiHoDStrategy: Generated {len(steps)} HOD approval steps"
        )

        return steps
```

### 3. Strategy Resolver

**File**: `core_platform/services/workflow/strategies/strategy_resolver.py`

```python
"""
Approval Chain Strategy Resolver.

Factory for creating strategy instances.
"""

from typing import Dict, Type
from .approval_chain_strategy import ApprovalChainStrategy
from .dop_matrix_strategy import DoPMatrixStrategy
from .multi_hod_strategy import MultiHoDStrategy


class ApprovalChainStrategyResolver:
    """
    Factory for approval chain strategies.

    Maintains registry of available strategies and
    provides instances on demand.
    """

    # Strategy registry
    _strategies: Dict[str, Type[ApprovalChainStrategy]] = {
        "dop_matrix": DoPMatrixStrategy,
        "multi_hod": MultiHoDStrategy,
        # Add new strategies here
    }

    def get_strategy(self, strategy_name: str) -> ApprovalChainStrategy:
        """
        Get strategy instance by name.

        Args:
            strategy_name: Name of strategy (case-insensitive)

        Returns:
            Strategy instance

        Raises:
            ValueError: If strategy not found
        """
        strategy_name = strategy_name.lower().strip()

        if strategy_name not in self._strategies:
            raise ValueError(
                f"Unknown approval chain strategy: {strategy_name}. "
                f"Available strategies: {list(self._strategies.keys())}"
            )

        strategy_class = self._strategies[strategy_name]
        return strategy_class()

    @classmethod
    def register_strategy(
        cls,
        name: str,
        strategy_class: Type[ApprovalChainStrategy]
    ) -> None:
        """
        Register a new strategy.

        Args:
            name: Strategy name (will be lowercased)
            strategy_class: Strategy class (must extend ApprovalChainStrategy)

        Raises:
            TypeError: If strategy_class doesn't extend ApprovalChainStrategy
        """
        if not issubclass(strategy_class, ApprovalChainStrategy):
            raise TypeError(
                f"{strategy_class} must extend ApprovalChainStrategy"
            )

        cls._strategies[name.lower()] = strategy_class

    @classmethod
    def list_strategies(cls) -> List[str]:
        """Get list of registered strategy names."""
        return list(cls._strategies.keys())
```

---

## Executor Implementation

### ApprovalChainExecutor

**File**: `core_platform/services/workflow/execution/approval_chain_executor.py`

```python
"""
Approval Chain Executor.

Handles execution and expansion of approval_chain steps.
"""

from typing import List, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.workflow.step_run import StepRun
from core_platform.entities.workflow.workflow_run import WorkflowRun
from core_platform.repositories.workflow.workflow_run import WorkflowRunRepository
from core_platform.services.workflow.strategies.strategy_resolver import ApprovalChainStrategyResolver
from core_platform.utils.logging import get_logger


logger = get_logger(__name__)


class ApprovalChainExecutor:
    """
    Executes approval_chain steps by expanding them into concrete approvals.

    Process:
    1. Parses approval_chain step configuration
    2. Retrieves workflow run context
    3. Resolves expansion strategy
    4. Generates expanded approval steps
    5. Creates StepRun entities
    6. Marks chain step as completed
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        self.strategy_resolver = ApprovalChainStrategyResolver()
        self.workflow_repo = WorkflowRunRepository(session)

    async def expand_chain_step(
        self,
        workflow_run_id: UUID,
        chain_step_run: StepRun,
        user_id: UUID
    ) -> List[StepRun]:
        """
        Expand approval_chain placeholder into concrete approval steps.

        Args:
            workflow_run_id: ID of workflow run
            chain_step_run: The approval_chain StepRun to expand
            user_id: User triggering expansion (for audit)

        Returns:
            List of new StepRun entities (already added to session)

        Raises:
            ValueError: If configuration invalid or context missing values
        """
        logger.info(
            f"Expanding approval_chain step: {chain_step_run.step_definition_id}"
        )

        # 1. Parse chain step config
        chain_config = chain_step_run.get_config()  # ApprovalChainStepConfig

        if not chain_config.is_composite():
            raise ValueError(
                f"Step {chain_step_run.step_definition_id} is not a composite step"
            )

        # 2. Get workflow run context
        workflow_run = await self.workflow_repo.get_by_id(workflow_run_id)
        if not workflow_run:
            raise ValueError(f"Workflow run not found: {workflow_run_id}")

        context = workflow_run.context or {}

        # 3. Resolve strategy
        strategy_name = chain_config.get_strategy_name()
        logger.info(f"Resolving strategy: {strategy_name}")

        strategy = self.strategy_resolver.get_strategy(strategy_name)

        # 4. Generate expanded steps
        expanded_step_dicts = await strategy.resolve_steps(
            chain_config.config,
            context,
            self.session
        )

        logger.info(
            f"Strategy generated {len(expanded_step_dicts)} approval steps"
        )

        # 5. Create StepRun entities
        step_runs = []
        base_sequence = chain_step_run.sequence

        for idx, step_dict in enumerate(expanded_step_dicts):
            step_run = self._create_step_run(
                workflow_run_id=workflow_run_id,
                step_dict=step_dict,
                sequence=base_sequence + idx + 1,
                parent_chain_id=chain_step_run.step_definition_id,
                user_id=user_id
            )

            step_runs.append(step_run)
            self.session.add(step_run)

        # 6. Mark chain step as completed
        chain_step_run.status = "completed"
        chain_step_run.completed_at = datetime.now(timezone.utc)
        chain_step_run.result = {
            "expanded_count": len(step_runs),
            "strategy": strategy_name,
            "expanded_step_ids": [sr.step_definition_id for sr in step_runs]
        }

        logger.info(
            f"Successfully expanded chain step into {len(step_runs)} approval steps"
        )

        return step_runs

    def _create_step_run(
        self,
        workflow_run_id: UUID,
        step_dict: Dict[str, Any],
        sequence: int,
        parent_chain_id: str,
        user_id: UUID
    ) -> StepRun:
        """
        Create a StepRun entity from step dictionary.

        Args:
            workflow_run_id: Parent workflow run ID
            step_dict: Step configuration dictionary
            sequence: Sequence number in workflow
            parent_chain_id: ID of parent approval_chain step
            user_id: User creating the step (for audit)

        Returns:
            StepRun entity (not yet persisted)
        """
        # Extract fields from step_dict
        step_id = step_dict.get("id", f"expanded_{uuid4()}")
        step_type = step_dict.get("type", "approval")
        step_name = step_dict.get("name", "Approval")
        level = step_dict.get("level", 1)
        assignment = step_dict.get("assignment", {})
        metadata = step_dict.get("metadata", {})

        # Add parent chain reference
        metadata["parent_chain_id"] = parent_chain_id
        metadata["generated_at"] = datetime.now(timezone.utc).isoformat()

        # Create context for step (flattened structure)
        step_context = {
            "id": step_id,
            "type": step_type,
            "name": step_name,
            "level": level,
            "assignment": assignment,
            "metadata": metadata,
            "resolved_assignees": []  # Will be resolved at runtime
        }

        # Create StepRun entity
        step_run = StepRun(
            id=uuid4(),
            workflow_run_id=workflow_run_id,
            step_definition_id=step_id,
            step_name=step_name,
            step_type=step_type,
            sequence=sequence,
            status="pending",
            context=step_context,
            created_by=user_id
        )

        return step_run
```

---

## Integration Points

### StepExecutor Integration

**File**: `core_platform/services/workflow/execution/step_executor.py` (MODIFY)

**Add chain expansion handling**:

```python
from core_platform.entities.workflow.steps.approval_chain import ApprovalChainStepConfig
from core_platform.services.workflow.execution.approval_chain_executor import ApprovalChainExecutor

class StepExecutor:
    # ... existing code ...

    async def execute_step(
        self,
        step_run: StepRun,
        user_id: UUID
    ) -> None:
        """
        Execute a workflow step.

        Args:
            step_run: Step to execute
            user_id: User executing the step
        """
        # Get typed config
        config = step_run.get_config()

        # Handle approval_chain steps
        if isinstance(config, ApprovalChainStepConfig):
            logger.info(
                f"Executing approval_chain step: {step_run.step_definition_id}"
            )

            chain_executor = ApprovalChainExecutor(self.session)
            expanded_steps = await chain_executor.expand_chain_step(
                step_run.workflow_run_id,
                step_run,
                user_id
            )

            logger.info(
                f"Approval chain expanded into {len(expanded_steps)} steps"
            )

            # Chain step is now completed (placeholder removed)
            # Expanded steps are pending and will be executed next

            return

        # Handle other step types...
        # ... existing code ...
```

---

## Context Schema

### Workflow Run Context Structure

```json
{
  "capex": {
    "proposal_id": "uuid",
    "initial_amount": 5010.0,
    "matched_matrix_id": "uuid",
    "department_id": "uuid",
    "org_unit": "uuid",
    "fiscal_year": 2025
  },
  "cross_util": {
    "type": "internal",
    "shortfall_amount": 10.0,
    "final_amount": 5010.0,  // Updated after HOD/SPG
    "donor_departments": [],  // Populated after HOD selection
    "requesting_department": "uuid"
  }
}
```

### Context Update Points

1. **Workflow Start**: Initial values populated
2. **After HOD Approval**: `final_amount` and `donor_departments` updated
3. **After SPG Approval**: `final_amount` may be further adjusted
4. **Before DoP Chain**: Context must have final values

---

## API Contracts

### Strategy Interface

```python
class ApprovalChainStrategy(ABC):
    @abstractmethod
    async def resolve_steps(
        self,
        config: ApprovalChainConfig,
        context: Dict[str, Any],
        session: AsyncSession
    ) -> List[Dict[str, Any]]:
        """
        Returns:
            List[Dict] where each dict has:
                - id: str
                - type: str = "approval"
                - name: str
                - level: int
                - assignment: Dict
                - metadata: Dict
        """
```

---

## Error Handling

### Exception Hierarchy

```python
class ApprovalChainError(Exception):
    """Base exception for approval chain errors."""

class StrategyNotFoundError(ApprovalChainError):
    """Strategy not registered."""

class InvalidStrategyConfigError(ApprovalChainError):
    """Strategy configuration invalid."""

class MissingContextValueError(ApprovalChainError):
    """Required context value not found."""
```

### Error Scenarios

| Error | Cause | Handling |
|-------|-------|----------|
| StrategyNotFoundError | Unknown strategy name | Log error, fail workflow |
| MissingContextValueError | Required path not in context | Log error, fail workflow |
| InvalidStrategyConfigError | Invalid config (missing paths) | Fail at definition creation time |

---

## Edge Cases

### 1. Empty Expansion

**Scenario**: Strategy returns empty list (e.g., amount ≤ 5L for DoP)

**Handling**:
- Mark chain step as completed
- No expanded steps created
- Workflow proceeds to next step

### 2. Context Path Not Found

**Scenario**: `amount_path` configured but value not in context

**Handling**:
- Raise `MissingContextValueError`
- Mark step as failed
- Halt workflow execution

### 3. Parallel Step Execution

**Scenario**: Multi-HOD with `parallel: true`

**Handling**:
- All expanded steps created with same sequence number
- Workflow engine handles parallel execution
- Proceed only when ALL complete

---

## Testing

### Unit Tests

**File**: `tests/unit/services/workflow/strategies/test_dop_matrix_strategy.py`

```python
import pytest
from decimal import Decimal
from core_platform.services.workflow.strategies.dop_matrix_strategy import DoPMatrixStrategy
from core_platform.entities.workflow.steps.approval_chain import ApprovalChainConfig

@pytest.mark.asyncio
async def test_dop_matrix_5L_generates_vp():
    """Amount = 6L should generate only VP approval."""
    strategy = DoPMatrixStrategy()
    config = ApprovalChainConfig(
        strategy="dop_matrix",
        amount_path="cross_util.final_amount"
    )
    context = {
        "cross_util": {
            "final_amount": Decimal("600000")  # 6L
        }
    }

    steps = await strategy.resolve_steps(config, context, None)

    assert len(steps) == 1
    assert steps[0]["assignment"]["role_code"] == "VP"

@pytest.mark.asyncio
async def test_dop_matrix_15L_generates_vp_evp_dyceo():
    """Amount = 16L should generate VP, EVP, DyCEO."""
    strategy = DoPMatrixStrategy()
    config = ApprovalChainConfig(
        strategy="dop_matrix",
        amount_path="cross_util.final_amount"
    )
    context = {
        "cross_util": {
            "final_amount": Decimal("1600000")  # 16L
        }
    }

    steps = await strategy.resolve_steps(config, context, None)

    assert len(steps) == 3
    assert steps[0]["assignment"]["role_code"] == "VP"
    assert steps[1]["assignment"]["role_code"] == "EVP"
    assert steps[2]["assignment"]["role_code"] == "DyCEO"
```

---

## Implementation Checklist

- [ ] Create Pydantic models (ApprovalChainConfig, ApprovalChainStepConfig)
- [ ] Add constant STEP_TYPE_APPROVAL_CHAIN
- [ ] Update StepConfig union
- [ ] Create ApprovalChainStrategy interface
- [ ] Implement DoPMatrixStrategy
- [ ] Implement MultiHoDStrategy
- [ ] Create ApprovalChainStrategyResolver
- [ ] Implement ApprovalChainExecutor
- [ ] Integrate with StepExecutor
- [ ] Update workflow definition creation
- [ ] Update context population
- [ ] Write unit tests for strategies
- [ ] Write integration tests
- [ ] Update documentation

**Estimated effort**: 2-3 days for complete implementation and testing.
