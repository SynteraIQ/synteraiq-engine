# rag/integration/capex_pipeline.py
"""
End-to-end CapEx document processing pipeline.

Integrates document parsing, chunking, embedding, orchestration,
agent execution, RAG enhancement, and persistence.
"""

import asyncio
import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime
from dataclasses import dataclass
import hashlib

# Document Processing
from ..ingestion.parsers.finance.capex import (
    CapExPDFParser,
    CapExWordParser, 
    CapExSpreadsheetParser
)
from ..ingestion.chunkers.adaptive_chunker import AdaptiveChunker, AdaptiveChunkerConfig
from ..ingestion.chunkers.base_chunker import Chunk

# Vector Store & Retrieval
from ..vectorstore.providers.enhanced_chromadb_store import (
    EnhancedChromaDBStore,
    ChromaDBConfig
)
from ..vectorstore.base_store import VectorRecord, EmbeddingModel
from ..retrieval.retrievers.capex_retriever import CapExRetriever, CapExQuery

# Orchestration
from orchestrator.plan import Plan, Step, NodeKind, ExecutionMode, RetryPolicy
from orchestrator.runner import PlanRunner, RunnerConfig, ExecutionContext
from orchestrator.executors import AgentExecutor, LLMExecutor, RAGExecutor, ToolExecutor

# Agents
from agents.common import (
    CostEstimatorAgent,
    ROIEstimatorAgent,
    DescriptionSuggesterAgent,
    JustificationSuggesterAgent, 
    ProposalNumberSuggesterAgent,
    AutofillAgent
)
from agents.core import AgentRequest

# LLM
from llm.client import LLMClient
from llm.config import LLMConfig

# Database
from core_platform.services.finance.capex import CapExProposalService
from core_platform.entities.finance.capex import CapExProposal

logger = logging.getLogger(__name__)


@dataclass
class PipelineConfig:
    """Configuration for CapEx pipeline"""
    # Vector store
    vector_persist_dir: str = "./data/vector_store"
    collection_name: str = "capex_documents"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    
    # Chunking
    chunk_max_tokens: int = 512
    chunk_min_tokens: int = 100
    group_financial_sections: bool = True
    
    # Orchestration
    max_parallel_agents: int = 5
    agent_timeout: float = 30.0
    enable_caching: bool = True
    
    # RAG
    retrieval_top_k: int = 10
    similarity_threshold: float = 0.7
    use_reranking: bool = True
    
    # LLM
    llm_provider: str = "openai"
    llm_model: str = "gpt-4"
    llm_temperature: float = 0.7


@dataclass
class ProcessingResult:
    """Result of document processing"""
    success: bool
    proposal_id: Optional[str] = None
    autofilled_fields: Dict[str, Any] = None
    confidence_scores: Dict[str, float] = None
    processing_time: float = 0.0
    chunks_processed: int = 0
    agents_executed: List[str] = None
    errors: List[str] = None
    metadata: Dict[str, Any] = None


class ParserFactory:
    """Factory for creating appropriate parser based on file type"""
    
    @staticmethod
    def get_parser(file_path: str):
        """Get parser based on file extension"""
        ext = Path(file_path).suffix.lower()
        
        if ext == '.pdf':
            return CapExPDFParser()
        elif ext in ['.docx', '.doc']:
            return CapExWordParser()
        elif ext in ['.xlsx', '.xls']:
            return CapExSpreadsheetParser()
        else:
            raise ValueError(f"Unsupported file type: {ext}")


