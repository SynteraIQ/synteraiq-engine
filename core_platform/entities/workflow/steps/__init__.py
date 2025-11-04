"""
Workflow Step Types - Type-Safe Step Configurations

Provides Pydantic-validated step types for workflow definitions.
Entity-agnostic, works across all playbooks.

Usage:
    from core_platform.entities.workflow.steps import (
        TriggerStepConfig,
        ApprovalStepConfig,
        parse_step_config
    )

    # Create typed step
    trigger = TriggerStepConfig(
        entity_type="CapExProposal",
        entity_number="CAPEX-2025-001",
        initiator_name="Roja Rani",
        ...
    )

    # Or parse from dict
    step_dict = {"type": "trigger", ...}
    typed_step = parse_step_config(step_dict)
"""

from typing import Dict, Type, Union, List
from pydantic import ValidationError

# Assignment types
from .assignment_types import (
    AssignmentType,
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


def parse_step_config(step_dict: dict) -> BaseStepConfig:
    """
    Parse a step dict into appropriate typed config.

    Uses registry to determine correct class based on 'type' field.

    Args:
        step_dict: Step configuration dict

    Returns:
        Typed step config (TriggerStepConfig, ApprovalStepConfig, etc.)

    Raises:
        ValueError: If step type is unknown
        ValidationError: If step config is invalid

    Examples:
        >>> step_dict = {"type": "trigger", "entity_type": "CapExProposal", ...}
        >>> typed_step = parse_step_config(step_dict)
        >>> isinstance(typed_step, TriggerStepConfig)
        True
    """
    step_type = step_dict.get("type")

    if not step_type:
        raise ValueError("Step config missing 'type' field")

    if step_type not in STEP_TYPE_REGISTRY:
        raise ValueError(
            f"Unknown step type: '{step_type}'. "
            f"Valid types: {list(STEP_TYPE_REGISTRY.keys())}"
        )

    step_class = STEP_TYPE_REGISTRY[step_type]

    try:
        return step_class(**step_dict)
    except ValidationError as e:
        raise ValidationError(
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


def validate_workflow_definition(definition: dict) -> List[BaseStepConfig]:
    """
    Validate entire workflow definition.

    Extracts steps from step_groups and validates each one.

    Args:
        definition: Workflow definition dict with step_groups

    Returns:
        List of all validated, typed step configs

    Raises:
        ValueError: If workflow structure or any step is invalid
    """
    if 'step_groups' not in definition:
        raise ValueError("Workflow definition missing 'step_groups'")

    all_steps = []

    for group_idx, group in enumerate(definition['step_groups']):
        if 'steps' not in group:
            raise ValueError(f"Step group {group_idx} missing 'steps'")

        group_steps = validate_workflow_steps(group['steps'])
        all_steps.extend(group_steps)

    return all_steps


# ============================================================================
# Exports
# ============================================================================

__all__ = [
    # Assignment types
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

    # Parsing & validation
    "parse_step_config",
    "validate_workflow_steps",
    "validate_workflow_definition",
]

