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
from typing import Optional
import logging

from temporalio.client import Client, TLSConfig

logger = logging.getLogger(__name__)

_temporal_client: Optional[Client] = None


async def get_temporal_client() -> Client:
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
        if os.getenv("TEMPORAL_TLS_CERT") and os.getenv("TEMPORAL_TLS_KEY"):
            tls_config = TLSConfig(
                client_cert=open(os.getenv("TEMPORAL_TLS_CERT"), "rb").read(),
                client_private_key=open(os.getenv("TEMPORAL_TLS_KEY"), "rb").read()
            )
        
        try:
            _temporal_client = await Client.connect(
                host,
                namespace=namespace,
                tls=tls_config
            )
            logger.info(f"Connected to Temporal at {host} (namespace: {namespace})")
        except Exception as e:
            logger.error(f"Failed to connect to Temporal: {str(e)}")
            # For MVP, create a mock client
            _temporal_client = MockTemporalClient()
    
    return _temporal_client


class MockTemporalClient:
    """
    Mock Temporal client for development/testing when Temporal server is not available.
    
    This allows the application to run without a real Temporal server by:
    - Accepting workflow submissions without error
    - Returning mock handles and results
    - Logging what would have been sent to Temporal
    
    Useful for:
    - Local development without Temporal setup
    - Unit testing
    - MVP demonstrations
    
    Note: No actual workflow execution occurs with the mock client.
    """
    
    async def start_workflow(self, workflow, *args, **kwargs):
        """Mock workflow start."""
        logger.warning("Using mock Temporal client - workflow not actually started")
        
        class MockHandle:
            id = f"mock-workflow-{kwargs.get('id', 'unknown')}"
            result_run_id = "mock-run-id"
            
            async def result(self):
                return {"status": "mocked"}
        
        return MockHandle()
    
    async def get_workflow_handle(self, workflow_id: str):
        """Mock getting workflow handle."""
        class MockHandle:
            id = workflow_id
            
            async def query(self, query_name: str):
                return {"status": "running"}
            
            async def signal(self, signal_name: str, *args):
                logger.info(f"Mock signal {signal_name} sent to {workflow_id}")
        
        return MockHandle()