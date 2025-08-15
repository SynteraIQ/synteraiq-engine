# rag/pipeline/autofill_pipeline.py
"""
Autofill Pipeline - Orchestrates document processing for form autofilling.

This pipeline coordinates:
1. Document ingestion (RAG)
2. Information extraction (Agents)
3. Context enhancement (Retrieval)
4. Form population (Autofill)

It's domain-agnostic and can be specialized for different forms.
"""

from abc import abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol
import logging
import time

from .base_pipeline import BaseRAGPipeline, PipelineResult
from ..ingestion.chunkers.base_chunker import Chunk

from orchestrator.plan import Plan, Step, NodeKind
from orchestrator.runner import PlanRunner, ExecutionContext

logger = logging.getLogger(__name__)


@dataclass
class AutofillResult:
    """Result from autofill pipeline"""
    success: bool
    form_data: Dict[str, Any]
    confidence_scores: Dict[str, float]
    processing_time: float
    sources: List[Dict[str, Any]]  # Source chunks used
    metadata: Dict[str, Any]
    errors: List[str] = None


class FieldExtractor(Protocol):
    """Protocol for field extraction strategies"""
    async def extract(self, chunks: List[Chunk], context: Dict) -> Dict[str, Any]: ...


class AutofillPipeline(BaseRAGPipeline):
    """
    Base autofill pipeline that combines RAG with agent orchestration.
    
    This is the foundation for ALL autofill workflows (CapEx, HR, Legal, etc.).
    """
    
    def __init__(self,
                 plan_runner: PlanRunner,
                 field_extractors: Dict[str, FieldExtractor],
                 *args, **kwargs):
        """
        Initialize autofill pipeline.
        
        Args:
            plan_runner: Orchestration runner
            field_extractors: Map of field_name → extraction strategy
            *args, **kwargs: Base pipeline arguments
        """
        super().__init__(*args, **kwargs)
        self.plan_runner = plan_runner
        self.field_extractors = field_extractors
    
    async def process(self, 
                     file_path: str,
                     form_type: str,
                     **kwargs) -> AutofillResult:
        """
        Process document for form autofilling.
        
        Args:
            file_path: Path to document
            form_type: Type of form to autofill
            **kwargs: Additional arguments
            
        Returns:
            AutofillResult with populated form data
        """
        start_time = time.time()
        
        # Step 1: Ingest document into RAG
        ingest_result = await self.ingest_document(file_path, kwargs.get("metadata"))
        
        if not ingest_result.success:
            return AutofillResult(
                success=False,
                form_data={},
                confidence_scores={},
                processing_time=time.time() - start_time,
                sources=[],
                metadata={"form_type": form_type},
                errors=ingest_result.errors
            )
        
        # Step 2: Build extraction plan
        chunks = ingest_result.chunks
        extraction_plan = self._build_extraction_plan(chunks, form_type)
        
        # Step 3: Execute extraction with orchestrator
        context = await self.plan_runner.run(
            extraction_plan,
            initial_context={
                "chunks": chunks,
                "form_type": form_type,
                **kwargs
            }
        )
        
        # Step 4: Aggregate extracted fields
        form_data, confidence = self._aggregate_results(context)
        
        # Step 5: Enhance with RAG context
        enhanced_data = await self._enhance_with_rag(form_data, form_type)
        
        # Step 6: Get source attributions
        sources = self._get_sources(chunks, form_data)
        
        return AutofillResult(
            success=True,
            form_data=enhanced_data,
            confidence_scores=confidence,
            processing_time=time.time() - start_time,
            sources=sources,
            metadata={
                "form_type": form_type,
                "chunks_processed": len(chunks),
                "fields_extracted": len(form_data)
            }
        )
    
    @abstractmethod
    def _build_extraction_plan(self, 
                               chunks: List[Chunk],
                               form_type: str) -> Plan:
        """
        Build the extraction plan for the specific form type.
        
        Subclasses implement domain-specific logic.
        
        Args:
            chunks: Document chunks
            form_type: Type of form
            
        Returns:
            Orchestration plan
        """
        pass
    
    def _aggregate_results(self, 
                          context: ExecutionContext) -> tuple[Dict, Dict]:
        """
        Aggregate results from extraction steps.
        
        Args:
            context: Execution context with results
            
        Returns:
            Tuple of (form_data, confidence_scores)
        """
        form_data = {}
        confidence = {}
        
        for step_id, result in context.results.items():
            if result.is_success() and result.output:
                field_name = result.output.get("field_name")
                if field_name:
                    form_data[field_name] = result.output.get("value")
                    confidence[field_name] = result.output.get("confidence", 0.5)
        
        return form_data, confidence
    
    async def _enhance_with_rag(self, 
                               form_data: Dict,
                               form_type: str) -> Dict:
        """
        Enhance form data with RAG context.
        
        Args:
            form_data: Extracted form data
            form_type: Type of form
            
        Returns:
            Enhanced form data
        """
        enhanced = form_data.copy()
        
        # Search for similar forms
        similar_results = await self.search(
            f"{form_type} similar to {form_data}",
            top_k=3,
            filters={"form_type": form_type}
        )
        
        # Use similar forms to fill missing fields
        for result in similar_results:
            metadata = result.get("metadata", {})
            for field, value in metadata.items():
                if field not in enhanced or enhanced[field] is None:
                    enhanced[field] = value
        
        return enhanced
    
    def _get_sources(self, 
                    chunks: List[Chunk],
                    form_data: Dict) -> List[Dict]:
        """
        Get source attributions for extracted data.
        
        Args:
            chunks: Document chunks
            form_data: Extracted form data
            
        Returns:
            List of source references
        """
        sources = []
        
        # Simple attribution - match values to chunks
        for field, value in form_data.items():
            if value:
                for chunk in chunks:
                    if str(value).lower() in chunk.text.lower():
                        sources.append({
                            "field": field,
                            "value": value,
                            "source_text": chunk.text[:200],
                            "chunk_id": chunk.metadata.chunk_id,
                            "confidence": chunk.metadata.confidence
                        })
                        break
        
        return sources