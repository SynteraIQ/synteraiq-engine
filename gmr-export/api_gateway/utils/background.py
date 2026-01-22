"""
Background Task Utilities - Async task processing

Provides utilities for handling long-running operations in the background.
"""

import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple
from datetime import datetime, timezone
from uuid import UUID, uuid4
from enum import Enum
from fastapi import BackgroundTasks
import traceback


logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    """Background task status."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskResult:
    """Background task result container."""
    
    def __init__(
        self,
        task_id: str,
        status: TaskStatus = TaskStatus.PENDING,
        result: Any = None,
        error: str = None,
        progress: int = 0,
        message: str = None
    ):
        self.task_id = task_id
        self.status = status
        self.result = result
        self.error = error
        self.progress = progress
        self.message = message
        self.created_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "task_id": self.task_id,
            "status": self.status.value,
            "result": self.result,
            "error": self.error,
            "progress": self.progress,
            "message": self.message,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }


class BackgroundTaskManager:
    """
    Manager for background tasks with progress tracking.
    
    Usage:
        manager = BackgroundTaskManager()
        task_id = await manager.create_task(
            long_running_function,
            arg1, arg2,
            user_id=current_user.id
        )
        
        # Check status
        status = manager.get_task_status(task_id)
    """
    
    def __init__(self):
        """Initialize task manager."""
        # In production, use Redis or database for persistence
        self._tasks: Dict[str, TaskResult] = {}
        self._task_futures: Dict[str, asyncio.Task] = {}
    
    async def create_task(
        self,
        func: Callable,
        *args,
        task_id: Optional[str] = None,
        **kwargs
    ) -> str:
        """
        Create and start a background task.
        
        Args:
            func: Async function to run
            *args: Function arguments
            task_id: Optional custom task ID
            **kwargs: Function keyword arguments
            
        Returns:
            Task ID for tracking
        """
        if task_id is None:
            task_id = str(uuid4())
        
        # Create task result container
        task_result = TaskResult(task_id=task_id)
        self._tasks[task_id] = task_result
        
        # Create and start async task
        task = asyncio.create_task(
            self._run_task(task_id, func, args, kwargs)
        )
        self._task_futures[task_id] = task
        
        logger.info(f"Background task created: {task_id}")
        return task_id
    
    async def _run_task(
        self,
        task_id: str,
        func: Callable,
        args: Tuple[Any, ...],
        kwargs: Dict[str, Any]
    ):
        """
        Run task and update status.
        
        Args:
            task_id: Task identifier
            func: Function to run
            args: Function arguments
            kwargs: Function keyword arguments
        """
        task_result = self._tasks[task_id]
        
        try:
            # Update status to running
            task_result.status = TaskStatus.RUNNING
            task_result.updated_at = datetime.now(timezone.utc)
            logger.info(f"Background task started: {task_id}")
            
            # Run the function
            result = await func(*args, **kwargs)
            
            # Update with success
            task_result.status = TaskStatus.COMPLETED
            task_result.result = result
            task_result.progress = 100
            task_result.updated_at = datetime.now(timezone.utc)
            logger.info(f"Background task completed: {task_id}")
            
        except asyncio.CancelledError:
            # Task was cancelled
            task_result.status = TaskStatus.CANCELLED
            task_result.message = "Task was cancelled"
            task_result.updated_at = datetime.now(timezone.utc)
            logger.warning(f"Background task cancelled: {task_id}")
            raise
            
        except Exception as e:
            # Task failed
            task_result.status = TaskStatus.FAILED
            task_result.error = str(e)
            task_result.message = "Task failed with error"
            task_result.updated_at = datetime.now(timezone.utc)
            logger.error(
                f"Background task failed: {task_id}",
                exc_info=True
            )
        
        finally:
            # Clean up future reference
            if task_id in self._task_futures:
                del self._task_futures[task_id]
    
    def get_task_status(self, task_id: str) -> Optional[TaskResult]:
        """
        Get task status and result.
        
        Args:
            task_id: Task identifier
            
        Returns:
            Task result or None
        """
        return self._tasks.get(task_id)
    
    def list_tasks(
        self,
        status: Optional[TaskStatus] = None,
        limit: int = 100
    ) -> List[TaskResult]:
        """
        List tasks with optional filtering.
        
        Args:
            status: Filter by status
            limit: Maximum results
            
        Returns:
            List of task results
        """
        tasks = list(self._tasks.values())
        
        if status:
            tasks = [t for t in tasks if t.status == status]
        
        # Sort by creation time (newest first)
        tasks.sort(key=lambda t: t.created_at, reverse=True)
        
        return tasks[:limit]
    
    async def cancel_task(self, task_id: str) -> bool:
        """
        Cancel a running task.
        
        Args:
            task_id: Task identifier
            
        Returns:
            True if cancelled successfully
        """
        if task_id in self._task_futures:
            task = self._task_futures[task_id]
            if not task.done():
                task.cancel()
                logger.info(f"Task cancellation requested: {task_id}")
                return True
        
        return False
    
    def update_progress(
        self,
        task_id: str,
        progress: int,
        message: Optional[str] = None
    ):
        """
        Update task progress (for long-running tasks).
        
        Args:
            task_id: Task identifier
            progress: Progress percentage (0-100)
            message: Optional status message
        """
        if task_id in self._tasks:
            task_result = self._tasks[task_id]
            task_result.progress = min(100, max(0, progress))
            if message:
                task_result.message = message
            task_result.updated_at = datetime.now(timezone.utc)
    
    def cleanup_old_tasks(self, hours: int = 24):
        """
        Remove old completed/failed tasks.
        
        Args:
            hours: Remove tasks older than this many hours
        """
        cutoff = datetime.now(timezone.utc).timestamp() - (hours * 3600)
        
        to_remove = []
        for task_id, task_result in self._tasks.items():
            if task_result.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                if task_result.updated_at.timestamp() < cutoff:
                    to_remove.append(task_id)
        
        for task_id in to_remove:
            del self._tasks[task_id]
            logger.debug(f"Cleaned up old task: {task_id}")
        
        if to_remove:
            logger.info(f"Cleaned up {len(to_remove)} old tasks")


# Global task manager instance
task_manager = BackgroundTaskManager()


async def run_in_background(
    func: Callable,
    *args,
    task_name: str = None,
    user_id: Optional[UUID] = None,
    **kwargs
) -> str:
    """
    Convenience function to run a task in background.
    
    Args:
        func: Async function to run
        *args: Function arguments
        task_name: Optional task name for logging
        user_id: Optional user ID for tracking
        **kwargs: Function keyword arguments
        
    Returns:
        Task ID for tracking
    
    Example:
        task_id = await run_in_background(
            generate_report,
            proposal_id,
            task_name="report_generation",
            user_id=current_user.id
        )
    """
    task_id = await task_manager.create_task(
        func,
        *args,
        **kwargs
    )
    
    if task_name:
        logger.info(
            f"Background task '{task_name}' started",
            extra={"task_id": task_id, "user_id": str(user_id) if user_id else None}
        )
    
    return task_id


def add_background_task(
    background_tasks: BackgroundTasks,
    func: Callable,
    *args,
    **kwargs
):
    """
    Add task using FastAPI's BackgroundTasks.
    
    This is simpler but doesn't provide progress tracking.
    
    Args:
        background_tasks: FastAPI BackgroundTasks instance
        func: Function to run (can be sync or async)
        *args: Function arguments
        **kwargs: Function keyword arguments
    
    Example:
        @router.post("/generate")
        async def generate(
            background_tasks: BackgroundTasks
        ):
            add_background_task(
                background_tasks,
                send_email,
                user_email,
                subject="Report Ready"
            )
    """
    background_tasks.add_task(func, *args, **kwargs)