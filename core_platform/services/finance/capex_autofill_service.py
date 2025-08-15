# core_platform/services/finance/capex_autofill_service_v2.py
"""
Unified CapEx Autofill Service - Single source of truth for CapEx form autofilling.

Combines the best of:
- LLM-based extraction (for simple documents)
- RAG-based enhancement (for context and history)
- Agent orchestration (for complex extraction)
- Confidence scoring (for transparency)
"""

import logging
import time
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import hashlib

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

# Document processing
from rag.ingestion.parsers.finance.capex import (
    CapExPDFParser,
    CapExWordParser,
    CapExSpreadsheetParser
)
from rag.ingestion.chunkers.adaptive_chunker import AdaptiveChunker, AdaptiveChunkerConfig
from rag.ingestion.chunkers.base_chunker import Chunk

# Vector store and retrieval
from rag.vectorstore.providers.enhanced_chromadb_store import (
    EnhancedChromaDBStore,
    ChromaDBConfig
)
from rag.vectorstore.base_store import VectorRecord, EmbeddingModel
from rag.retrieval.retrievers.capex_retriever import CapExRetriever, CapExQuery

# Orchestration
from orchestrator.plan import Plan, Step, NodeKind, ExecutionMode, RetryPolicy
from orchestrator.runner import PlanRunner, RunnerConfig, ExecutionContext

# Agents
from agents.common import (
    CostEstimatorAgent,
    ROIEstimatorAgent,
    DescriptionSuggesterAgent,
    JustificationSuggesterAgent,
    ProposalNumberSuggesterAgent
)

# LLM
from llm.client import LLMClient
from llm.config import LLMConfig

# Database
from core_platform.repositories.finance.capex import CapExProposalRepository
from core_platform.entities.finance.capex import CapExProposal

logger = logging.getLogger(__name__)


class ConfidenceLevel(Enum):
    """Confidence level categories"""
    HIGH = "high"       # 80-100% - Direct extraction
    MEDIUM = "medium"   # 50-79% - Inferred or partial
    LOW = "low"         # 20-49% - Weak inference
    NONE = "none"       # 0-19% - No confidence


@dataclass
class FieldExtraction:
    """Single field extraction result"""
    value: Any
    confidence: float
    source: str
    method: str  # llm, agent, rag, default
    reasoning: str
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    
    @property
    def confidence_level(self) -> ConfidenceLevel:
        if self.confidence >= 0.8:
            return ConfidenceLevel.HIGH
        elif self.confidence >= 0.5:
            return ConfidenceLevel.MEDIUM
        elif self.confidence >= 0.2:
            return ConfidenceLevel.LOW
        return ConfidenceLevel.NONE
    
    @property
    def requires_review(self) -> bool:
        return self.confidence < 0.7


