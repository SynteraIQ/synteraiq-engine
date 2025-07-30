import asyncio
import os
from typing import Optional
from temporalio.client import Client
from temporalio import workflow
import uuid
import logging

logger = logging.getLogger(__name__)

class TemporalCapExClient:
    def __init__(self, temporal_host: Optional[str] = None):
        # Use environment variable if provided, otherwise fall back to parameter or default
        self.temporal_host = os.getenv("TEMPORAL_HOST", "localhost:7233")
        self.client: Optional[Client] = None
    
    async def connect(self):
        """Connect to Temporal server"""
        if not self.client:
            try:
                self.client = await Client.connect(self.temporal_host)
                logger.info(f"Connected to Temporal server at {self.temporal_host}")
            except Exception as e:
                logger.error(f"Failed to connect asdfdas to Temporal server: {e} at {self.temporal_host}")
                raise
    
    async def trigger_capex_approval(self, request_id: str, project_name: str, amount: float) -> str:
        """Trigger a CapEx approval workflow"""
        await self.connect()
        
        # Generate unique workflow ID
        workflow_id = f"capex-approval-{uuid.uuid4().hex[:8]}"
        
        try:
            # Start the workflow
            handle = await self.client.start_workflow(
                "CapExApprovalWorkflow",
                request_id,
                id=workflow_id,
                task_queue="CAPEX_TASK_QUEUE",
            )
            
            logger.info(f"Started CapEx approval workflow: {workflow_id} for request: {request_id}")
            
            # Wait for completion and get result
            result = await handle.result()
            return result
        except Exception as e:
            logger.error(f"Failed to trigger CapEx approval workflow: {e}")
            raise
    
    async def get_workflow_status(self, workflow_id: str) -> dict:
        """Get workflow status and details"""
        await self.connect()
        
        try:
            handle = self.client.get_workflow_handle(workflow_id)
            desc = await handle.describe()
            
            return {
                "workflow_id": workflow_id,
                "status": desc.status.name,
                "run_id": desc.run_id,
                "workflow_type": desc.workflow_type,
                "start_time": desc.start_time.isoformat() if desc.start_time else None,
                "close_time": desc.close_time.isoformat() if desc.close_time else None,
            }
        except Exception as e:
            logger.error(f"Failed to get workflow status for {workflow_id}: {e}")
            return {
                "workflow_id": workflow_id,
                "status": "NOT_FOUND",
                "error": str(e)
            }
    
    async def close(self):
        """Close the Temporal client connection"""
        if self.client:
            await self.client.close()
            logger.info("Temporal client connection closed")

# Global client instance
temporal_client = TemporalCapExClient() 