"""Response contracts for the read-only agent specification catalog."""

from typing import Literal

from pydantic import BaseModel


class AgentCatalogItem(BaseModel):
    id: str
    name: str
    kind: Literal["planner", "specialist"]
    purpose: str
    inputs: list[str]
    loop_steps: list[str]
    boundaries: list[str]
    output: str


class AgentCatalogResponse(BaseModel):
    success: bool
    data: list[AgentCatalogItem]
