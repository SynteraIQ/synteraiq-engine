"""
Background task manager for running the approval polling service in FastAPI.
"""
import asyncio
from contextlib import asynccontextmanager
from typing import Optional
import logging
import os

from fastapi import FastAPI
from flow.core.services.approval_polling_service import (
    ApprovalPollingService,
    PollingConfig,
    start_polling_service,
    stop_polling_service,
    get_polling_service
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan context manager for managing background tasks.
    
    This starts the polling service when the app starts and stops it when shutting down.
    """
    # Configure polling service
    config = PollingConfig(
        poll_interval_seconds=int(os.getenv("APPROVAL_POLL_INTERVAL", "5")),
        batch_size=int(os.getenv("APPROVAL_BATCH_SIZE", "100")),
        stale_after_seconds=int(os.getenv("APPROVAL_STALE_AFTER", "30")),
        timeout_check_interval=int(os.getenv("APPROVAL_TIMEOUT_CHECK", "60")),
        max_retries=int(os.getenv("APPROVAL_MAX_RETRIES", "3")),
        retry_delay_seconds=int(os.getenv("APPROVAL_RETRY_DELAY", "5")),
        enable_metrics=os.getenv("APPROVAL_ENABLE_METRICS", "true").lower() == "true",
        enable_health_check=os.getenv("APPROVAL_ENABLE_HEALTH", "true").lower() == "true",
        database_url=os.getenv("DATABASE_URL")
    )
    
    # Start polling service
    logger.info("Starting background tasks")
    try:
        polling_service = await start_polling_service(config)
        logger.info("Background polling service started successfully")
        
        # Store reference in app state
        app.state.polling_service = polling_service
        
    except Exception as e:
        logger.error(f"Failed to start background tasks: {str(e)}")
        # Continue running app even if background tasks fail
    
    yield  # App runs here
    
    # Shutdown
    logger.info("Stopping background tasks")
    try:
        await stop_polling_service()
        logger.info("Background polling service stopped successfully")
    except Exception as e:
        logger.error(f"Error stopping background tasks: {str(e)}")


def setup_background_tasks(app: FastAPI):
    """
    Setup background tasks for the FastAPI application.
    
    Usage:
        app = FastAPI()
        setup_background_tasks(app)
    """
    # Add lifespan handler
    app.router.lifespan_context = lifespan
    
    # Add health check endpoint
    @app.get("/api/v1/workflow/polling/health")
    async def polling_health():
        """Get health status of the polling service."""
        service = get_polling_service()
        if service:
            return {
                "status": "healthy" if service.is_healthy() else "unhealthy",
                "metrics": service.get_metrics()
            }
        return {
            "status": "not_started",
            "metrics": {}
        }
    
    # Add metrics endpoint
    @app.get("/api/v1/workflow/polling/metrics")
    async def polling_metrics():
        """Get metrics from the polling service."""
        service = get_polling_service()
        if service:
            return service.get_metrics()
        return {"error": "Polling service not started"}
    
    logger.info("Background tasks setup complete")


class BackgroundTaskManager:
    """
    Manager for background tasks that can be used independently of FastAPI.
    
    Useful for testing or running in different contexts.
    """
    
    def __init__(self, config: Optional[PollingConfig] = None):
        self.config = config or PollingConfig()
        self.polling_service: Optional[ApprovalPollingService] = None
        self._running = False
    
    async def start(self):
        """Start all background tasks."""
        if self._running:
            logger.warning("Background tasks already running")
            return
        
        logger.info("Starting background task manager")
        
        # Start polling service
        self.polling_service = ApprovalPollingService(self.config)
        await self.polling_service.start()
        
        self._running = True
        logger.info("Background task manager started")
    
    async def stop(self):
        """Stop all background tasks."""
        if not self._running:
            return
        
        logger.info("Stopping background task manager")
        
        # Stop polling service
        if self.polling_service:
            await self.polling_service.stop()
            self.polling_service = None
        
        self._running = False
        logger.info("Background task manager stopped")
    
    async def run_forever(self):
        """Run background tasks forever (useful for standalone mode)."""
        await self.start()
        
        try:
            # Keep running until interrupted
            while self._running:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            logger.info("Received interrupt signal")
        finally:
            await self.stop()
    
    def get_metrics(self):
        """Get metrics from all background tasks."""
        metrics = {}
        
        if self.polling_service:
            metrics["polling_service"] = self.polling_service.get_metrics()
        
        return metrics
    
    def is_healthy(self):
        """Check if all background tasks are healthy."""
        if not self._running:
            return False
        
        if self.polling_service and not self.polling_service.is_healthy():
            return False
        
        return True


async def run_standalone_polling():
    """
    Run the polling service in standalone mode.
    
    This is useful for running the polling service as a separate process.
    """
    import signal
    
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Create manager
    manager = BackgroundTaskManager()
    
    # Setup signal handlers
    def signal_handler(sig, frame):
        logger.info(f"Received signal {sig}")
        asyncio.create_task(manager.stop())
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Run forever
    logger.info("Starting standalone polling service")
    await manager.run_forever()


# CLI entry point
if __name__ == "__main__":
    asyncio.run(run_standalone_polling())