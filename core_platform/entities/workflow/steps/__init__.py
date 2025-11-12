"""
Workflow Step Types - Type-Safe Step Configurations

Provides Pydantic-validated step types for workflow definitions.
Entity-agnostic, works across all playbooks.

ARCHITECTURE (Following n8n Pattern):
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
- JSON/Dict as source of truth (storage, transmission)
- Pydantic for creation + validation (development time)
- NO conversion when reading (fast dict operations)

RECOMMENDED USAGE:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Creating Steps (Resolution Service):
    from core_platform.entities.workflow.steps import TriggerStepConfig

    # Create with Pydantic (validation + IDE support)
    trigger = TriggerStepConfig(
        entity_type="CapExProposal",
        entity_number="CAPEX-2025-001",
        initiator_name="Roja Rani",
        assigned_to_users=[proposal.submitted_by],
        ...
    )

    # Convert to dict for JSON storage
    step_dict = trigger.dict()  # Pydantic → dict
    steps.append(step_dict)

Reading Steps (Submission Service):
    # Read from DB (already dicts)
    workflow_steps = workflow_def.definition['items'][0]['steps']  # Assuming first item is a StepGroup

    # Use dicts directly (NO parse_step_config)
    for step in workflow_steps:
        if step['type'] == 'trigger':
            assigned_to = step['assigned_to_users']  # Fast dict access
        elif step['type'] == 'approval':
            if step['assigned_to_type'] == 'business_role':
                role = step['assigned_to_business_role']

Validation (Optional - Testing/Debugging):
    # Only use parse_step_config for validation
    try:
        typed_step = parse_step_config(step_dict)  # Validates structure
    except ValidationError as e:
        logger.error(f"Invalid step: {e}")
"""

from typing import Dict, Type, Union, List
from pydantic import ValidationError

# Assignment types (polymorphic)
from .assignment_types import (
    # Polymorphic models
    Assignment,
    UserAssignment,
    RoleAssignment,
    BusinessRoleAssignment,
    DynamicAssignment,
    NoAssignment,
    # Legacy enum
    AssignmentType,
    # Resolution utilities
    AssignmentResolutionContext,
    resolve_assignment
)

# Base class
from .base_step import BaseStepConfig

# Concrete step types
from .trigger_step import TriggerStepConfig
from .approval_step import ApprovalStepConfig
from .automation_step import AutomationStepConfig
from .conditional_step import ConditionalStepConfig


# ============================================================================
# Step Type Registry
# ============================================================================

STEP_TYPE_REGISTRY: Dict[str, Type[BaseStepConfig]] = {
    "trigger": TriggerStepConfig,
    "approval": ApprovalStepConfig,
    "automation": AutomationStepConfig,
    "conditional": ConditionalStepConfig,
}
"""
Registry mapping step type string to Pydantic class.

Extensible: Playbooks can register custom step types.
"""


def register_step_type(type_name: str, step_class: Type[BaseStepConfig]) -> None:
    """
    Register a custom step type.

    Args:
        type_name: Step type identifier
        step_class: Pydantic model class (must inherit from BaseStepConfig)

    Raises:
        TypeError: If step_class doesn't inherit from BaseStepConfig
    """
    if not issubclass(step_class, BaseStepConfig):
        raise TypeError(f"{step_class} must inherit from BaseStepConfig")

    STEP_TYPE_REGISTRY[type_name] = step_class