class ChunkToAgentDispatcher:
    """Maps chunks to appropriate agents for processing"""
    
    def dispatch(self, chunks: List[Chunk], metadata: Dict) -> List[Step]:
        """
        Create orchestration steps based on chunk content.
        
        Args:
            chunks: List of document chunks
            metadata: Additional metadata
            
        Returns:
            List of orchestration steps
        """
        steps = []
        
        # Analyze chunks to determine which agents to invoke
        has_financial = any(c.metadata.is_financial for c in chunks)
        has_tables = any(c.metadata.contains_table for c in chunks)
        has_description = any("description" in c.text.lower() for c in chunks)
        
        # Always generate proposal number first
        steps.append(Step(
            id="generate_proposal_number",
            name="Generate Proposal Number",
            kind=NodeKind.AGENT,
            params={
                "agent_type": "proposal_number",
                "metadata": metadata
            },
            retry_policy=RetryPolicy(max_attempts=2)
        ))
        
        # Cost extraction if financial content exists
        if has_financial or has_tables:
            steps.append(Step(
                id="extract_costs",
                name="Extract Costs",
                kind=NodeKind.AGENT,
                params={
                    "agent_type": "cost_estimator",
                    "chunks": [c.to_dict() for c in chunks if c.metadata.is_financial][:5]
                },
                dependencies=["generate_proposal_number"],
                retry_policy=RetryPolicy(max_attempts=3),
                timeout=30.0
            ))
            
            # ROI calculation depends on costs
            steps.append(Step(
                id="calculate_roi",
                name="Calculate ROI",
                kind=NodeKind.AGENT,
                params={
                    "agent_type": "roi_estimator",
                    "chunks": [c.to_dict() for c in chunks if c.metadata.is_financial][:5]
                },
                dependencies=["extract_costs"],
                retry_policy=RetryPolicy(max_attempts=2),
                timeout=30.0
            ))
        
        # Generate description
        steps.append(Step(
            id="generate_description",
            name="Generate Description",
            kind=NodeKind.AGENT,
            params={
                "agent_type": "description",
                "chunks": [c.to_dict() for c in chunks[:3]]  # First 3 chunks
            },
            dependencies=["generate_proposal_number"],
            retry_policy=RetryPolicy(max_attempts=2),
            timeout=30.0
        ))
        
        # Generate justification (depends on all other info)
        dependencies = ["generate_description"]
        if has_financial:
            dependencies.extend(["extract_costs", "calculate_roi"])
            
        steps.append(Step(
            id="generate_justification",
            name="Generate Justification",
            kind=NodeKind.AGENT,
            params={
                "agent_type": "justification",
                "chunks": [c.to_dict() for c in chunks[:5]]
            },
            dependencies=dependencies,
            retry_policy=RetryPolicy(max_attempts=2),
            timeout=30.0
        ))
        
        # Final autofill step
        steps.append(Step(
            id="autofill_form",
            name="Autofill Form",
            kind=NodeKind.AGENT,
            params={
                "agent_type": "autofill",
                "aggregate_results": True
            },
            dependencies=["generate_justification"],
            retry_policy=RetryPolicy(max_attempts=1)
        ))
        
        return steps


class RAGContextProvider:
    """Provides RAG context to agents during execution"""
    
    def __init__(self, retriever: CapExRetriever):
        self.retriever = retriever
        self._context_cache = {}
    
    async def get_context(self, query: str, doc_type: str = "capex") -> Dict[str, Any]:
        """
        Retrieve relevant context from vector store.
        
        Args:
            query: Search query
            doc_type: Document type filter
            
        Returns:
            Context dictionary with similar documents
        """
        # Check cache
        cache_key = hashlib.md5(f"{query}:{doc_type}".encode()).hexdigest()
        if cache_key in self._context_cache:
            return self._context_cache[cache_key]
        
        # Search for similar content
        capex_query = CapExQuery(
            text=query,
            top_k=5,
            expand=True
        )
        
        results = self.retriever.retrieve_capex(capex_query)
        
        # Extract relevant context
        context = {
            "similar_proposals": [],
            "historical_costs": [],
            "approved_justifications": [],
            "best_practices": []
        }
        
        for chunk in results:
            metadata = chunk.metadata
            
            # Categorize by content type
            if metadata.get("section_type") == "cost":
                context["historical_costs"].append({
                    "text": chunk.text,
                    "score": chunk.score
                })
            elif metadata.get("section_type") == "justification":
                context["approved_justifications"].append({
                    "text": chunk.text,
                    "score": chunk.score
                })
            else:
                context["similar_proposals"].append({
                    "text": chunk.text,
                    "score": chunk.score,
                    "metadata": metadata
                })
        
        # Cache context
        self._context_cache[cache_key] = context
        
        return context


