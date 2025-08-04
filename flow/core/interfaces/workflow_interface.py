"""
Workflow Interface - Common interface for all platform workflows
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from enum import Enum
from datetime import datetime


class WorkflowStatus(Enum):
    """Workflow execution status"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PAUSED = "paused"


class WorkflowPriority(Enum):
    """Workflow priority levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class WorkflowContext:
    """Context passed through workflow execution"""
    workflow_id: str
    workflow_type: str
    initiator_id: str
    organization_id: str
    account_id: str
    metadata: Dict[str, Any]
    created_at: datetime
    priority: WorkflowPriority = WorkflowPriority.MEDIUM


@dataclass
class WorkflowStep:
    """Individual workflow step"""
    step_id: str
    step_name: str
    step_type: str
    input_data: Dict[str, Any]
    output_data: Optional[Dict[str, Any]] = None
    status: WorkflowStatus = WorkflowStatus.PENDING
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


@dataclass
class WorkflowResult:
    """Workflow execution result"""
    workflow_id: str
    status: WorkflowStatus
    steps_completed: List[WorkflowStep]
    final_output: Dict[str, Any]
    error: Optional[str] = None
    started_at: datetime = None
    completed_at: datetime = None
    duration_seconds: Optional[float] = None


class IWorkflow(ABC):
    """Base interface for all workflows"""
    
    @abstractmethod
    async def execute(self, context: WorkflowContext) -> WorkflowResult:
        """Execute the workflow"""
        pass
    
    @abstractmethod
    def validate_input(self, input_data: Dict[str, Any]) -> bool:
        """Validate workflow input"""
        pass
    
    @abstractmethod
    def get_workflow_definition(self) -> Dict[str, Any]:
        """Get workflow definition"""
        pass


class IWorkflowActivity(ABC):
    """Base interface for workflow activities"""
    
    @abstractmethod
    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """Execute the activity"""
        pass
    
    @abstractmethod
    def validate_input(self, input_data: Dict[str, Any]) -> bool:
        """Validate activity input"""
        pass
    
    @abstractmethod
    def get_retry_policy(self) -> Dict[str, Any]:
        """Get activity retry policy"""
        pass


class IWorkflowOrchestrator(ABC):
    """Interface for workflow orchestration"""
    
    @abstractmethod
    async def start_workflow(
        self,
        workflow_type: str,
        input_data: Dict[str, Any],
        context: WorkflowContext
    ) -> str:
        """Start a new workflow instance"""
        pass
    
    @abstractmethod
    async def get_workflow_status(self, workflow_id: str) -> WorkflowStatus:
        """Get workflow execution status"""
        pass
    
    @abstractmethod
    async def cancel_workflow(self, workflow_id: str) -> bool:
        """Cancel a running workflow"""
        pass
    
    @abstractmethod
    async def get_workflow_history(self, workflow_id: str) -> List[WorkflowStep]:
        """Get workflow execution history"""
        pass