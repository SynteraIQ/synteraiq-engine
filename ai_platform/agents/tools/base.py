"""
Shared tool interfaces for SynteraIQ agents.

Tools provide a thin, typed layer over domain services so that agents can
invoke business capabilities in a controlled, auditable manner.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, Sequence, Type, TypeVar
from uuid import UUID

from pydantic import BaseModel, Field

# Standard Module Types (from current_module)
CAPEX_MODULES = {"aop", "proposal", "budget", "approval"}
PLATFORM_MODULES = {"user", "role", "department", "audit", "workspace"}

# Module Type → Entity Type Mapping
MODULE_TO_ENTITY_TYPE = {
    "aop": "aop_project",
    "proposal": "proposal",
    "budget": "budget",
    "approval": "approval",
    "user": "user",
    "role": "role",
    "department": "department",
    "audit": "audit",
    "workspace": "workspace",
}


class ToolExecutionError(RuntimeError):
    """Raised when a tool cannot execute successfully."""

    def __init__(self, message: str, *, code: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.code = code or "TOOL_EXECUTION_ERROR"
        self.details = details or {}


class ToolInput(BaseModel):
    """Base class for tool input payloads."""


class ToolOutput(BaseModel):
    """Base class for tool response payloads."""

    # Optional field for applied filters (for UI feedback)
    applied_filters: Optional[Dict[str, Any]] = Field(default=None, description="Filters applied to this result")


class ToolContext(BaseModel):
    """
    Context provided to every tool invocation.

    Carries authenticated user information and tenancy scope so that the tool
    can enforce authorization and invoke domain services safely.
    """

    user_id: UUID = Field(..., description="Authenticated user initiating the tool call")
    account_id: UUID = Field(..., description="Account scope for the tool invocation")
    workspace_id: Optional[UUID] = Field(default=None, description="Workspace scope if applicable")
    playbook_id: Optional[UUID] = Field(default=None, description="Playbook scope for the agent interaction")
    request_id: Optional[str] = Field(default=None, description="Correlation identifier for tracing")
    locale: Optional[str] = Field(default=None, description="Preferred locale for formatting, if available")
    row_context: Optional[Dict[str, Any]] = Field(default=None, description="Scoped row context (e.g., proposal) for follow-ups")

    class Config:
        frozen = True


InputT = TypeVar("InputT", bound=ToolInput)
OutputT = TypeVar("OutputT", bound=ToolOutput)


class BaseTool(ABC):
    """
    Abstract base class for agent tools.

    Concrete tools should define:
      - `name`: unique identifier
      - `description`: human readable description for prompts/UI
      - `required_permissions`: list of permission keys required to run
      - `input_model`: pydantic model describing accepted payload
      - `output_model`: pydantic model describing returned payload
    """

    name: str
    description: str
    required_permissions: Sequence[str] = ()
    input_model: Type[InputT]
    output_model: Type[OutputT]

    @abstractmethod
    async def run(self, payload: InputT, context: ToolContext) -> OutputT:
        """Execute the tool and return structured output."""

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Optionally format the tool result into a user-facing string."""
        return None

    # DEPRECATED: Filter extraction is no longer used.
    # The LLM directly sets tool parameters via function calling.
    # This method is kept for backward compatibility but should not be called.
    async def extract_filters(self, message: str, context: ToolContext) -> Dict[str, Any]:
        """
        DEPRECATED: Filter extraction is no longer used.

        The tool selector uses LLM function calling to directly extract parameters
        from the user's message. Tools should rely on their input_model schema
        and description to guide the LLM, not filter extraction.

        This method is kept for backward compatibility but returns empty dict.
        """
        import logging
        logging.getLogger(__name__).debug(
            f"extract_filters called for {self.name} but is deprecated - LLM sets parameters directly"
        )
        return {}

    def _get_module_type(self, context: Optional[ToolContext]) -> Optional[str]:
        """
        Extract standardized module type from context.

        Args:
            context: Optional tool context

        Returns:
            Module type string (e.g., "aop", "proposal", "user") or None
        """
        if context and context.row_context:
            return context.row_context.get("current_module")
        return None

    def _is_module_type(self, context: Optional[ToolContext], module_type: str) -> bool:
        """
        Check if context matches specific module type.

        Args:
            context: Optional tool context
            module_type: Module type to check (e.g., "aop", "proposal")

        Returns:
            True if context matches the module type, False otherwise
        """
        return self._get_module_type(context) == module_type

    def _get_entity_type(self) -> Optional[str]:
        """
        Infer entity type from tool name.

        Override in subclasses for custom entity types.
        """
        name_lower = self.name.lower()

        # Map tool names to entity types
        if "user" in name_lower:
            return "users"
        elif "role" in name_lower:
            return "roles"
        elif "department" in name_lower:
            return "departments"
        elif "audit" in name_lower:
            return "audit"
        elif "proposal" in name_lower:
            return "proposals"
        elif "approval" in name_lower:
            return "approvals"
        elif "budget" in name_lower:
            return "budgets"
        elif "project" in name_lower:
            return "projects"

        return None
