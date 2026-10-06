"""Contracts for the Family Safety mock-sighting demo workflow."""

from typing import Literal

from pydantic import BaseModel, Field


class FamilySafetyDemoRunRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class FamilySafetyAgentStep(BaseModel):
    agent_id: str
    agent_name: str
    status: Literal["completed", "skipped"]
    summary: str
    tool_calls: int
    model: str | None = None


class FamilySafetyDemoEvidence(BaseModel):
    source: str
    observed_at: str | None = None
    asset_name: str
    place_name: str
    distance_meters: int | None = None


class FamilySafetyDemoRunResponse(BaseModel):
    scenario_id: str
    simulation: bool
    answer: str
    reasoning: list[str]
    evidence: FamilySafetyDemoEvidence | None
    steps: list[FamilySafetyAgentStep]