class ResultPersistenceManager:
    """Manages persistence of results to both vector DB and main DB"""
    
    def __init__(self, 
                 vector_store: EnhancedChromaDBStore,
                 proposal_service: CapExProposalService):
        self.vector_store = vector_store
        self.proposal_service = proposal_service
    
    async def persist(self, 
                     results: Dict[str, Any],
                     chunks: List[Chunk],
                     metadata: Dict[str, Any]) -> str:
        """
        Persist results to both databases.
        
        Args:
            results: Processing results
            chunks: Document chunks
            metadata: Additional metadata
            
        Returns:
            Proposal ID
        """
        proposal_id = results.get("proposal_number", f"PROP-{int(time.time())}")
        
        # Save enhanced chunks to vector store for future RAG
        vector_records = self._create_enhanced_records(chunks, results, metadata)
        self.vector_store.add(vector_records)
        
        # Save structured data to main database
        proposal_data = {
            "proposal_no": proposal_id,
            "description": results.get("description", ""),
            "estimated_cost": results.get("estimated_cost", {}).get("total", 0),
            "roi_percentage": results.get("roi_analysis", {}).get("percentage", 0),
            "payback_period_months": results.get("roi_analysis", {}).get("payback_months", 0),
            "justification": results.get("justification", ""),
            "status": "draft",
            "metadata": {
                "processing_time": metadata.get("processing_time"),
                "confidence_scores": results.get("confidence", {}),
                "source_file": metadata.get("file_name")
            }
        }
        
        # Create proposal in database
        proposal = await self.proposal_service.create(proposal_data)
        
        logger.info(f"Persisted proposal {proposal_id} to both databases")
        
        return proposal_id
    
    def _create_enhanced_records(self, 
                                chunks: List[Chunk],
                                results: Dict,
                                metadata: Dict) -> List[VectorRecord]:
        """Create enhanced vector records with processing results"""
        records = []
        
        for chunk in chunks:
            # Enhance chunk metadata with results
            enhanced_metadata = {
                **chunk.metadata.__dict__,
                "proposal_id": results.get("proposal_number"),
                "processing_date": datetime.utcnow().isoformat(),
                "has_cost": "estimated_cost" in results,
                "has_roi": "roi_analysis" in results,
                "user_id": metadata.get("user_id"),
                "account_id": metadata.get("account_id")
            }
            
            record = VectorRecord(
                id=f"{chunk.metadata.chunk_id}_{int(time.time())}",
                text=chunk.text,
                metadata=enhanced_metadata
            )
            records.append(record)
        
        return records


