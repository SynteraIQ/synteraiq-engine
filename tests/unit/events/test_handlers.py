from __future__ import annotations

import asyncio

from flow.events.handlers import event_handler, handler_registry


def setup_function() -> None:
    handler_registry.reset()


def teardown_function() -> None:
    handler_registry.reset()


def test_event_handler_registers_metadata() -> None:
    @event_handler("proposal.submitted", max_concurrency=2, priority=10, timeout_seconds=5.0)
    async def handle_event(event, envelope):
        await asyncio.sleep(0)

    definitions = handler_registry.get("proposal.submitted")
    assert len(definitions) == 1
    definition = definitions[0]
    assert definition.priority == 10
    assert definition.max_concurrency == 2
    assert definition.timeout_seconds == 5.0
    assert definition.name == "handle_event"

