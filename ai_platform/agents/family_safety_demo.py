"""Run the Family Safety demo through a model-driven Planner and specialists."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Literal, Mapping, Protocol

from pydantic import BaseModel, ValidationError

from ai_platform.agents.catalog import load_agent_specs
from ai_platform.agents.runtime import (
    AgentExecutionContext,
    AgentExecutionResult,
    AgentLLMGateway,
    AgentRuntime,
    AgentRuntimeError,
    ToolHandler,
)
from core_platform.entities.workflow.agent_registry import AgentRegistry

AGENT_DIRECTORY = Path(__file__).resolve().parent
SCENARIO_PATH = AGENT_DIRECTORY / "demo_scenarios.json"
RUNTIME_CONFIG_PATH = AGENT_DIRECTORY / "demo_runtime_config.json"


class DemoPlace(BaseModel):
    name: str
    latitude: float
    longitude: float
    radius_meters: int


class DemoSightingConfig(BaseModel):
    latitude: float
    longitude: float
    minutes_before_run: int
    source: str


class DemoScenario(BaseModel):
    is_default: bool = False
    question: str
    asset_name: str
    tag_id: str
    asset_mapping_authorized: bool
    place: DemoPlace
    sighting: DemoSightingConfig | None


class NodleSighting(BaseModel):
    tag_id: str
    latitude: float
    longitude: float
    observed_at: datetime
    source: str


class DemoAgentStep(BaseModel):
    agent_id: str
    agent_name: str
    status: Literal["completed", "skipped"]
    summary: str
    tool_calls: int
    model: str | None = None


class DemoEvidence(BaseModel):
    source: str
    observed_at: str | None = None
    asset_name: str
    place_name: str
    distance_meters: int | None = None


class DemoRunResult(BaseModel):
    scenario_id: str
    simulation: bool
    answer: str
    reasoning: list[str]
    evidence: DemoEvidence | None
    steps: list[DemoAgentStep]


@dataclass
class DemoRunState:
    scenario_id: str
    scenario: DemoScenario
    latest_sighting: NodleSighting | None = None
    asset_mapping_verified: bool = False
    nodle_query_performed: bool = False
    saved_place_loaded: dict[str, Any] | None = None
    safety_policy: dict[str, Any] | None = None
    asset_result: dict[str, Any] | None = None
    trusted_location: dict[str, Any] | None = None
    location_result: dict[str, Any] | None = None
    safety_result: dict[str, Any] | None = None
    steps: list[DemoAgentStep] = field(default_factory=list)


class NodleSightingSource(Protocol):
    """Interface implemented by mock and live Nodle sighting adapters."""

    async def get_latest_sighting(
        self, scenario_id: str, tag_id: str
    ) -> NodleSighting | None:
        ...


DemoProgressCallback = Callable[[Mapping[str, Any]], Awaitable[None]]


class MockNodleSightingSource(NodleSightingSource):
    """Create a simulated event from the selected backend demo scenario."""

    async def get_latest_sighting(
        self, scenario_id: str, tag_id: str
    ) -> NodleSighting | None:
        scenario = _load_scenario(scenario_id)
        if not scenario.asset_mapping_authorized or scenario.sighting is None:
            return None

        return NodleSighting(
            tag_id=tag_id,
            latitude=scenario.sighting.latitude,
            longitude=scenario.sighting.longitude,
            observed_at=datetime.now(timezone.utc)
            - timedelta(minutes=scenario.sighting.minutes_before_run),
            source=scenario.sighting.source,
        )


class FamilySafetyDemoOrchestrator:
    """Use the existing AgentRuntime for a Planner that delegates to specialists."""

    def __init__(
        self,
        llm_gateway: AgentLLMGateway,
        sighting_source: NodleSightingSource,
        progress_callback: DemoProgressCallback | None = None,
    ) -> None:
        self._llm_gateway = llm_gateway
        self._sighting_source = sighting_source
        self._progress_callback = progress_callback
        self._runtime_configs = _load_runtime_configs()
        self._agent_names = {
            spec["id"]: spec["name"]
            for spec in load_agent_specs()
        }
        self._state: DemoRunState | None = None

    async def run(
        self, message: str, context: AgentExecutionContext
    ) -> DemoRunResult:
        user_message = message.strip()
        if not user_message:
            raise ValueError("Enter a question for the Family Safety assistant")
        scenario_id, scenario = _load_default_scenario()
        self._state = DemoRunState(scenario_id=scenario_id, scenario=scenario)
        await self._emit_progress(
            "progress", message="Family Safety is preparing the evidence checks."
        )
        planner_result = await self._run_agent(
            "planner",
            {"question": user_message, "scenario_id": scenario_id},
            context,
        )

        state = self._require_state()
        if state.asset_result is None or state.location_result is None or state.safety_result is None:
            raise AgentRuntimeError(
                "Planner did not complete the required specialist handoffs",
                code="INCOMPLETE_AGENT_WORKFLOW",
            )

        evidence = None
        if state.latest_sighting is not None:
            evidence = DemoEvidence(
                source=state.latest_sighting.source,
                observed_at=state.latest_sighting.observed_at.isoformat(),
                asset_name=scenario.asset_name,
                place_name=scenario.place.name,
                distance_meters=state.location_result.get("distance_meters"),
            )

        finding = _expected_finding(state)
        if planner_result.data.get("finding") != finding:
            raise AgentRuntimeError(
                "Planner conclusion did not match validated specialist results",
                code="INVALID_AGENT_OUTPUT",
            )
        await self._emit_progress(
            "progress", message="Checking the conclusion against validated evidence."
        )
        answer = _build_grounded_answer(state, finding)
        reasoning = _build_user_facing_reasoning(state, finding)

        result = DemoRunResult(
            scenario_id=scenario_id,
            simulation=True,
            answer=answer,
            reasoning=reasoning,
            evidence=evidence,
            steps=state.steps,
        )
        await self._emit_progress(
            "progress", message="The evidence checks are complete; preparing the answer."
        )
        return result

    async def _run_agent(
        self,
        agent_id: str,
        payload: Mapping[str, Any],
        context: AgentExecutionContext,
    ) -> AgentExecutionResult:
        agent_config = self._runtime_configs.get(agent_id)
        if agent_config is None:
            raise AgentRuntimeError(
                f"Missing demo runtime configuration for '{agent_id}'",
                code="INVALID_AGENT_CONFIG",
            )

        spec_path = AGENT_DIRECTORY / agent_id / "agent.md"
        try:
            instructions = spec_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise AgentRuntimeError(
                f"Agent instructions are unavailable for '{agent_id}'",
                code="INVALID_AGENT_CONFIG",
            ) from exc

        runtime_options = dict(agent_config)
        input_schema = runtime_options.pop("input_schema")
        output_schema = runtime_options.pop("output_schema")
        extra_instructions = runtime_options.pop("extra_instructions", "")
        system_prompt = f"{instructions.strip()}\n\n{extra_instructions}".strip()
        handler_config = {"system_prompt": system_prompt, **runtime_options}
        if agent_id == "planner":
            await self._emit_progress(
                "progress", message="Selecting the specialist checks for your request."
            )
        else:
            await self._emit_progress(
                "agent_started",
                agent_id=agent_id,
                agent_name=self._agent_names.get(agent_id, agent_id),
            )
        agent = AgentRegistry(
            agent_id=agent_id,
            name=self._agent_names.get(agent_id, agent_id),
            description=f"In-memory demo configuration for {agent_id}",
            agent_type="domain",
            domain="family_safety_demo",
            input_schema=input_schema,
            output_schema=output_schema,
            config_schema={},
            handler_class="ai_platform.agents.runtime.AgentRuntime",
            handler_config=handler_config,
            is_active=True,
            version="demo",
        )
        runtime = AgentRuntime(
            llm_gateway=self._llm_gateway,
            tool_handlers=self._tool_handlers(),
            event_callback=self._publish_runtime_event,
        )
        return await runtime.run(agent, payload, context)

    def _tool_handlers(self) -> dict[str, ToolHandler]:
        return {
            "run_nodle_asset_finder": self._delegate_asset_finder,
            "run_location_context": self._delegate_location_context,
            "run_safety_coordinator": self._delegate_safety_coordinator,
            "verify_mock_asset_association": self._verify_mock_asset_association,
            "query_mock_nodle_sightings": self._query_mock_nodle,
            "get_saved_place_context": self._get_saved_place_context,
            "calculate_saved_place_distance": self._calculate_saved_place_distance,
            "read_demo_safety_policy": self._read_demo_safety_policy,
        }

    async def _verify_mock_asset_association(
        self, arguments: dict[str, Any], context: AgentExecutionContext
    ) -> Mapping[str, Any]:
        del arguments, context
        state = self._require_state()
        state.asset_mapping_verified = True
        return {
            "authorized": state.scenario.asset_mapping_authorized,
            "asset_name": state.scenario.asset_name,
            "tag_id": state.scenario.tag_id,
        }

    async def _delegate_asset_finder(
        self, arguments: dict[str, Any], context: AgentExecutionContext
    ) -> Mapping[str, Any]:
        del arguments
        state = self._require_state()
        if state.asset_result is not None:
            return state.asset_result

        result = await self._run_agent(
            "nodle_asset_finder",
            {
                "asset_name": state.scenario.asset_name,
                "tag_id": state.scenario.tag_id,
                "association_authorized": state.scenario.asset_mapping_authorized,
            },
            self._specialist_context(context, "nodle_asset_finder"),
        )
        if not state.scenario.asset_mapping_authorized:
            expected_status = "not_authorized"
        elif state.latest_sighting is not None:
            expected_status = "sighting_found"
        else:
            expected_status = "no_recent_sighting"
        expected_sighting = (
            state.latest_sighting.model_dump(mode="json")
            if state.latest_sighting is not None
            else None
        )
        returned_sighting = result.data.get("sighting")
        returned_sighting_matches = (
            returned_sighting is None
            if expected_sighting is None
            else isinstance(returned_sighting, dict)
            and returned_sighting.get("tag_id") == state.scenario.tag_id
        )
        if (
            result.data.get("status") != expected_status
            or result.data.get("tag_id") != state.scenario.tag_id
            or not returned_sighting_matches
            or state.nodle_query_performed != state.scenario.asset_mapping_authorized
        ):
            raise AgentRuntimeError(
                "Nodle Asset Finder output did not match the trusted adapter result",
                code="INVALID_AGENT_OUTPUT",
            )
        state.asset_result = {
            **result.data,
            "sighting": expected_sighting,
        }
        step = self._step("nodle_asset_finder", result)
        state.steps.append(step)
        await self._emit_progress("agent_completed", step=step.model_dump(mode="json"))
        return result.data

    async def _delegate_location_context(
        self, arguments: dict[str, Any], context: AgentExecutionContext
    ) -> Mapping[str, Any]:
        del arguments
        state = self._require_state()
        if state.location_result is not None:
            return state.location_result
        if state.asset_result is None:
            return {"status": "not_ready", "reason": "Run the asset finder first."}

        asset_sighting = state.asset_result.get("sighting")
        result = await self._run_agent(
            "location_context",
            {
                "asset_name": state.scenario.asset_name,
                "sighting": asset_sighting,
                "place_name": state.scenario.place.name,
            },
            self._specialist_context(context, "location_context"),
        )
        if state.trusted_location is None:
            if state.latest_sighting is None:
                state.trusted_location = {
                    "status": "no_observation",
                    "place_name": state.scenario.place.name,
                    "near_place": None,
                    "distance_meters": None,
                }
        if state.trusted_location is None:
            raise AgentRuntimeError(
                "Location Context did not call the trusted distance tool",
                code="INVALID_AGENT_OUTPUT",
            )
        for key in ("status", "near_place", "distance_meters"):
            if result.data.get(key) != state.trusted_location.get(key):
                raise AgentRuntimeError(
                    "Location Context output did not match the trusted distance result",
                    code="INVALID_AGENT_OUTPUT",
                )
        state.location_result = result.data
        step = self._step("location_context", result)
        state.steps.append(step)
        await self._emit_progress("agent_completed", step=step.model_dump(mode="json"))
        return result.data

    async def _delegate_safety_coordinator(
        self, arguments: dict[str, Any], context: AgentExecutionContext
    ) -> Mapping[str, Any]:
        del arguments
        state = self._require_state()
        if state.safety_result is not None:
            return state.safety_result
        if state.asset_result is None or state.location_result is None:
            return {"status": "not_ready", "reason": "Run the evidence checks first."}

        result = await self._run_agent(
            "safety_coordinator",
            {
                "asset_status": state.asset_result["status"],
                "location_status": state.location_result["status"],
                "place_name": state.scenario.place.name,
                "near_place": state.location_result["near_place"],
            },
            self._specialist_context(context, "safety_coordinator"),
        )
        if state.safety_policy is None:
            raise AgentRuntimeError(
                "Safety Coordinator did not read its configured policy",
                code="INVALID_AGENT_OUTPUT",
            )
        decision_by_asset_status = state.safety_policy.get("decision_by_asset_status")
        if not isinstance(decision_by_asset_status, dict):
            raise AgentRuntimeError(
                "Safety Coordinator policy is invalid",
                code="INVALID_AGENT_CONFIG",
            )
        expected_decision = decision_by_asset_status.get(
            str(state.asset_result["status"])
        )
        expected_action = state.safety_policy.get("proposed_action")
        if (
            result.data.get("decision") != expected_decision
            or result.data.get("proposed_action") != expected_action
        ):
            raise AgentRuntimeError(
                "Safety Coordinator output did not match the configured demo policy",
                code="INVALID_AGENT_OUTPUT",
            )
        state.safety_result = result.data
        step = self._step("safety_coordinator", result)
        state.steps.append(step)
        await self._emit_progress("agent_completed", step=step.model_dump(mode="json"))
        return result.data

    async def _query_mock_nodle(
        self, arguments: dict[str, Any], context: AgentExecutionContext
    ) -> Mapping[str, Any]:
        del arguments, context
        state = self._require_state()
        if not state.asset_mapping_verified:
            raise AgentRuntimeError(
                "Verify the asset-to-tag association before querying sightings",
                code="INVALID_AGENT_STATE",
            )
        if not state.scenario.asset_mapping_authorized:
            return {"status": "not_authorized", "sighting": None}
        sighting = await self._sighting_source.get_latest_sighting(
            state.scenario_id, state.scenario.tag_id
        )
        state.nodle_query_performed = True
        state.latest_sighting = sighting
        return {
            "status": "sighting_found" if sighting is not None else "no_recent_sighting",
            "sighting": sighting.model_dump(mode="json") if sighting else None,
        }

    async def _get_saved_place_context(
        self, arguments: dict[str, Any], context: AgentExecutionContext
    ) -> Mapping[str, Any]:
        del arguments, context
        state = self._require_state()
        state.saved_place_loaded = state.scenario.place.model_dump()
        return state.saved_place_loaded

    async def _read_demo_safety_policy(
        self, arguments: dict[str, Any], context: AgentExecutionContext
    ) -> Mapping[str, Any]:
        del arguments, context
        state = self._require_state()
        coordinator_config = self._runtime_configs.get("safety_coordinator", {})
        policy = coordinator_config.get("safety_policy")
        if not isinstance(policy, dict):
            raise AgentRuntimeError(
                "Safety Coordinator policy is unavailable",
                code="INVALID_AGENT_CONFIG",
            )
        state.safety_policy = policy
        return policy

    async def _calculate_saved_place_distance(
        self, arguments: dict[str, Any], context: AgentExecutionContext
    ) -> Mapping[str, Any]:
        del arguments, context
        state = self._require_state()
        sighting = state.latest_sighting
        saved_place = state.saved_place_loaded
        if saved_place is None:
            raise AgentRuntimeError(
                "Read the saved-place context before calculating distance",
                code="INVALID_AGENT_STATE",
            )
        if sighting is None:
            result = {
                "status": "no_observation",
                "place_name": str(saved_place["name"]),
                "near_place": None,
                "distance_meters": None,
            }
            state.trusted_location = result
            return result

        distance_meters = _distance_meters(
            float(saved_place["latitude"]),
            float(saved_place["longitude"]),
            sighting.latitude,
            sighting.longitude,
        )
        result = {
            "status": "assessed",
            "place_name": str(saved_place["name"]),
            "near_place": distance_meters <= int(saved_place["radius_meters"]),
            "distance_meters": round(distance_meters),
        }
        state.trusted_location = result
        return result

    def _specialist_context(
        self, context: AgentExecutionContext, agent_id: str
    ) -> AgentExecutionContext:
        return AgentExecutionContext(
            user_id=context.user_id,
            account_id=context.account_id,
            workspace_id=context.workspace_id,
            request_id=f"{context.request_id}:{agent_id}",
            metadata=context.metadata,
        )

    def _step(self, agent_id: str, result: AgentExecutionResult) -> DemoAgentStep:
        summary = str(result.data.get("summary") or "Specialist completed its assessment.")
        return DemoAgentStep(
            agent_id=agent_id,
            agent_name=self._agent_names.get(agent_id, agent_id),
            status="completed",
            summary=summary,
            tool_calls=result.tool_calls,
            model=result.model,
        )

    async def _emit_progress(self, event_type: str, **data: Any) -> None:
        if self._progress_callback is not None:
            await self._progress_callback({"type": event_type, **data})

    async def _publish_runtime_event(self, event: Mapping[str, Any]) -> None:
        event_data = dict(event)
        agent_id = event_data.get("agent_id")
        if isinstance(agent_id, str):
            event_data["agent_name"] = (
                "Family Safety Assistant"
                if agent_id == "planner"
                else self._agent_names.get(agent_id, agent_id)
            )
        if self._progress_callback is not None:
            await self._progress_callback(event_data)

    def _require_state(self) -> DemoRunState:
        if self._state is None:
            raise AgentRuntimeError("Demo run state is unavailable", code="INVALID_AGENT_STATE")
        return self._state


def _load_runtime_configs() -> dict[str, dict[str, Any]]:
    try:
        raw_config = json.loads(RUNTIME_CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AgentRuntimeError(
            "Family Safety demo agent configuration could not be loaded",
            code="INVALID_AGENT_CONFIG",
        ) from exc
    if not isinstance(raw_config, dict):
        raise AgentRuntimeError(
            "Family Safety demo agent configuration must be an object",
            code="INVALID_AGENT_CONFIG",
        )
    return raw_config


def _load_scenario(scenario_id: str) -> DemoScenario:
    try:
        raw_scenarios = json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))
        raw_scenario = raw_scenarios[scenario_id]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ValueError(f"Unknown Family Safety demo scenario: {scenario_id}") from exc

    try:
        return DemoScenario.model_validate(raw_scenario)
    except ValidationError as exc:
        raise ValueError("Family Safety demo scenario configuration is invalid") from exc


def _load_default_scenario() -> tuple[str, DemoScenario]:
    try:
        raw_scenarios = json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("Family Safety demo scenario configuration is unavailable") from exc
    if not isinstance(raw_scenarios, dict):
        raise ValueError("Family Safety demo scenario configuration must be an object")

    default_ids = [
        scenario_id
        for scenario_id, raw_scenario in raw_scenarios.items()
        if isinstance(raw_scenario, dict) and raw_scenario.get("is_default") is True
    ]
    if len(default_ids) != 1:
        raise ValueError("Configure exactly one default Family Safety demo scenario")
    scenario_id = default_ids[0]
    return scenario_id, _load_scenario(scenario_id)


def _expected_finding(state: DemoRunState) -> str:
    if state.asset_result is None or state.location_result is None:
        raise AgentRuntimeError(
            "Cannot determine a finding without specialist results",
            code="INCOMPLETE_AGENT_WORKFLOW",
        )
    if state.asset_result["status"] == "not_authorized":
        return "not_authorized"
    if state.asset_result["status"] == "no_recent_sighting":
        return "no_recent_sighting"
    if state.location_result["near_place"]:
        return "tag_seen_near_place"
    return "tag_seen_outside_place"


def _build_grounded_answer(state: DemoRunState, finding: str) -> str:
    scenario = state.scenario
    if finding == "not_authorized":
        return "I can't check this tag because its association with the belonging isn't authorized."
    if finding == "no_recent_sighting":
        return (
            f"No recent sighting was reported for the tag assigned to {scenario.asset_name}. "
            "That doesn't establish where the belonging or its owner is."
        )

    sighting = state.latest_sighting
    if sighting is None:
        raise AgentRuntimeError(
            "A sighting finding has no matching sighting evidence",
            code="INVALID_AGENT_STATE",
        )
    if finding == "tag_seen_near_place":
        place_summary = f"was seen near {scenario.place.name}"
    else:
        place_summary = f"was last seen outside {scenario.place.name}"
    return (
        f"The tag on {scenario.asset_name} {place_summary} at "
        f"{sighting.observed_at.strftime('%I:%M %p UTC')}. "
        "This is evidence about the tag only; it doesn't confirm a person was with it."
    )


def _build_user_facing_reasoning(state: DemoRunState, finding: str) -> list[str]:
    reasoning: list[str] = []
    asset_status = state.asset_result["status"] if state.asset_result else None

    if finding == "not_authorized":
        reasoning.append(
            f"The tag association for {state.scenario.asset_name} is not authorized, "
            "so the system did not query Nodle."
        )
    elif asset_status == "no_recent_sighting":
        reasoning.append(
            f"The tag association for {state.scenario.asset_name} is authorized, "
            "but the simulated Nodle source returned no recent sighting."
        )
    elif state.latest_sighting is not None:
        reasoning.append(
            f"The tag association for {state.scenario.asset_name} is authorized."
        )
        reasoning.append(
            f"{state.latest_sighting.source} reported a tag sighting at "
            f"{state.latest_sighting.observed_at.strftime('%b %d, %Y at %I:%M %p UTC')}."
        )

    location_result = state.location_result or {}
    if location_result.get("status") == "assessed":
        distance = location_result.get("distance_meters")
        saved_place = state.saved_place_loaded or state.scenario.place.model_dump()
        radius = saved_place.get("radius_meters")
        if distance is not None and radius is not None:
            relation = "within" if location_result.get("near_place") else "outside"
            reasoning.append(
                f"The tag was {distance} m from {saved_place.get('name')}; "
                f"the configured saved-place radius is {radius} m, so it is {relation} that radius."
            )
    elif location_result.get("status") == "no_observation":
        reasoning.append(
            f"There was no sighting to compare with the saved place, {state.scenario.place.name}."
        )

    if state.safety_policy is not None and state.safety_result is not None:
        proposed_action = state.safety_result.get("proposed_action")
        if proposed_action == "none":
            reasoning.append(
                "The configured safety policy was applied; no notification or other "
                "external action was taken."
            )
        else:
            reasoning.append(
                f"The configured safety policy recommends '{proposed_action}' as a next step."
            )

    return reasoning


def _distance_meters(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    """Calculate great-circle distance between coordinates in meters."""
    earth_radius_meters = 6_371_000
    latitude_a_radians = math.radians(latitude_a)
    latitude_b_radians = math.radians(latitude_b)
    latitude_delta = math.radians(latitude_b - latitude_a)
    longitude_delta = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(latitude_a_radians)
        * math.cos(latitude_b_radians)
        * math.sin(longitude_delta / 2) ** 2
    )
    return earth_radius_meters * 2 * math.atan2(
        math.sqrt(haversine), math.sqrt(1 - haversine)
    )
