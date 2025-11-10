from __future__ import annotations

import pytest

from pydantic import BaseModel

from flow.events.base import (
    BaseEvent,
    EventContext,
    EventEnvelope,
    EventValidationError,
)


class SampleEvent(BaseEvent):
    event_name = "sample.event"

    class Payload(BaseModel):
        required_str: str
        optional_int: int | None = None


def test_build_envelope_returns_expected_structure() -> None:
    payload = {"required_str": "value", "optional_int": 10}
    context = EventContext(tenant_id="tenant", correlation_id="corr")

    envelope: EventEnvelope = SampleEvent.build_envelope(payload, context)

    assert envelope.event_name == "sample.event"
    assert envelope.payload == payload
    assert envelope.context.tenant_id == "tenant"


def test_build_envelope_requires_context_fields() -> None:
    payload = {"required_str": "value"}
    with pytest.raises(ValueError) as exc:
        SampleEvent.build_envelope(payload, {"tenant_id": "tenant"})
    assert "correlation_id" in str(exc.value)


def test_build_envelope_raises_validation_error_for_payload() -> None:
    with pytest.raises(EventValidationError):
        SampleEvent.build_envelope({}, {"tenant_id": "tenant", "correlation_id": "corr"})

