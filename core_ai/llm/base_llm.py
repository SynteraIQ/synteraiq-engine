"""
Base LLM Interface for Core AI
Provides a clean interface with only generate and stream_generate methods
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, Union, AsyncGenerator
from dataclasses import dataclass

from core_ai.model.chat.rag_models import RAGConfig
from core_ai.model.chat.context_models import ContextManagerConfig
from core_ai.model.vectordb.vector_models import Vector, VectorQuery
from core_ai.embedding.base_embedding import BaseEmbedding
from core_ai.vectordb.base_vector_db import BaseVectorDB
from core_ai.context_manager.in_memory_context import InMemoryContextManager


@dataclass
class LLMRequest:
    """Request structure for LLM calls"""
    prompt: str
    context: Optional[List[str]] = None
    model: Optional[str] = None
    temperature: float = 0.7
    max_tokens: Optional[int] = None
    top_p: float = 1.0
    stop: Optional[List[str]] = None
    system_prompt: Optional[str] = None
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


@dataclass
class LLMResponse:
    """Response structure for LLM calls"""
    content: str
    model: str
    usage: Dict[str, int] = None
    response_time: float = 0.0
    finish_reason: Optional[str] = None
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.usage is None:
            self.usage = {}
        if self.metadata is None:
            self.metadata = {}


class BaseLLM(ABC):
    """
    Base interface for all LLM providers.
    Only exposes generate and stream_generate methods.
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.has_knowledge_base = False
        self.has_context_manager = False
        self.rag_config = None
        self.embedding = None
        self.vector_db = None
        self.context_manager = None
        self.context_manager_config = None
    
    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """
        Generate a single response from the LLM.
        
        Args:
            request: The LLM request containing prompt and parameters
            
        Returns:
            LLMResponse containing the generated content and metadata
        """
        pass
    
    @abstractmethod
    async def stream_generate(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """
        Stream generate responses from the LLM.
        
        Args:
            request: The LLM request containing prompt and parameters
            
        Yields:
            String chunks of the generated response
        """
        pass
    
    async def health_check(self) -> bool:
        """
        Check if the LLM provider is healthy and accessible.
        
        Returns:
            True if healthy, False otherwise
        """
        try:
            test_request = LLMRequest(
                prompt="test",
                max_tokens=1,
                temperature=0
            )
            await self.generate(test_request)
            return True
        except Exception:
            return False

    def setup_knowledge_base(self, embedding: BaseEmbedding, vector_db: BaseVectorDB, rag_config: RAGConfig):
        """Setup knowledge base for AWS Bedrock."""
        self.has_knowledge_base = True
        self.embedding = embedding
        self.vector_db = vector_db
        self.rag_config = rag_config
    
    def cancel_knowledge_base(self):
        self.has_knowledge_base = False
        self.embedding = None
        self.vector_db = None
        self.rag_config = None

    def setup_context_manager(self, context_manager_config: ContextManagerConfig):
        self.has_context_manager = True
        self.context_manager_config = context_manager_config

        if self.context_manager_config.store_option == "fixed_window":
            self.context_manager = InMemoryContextManager()
        else:
            raise ValueError(f"Unsupported store option: {self.context_manager_config.store_option}")
    
    def cancel_context_manager(self):
        self.has_context_manager = False
        self.context_manager_config = None

    async def _get_knowledge(self, request: LLMRequest) -> LLMRequest:
        """Get knowledge for AWS Bedrock."""
        try:
            if not self.has_knowledge_base:
                print("No knowledge base configured, skipping knowledge retrieval")
                return request
            
            print(f"Starting knowledge retrieval for prompt: {request.prompt[:100]}...")
            
            # Get embedded query
            print("Generating query embedding...")
            query_embedding = await self.embedding.embed_text(request.prompt)
            if not query_embedding.success or not query_embedding.embeddings:
                print(f"Failed to generate query embedding: {query_embedding.error if hasattr(query_embedding, 'error') else 'No embeddings returned'}")
                return request
            
            query_embedding = query_embedding.embeddings[0]
            print(f"Query embedding generated successfully (dimension: {len(query_embedding)})")
            
            query = VectorQuery(
                vector=query_embedding,
                top_k=self.rag_config.top_k,
                namespace=self.rag_config.namespace
            )
            print(f"Searching vector database with top_k={self.rag_config.top_k}, namespace={self.rag_config.namespace}")

            retrieve_results = await self.vector_db.search_vectors(query)
            if not retrieve_results:
                print("No relevant documents found in vector database")
                return request
            
            print(f"Found {len(retrieve_results)} relevant documents")
            
            # Extract context from results
            context = []
            for i, result in enumerate(retrieve_results):
                try:
                    if result.metadata and "text" in result.metadata:
                        context.append(result.metadata["text"])
                        print(f"Document {i+1}: score={result.score:.4f}, text_length={len(result.metadata['text'])}")
                    else:
                        print(f"Document {i+1}: No text metadata found")
                except Exception as e:
                    print(f"Error processing document {i+1}: {e}")
            
            if not context:
                print("No valid text content found in retrieved documents")
                return request
            
            request.context = context
            print(f"Knowledge retrieval completed: {len(context)} documents added to context")
            return request
            
        except Exception as e:
            print(f"Error in knowledge retrieval: {e}")
            return request