def parse_step_config(config: dict) -> BaseStepConfig:
    """
    Deserialize step config from JSON to typed Pydantic model.

    CENTRALIZED DESERIALIZATION - used by step_run.get_config()!

    Supports TWO formats:
    1. Wrapped: {'type': 'approval', 'data': {...}}  (storage format)
    2. Direct: {'type': 'approval', ...}              (legacy format)

    Usage:
        # From step_run entity:
        config = step_run.get_config()  # Calls this internally

        # Or directly:
        from core_platform.entities.workflow.steps import parse_step_config
        config = parse_step_config(step_dict)

        # Type-safe access:
        if isinstance(config, ApprovalStepConfig):
            print(config.assignment.role_code)  # ✅ Type-safe!

    Args:
        config: Step configuration dict (either wrapped or direct)

    Returns:
        Typed Pydantic model (ApprovalStepConfig, TriggerStepConfig, etc.)

    Raises:
        ValueError: If step type is unknown or config is invalid
    """
    # Handle wrapped format: {'type': 'approval', 'data': {...}}
    if 'type' in config and 'data' in config and isinstance(config['data'], dict):
        step_type = config['type']
        step_data = config['data']
    else:
        # Direct format: {'type': 'approval', ...}
        step_type = config.get('type')
        step_data = config

    if not step_type:
        raise ValueError(
            f"Step config missing 'type' field. "
            f"Config keys: {list(config.keys())}"
        )

    if step_type not in STEP_TYPE_REGISTRY:
        raise ValueError(
            f"Unknown step type: '{step_type}'. "
            f"Valid types: {list(STEP_TYPE_REGISTRY.keys())}"
        )

    step_class = STEP_TYPE_REGISTRY[step_type]

    try:
        return step_class.parse_obj(step_data)
    except ValidationError as e:
        raise ValueError(
            f"Invalid configuration for step type '{step_type}': {e}"
        )


def validate_workflow_steps(step_dicts: List[dict]) -> List[BaseStepConfig]:
    """
    Validate all steps in a workflow.

    Args:
        step_dicts: List of step configuration dicts

    Returns:
        List of validated, typed step configs

    Raises:
        ValueError: If any step is invalid
    """
    validated_steps = []

    for idx, step_dict in enumerate(step_dicts):
        try:
            typed_step = parse_step_config(step_dict)
            validated_steps.append(typed_step)
        except (ValueError, ValidationError) as e:
            raise ValueError(
                f"Step {idx} ('{step_dict.get('name', 'unknown')}') validation failed: {e}"
            )

    return validated_steps


def create_step_dict(step_config: BaseStepConfig) -> dict:
    """
    Create a validated step dict from Pydantic config.

    RECOMMENDED for creating steps (Resolution Service).

    Usage:
        trigger = TriggerStepConfig(...)
        step_dict = create_step_dict(trigger)  # Validated dict
        steps.append(step_dict)

    This is just an alias for .dict() but makes code clearer.

    Args:
        step_config: Typed step config (Pydantic)

    Returns:
        Dict ready for JSON serialization
    """
    return step_config.dict()


def validate_workflow_definition(definition: dict) -> List[BaseStepConfig]:
    """
    Validate entire workflow definition.

    Extracts steps from items (Steps or StepGroups) and validates each one.

    Args:
        definition: Workflow definition dict with items

    Returns:
        List of all validated, typed step configs

    Raises:
        ValueError: If workflow structure or any step is invalid
    """
    if 'items' not in definition:
        raise ValueError("Workflow definition missing 'items'")

    all_steps = []

    for item_idx, item in enumerate(definition['items']):
        # Check if item is a StepGroup (has nested 'steps')
        if 'steps' in item and isinstance(item['steps'], list):
            # It's a StepGroup
            group_steps = validate_workflow_steps(item['steps'])
            all_steps.extend(group_steps)
        else:
            # It's a direct Step
            step_config = validate_workflow_steps([item])
            all_steps.extend(step_config)

    return all_steps


# ============================================================================
# Exports
# ============================================================================

__all__ = [
    # Polymorphic Assignment Models (NEW!)
    "Assignment",
    "UserAssignment",
    "RoleAssignment",
    "BusinessRoleAssignment",
    "DynamicAssignment",
    "NoAssignment",

    # Legacy Assignment Types (Backward Compatibility)
    "AssignmentType",
    "AssignmentResolutionContext",
    "resolve_assignment",

    # Base class
    "BaseStepConfig",

    # Step types
    "TriggerStepConfig",
    "ApprovalStepConfig",
    "AutomationStepConfig",
    "ConditionalStepConfig",

    # Registry
    "STEP_TYPE_REGISTRY",
    "register_step_type",

    # Creation (RECOMMENDED)
    "create_step_dict",

    # Validation (OPTIONAL)
    "parse_step_config",
    "validate_workflow_steps",
    "validate_workflow_definition",
]

