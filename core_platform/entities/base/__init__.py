"""
Base Entities

Base classes for workflow entities and step groups.

NOTE: This module shadows core_platform.entities.base (the file), so we need
to import Base, BaseEntity, MinimalEntity from the parent module explicitly.
"""

# Import database base classes from parent module's base.py file
# We need to import these using the full path since this __init__.py shadows base.py
import importlib.util
import sys
from pathlib import Path

base_py_path = Path(__file__).parent.parent / "base.py"
spec = importlib.util.spec_from_file_location("entities_base_module", base_py_path)
if spec and spec.loader:
    entities_base_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entities_base_module)
    Base = entities_base_module.Base
    BaseEntity = entities_base_module.BaseEntity
    MinimalEntity = entities_base_module.MinimalEntity
else:
    raise ImportError("Failed to load base.py module")

# Import from this module (step groups and workflow entities)
from .base_step_group import BaseStepGroup
from .workflow_entity import WorkflowEntity

__all__ = ["Base", "BaseEntity", "MinimalEntity", "BaseStepGroup", "WorkflowEntity"]
