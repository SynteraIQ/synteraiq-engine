"""
Event Emitter - Broadcast events to all running workflows.

This module provides functionality to broadcast events to all running
Temporal workflows. Events are validated against registered schemas
and sent as signals to workflows.
"""
import logging
from typing import Dict, Any, Optional, List
from temporalio.client import Client

from flow.events.registry import event_registry
from flow.events.base import EventNotFoundError

logger = logging.getLogger(__name__)


async def broadcast_event(
    event_name: str,
    payload: Dict[str, Any],
    client: Optional[Client] = None,
    workflow_type: Optional[str] = None
) -> Dict[str, Any]:
    """
    Broadcast an event to all running workflows.
    
    This function:
    1. Validates the event exists and payload matches schema
    2. Finds all running workflows (optionally filtered by type)
    3. Sends signal to each workflow with the event data
    
    Args:
        event_name: Name of the registered event
        payload: Event payload data
        client: Optional Temporal client (will be created if not provided)
        workflow_type: Optional workflow type filter
        
    Returns:
        Dictionary with broadcast results:
            - event_name: Name of the event
            - validated: Whether payload was validated
            - workflows_found: Number of running workflows found
            - signals_sent: Number of successful signals
            - errors: List of any errors encountered
    
    Example:
        result = await broadcast_event(
            "payment_received",
            {"payment_id": "123", "amount": 100.0}
        )
        print(f"Signaled {result['signals_sent']} workflows")
    """
    logger.info(f"Broadcasting event '{event_name}'")
    
    result = {
        "event_name": event_name,
        "validated": False,
        "workflows_found": 0,
        "signals_sent": 0,
        "errors": []
    }
    
    # Step 1: Validate event exists and get metadata
    try:
        if not event_registry.is_registered(event_name):
            error = f"Event '{event_name}' not registered"
            logger.error(error)
            result["errors"].append(error)
            return result
        
        event_metadata = event_registry.get_event_metadata(event_name)
        signal_name = event_metadata.signal_name or event_name
        
        # Validate payload
        validation_error = event_registry.validate_event_payload(event_name, payload)
        if validation_error:
            logger.error(f"Payload validation failed: {validation_error}")
            result["errors"].append(validation_error)
            return result
        
        result["validated"] = True
        logger.debug(f"Payload validated for event '{event_name}'")
        
    except Exception as e:
        error = f"Event validation error: {str(e)}"
        logger.error(error)
        result["errors"].append(error)
        return result
    
    # Step 2: Get Temporal client
    if client is None:
        try:
            from flow.temporal.client import get_temporal_client
            client = await get_temporal_client()
        except Exception as e:
            error = f"Failed to get Temporal client: {str(e)}"
            logger.error(error)
            result["errors"].append(error)
            return result
    
    # Step 3: Find running workflows
    try:
        # Query for running workflows
        # Note: This queries all running workflows. In production, you might want to:
        # - Filter by workflow type
        # - Use workflow search attributes
        # - Maintain a registry of active workflows
        
        query = "ExecutionStatus='Running'"
        if workflow_type:
            query += f" AND WorkflowType='{workflow_type}'"
        
        workflows = []
        async for workflow in client.list_workflows(query=query):
            workflows.append(workflow)
        
        result["workflows_found"] = len(workflows)
        logger.info(f"Found {len(workflows)} running workflows")
        
        if len(workflows) == 0:
            logger.warning("No running workflows found to signal")
            return result
        
    except Exception as e:
        error = f"Failed to query workflows: {str(e)}"
        logger.error(error)
        result["errors"].append(error)
        return result
    
    # Step 4: Broadcast event to all workflows
    signals_sent = 0
    for workflow_info in workflows:
        try:
            # Get workflow handle
            handle = client.get_workflow_handle(workflow_info.id)
            
            # Send signal with event data
            await handle.signal(signal_name, payload)
            
            signals_sent += 1
            logger.debug(f"Sent signal '{signal_name}' to workflow {workflow_info.id}")
            
        except Exception as e:
            error = f"Failed to signal workflow {workflow_info.id}: {str(e)}"
            logger.warning(error)
            result["errors"].append(error)
    
    result["signals_sent"] = signals_sent
    
    logger.info(
        f"Event broadcast complete: "
        f"{signals_sent}/{len(workflows)} workflows signaled"
    )
    
    return result


async def emit_event(
    event_name: str,
    payload: Dict[str, Any],
    target_workflow_id: Optional[str] = None,
    client: Optional[Client] = None
) -> bool:
    """
    Emit an event to a specific workflow or broadcast to all.
    
    This is a convenience function that either:
    - Sends event to a specific workflow if target_workflow_id is provided
    - Broadcasts to all running workflows if target_workflow_id is None
    
    Args:
        event_name: Name of the registered event
        payload: Event payload data
        target_workflow_id: Optional specific workflow ID to target
        client: Optional Temporal client
        
    Returns:
        True if event was sent successfully
    
    Example:
        # Broadcast to all
        await emit_event("payment_received", {"payment_id": "123"})
        
        # Send to specific workflow
        await emit_event(
            "payment_received",
            {"payment_id": "123"},
            target_workflow_id="workflow-123"
        )
    """
    logger.info(f"Emitting event '{event_name}'")
    
    # Validate event
    if not event_registry.is_registered(event_name):
        logger.error(f"Event '{event_name}' not registered")
        return False
    
    validation_error = event_registry.validate_event_payload(event_name, payload)
    if validation_error:
        logger.error(f"Payload validation failed: {validation_error}")
        return False
    
    # Get signal name
    event_metadata = event_registry.get_event_metadata(event_name)
    signal_name = event_metadata.signal_name or event_name
    
    # Get client
    if client is None:
        try:
            from flow.temporal.client import get_temporal_client
            client = await get_temporal_client()
        except Exception as e:
            logger.error(f"Failed to get Temporal client: {e}")
            return False
    
    try:
        if target_workflow_id:
            # Send to specific workflow
            handle = client.get_workflow_handle(target_workflow_id)
            await handle.signal(signal_name, payload)
            logger.info(f"Sent event to workflow {target_workflow_id}")
            return True
        else:
            # Broadcast to all workflows
            result = await broadcast_event(event_name, payload, client)
            return result["signals_sent"] > 0
            
    except Exception as e:
        logger.error(f"Failed to emit event: {e}")
        return False


__all__ = [
    "broadcast_event",
    "emit_event",
]
