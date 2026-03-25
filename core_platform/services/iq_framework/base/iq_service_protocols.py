"""
IQ Service Protocols and Interfaces

Defines standardized interfaces for IQ services to ensure consistency
and enable composition of different IQ capabilities.
"""

from __future__ import annotations
from typing import Protocol, Generic, TypeVar, Optional, Dict, Any, List, Union
from dataclasses import dataclass
from abc import ABC, abstractmethod
from enum import Enum
from uuid import UUID
from datetime import datetime

# Type variables for generic protocols
InputT = TypeVar('InputT')
OutputT = TypeVar('OutputT')
ContextT = TypeVar('ContextT')


class IQStatus(str, Enum):
    """Standard IQ operation status"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PARTIAL = "partial"


@dataclass
class IQResult(Generic[OutputT]):
    """
    Standard result structure for IQ operations.
    
    Provides consistent result format across all IQ services.
    """
    success: bool
    data: Optional[OutputT] = None
    status: IQStatus = IQStatus.COMPLETED
    message: Optional[str] = None
    error_code: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    processing_time_ms: Optional[int] = None
    created_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
    
    @classmethod
    def success_result(
        cls, 
        data: OutputT, 
        message: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        processing_time_ms: Optional[int] = None
    ) -> IQResult[OutputT]:
        """Create a successful result."""
        return cls(
            success=True,
            data=data,
            status=IQStatus.COMPLETED,
            message=message,
            metadata=metadata,
            processing_time_ms=processing_time_ms
        )
    
    @classmethod
    def error_result(
        cls,
        message: str,
        error_code: Optional[str] = None,
        status: IQStatus = IQStatus.FAILED,
        metadata: Optional[Dict[str, Any]] = None
    ) -> IQResult[OutputT]:
        """Create an error result."""
        return cls(
            success=False,
            status=status,
            message=message,
            error_code=error_code,
            metadata=metadata
        )
    
    @classmethod
    def processing_result(
        cls,
        message: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> IQResult[OutputT]:
        """Create a processing result."""
        return cls(
            success=True,
            status=IQStatus.PROCESSING,
            message=message,
            metadata=metadata
        )


@dataclass
class IQContext:
    """
    Context for IQ operations.
    
    Provides shared context across IQ service operations.
    """
    user_id: Optional[UUID] = None
    workspace_id: Optional[UUID] = None
    account_id: Optional[UUID] = None
    request_id: Optional[str] = None
    session_id: Optional[str] = None
    session: Optional[Any] = None  # Database session
    metadata: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert context to dictionary."""
        return {
            "user_id": str(self.user_id) if self.user_id else None,
            "workspace_id": str(self.workspace_id) if self.workspace_id else None,
            "account_id": str(self.account_id) if self.account_id else None,
            "request_id": self.request_id,
            "session_id": self.session_id,
            "metadata": self.metadata or {}
        }


class IQServiceProtocol(Protocol[InputT, OutputT]):
    """
    Protocol for IQ services.
    
    Defines the standard interface that all IQ services must implement.
    """
    
    async def process(
        self, 
        input_data: InputT, 
        context: IQContext
    ) -> IQResult[OutputT]:
        """
        Process input data and return result.
        
        Args:
            input_data: Input data for processing
            context: IQ operation context
            
        Returns:
            IQResult with processed data or error information
        """
        ...
    
    async def validate_input(self, input_data: InputT) -> bool:
        """
        Validate input data.
        
        Args:
            input_data: Input data to validate
            
        Returns:
            True if valid, False otherwise
        """
        ...
    
    def get_service_info(self) -> Dict[str, Any]:
        """
        Get service information.
        
        Returns:
            Dictionary with service metadata
        """
        ...


class IQComponentProtocol(Protocol[InputT, OutputT]):
    """
    Protocol for IQ components.
    
    Components are smaller, reusable processing units that can be
    composed into larger IQ services.
    """
    
    async def execute(
        self, 
        input_data: InputT, 
        context: IQContext
    ) -> IQResult[OutputT]:
        """
        Execute component processing.
        
        Args:
            input_data: Input data for processing
            context: IQ operation context
            
        Returns:
            IQResult with processed data
        """
        ...
    
    def get_component_info(self) -> Dict[str, Any]:
        """
        Get component information.
        
        Returns:
            Dictionary with component metadata
        """
        ...


class IQComposableProtocol(Protocol):
    """
    Protocol for composable IQ services.
    
    Services that can be composed with other IQ services.
    """
    
    def compose_with(self, other_service: IQServiceProtocol) -> IQServiceProtocol:
        """
        Compose this service with another service.
        
        Args:
            other_service: Service to compose with
            
        Returns:
            Composed service
        """
        ...
    
    def get_dependencies(self) -> List[str]:
        """
        Get list of service dependencies.
        
        Returns:
            List of dependency service names
        """
        ...


# Common IQ operation types
@dataclass
class IngestInput:
    """Input for ingestion operations."""
    source_uri: str
    content_type: str
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class IngestOutput:
    """Output for ingestion operations."""
    item_id: UUID
    status: str
    chunks_created: int
    processing_time_ms: int


@dataclass
class AskInput:
    """Input for ask operations."""
    query: str
    context: Optional[Dict[str, Any]] = None
    max_results: int = 5


@dataclass
class AskOutput:
    """Output for ask operations."""
    answer: str
    citations: List[Dict[str, Any]]
    confidence: float
    processing_time_ms: int
    follow_up_questions: List[str] = None
    
    def __post_init__(self):
        if self.follow_up_questions is None:
            self.follow_up_questions = []


@dataclass
class SearchInput:
    """Input for search operations."""
    query: str
    filters: Optional[Dict[str, Any]] = None
    limit: int = 20


@dataclass
class SearchOutput:
    """Output for search operations."""
    results: List[Dict[str, Any]]
    total_count: int
    processing_time_ms: int


@dataclass
class PublishInput:
    """Input for publish operations."""
    item_id: UUID
    review_data: Optional[Dict[str, Any]] = None


@dataclass
class PublishOutput:
    """Output for publish operations."""
    item_id: UUID
    status: str
    published_at: datetime


@dataclass
class TrainInput:
    """Input for training operations."""
    training_data: List[Dict[str, Any]]
    model_config: Optional[Dict[str, Any]] = None


@dataclass
class TrainOutput:
    """Output for training operations."""
    model_id: str
    accuracy: float
    training_time_ms: int


# Specific IQ Service Protocols
class ISearchIQ(IQServiceProtocol[SearchInput, SearchOutput]):
    """Protocol for search IQ services."""
    pass


class IAskIQ(IQServiceProtocol[AskInput, AskOutput]):
    """Protocol for question answering IQ services."""
    pass


class IPublishIQ(IQServiceProtocol[PublishInput, PublishOutput]):
    """Protocol for publishing IQ services."""
    pass


class ITrainIQ(IQServiceProtocol[TrainInput, TrainOutput]):
    """Protocol for training IQ services."""
    pass