@dataclass
class CapExForm:
    """Structured CapEx form data"""
    proposal_number: Optional[str] = None
    project_name: Optional[str] = None
    description: Optional[str] = None
    justification: Optional[str] = None
    estimated_cost: Optional[float] = None
    currency: str = "USD"
    roi_percentage: Optional[float] = None
    payback_months: Optional[int] = None
    department: Optional[str] = None
    vendor: Optional[str] = None
    timeline: Optional[str] = None
    risks: Optional[List[str]] = None
    
    # Metadata
    confidence_scores: Dict[str, float] = field(default_factory=dict)
    extraction_methods: Dict[str, str] = field(default_factory=dict)
    sources: Dict[str, str] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API response"""
        return {
            "proposal_number": self.proposal_number,
            "project_name": self.project_name,
            "description": self.description,
            "justification": self.justification,
            "estimated_cost": self.estimated_cost,
            "currency": self.currency,
            "roi_percentage": self.roi_percentage,
            "payback_months": self.payback_months,
            "department": self.department,
            "vendor": self.vendor,
            "timeline": self.timeline,
            "risks": self.risks,
            "metadata": {
                "confidence_scores": self.confidence_scores,
                "extraction_methods": self.extraction_methods,
                "sources": self.sources
            }
        }


class DocumentProcessor:
    """Handles document parsing and chunking"""
    
    def __init__(self):
        self.parsers = {
            '.pdf': CapExPDFParser(),
            '.docx': CapExWordParser(),
            '.doc': CapExWordParser(),
            '.xlsx': CapExSpreadsheetParser(),
            '.xls': CapExSpreadsheetParser()
        }
        
        self.chunker = AdaptiveChunker(
            AdaptiveChunkerConfig(
                max_tokens=512,
                group_financial_sections=True,
                keep_budget_tables_intact=True
            )
        )
    
    async def process(self, file_path: str) -> Tuple[List[Any], List[Chunk]]:
        """
        Process document into parsed blocks and chunks.
        
        Returns:
            Tuple of (parsed_blocks, chunks)
        """
        ext = Path(file_path).suffix.lower()
        parser = self.parsers.get(ext)
        
        if not parser:
            raise ValueError(f"Unsupported file type: {ext}")
        
        # Parse document
        blocks = await parser.parse(file_path)
        
        # Chunk for embedding
        chunks = self.chunker.chunk(blocks)
        
        return blocks, chunks


class ExtractionOrchestrator:
    """Orchestrates agent-based field extraction"""
    
    def __init__(self):
        # Initialize agents
        self.agents = {
            "cost_estimator": CostEstimatorAgent(),
            "roi_estimator": ROIEstimatorAgent(),
            "description": DescriptionSuggesterAgent(),
            "justification": JustificationSuggesterAgent(),
            "proposal_number": ProposalNumberSuggesterAgent()
        }
        
        # Initialize plan runner
        self.runner = PlanRunner(
            RunnerConfig(
                max_parallel=3,
                enable_caching=True,
                enable_metrics=True
            )
        )
    
    def build_extraction_plan(self, chunks: List[Chunk]) -> Plan:
        """Build orchestration plan for field extraction"""
        steps = []
        
        # Analyze what's extractable
        has_financial = any(c.metadata.is_financial for c in chunks)
        has_tables = any(c.metadata.contains_table for c in chunks)
        
        # Always generate proposal number
        steps.append(Step(
            id="proposal_number",
            name="Generate Proposal Number",
            kind=NodeKind.AGENT,
            params={"agent": "proposal_number"}
        ))
        
        # Extract costs if financial content exists
        if has_financial or has_tables:
            steps.append(Step(
                id="extract_costs",
                name="Extract Costs",
                kind=NodeKind.AGENT,
                params={
                    "agent": "cost_estimator",
                    "chunks": [c.to_dict() for c in chunks if c.metadata.is_financial][:5]
                },
                retry_policy=RetryPolicy(max_attempts=2)
            ))
            
            # Calculate ROI if costs available
            steps.append(Step(
                id="calculate_roi",
                name="Calculate ROI",
                kind=NodeKind.AGENT,
                params={
                    "agent": "roi_estimator",
                    "chunks": [c.to_dict() for c in chunks if c.metadata.is_financial][:3]
                },
                dependencies=["extract_costs"]
            ))
        
        # Generate description
        steps.append(Step(
            id="generate_description",
            name="Generate Description",
            kind=NodeKind.AGENT,
            params={
                "agent": "description",
                "chunks": [c.to_dict() for c in chunks[:3]]
            }
        ))
        
        # Generate justification (depends on all info)
        dependencies = ["generate_description"]
        if has_financial:
            dependencies.extend(["extract_costs", "calculate_roi"])
            
        steps.append(Step(
            id="generate_justification",
            name="Generate Justification",
            kind=NodeKind.AGENT,
            params={
                "agent": "justification",
                "chunks": [c.to_dict() for c in chunks[:5]]
            },
            dependencies=dependencies
        ))
        
        return Plan(
            id=f"capex_extraction_{int(time.time())}",
            name="CapEx Field Extraction",
            steps=steps,
            execution_mode=ExecutionMode.ADAPTIVE
        )
    
    async def extract_fields(self, chunks: List[Chunk]) -> Dict[str, FieldExtraction]:
        """
        Extract fields using orchestrated agents.
        
        Returns:
            Dictionary of field_name -> FieldExtraction
        """
        plan = self.build_extraction_plan(chunks)
        context = await self.runner.run(plan, initial_context={"chunks": chunks})
        
        # Convert results to FieldExtraction format
        extractions = {}
        
        for step_id, result in context.results.items():
            if result.is_success() and result.output:
                field_name = self._step_to_field(step_id)
                if field_name:
                    extractions[field_name] = FieldExtraction(
                        value=result.output.get("value"),
                        confidence=result.output.get("confidence", 0.7),
                        source=f"agent:{step_id}",
                        method="agent",
                        reasoning=result.output.get("reasoning", "Agent extraction")
                    )
        
        return extractions
    
    def _step_to_field(self, step_id: str) -> Optional[str]:
        """Map step ID to form field name"""
        mapping = {
            "proposal_number": "proposal_number",
            "extract_costs": "estimated_cost",
            "calculate_roi": "roi_percentage",
            "generate_description": "description",
            "generate_justification": "justification"
        }
        return mapping.get(step_id)


class RAGEnhancer:
    """Enhances extracted data with RAG context"""
    
    def __init__(self):
        # Initialize vector store
        embedder = EmbeddingModel("sentence-transformers/all-MiniLM-L6-v2")
        self.vector_store = EnhancedChromaDBStore(
            embedder,
            ChromaDBConfig(
                collection_name="capex_documents",
                persist_directory="./data/capex_vectors",
                enable_caching=True
            )
        )
        
        # Initialize retriever
        self.retriever = CapExRetriever(
            store=self.vector_store,
            use_hybrid=True
        )
    
    async def store_document(self, chunks: List[Chunk], metadata: Dict[str, Any]):
        """Store document chunks for future RAG"""
        records = []
        for chunk in chunks:
            record = VectorRecord(
                id=f"{chunk.metadata.chunk_id}_{int(time.time())}",
                text=chunk.text,
                metadata={
                    **chunk.metadata.__dict__,
                    **metadata
                }
            )
            records.append(record)
        
        self.vector_store.add(records)
    
    async def enhance_with_similar(self, 
                                  form: CapExForm,
                                  query_context: str) -> CapExForm:
        """
        Enhance form with data from similar proposals.
        
        Args:
            form: Current form data
            query_context: Context for similarity search
            
        Returns:
            Enhanced form
        """
        # Search for similar proposals
        query = CapExQuery(
            text=query_context,
            top_k=5,
            expand=True
        )
        
        similar_chunks = self.retriever.retrieve_capex(query)
        
        # Extract patterns from similar proposals
        for chunk in similar_chunks:
            metadata = chunk.metadata
            
            # Fill missing vendor if found
            if not form.vendor and metadata.get("vendor"):
                form.vendor = metadata["vendor"]
                form.confidence_scores["vendor"] = 0.6
                form.extraction_methods["vendor"] = "rag_similar"
                form.sources["vendor"] = f"similar:{chunk.id}"
            
            # Use average timeline if missing
            if not form.timeline and metadata.get("timeline"):
                form.timeline = metadata["timeline"]
                form.confidence_scores["timeline"] = 0.5
                form.extraction_methods["timeline"] = "rag_average"
                form.sources["timeline"] = f"similar:{chunk.id}"
        
        return form


class CapExAutofillService:
    """
    Unified CapEx autofill service - THE single source of truth.
    
    Combines document processing, agent extraction, RAG enhancement,
    and confidence scoring into one clean service.
    """
    
    def __init__(self, session: Optional[AsyncSession] = None):
        """Initialize the unified service"""
        self.session = session
        
        # Initialize components
        self.document_processor = DocumentProcessor()
        self.extraction_orchestrator = ExtractionOrchestrator()
        self.rag_enhancer = RAGEnhancer()
        
        # Initialize LLM for simple extraction
        self.llm_client = LLMClient(LLMConfig())
        
        # Repository for persistence
        self.proposal_repository = CapExProposalRepository(session) if session else None
        
        logger.info("Initialized unified CapEx autofill service")
    
    async def autofill_from_document(self,
                                    file: UploadFile,
                                    user_context: Dict[str, Any]) -> CapExForm:
        """
        Main entry point for CapEx form autofilling.
        
        Args:
            file: Uploaded document
            user_context: User and account information
            
        Returns:
            Populated CapEx form with confidence scores
        """
        start_time = time.time()
        
        # Save uploaded file temporarily
        temp_path = await self._save_temp_file(file)
        
        try:
            # 1. Process document
            logger.info(f"Processing document: {file.filename}")
            blocks, chunks = await self.document_processor.process(temp_path)
            
            # 2. Store in vector database for RAG
            await self.rag_enhancer.store_document(
                chunks,
                {
                    "filename": file.filename,
                    "user_id": user_context.get("user_id"),
                    "account_id": user_context.get("account_id"),
                    "upload_time": time.time()
                }
            )
            
            # 3. Extract fields using agents
            logger.info("Extracting fields with agents")
            extractions = await self.extraction_orchestrator.extract_fields(chunks)
            
            # 4. Build form from extractions
            form = self._build_form(extractions)
            
            # 5. Enhance with RAG context
            logger.info("Enhancing with RAG context")
            query_context = f"{form.project_name or ''} {form.description or ''}"
            form = await self.rag_enhancer.enhance_with_similar(form, query_context)
            
            # 6. Fill missing critical fields with LLM
            form = await self._fill_missing_with_llm(form, chunks)
            
            # 7. Persist if repository available
            if self.proposal_repository:
                await self._persist_proposal(form, user_context)
            
            # Log performance
            processing_time = time.time() - start_time
            logger.info(f"Autofill completed in {processing_time:.2f}s")
            
            return form
            
        finally:
            # Cleanup temp file
            Path(temp_path).unlink(missing_ok=True)
    
    async def autofill_from_text(self,
                                text: str,
                                user_context: Dict[str, Any]) -> CapExForm:
        """
        Autofill from raw text (simpler path).
        
        Args:
            text: Raw text input
            user_context: User and account information
            
        Returns:
            Populated CapEx form
        """
        # Direct LLM extraction for simple text
        prompt = f"""
        Extract CapEx proposal information from this text:
        
        {text}
        
        Extract: project_name, description, estimated_cost, justification, roi_percentage
        """
        
        response = await self.llm_client.complete(prompt)
        
        # Parse response and build form
        form = CapExForm()
        # ... parsing logic ...
        
        return form
    
    def _build_form(self, extractions: Dict[str, FieldExtraction]) -> CapExForm:
        """Build form from field extractions"""
        form = CapExForm()
        
        for field_name, extraction in extractions.items():
            if hasattr(form, field_name):
                setattr(form, field_name, extraction.value)
                form.confidence_scores[field_name] = extraction.confidence
                form.extraction_methods[field_name] = extraction.method
                form.sources[field_name] = extraction.source
        
        return form
    
    async def _fill_missing_with_llm(self, 
                                    form: CapExForm,
                                    chunks: List[Chunk]) -> CapExForm:
        """Fill critical missing fields using LLM"""
        # Check for missing critical fields
        if not form.project_name and chunks:
            # Try to extract from first chunk
            prompt = f"Extract project name from: {chunks[0].text[:500]}"
            response = await self.llm_client.complete(prompt)
            if response:
                form.project_name = response
                form.confidence_scores["project_name"] = 0.6
                form.extraction_methods["project_name"] = "llm_fallback"
        
        return form
    
    async def _save_temp_file(self, file: UploadFile) -> str:
        """Save uploaded file temporarily"""
        temp_dir = Path("./temp")
        temp_dir.mkdir(exist_ok=True)
        
        temp_path = temp_dir / f"{int(time.time())}_{file.filename}"
        
        content = await file.read()
        temp_path.write_bytes(content)
        
        return str(temp_path)
    
    async def _persist_proposal(self, form: CapExForm, user_context: Dict[str, Any]):
        """Persist proposal to database"""
        if not self.proposal_repository:
            return
        
        proposal = CapExProposal(
            proposal_no=form.proposal_number or f"PROP-{int(time.time())}",
            project_name=form.project_name,
            description=form.description,
            justification=form.justification,
            estimated_cost=form.estimated_cost,
            currency=form.currency,
            roi_percentage=form.roi_percentage,
            payback_period_months=form.payback_months,
            department=form.department,
            vendor_name=form.vendor,
            created_by=user_context.get("user_id"),
            account_id=user_context.get("account_id")
        )
        
        await self.proposal_repository.create(proposal)
    
    def get_field_confidence(self, form: CapExForm, field_name: str) -> Dict[str, Any]:
        """
        Get detailed confidence information for a specific field.
        
        Returns:
            Dictionary with confidence details
        """
        return {
            "field": field_name,
            "value": getattr(form, field_name, None),
            "confidence": form.confidence_scores.get(field_name, 0),
            "confidence_level": self._get_confidence_level(
                form.confidence_scores.get(field_name, 0)
            ),
            "method": form.extraction_methods.get(field_name, "unknown"),
            "source": form.sources.get(field_name, "unknown"),
            "requires_review": form.confidence_scores.get(field_name, 0) < 0.7
        }
    
    def _get_confidence_level(self, confidence: float) -> str:
        """Convert confidence score to level"""
        if confidence >= 0.8:
            return "high"
        elif confidence >= 0.5:
            return "medium"
        elif confidence >= 0.2:
            return "low"
        return "none"


# Singleton instance management
_service_instance: Optional[CapExAutofillService] = None


def get_capex_autofill_service(session: Optional[AsyncSession] = None) -> CapExAutofillService:
    """Get or create service instance"""
    global _service_instance
    
    if _service_instance is None:
        _service_instance = CapExAutofillService(session)
    
    return _service_instance


# For dependency injection in FastAPI
async def get_autofill_service(session: AsyncSession) -> CapExAutofillService:
    """FastAPI dependency for autofill service"""
    return CapExAutofillService(session)