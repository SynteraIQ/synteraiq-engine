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

    def match_intent(self, message: str) -> Optional[Dict[str, Any]]:
        """
        Optionally map a free-form message to a tool payload.

        Returns a dictionary payload when the message should invoke this tool,
        otherwise None.
        """
        return None

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        """Optionally format the tool result into a user-facing string."""
        return None
