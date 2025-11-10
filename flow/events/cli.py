"""
Developer CLI for inspecting and validating workflow events.

Usage:
    python -m flow.events.cli list
    python -m flow.events.cli show proposal.submitted --json
    python -m flow.events.cli emit proposal.submitted -p '{"proposal_id": "..."}'
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import typer

from flow.events.base import EventContext, EventEnvelope, EventValidationError
from flow.events.registry import event_registry

app = typer.Typer(help="Workflow event developer tooling.")


def _load_payload(payload: Optional[str], payload_file: Optional[Path]) -> Dict[str, Any]:
    if payload and payload_file:
        raise typer.BadParameter("Provide either --payload or --payload-file, not both.")

    if payload_file:
        try:
            data = payload_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise typer.BadParameter(f"Failed to read payload file: {exc}") from exc
        payload = data

    if not payload:
        return {}

    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"Payload is not valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise typer.BadParameter("Payload JSON must be an object.")
    return parsed


def _dump_json(data: Any, pretty: bool) -> str:
    if pretty:
        return json.dumps(data, indent=2, sort_keys=True, default=str)
    return json.dumps(data, separators=(",", ":"), default=str)


@app.command("list")
def list_events(json_output: bool = typer.Option(False, "--json", help="Return JSON array instead of text.")) -> None:
    """
    List all registered events in the system.
    """
    registry = event_registry
    events = sorted(registry.list_events())
    if json_output:
        typer.echo(_dump_json(events, pretty=True))
        return
    if not events:
        typer.echo("No events registered.")
        raise typer.Exit(code=0)

    for name in events:
        typer.echo(name)


@app.command("show")
def show_event(
    event_name: str,
    json_output: bool = typer.Option(False, "--json", help="Emit metadata as JSON."),
) -> None:
    """
    Display metadata and schema details for a specific event.
    """
    registry = event_registry
    if not registry.is_registered(event_name):
        typer.secho(f"Event '{event_name}' not found.", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1)

    metadata = registry.get_event_metadata(event_name)
    payload_schema = metadata.payload_schema or {}

    details = {
        "name": metadata.name,
        "description": metadata.description,
        "event_type": metadata.event_type.value,
        "category": metadata.category.value,
        "version": metadata.version,
        "author": metadata.author,
        "signal_name": metadata.signal_name,
        "tenant_scoped": metadata.tenant_scoped,
        "requires_correlation_id": metadata.requires_correlation_id,
        "requires_trace_id": metadata.requires_trace_id,
        "required_context_keys": sorted(metadata.required_context_keys),
        "optional_context_keys": sorted(metadata.optional_context_keys),
        "tags": sorted(metadata.tags),
        "payload_schema": payload_schema,
    }

    if json_output:
        typer.echo(_dump_json(details, pretty=True))
        return

    typer.echo(f"Name:            {details['name']}")
    typer.echo(f"Description:     {details['description']}")
    typer.echo(f"Type:            {details['event_type']}")
    typer.echo(f"Category:        {details['category']}")
    typer.echo(f"Version:         {details['version']}")
    typer.echo(f"Signal:          {details['signal_name']}")
    typer.echo(f"Tenant Scoped:   {details['tenant_scoped']}")
    typer.echo(f"Correlation ID:  {details['requires_correlation_id']}")
    typer.echo(f"Trace ID:        {details['requires_trace_id']}")
    typer.echo(f"Tags:            {', '.join(details['tags']) or '-'}")
    typer.echo(f"Required Context:{', '.join(details['required_context_keys']) or '-'}")
    typer.echo(f"Optional Context:{', '.join(details['optional_context_keys']) or '-'}")
    typer.echo("Payload Schema:")
    typer.echo(_dump_json(payload_schema, pretty=True))


@app.command("emit")
def emit_event(
    event_name: str,
    payload: Optional[str] = typer.Option(None, "--payload", "-p", help="JSON string payload."),
    payload_file: Optional[Path] = typer.Option(
        None,
        "--payload-file",
        "-f",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Path to JSON payload file.",
    ),
    tenant_id: Optional[str] = typer.Option(None, "--tenant-id", help="Tenant/account identifier."),
    correlation_id: Optional[str] = typer.Option(None, "--correlation-id", help="Correlation identifier."),
    causation_id: Optional[str] = typer.Option(None, "--causation-id", help="Originating event identifier."),
    triggered_by: Optional[str] = typer.Option(None, "--triggered-by", help="Actor/system emitting the event."),
    trace_id: Optional[str] = typer.Option(None, "--trace-id", help="Tracing identifier."),
    priority: int = typer.Option(0, "--priority", help="Dispatch priority (lower numbers first)."),
    source: Optional[str] = typer.Option("cli", "--source", help="Source identifier stored with the event."),
    dry_run: bool = typer.Option(True, "--dry-run/--execute", help="Execute emit after validation."),
    json_output: bool = typer.Option(False, "--json", help="Return envelope as JSON."),
) -> None:
    """
    Validate an event payload and optionally emit it.

    The default behavior is a dry run that only validates and prints the envelope.
    """
    registry = event_registry
    if not registry.is_registered(event_name):
        typer.secho(f"Event '{event_name}' not found.", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1)

    event_cls = registry.get_event_class(event_name)
    payload_dict = _load_payload(payload, payload_file)

    context = EventContext(
        tenant_id=tenant_id,
        correlation_id=correlation_id,
        causation_id=causation_id,
        triggered_by=triggered_by,
        trace_id=trace_id,
    )

    try:
        envelope: EventEnvelope = event_cls.build_envelope(payload_dict, context)
    except (EventValidationError, ValueError) as exc:
        typer.secho(str(exc), err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1)

    if dry_run:
        typer.echo(_dump_json(envelope.model_dump(), pretty=True))
        raise typer.Exit(code=0)

    # Import lazily to avoid Temporal dependency for dry runs.
    from flow.events.emitter import emit_event as temporal_emit_event  # pylint: disable=import-outside-toplevel

    try:
        import asyncio

        event_id = asyncio.run(
            temporal_emit_event(
                event_name,
                payload_dict,
                context=context,
                priority=priority,
                source=source,
                target_workflow_id=None,
                target_workflow_type=None,
            )
        )
    except Exception as exc:  # pylint: disable=broad-except
        typer.secho(f"Failed to emit event: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1)

    if json_output:
        typer.echo(
            _dump_json(
                {
                    "event_id": str(event_id),
                    "envelope": envelope.model_dump(),
                },
                pretty=True,
            )
        )
    else:
        typer.echo(f"Event '{event_name}' persisted with id {event_id}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
