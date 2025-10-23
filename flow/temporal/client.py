"""
Temporal client connection management.

This module provides the Temporal client singleton that application code uses
to submit workflows for execution. The client handles:
- Connection to Temporal server
- TLS configuration for secure connections
- Mock client for testing without Temporal server
- Singleton pattern to reuse connections

Usage:
    from flow.temporal.client import get_temporal_client
    
    client = await get_temporal_client()
    handle = await client.start_workflow(MyWorkflow.run, ...)
    result = await handle.result()

Note: This is for SUBMITTING workflows. The actual EXECUTION happens in worker.py
"""
import os
from typing import Optional, Any, Dict, Union
import logging

from temporalio.client import Client
from temporalio.service import TLSConfig

logger = logging.getLogger(__name__)

_temporal_client: Optional[Union[Client, "MockTemporalClient"]] = None


async def get_temporal_client() -> Union[Client, "MockTemporalClient"]:
    """
    Get or create Temporal client instance for submitting workflows.
    
    This returns a singleton client that your application uses to:
    - Start new workflow executions
    - Query running workflows
    - Send signals to workflows
    - Get workflow results
    
    The client connects to the Temporal server but does NOT execute workflows.
    Workflow execution happens in separate worker processes (see worker.py).
    
    Configuration via environment variables:
    - TEMPORAL_HOST: Temporal server host (default: localhost:7233)
    - TEMPORAL_NAMESPACE: Namespace (default: default)
    - TEMPORAL_TLS_CERT: Path to TLS certificate (optional)
    - TEMPORAL_TLS_KEY: Path to TLS key (optional)
    
    Returns:
        Client: Temporal client instance (or MockTemporalClient if connection fails)
    """
    global _temporal_client
    
    if _temporal_client is None:
        host = os.getenv("TEMPORAL_HOST", "localhost:7233")
        namespace = os.getenv("TEMPORAL_NAMESPACE", "default")
        
        # TLS configuration (optional)
        tls_config = None
        tls_cert = os.getenv("TEMPORAL_TLS_CERT")
        tls_key = os.getenv("TEMPORAL_TLS_KEY")
        if tls_cert and tls_key:
            tls_config = TLSConfig(
                client_cert=open(tls_cert, "rb").read(),
                client_private_key=open(tls_key, "rb").read()
            )
        
        try:
            connect_kwargs: Dict[str, Any] = {"target_host": host, "namespace": namespace}
            if tls_config:
                connect_kwargs["tls"] = tls_config
            _temporal_client = await Client.connect(**connect_kwargs)
            logger.info(f"Connected to Temporal at {host} (namespace: {namespace})")
        except Exception as e:
            logger.error(f"Failed to connect to Temporal server at {host}: {str(e)}")
            logger.error(
                "Temporal server is required for workflow execution. "
                "Please ensure Temporal is running. "
                "Start it with: docker compose up -d temporal"
            )
            raise RuntimeError(
                f"Cannot connect to Temporal server at {host}. "
                "Workflows require Temporal to be running. "
                "Start Temporal with: docker compose up -d temporal"
            ) from e

    return _temporal_client