class CapExRAGPipeline:
    """
    End-to-end pipeline for CapEx document processing.
    
    Coordinates all components from document upload to form autofill.
    """
    
    def __init__(self, config: Optional[PipelineConfig] = None):
        """Initialize pipeline with configuration"""
        self.config = config or PipelineConfig()
        
        # Initialize components
        self._init_vector_store()
        self._init_chunker()
        self._init_retriever()
        self._init_orchestrator()
        self._init_agents()
        self._init_persistence()
        
        # Helper components
        self.parser_factory = ParserFactory()
        self.dispatcher = ChunkToAgentDispatcher()
        self.context_provider = RAGContextProvider(self.retriever)
        
        logger.info("CapEx RAG Pipeline initialized")
    
    def _init_vector_store(self):
        """Initialize vector store"""
        embedder = EmbeddingModel(self.config.embedding_model)
        
        store_config = ChromaDBConfig(
            collection_name=self.config.collection_name,
            persist_directory=self.config.vector_persist_dir,
            enable_caching=True,
            enable_hybrid=True
        )
        
        self.vector_store = EnhancedChromaDBStore(embedder, store_config)
    
    def _init_chunker(self):
        """Initialize adaptive chunker"""
        chunker_config = AdaptiveChunkerConfig(
            max_tokens=self.config.chunk_max_tokens,
            min_tokens=self.config.chunk_min_tokens,
            group_financial_sections=self.config.group_financial_sections,
            keep_budget_tables_intact=True
        )
        
        self.chunker = AdaptiveChunker(chunker_config)
    
    def _init_retriever(self):
        """Initialize CapEx retriever"""
        self.retriever = CapExRetriever(
            store=self.vector_store,
            use_hybrid=True
        )
    
    def _init_orchestrator(self):
        """Initialize orchestration components"""
        # Create executor registry
        self.executor_registry = {
            NodeKind.AGENT: AgentExecutor(self.agents),
            NodeKind.LLM: LLMExecutor(LLMClient(LLMConfig())),
            NodeKind.RAG: RAGExecutor(self.retriever),
            NodeKind.TOOL: ToolExecutor()
        }
        
        # Configure runner
        runner_config = RunnerConfig(
            max_parallel=self.config.max_parallel_agents,
            global_timeout=300.0,  # 5 minutes
            enable_caching=self.config.enable_caching,
            enable_metrics=True
        )
        
        self.plan_runner = PlanRunner(runner_config, self.executor_registry)
    
    def _init_agents(self):
        """Initialize agent registry"""
        self.agents = {
            "cost_estimator": CostEstimatorAgent(),
            "roi_estimator": ROIEstimatorAgent(),
            "description": DescriptionSuggesterAgent(),
            "justification": JustificationSuggesterAgent(),
            "proposal_number": ProposalNumberSuggesterAgent(),
            "autofill": AutofillAgent()
        }
    
    def _init_persistence(self):
        """Initialize persistence manager"""
        # Note: In production, inject the service
        proposal_service = CapExProposalService()
        
        self.persistence_manager = ResultPersistenceManager(
            self.vector_store,
            proposal_service
        )
    
    async def process_document(self,
                              file_path: str,
                              metadata: Optional[Dict[str, Any]] = None) -> ProcessingResult:
        """
        Process a CapEx document end-to-end.
        
        Args:
            file_path: Path to document file
            metadata: Additional metadata (user_id, account_id, etc.)
            
        Returns:
            ProcessingResult with autofilled data
        """
        start_time = time.time()
        metadata = metadata or {}
        errors = []
        
        try:
            # Step 1: Parse document
            logger.info(f"Parsing document: {file_path}")
            parser = self.parser_factory.get_parser(file_path)
            blocks = await parser.parse(file_path)
            
            if not blocks:
                raise ValueError("No content extracted from document")
            
            # Step 2: Chunk blocks
            logger.info(f"Chunking {len(blocks)} blocks")
            chunks = self.chunker.chunk(blocks)
            
            # Step 3: Store chunks in vector DB
            logger.info(f"Storing {len(chunks)} chunks in vector store")
            records = self._chunks_to_records(chunks, metadata)
            self.vector_store.add(records)
            
            # Step 4: Build orchestration plan
            logger.info("Building orchestration plan")
            steps = self.dispatcher.dispatch(chunks, metadata)
            
            plan = Plan(
                id=f"capex_{int(time.time())}",
                name="CapEx Document Processing",
                steps=steps,
                execution_mode=ExecutionMode.ADAPTIVE
            )
            
            # Step 5: Execute plan with agents
            logger.info("Executing orchestration plan")
            context = await self.plan_runner.run(
                plan,
                initial_context={
                    "chunks": chunks,
                    "metadata": metadata,
                    "file_path": file_path
                }
            )
            
            # Step 6: Aggregate results
            results = self._aggregate_results(context)
            
            # Step 7: Persist results
            logger.info("Persisting results")
            proposal_id = await self.persistence_manager.persist(
                results,
                chunks,
                metadata
            )
            
            # Calculate processing time
            processing_time = time.time() - start_time
            
            return ProcessingResult(
                success=True,
                proposal_id=proposal_id,
                autofilled_fields=results.get("form_data", {}),
                confidence_scores=results.get("confidence", {}),
                processing_time=processing_time,
                chunks_processed=len(chunks),
                agents_executed=[s.id for s in steps],
                metadata={
                    "file_name": Path(file_path).name,
                    "file_size": os.path.getsize(file_path),
                    "blocks_extracted": len(blocks)
                }
            )
            
        except Exception as e:
            logger.error(f"Pipeline error: {e}")
            errors.append(str(e))
            
            return ProcessingResult(
                success=False,
                processing_time=time.time() - start_time,
                errors=errors
            )
    
    def _chunks_to_records(self, 
                          chunks: List[Chunk],
                          metadata: Dict) -> List[VectorRecord]:
        """Convert chunks to vector records"""
        records = []
        
        for chunk in chunks:
            record = VectorRecord(
                id=chunk.metadata.chunk_id,
                text=chunk.text,
                metadata={
                    **chunk.metadata.__dict__,
                    "user_id": metadata.get("user_id"),
                    "account_id": metadata.get("account_id"),
                    "upload_time": datetime.utcnow().isoformat()
                }
            )
            records.append(record)
        
        return records
    
    def _aggregate_results(self, context: ExecutionContext) -> Dict[str, Any]:
        """Aggregate results from all agents"""
        aggregated = {
            "proposal_number": None,
            "estimated_cost": {},
            "roi_analysis": {},
            "description": "",
            "justification": "",
            "form_data": {},
            "confidence": {}
        }
        
        # Extract results from each step
        for step_id, result in context.results.items():
            if result.is_success() and result.output:
                if "proposal_number" in step_id:
                    aggregated["proposal_number"] = result.output.get("proposal_number")
                    aggregated["confidence"]["proposal_number"] = result.output.get("confidence", 0.9)
                    
                elif "cost" in step_id:
                    aggregated["estimated_cost"] = result.output.get("costs", {})
                    aggregated["confidence"]["cost"] = result.output.get("confidence", 0.8)
                    
                elif "roi" in step_id:
                    aggregated["roi_analysis"] = result.output.get("roi", {})
                    aggregated["confidence"]["roi"] = result.output.get("confidence", 0.7)
                    
                elif "description" in step_id:
                    aggregated["description"] = result.output.get("description", "")
                    aggregated["confidence"]["description"] = result.output.get("confidence", 0.85)
                    
                elif "justification" in step_id:
                    aggregated["justification"] = result.output.get("justification", "")
                    aggregated["confidence"]["justification"] = result.output.get("confidence", 0.8)
                    
                elif "autofill" in step_id:
                    aggregated["form_data"] = result.output.get("form", {})
        
        return aggregated
    
    async def search_similar_proposals(self, 
                                      query: str,
                                      filters: Optional[Dict] = None) -> List[Dict]:
        """
        Search for similar proposals in the knowledge base.
        
        Args:
            query: Search query
            filters: Optional filters
            
        Returns:
            List of similar proposals
        """
        capex_query = CapExQuery(
            text=query,
            filters=filters,
            top_k=10,
            expand=True
        )
        
        results = self.retriever.retrieve_capex(capex_query)
        
        return [
            {
                "id": chunk.id,
                "text": chunk.text[:200],  # First 200 chars
                "score": chunk.score,
                "metadata": chunk.metadata
            }
            for chunk in results
        ]


# Singleton instance
_pipeline_instance: Optional[CapExRAGPipeline] = None


def get_pipeline(config: Optional[PipelineConfig] = None) -> CapExRAGPipeline:
    """Get or create pipeline instance"""
    global _pipeline_instance
    
    if _pipeline_instance is None:
        _pipeline_instance = CapExRAGPipeline(config)
    
    return _pipeline_instance


# Example usage
if __name__ == "__main__":
    async def main():
        # Initialize pipeline
        pipeline = get_pipeline()
        
        # Process a document
        result = await pipeline.process_document(
            file_path="tests/data/capex_proposal.pdf",
            metadata={
                "user_id": "user123",
                "account_id": "account456"
            }
        )
        
        if result.success:
            print(f"Successfully processed document")
            print(f"Proposal ID: {result.proposal_id}")
            print(f"Processing time: {result.processing_time:.2f}s")
            print(f"Chunks processed: {result.chunks_processed}")
            print(f"Autofilled fields: {result.autofilled_fields}")
        else:
            print(f"Processing failed: {result.errors}")
    
    asyncio.run(main())