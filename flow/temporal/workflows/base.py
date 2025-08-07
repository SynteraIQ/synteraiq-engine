"""
Base Temporal workflow class.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
from datetime import datetime
import logging

from temporalio import workflow


@dataclass
class WorkflowConfig:
    """Configuration for workflow execution."""
    
    workflow_id: str
    task_queue: str
    workflow_name: str
    account_id: str
    user_id: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    retry_policy: Optional[Dict[str, Any]] = None
    execution_timeout: Optional[int] = 3600  # Default 1 hour
    

class BaseWorkflow(ABC):
    """
    Base class for all Temporal workflows.
    
    Provides common functionality for workflow execution,
    state management, and error handling.
    """
    
    def __init__(self):
        """Initialize base workflow."""
        self.logger = workflow.logger
        self.state = {}
        self.start_time = None
        self.end_time = None
        
    @workflow.defn
    @abstractmethod
    async def run(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main workflow execution method.
        
        Args:
            config: Workflow configuration
            
        Returns:
            Workflow execution result
        """
        pass
    
    async def initialize(self, config: Dict[str, Any]):
        """
        Initialize workflow state.
        
        Args:
            config: Workflow configuration
        """
        self.start_time = datetime.utcnow()
        self.state = {
            "status": "running",
            "workflow_id": config.get("workflow_id"),
            "started_at": self.start_time.isoformat(),
            "config": config
        }
        
        self.logger.info(
            f"Workflow initialized: {config.get('workflow_name')}",
            extra={"workflow_id": config.get("workflow_id")}
        )
    
    async def finalize(self, result: Optional[Dict[str, Any]] = None, error: Optional[str] = None):
        """
        Finalize workflow execution.
        
        Args:
            result: Workflow result
            error: Error message if failed
        """
        self.end_time = datetime.utcnow()
        
        if error:
            self.state["status"] = "failed"
            self.state["error"] = error
            self.logger.error(f"Workflow failed: {error}")
        else:
            self.state["status"] = "completed"
            self.state["result"] = result
            self.logger.info("Workflow completed successfully")
        
        self.state["completed_at"] = self.end_time.isoformat()
        self.state["duration_seconds"] = (self.end_time - self.start_time).total_seconds()
    
    def update_state(self, key: str, value: Any):
        """
        Update workflow state.
        
        Args:
            key: State key
            value: State value
        """
        self.state[key] = value
        self.logger.debug(f"State updated: {key} = {value}")
    
    def get_state(self, key: str = None) -> Any:
        """
        Get workflow state.
        
        Args:
            key: Optional state key
            
        Returns:
            State value or entire state
        """
        if key:
            return self.state.get(key)
        return self.state.copy()