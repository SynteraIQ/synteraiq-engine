"""
Temporal client configuration and factory.
"""
import os
from typing import Optional
import logging

from temporalio import client
from temporalio.client import Client

logger = logging.getLogger(__name__)

# Global client instance
_temporal_client: Optional[Client] = None


async def get_temporal_client() -> Client:
    """
    Get or create Temporal client instance.
    
    Uses singleton pattern to reuse client connections.
    
    Returns:
        Temporal client instance
    """
    global _temporal_client
    
    if _temporal_client is None:
        # Get Temporal configuration from environment
        temporal_host = os.getenv("TEMPORAL_HOST", "localhost:7233")
        namespace = os.getenv("TEMPORAL_NAMESPACE", "default")
        
        logger.info(f"Connecting to Temporal at {temporal_host}, namespace: {namespace}")
        
        # Create client
        _temporal_client = await Client.connect(
            temporal_host,
            namespace=namespace
        )
        
        logger.info("Temporal client connected successfully")
    
    return _temporal_client


async def close_temporal_client():
    """
    Close the Temporal client connection.
    
    Should be called during application shutdown.
    """
    global _temporal_client
    
    if _temporal_client:
        # Temporal Python SDK clients don't have explicit close
        # but we reset the singleton
        _temporal_client = None
        logger.info("Temporal client connection closed")