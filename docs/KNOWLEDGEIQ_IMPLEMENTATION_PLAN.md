# KnowledgeIQ Implementation Plan

## Executive Summary

KnowledgeIQ is the foundational intelligence layer of SynteraIQ, transforming decades of organizational documents into a searchable, intelligent knowledge base using RAG (Retrieval-Augmented Generation) technology. This implementation plan provides a complete technical roadmap for building KnowledgeIQ with document ingestion, processing pipelines, SME review workflows, and continuous learning capabilities.

---

## System Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                     KnowledgeIQ Platform                      │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐│
│  │Document  │──▶│Processing│──▶│   RAG    │──▶│  Query   ││
│  │Ingestion │   │ Pipeline │   │  Engine  │   │Interface ││
│  └──────────┘   └──────────┘   └──────────┘   └──────────┘│
│        │              │              │              │        │
│        ▼              ▼              ▼              ▼        │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐│
│  │ Storage  │   │  Chunk   │   │  Vector  │   │    LLM   ││
│  │   (S3)   │   │    DB    │   │    DB    │   │ Service  ││
│  └──────────┘   └──────────┘   └──────────┘   └──────────┘│
│                                                              │
│  ┌──────────────────────────────────────────────────────┐  │
│  │            SME Review & Feedback Loop                │  │
│  └──────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## Phase 1: Foundation (Weeks 1-2)

### 1.1 Database Schema Setup

Create the core entities for KnowledgeIQ:

```python
# core_platform/entities/knowledge/__init__.py
from .document import KnowledgeDocument, DocumentStatus, DocumentType
from .chunk import DocumentChunk, ChunkStrategy
from .review import DocumentReview, ReviewDecision
from .query import KnowledgeQuery, LearningFeedback
from .workflow import WorkflowTemplate
```

### 1.2 Create Migration

```bash
# Generate migration
alembic revision --autogenerate -m "Add KnowledgeIQ entities"

# Apply migration
alembic upgrade head
```

### 1.3 Vector Database Setup

```python
# infrastructure/vector_db.py
import os
from typing import List, Dict, Any
from pinecone import Pinecone, ServerlessSpec
import weaviate
from qdrant_client import QdrantClient

class VectorDBManager:
    """Manage vector database connections"""
    
    def __init__(self, provider: str = "pinecone"):
        self.provider = provider
        self._init_client()
    
    def _init_client(self):
        if self.provider == "pinecone":
            self.client = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
            self.index = self.client.Index("knowledge-docs")
        elif self.provider == "weaviate":
            self.client = weaviate.Client(
                url=os.getenv("WEAVIATE_URL"),
                auth_client_secret=weaviate.AuthApiKey(os.getenv("WEAVIATE_API_KEY"))
            )
        elif self.provider == "qdrant":
            self.client = QdrantClient(
                url=os.getenv("QDRANT_URL"),
                api_key=os.getenv("QDRANT_API_KEY")
            )
```

---

## Phase 2: Document Ingestion Service (Week 3)

### 2.1 Document Ingestion Service

```python
# core_platform/services/knowledge/document_ingestion_service.py
from typing import Optional, List, BinaryIO
from uuid import UUID
import hashlib
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.entities.knowledge import KnowledgeDocument, DocumentStatus
from core_platform.repositories.knowledge import DocumentRepository
from core_platform.services.storage import StorageService

class DocumentIngestionService(BaseService):
    """Service for ingesting documents into KnowledgeIQ"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._repo = DocumentRepository(session)
        self._storage = StorageService()
    
    async def ingest_document(
        self,
        file: BinaryIO,
        filename: str,
        workspace_id: UUID,
        user_id: UUID,
        metadata: Optional[Dict] = None
    ) -> ServiceResult:
        """
        Ingest a new document into the system
        """
        try:
            # Calculate file hash for deduplication
            file_content = file.read()
            file_hash = hashlib.sha256(file_content).hexdigest()
            
            # Check for duplicates
            existing = await self._repo.find_by_hash(workspace_id, file_hash)
            if existing:
                return ServiceResult.error_result(
                    message="Document already exists",
                    errors=["duplicate_document"],
                    data={"document_id": str(existing.id)}
                )
            
            # Upload to storage
            storage_path = f"documents/{workspace_id}/{file_hash}/{filename}"
            storage_url = await self._storage.upload(file_content, storage_path)
            
            # Create document record
            document = KnowledgeDocument(
                title=metadata.get("title", filename),
                description=metadata.get("description"),
                file_name=filename,
                file_path=storage_url,
                file_size=len(file_content),
                file_hash=file_hash,
                workspace_id=workspace_id,
                uploaded_by=user_id,
                status=DocumentStatus.UPLOADED,
                tags=metadata.get("tags", []),
                category=metadata.get("category"),
                source=metadata.get("source", "manual_upload")
            )
            
            await self._repo.create(document)
            
            # Trigger processing pipeline
            await self._trigger_processing_pipeline(document.id)
            
            return ServiceResult.success_result(
                data={"document_id": str(document.id)},
                message="Document uploaded successfully"
            )
            
        except Exception as e:
            return ServiceResult.error_result(
                message="Failed to ingest document",
                errors=[str(e)]
            )
    
    async def _trigger_processing_pipeline(self, document_id: UUID):
        """Trigger async processing pipeline"""
        from core_platform.tasks import process_document
        process_document.delay(str(document_id))
```

### 2.2 File Type Detection and Parsing

```python
# core_platform/services/knowledge/parsers/__init__.py
from typing import Dict, Any, Protocol
import magic
from abc import abstractmethod

class DocumentParser(Protocol):
    """Protocol for document parsers"""
    
    @abstractmethod
    async def parse(self, file_path: str) -> Dict[str, Any]:
        """Parse document and extract content"""
        ...

class ParserFactory:
    """Factory for creating appropriate parser"""
    
    @staticmethod
    def get_parser(file_path: str) -> DocumentParser:
        mime = magic.from_file(file_path, mime=True)
        
        if mime == "application/pdf":
            from .pdf_parser import PDFParser
            return PDFParser()
        elif mime in ["application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"]:
            from .word_parser import WordParser
            return WordParser()
        elif mime in ["application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"]:
            from .excel_parser import ExcelParser
            return ExcelParser()
        else:
            from .text_parser import TextParser
            return TextParser()
```

---

## Phase 3: Processing Pipeline (Week 4)

### 3.1 Document Processing Pipeline

```python
# core_platform/services/knowledge/processing_pipeline.py
from typing import List, Dict, Any
from uuid import UUID
from celery import chain
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.knowledge import (
    KnowledgeDocument, DocumentStatus, 
    DocumentChunk, ChunkStrategy
)

class DocumentProcessingPipeline:
    """Orchestrates document processing workflow"""
    
    def __init__(self, document_id: UUID):
        self.document_id = document_id
        self.workflow_steps = []
    
    async def execute(self):
        """Execute the processing pipeline"""
        async with get_async_session() as session:
            document = await self._get_document(session)
            
            # Step 1: Parse Document
            parsed_content = await self._parse_document(document)
            
            # Step 2: Chunk Document
            chunks = await self._chunk_document(document, parsed_content)
            
            # Step 3: Generate Embeddings
            embeddings = await self._generate_embeddings(chunks)
            
            # Step 4: Store in Vector DB
            await self._store_vectors(document, chunks, embeddings)
            
            # Step 5: Extract Metadata
            metadata = await self._extract_metadata(parsed_content)
            
            # Step 6: Generate Q&A Pairs
            qa_pairs = await self._generate_qa_pairs(chunks)
            
            # Step 7: Quality Check
            quality_score = await self._quality_check(document, chunks)
            
            # Step 8: Trigger Review if needed
            if quality_score < 0.9 or document.requires_review:
                await self._trigger_review(document)
            else:
                await self._auto_approve(document)
    
    async def _parse_document(self, document: KnowledgeDocument) -> Dict:
        """Parse document content"""
        from core_platform.services.knowledge.parsers import ParserFactory
        
        parser = ParserFactory.get_parser(document.file_path)
        content = await parser.parse(document.file_path)
        
        # Update document status
        document.status = DocumentStatus.PARSED
        document.page_count = content.get("page_count")
        document.word_count = content.get("word_count")
        
        return content
    
    async def _chunk_document(
        self, 
        document: KnowledgeDocument, 
        content: Dict
    ) -> List[DocumentChunk]:
        """Chunk document into smaller pieces"""
        from core_platform.services.knowledge.chunking import ChunkingService
        
        chunker = ChunkingService(strategy=ChunkStrategy.SEMANTIC)
        chunks_data = await chunker.chunk(
            text=content["text"],
            max_tokens=512,
            overlap=50
        )
        
        # Create chunk entities
        chunks = []
        for idx, chunk_data in enumerate(chunks_data):
            chunk = DocumentChunk(
                document_id=document.id,
                chunk_index=idx,
                chunk_text=chunk_data["text"],
                chunk_tokens=chunk_data["tokens"],
                page_number=chunk_data.get("page"),
                section_title=chunk_data.get("section"),
                chunk_metadata=chunk_data.get("metadata", {})
            )
            chunks.append(chunk)
        
        document.status = DocumentStatus.CHUNKED
        return chunks
    
    async def _generate_embeddings(
        self, 
        chunks: List[DocumentChunk]
    ) -> List[List[float]]:
        """Generate embeddings for chunks"""
        from core_platform.services.knowledge.embeddings import EmbeddingService
        
        embedder = EmbeddingService(model="text-embedding-3-small")
        
        texts = [chunk.chunk_text for chunk in chunks]
        embeddings = await embedder.generate_batch(texts)
        
        # Update chunks with embeddings
        for chunk, embedding in zip(chunks, embeddings):
            chunk.embedding_vector = embedding
            chunk.embedding_dimension = len(embedding)
        
        return embeddings
```

### 3.2 Chunking Service

```python
# core_platform/services/knowledge/chunking.py
from typing import List, Dict, Any
from langchain.text_splitter import (
    RecursiveCharacterTextSplitter,
    TokenTextSplitter,
    SentenceTransformersTokenTextSplitter
)
import tiktoken

class ChunkingService:
    """Service for chunking documents"""
    
    def __init__(self, strategy: ChunkStrategy = ChunkStrategy.SEMANTIC):
        self.strategy = strategy
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
    
    async def chunk(
        self,
        text: str,
        max_tokens: int = 512,
        overlap: int = 50
    ) -> List[Dict[str, Any]]:
        """Chunk text into smaller pieces"""
        
        if self.strategy == ChunkStrategy.SEMANTIC:
            return await self._semantic_chunk(text, max_tokens, overlap)
        elif self.strategy == ChunkStrategy.FIXED_SIZE:
            return await self._fixed_size_chunk(text, max_tokens, overlap)
        elif self.strategy == ChunkStrategy.SENTENCE:
            return await self._sentence_chunk(text, max_tokens)
        else:
            return await self._recursive_chunk(text, max_tokens, overlap)
    
    async def _semantic_chunk(
        self, 
        text: str, 
        max_tokens: int,
        overlap: int
    ) -> List[Dict]:
        """Semantic chunking based on content structure"""
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=max_tokens * 4,  # Approximate chars
            chunk_overlap=overlap * 4,
            separators=["\n\n", "\n", ". ", " ", ""],
            length_function=lambda x: len(self.tokenizer.encode(x))
        )
        
        chunks = splitter.split_text(text)
        
        return [
            {
                "text": chunk,
                "tokens": len(self.tokenizer.encode(chunk)),
                "metadata": {
                    "strategy": "semantic",
                    "max_tokens": max_tokens
                }
            }
            for chunk in chunks
        ]
```

---

## Phase 4: RAG Engine (Week 5)

### 4.1 RAG Service Implementation

```python
# core_platform/services/knowledge/rag_service.py
from typing import List, Dict, Any, Optional
from uuid import UUID
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from infrastructure.vector_db import VectorDBManager
from core_platform.services.knowledge.embeddings import EmbeddingService
from core_platform.services.llm import LLMService

class RAGService(BaseService):
    """RAG (Retrieval-Augmented Generation) service"""
    
    def __init__(self, session: AsyncSession, workspace_id: UUID):
        super().__init__(session)
        self.workspace_id = workspace_id
        self.vector_db = VectorDBManager()
        self.embedder = EmbeddingService()
        self.llm = LLMService()
    
    async def query(
        self,
        query_text: str,
        top_k: int = 5,
        filters: Optional[Dict] = None,
        include_sources: bool = True
    ) -> ServiceResult:
        """
        Execute RAG query
        """
        try:
            # Step 1: Generate query embedding
            query_embedding = await self.embedder.generate(query_text)
            
            # Step 2: Retrieve relevant chunks
            retrieved_chunks = await self._retrieve_chunks(
                query_embedding,
                top_k,
                filters
            )
            
            if not retrieved_chunks:
                return ServiceResult.error_result(
                    message="No relevant information found",
                    errors=["no_results"]
                )
            
            # Step 3: Re-rank results
            reranked_chunks = await self._rerank_chunks(
                query_text,
                retrieved_chunks
            )
            
            # Step 4: Generate answer
            answer = await self._generate_answer(
                query_text,
                reranked_chunks
            )
            
            # Step 5: Format response
            response = {
                "answer": answer,
                "confidence": self._calculate_confidence(reranked_chunks),
            }
            
            if include_sources:
                response["sources"] = self._format_sources(reranked_chunks)
            
            # Step 6: Log query for learning
            await self._log_query(
                query_text,
                query_embedding,
                retrieved_chunks,
                answer
            )
            
            return ServiceResult.success_result(data=response)
            
        except Exception as e:
            return ServiceResult.error_result(
                message="Query failed",
                errors=[str(e)]
            )
    
    async def _retrieve_chunks(
        self,
        query_embedding: List[float],
        top_k: int,
        filters: Optional[Dict]
    ) -> List[Dict]:
        """Retrieve relevant chunks from vector DB"""
        
        # Build filter query
        vector_filters = {
            "workspace_id": str(self.workspace_id),
            "status": "published"
        }
        
        if filters:
            vector_filters.update(filters)
        
        # Query vector database
        results = self.vector_db.query(
            vector=query_embedding,
            top_k=top_k * 2,  # Get more for re-ranking
            filter=vector_filters,
            include_metadata=True
        )
        
        # Fetch chunk details from database
        chunks = []
        for result in results:
            chunk = await self._get_chunk_details(result["id"])
            if chunk:
                chunks.append({
                    "chunk": chunk,
                    "score": result["score"],
                    "metadata": result.get("metadata", {})
                })
        
        return chunks
    
    async def _rerank_chunks(
        self,
        query: str,
        chunks: List[Dict]
    ) -> List[Dict]:
        """Re-rank chunks using cross-encoder"""
        from sentence_transformers import CrossEncoder
        
        model = CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')
        
        # Prepare pairs for re-ranking
        pairs = [[query, chunk["chunk"].chunk_text] for chunk in chunks]
        
        # Get re-ranking scores
        scores = model.predict(pairs)
        
        # Combine with original scores
        for i, chunk in enumerate(chunks):
            chunk["rerank_score"] = scores[i]
            chunk["combined_score"] = (
                0.3 * chunk["score"] + 0.7 * chunk["rerank_score"]
            )
        
        # Sort by combined score
        chunks.sort(key=lambda x: x["combined_score"], reverse=True)
        
        return chunks[:5]  # Return top 5 after re-ranking
    
    async def _generate_answer(
        self,
        query: str,
        chunks: List[Dict]
    ) -> str:
        """Generate answer using LLM"""
        
        # Prepare context
        context = "\n\n".join([
            f"[Source {i+1}]: {chunk['chunk'].chunk_text}"
            for i, chunk in enumerate(chunks)
        ])
        
        # Create prompt
        prompt = f"""You are a helpful AI assistant answering questions based on the provided context.
        
Context:
{context}

Question: {query}

Instructions:
1. Answer based ONLY on the provided context
2. If the context doesn't contain the answer, say so
3. Cite sources using [Source N] format
4. Be concise but complete

Answer:"""
        
        # Generate answer
        response = await self.llm.generate(
            prompt,
            max_tokens=500,
            temperature=0.3
        )
        
        return response
```

### 4.2 Embedding Service

```python
# core_platform/services/knowledge/embeddings.py
from typing import List, Optional
import openai
import numpy as np
from tenacity import retry, stop_after_attempt, wait_exponential

class EmbeddingService:
    """Service for generating embeddings"""
    
    def __init__(self, model: str = "text-embedding-3-small"):
        self.model = model
        self.client = openai.AsyncOpenAI()
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def generate(self, text: str) -> List[float]:
        """Generate embedding for single text"""
        response = await self.client.embeddings.create(
            model=self.model,
            input=text
        )
        return response.data[0].embedding
    
    async def generate_batch(
        self,
        texts: List[str],
        batch_size: int = 100
    ) -> List[List[float]]:
        """Generate embeddings for multiple texts"""
        embeddings = []
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            response = await self.client.embeddings.create(
                model=self.model,
                input=batch
            )
            embeddings.extend([e.embedding for e in response.data])
        
        return embeddings
```

---

## Phase 5: SME Review Workflow (Week 6)

### 5.1 Review Assignment Service

```python
# core_platform/services/knowledge/review_service.py
from typing import Optional, List
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.entities.knowledge import (
    DocumentReview, ReviewDecision, KnowledgeDocument
)

class ReviewService(BaseService):
    """Service for managing document reviews"""
    
    async def assign_review(
        self,
        document_id: UUID,
        reviewer_id: UUID,
        priority: int = 5
    ) -> ServiceResult:
        """Assign document for review"""
        
        # Check if review already exists
        existing = await self._get_existing_review(document_id, reviewer_id)
        if existing and existing.status != "completed":
            return ServiceResult.error_result(
                message="Review already assigned",
                errors=["duplicate_assignment"]
            )
        
        # Create review assignment
        review = DocumentReview(
            document_id=document_id,
            reviewer_id=reviewer_id,
            status="pending",
            assigned_at=datetime.utcnow()
        )
        
        await self._repo.create(review)
        
        # Send notification
        await self._notify_reviewer(reviewer_id, document_id)
        
        return ServiceResult.success_result(
            data={"review_id": str(review.id)},
            message="Review assigned successfully"
        )
    
    async def submit_review(
        self,
        review_id: UUID,
        decision: ReviewDecision,
        feedback: Dict[str, Any]
    ) -> ServiceResult:
        """Submit review feedback"""
        
        review = await self._get_review(review_id)
        if not review:
            return ServiceResult.error_result(
                message="Review not found",
                errors=["review_not_found"]
            )
        
        # Update review
        review.decision = decision
        review.completed_at = datetime.utcnow()
        review.status = "completed"
        review.overall_quality_score = feedback.get("quality_score")
        review.accuracy_score = feedback.get("accuracy_score")
        review.completeness_score = feedback.get("completeness_score")
        review.relevance_score = feedback.get("relevance_score")
        review.feedback_summary = feedback.get("summary")
        review.suggested_changes = feedback.get("changes", {})
        review.flagged_sections = feedback.get("flagged_sections", {})
        review.reviewed_chunks = feedback.get("reviewed_chunks", {})
        
        await self._repo.update(review)
        
        # Update document based on decision
        await self._process_review_decision(review)
        
        # Trigger learning if feedback provided
        if review.suggested_changes:
            await self._trigger_learning(review)
        
        return ServiceResult.success_result(
            message="Review submitted successfully"
        )
    
    async def _process_review_decision(self, review: DocumentReview):
        """Process review decision"""
        document = await self._get_document(review.document_id)
        
        if review.decision == ReviewDecision.APPROVE:
            document.status = DocumentStatus.APPROVED
            document.confidence_score = review.overall_quality_score / 10
            
            # Auto-publish if score is high
            if review.overall_quality_score >= 8:
                document.status = DocumentStatus.PUBLISHED
                await self._publish_to_vector_db(document)
                
        elif review.decision == ReviewDecision.REJECT:
            document.status = DocumentStatus.REJECTED
            
        elif review.decision == ReviewDecision.REQUEST_CHANGES:
            document.status = DocumentStatus.REVIEW_PENDING
            await self._apply_suggested_changes(document, review.suggested_changes)
            
        elif review.decision == ReviewDecision.ESCALATE:
            await self._escalate_review(review)
        
        await self._repo.update(document)
```

### 5.2 Review UI Components

```python
# api_gateway/routers/knowledge/review.py
from fastapi import APIRouter, Depends, HTTPException
from typing import List, Optional
from uuid import UUID

from api_gateway.contracts.knowledge import (
    ReviewAssignmentRequest,
    ReviewSubmissionRequest,
    ReviewResponse,
    DocumentReviewList
)
from core_platform.services.knowledge.review_service import ReviewService

router = APIRouter(prefix="/knowledge/reviews", tags=["knowledge-reviews"])

@router.post("/assign", response_model=ReviewResponse)
async def assign_review(
    request: ReviewAssignmentRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Assign document for review"""
    service = ReviewService(session)
    result = await service.assign_review(
        document_id=request.document_id,
        reviewer_id=request.reviewer_id or current_user.id,
        priority=request.priority
    )
    
    if not result.success:
        raise HTTPException(400, detail=result.errors)
    
    return ReviewResponse(
        success=True,
        review_id=result.data["review_id"],
        message=result.message
    )

@router.get("/pending", response_model=DocumentReviewList)
async def get_pending_reviews(
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Get pending reviews for current user"""
    service = ReviewService(session)
    result = await service.get_pending_reviews(current_user.id)
    
    return DocumentReviewList(
        reviews=result.data["reviews"],
        total=result.data["total"]
    )

@router.post("/{review_id}/submit", response_model=ReviewResponse)
async def submit_review(
    review_id: UUID,
    request: ReviewSubmissionRequest,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Submit review feedback"""
    service = ReviewService(session)
    
    # Verify reviewer
    review = await service.get_review(review_id)
    if review.reviewer_id != current_user.id:
        raise HTTPException(403, detail="Not authorized to submit this review")
    
    result = await service.submit_review(
        review_id=review_id,
        decision=request.decision,
        feedback={
            "quality_score": request.quality_score,
            "accuracy_score": request.accuracy_score,
            "completeness_score": request.completeness_score,
            "relevance_score": request.relevance_score,
            "summary": request.feedback_summary,
            "changes": request.suggested_changes,
            "flagged_sections": request.flagged_sections,
            "reviewed_chunks": request.reviewed_chunks
        }
    )
    
    if not result.success:
        raise HTTPException(400, detail=result.errors)
    
    return ReviewResponse(
        success=True,
        message="Review submitted successfully"
    )
```

---

## Phase 6: Continuous Learning (Week 7)

### 6.1 Learning Service

```python
# core_platform/services/knowledge/learning_service.py
from typing import Dict, Any, List
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.entities.knowledge import (
    LearningFeedback, KnowledgeQuery, DocumentChunk
)

class LearningService(BaseService):
    """Service for continuous learning and improvement"""
    
    async def collect_feedback(
        self,
        query_id: UUID,
        user_id: UUID,
        feedback_type: str,
        content: Dict[str, Any]
    ) -> ServiceResult:
        """Collect user feedback on query results"""
        
        feedback = LearningFeedback(
            query_id=query_id,
            feedback_type=feedback_type,
            original_content=content.get("original"),
            suggested_content=content.get("suggested"),
            feedback_reason=content.get("reason"),
            provided_by=user_id,
            processed=False
        )
        
        await self._repo.create(feedback)
        
        # Trigger async processing
        await self._process_feedback_async(feedback.id)
        
        return ServiceResult.success_result(
            message="Feedback recorded"
        )
    
    async def process_feedback_batch(self):
        """Process pending feedback in batch"""
        
        # Get unprocessed feedback
        pending_feedback = await self._repo.get_unprocessed_feedback(limit=100)
        
        for feedback in pending_feedback:
            try:
                await self._process_single_feedback(feedback)
                feedback.processed = True
                await self._repo.update(feedback)
            except Exception as e:
                logger.error(f"Failed to process feedback {feedback.id}: {e}")
    
    async def _process_single_feedback(self, feedback: LearningFeedback):
        """Process individual feedback item"""
        
        if feedback.feedback_type == "correction":
            await self._handle_correction(feedback)
        elif feedback.feedback_type == "addition":
            await self._handle_addition(feedback)
        elif feedback.feedback_type == "quality":
            await self._handle_quality_feedback(feedback)
    
    async def _handle_correction(self, feedback: LearningFeedback):
        """Handle correction feedback"""
        
        # Find affected chunks
        query = await self._get_query(feedback.query_id)
        affected_chunk_ids = [
            chunk["chunk_id"] 
            for chunk in query.retrieved_chunks
        ]
        
        # Update chunks with correction
        for chunk_id in affected_chunk_ids:
            chunk = await self._get_chunk(chunk_id)
            if chunk:
                # Store original for rollback
                chunk.chunk_metadata = chunk.chunk_metadata or {}
                chunk.chunk_metadata["corrections"] = chunk.chunk_metadata.get("corrections", [])
                chunk.chunk_metadata["corrections"].append({
                    "original": feedback.original_content,
                    "corrected": feedback.suggested_content,
                    "reason": feedback.feedback_reason,
                    "timestamp": datetime.utcnow().isoformat(),
                    "user_id": str(feedback.provided_by)
                })
                
                # Update importance score based on corrections
                chunk.importance_score = chunk.importance_score * 0.95
                
                await self._repo.update(chunk)
        
        feedback.applied = True
        feedback.applied_at = datetime.utcnow()
        feedback.affected_chunks = affected_chunk_ids
    
    async def update_embeddings_from_feedback(self):
        """Periodically update embeddings based on feedback"""
        
        # Get chunks with corrections
        chunks_to_update = await self._repo.get_chunks_with_corrections()
        
        for chunk in chunks_to_update:
            corrections = chunk.chunk_metadata.get("corrections", [])
            
            if len(corrections) >= 3:  # Threshold for re-embedding
                # Generate new text incorporating corrections
                updated_text = await self._generate_updated_text(
                    chunk.chunk_text,
                    corrections
                )
                
                # Generate new embedding
                from core_platform.services.knowledge.embeddings import EmbeddingService
                embedder = EmbeddingService()
                new_embedding = await embedder.generate(updated_text)
                
                # Update chunk
                chunk.chunk_text = updated_text
                chunk.embedding_vector = new_embedding
                chunk.chunk_metadata["last_updated"] = datetime.utcnow().isoformat()
                chunk.chunk_metadata["update_reason"] = "feedback_incorporation"
                
                await self._repo.update(chunk)
```

### 6.2 Analytics and Monitoring

```python
# core_platform/services/knowledge/analytics_service.py
from typing import Dict, Any, List
from datetime import datetime, timedelta
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

class KnowledgeAnalyticsService(BaseService):
    """Analytics for KnowledgeIQ performance"""
    
    async def get_usage_metrics(
        self,
        workspace_id: UUID,
        start_date: datetime,
        end_date: datetime
    ) -> Dict[str, Any]:
        """Get usage metrics for knowledge base"""
        
        metrics = {}
        
        # Query volume
        query_count = await self._repo.count_queries(
            workspace_id,
            start_date,
            end_date
        )
        metrics["total_queries"] = query_count
        
        # Average response time
        avg_response_time = await self._repo.get_avg_response_time(
            workspace_id,
            start_date,
            end_date
        )
        metrics["avg_response_time_ms"] = avg_response_time
        
        # User satisfaction
        satisfaction = await self._repo.get_satisfaction_scores(
            workspace_id,
            start_date,
            end_date
        )
        metrics["satisfaction_score"] = satisfaction
        
        # Document statistics
        doc_stats = await self._repo.get_document_stats(workspace_id)
        metrics["documents"] = doc_stats
        
        # Chunk statistics
        chunk_stats = await self._repo.get_chunk_stats(workspace_id)
        metrics["chunks"] = chunk_stats
        
        # Review statistics
        review_stats = await self._repo.get_review_stats(workspace_id)
        metrics["reviews"] = review_stats
        
        # Learning metrics
        learning_stats = await self._repo.get_learning_stats(workspace_id)
        metrics["learning"] = learning_stats
        
        return metrics
    
    async def get_query_performance(
        self,
        workspace_id: UUID,
        limit: int = 100
    ) -> List[Dict]:
        """Analyze query performance"""
        
        queries = await self._repo.get_recent_queries(workspace_id, limit)
        
        performance_data = []
        for query in queries:
            perf = {
                "query": query.query_text[:100],
                "timestamp": query.created_at,
                "response_time_ms": query.total_time_ms,
                "confidence_score": query.confidence_score,
                "user_rating": query.user_rating,
                "was_helpful": query.was_helpful,
                "chunks_retrieved": len(query.retrieved_chunks or [])
            }
            performance_data.append(perf)
        
        return performance_data
```

---

## Phase 7: Integration & Testing (Week 8)

### 7.1 API Endpoints

```python
# api_gateway/routers/knowledge/documents.py
from fastapi import APIRouter, File, UploadFile, Depends, HTTPException
from typing import List, Optional
from uuid import UUID

router = APIRouter(prefix="/knowledge", tags=["knowledge"])

@router.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    title: Optional[str] = None,
    category: Optional[str] = None,
    tags: Optional[List[str]] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Upload a document to KnowledgeIQ"""
    
    service = DocumentIngestionService(session)
    result = await service.ingest_document(
        file=file.file,
        filename=file.filename,
        workspace_id=current_user.workspace_id,
        user_id=current_user.id,
        metadata={
            "title": title or file.filename,
            "category": category,
            "tags": tags or []
        }
    )
    
    if not result.success:
        raise HTTPException(400, detail=result.errors)
    
    return {
        "success": True,
        "document_id": result.data["document_id"],
        "message": "Document uploaded successfully"
    }

@router.post("/query")
async def query_knowledge(
    query: str,
    top_k: int = 5,
    include_sources: bool = True,
    filters: Optional[Dict] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Query the knowledge base"""
    
    rag_service = RAGService(session, current_user.workspace_id)
    result = await rag_service.query(
        query_text=query,
        top_k=top_k,
        filters=filters,
        include_sources=include_sources
    )
    
    if not result.success:
        raise HTTPException(400, detail=result.errors)
    
    # Log user interaction
    await rag_service.log_user_interaction(
        query_id=result.data.get("query_id"),
        user_id=current_user.id
    )
    
    return result.data

@router.post("/feedback")
async def submit_feedback(
    query_id: UUID,
    rating: Optional[int] = None,
    was_helpful: Optional[bool] = None,
    feedback_text: Optional[str] = None,
    suggested_answer: Optional[str] = None,
    session: AsyncSession = Depends(get_async_session),
    current_user: CurrentUser = Depends(get_current_user)
):
    """Submit feedback on query results"""
    
    learning_service = LearningService(session)
    
    if suggested_answer:
        result = await learning_service.collect_feedback(
            query_id=query_id,
            user_id=current_user.id,
            feedback_type="correction",
            content={
                "suggested": suggested_answer,
                "reason": feedback_text
            }
        )
    
    # Update query with rating
    if rating or was_helpful is not None:
        await learning_service.update_query_feedback(
            query_id=query_id,
            rating=rating,
            was_helpful=was_helpful,
            feedback_text=feedback_text
        )
    
    return {"success": True, "message": "Feedback recorded"}
```

### 7.2 Testing Strategy

```python
# tests/test_knowledge_iq.py
import pytest
from uuid import uuid4
from io import BytesIO

@pytest.mark.asyncio
async def test_document_ingestion(async_session, test_user):
    """Test document ingestion pipeline"""
    
    # Create test document
    file_content = b"This is a test document for KnowledgeIQ"
    file = BytesIO(file_content)
    
    service = DocumentIngestionService(async_session)
    result = await service.ingest_document(
        file=file,
        filename="test.txt",
        workspace_id=test_user.workspace_id,
        user_id=test_user.id,
        metadata={"category": "test"}
    )
    
    assert result.success
    assert "document_id" in result.data
    
    # Verify document was created
    document = await service.get_document(result.data["document_id"])
    assert document.file_name == "test.txt"
    assert document.status == DocumentStatus.UPLOADED

@pytest.mark.asyncio
async def test_rag_query(async_session, test_workspace, sample_documents):
    """Test RAG query functionality"""
    
    # Setup: Ensure documents are indexed
    for doc in sample_documents:
        await process_document(doc.id)
    
    # Test query
    rag_service = RAGService(async_session, test_workspace.id)
    result = await rag_service.query(
        query_text="What is the company policy on remote work?",
        top_k=3
    )
    
    assert result.success
    assert "answer" in result.data
    assert "sources" in result.data
    assert result.data["confidence"] > 0.5

@pytest.mark.asyncio
async def test_review_workflow(async_session, test_document, test_reviewer):
    """Test document review workflow"""
    
    review_service = ReviewService(async_session)
    
    # Assign review
    assign_result = await review_service.assign_review(
        document_id=test_document.id,
        reviewer_id=test_reviewer.id,
        priority=1
    )
    assert assign_result.success
    
    # Submit review
    review_id = assign_result.data["review_id"]
    submit_result = await review_service.submit_review(
        review_id=review_id,
        decision=ReviewDecision.APPROVE,
        feedback={
            "quality_score": 9,
            "accuracy_score": 9,
            "completeness_score": 8,
            "relevance_score": 10,
            "summary": "Excellent document"
        }
    )
    assert submit_result.success
    
    # Verify document status
    document = await review_service.get_document(test_document.id)
    assert document.status == DocumentStatus.APPROVED
```

---

## Implementation Timeline

### Week 1-2: Foundation
- [ ] Set up database entities
- [ ] Create migrations
- [ ] Set up vector database
- [ ] Configure storage (S3/Azure)

### Week 3: Document Ingestion
- [ ] Build ingestion service
- [ ] Implement file parsers
- [ ] Create upload API
- [ ] Test with various file types

### Week 4: Processing Pipeline
- [ ] Implement chunking strategies
- [ ] Build embedding generation
- [ ] Create pipeline orchestration
- [ ] Set up async processing

### Week 5: RAG Engine
- [ ] Implement retrieval service
- [ ] Build re-ranking logic
- [ ] Integrate LLM for generation
- [ ] Create query API

### Week 6: SME Review
- [ ] Build review assignment system
- [ ] Create review UI components
- [ ] Implement feedback collection
- [ ] Add quality scoring

### Week 7: Continuous Learning
- [ ] Build feedback processing
- [ ] Implement embedding updates
- [ ] Create analytics dashboard
- [ ] Add monitoring

### Week 8: Integration & Testing
- [ ] Complete API endpoints
- [ ] Write comprehensive tests
- [ ] Performance optimization
- [ ] Documentation

---

## Performance Targets

### Response Times
- Document upload: < 2 seconds
- Processing pipeline: < 60 seconds per document
- RAG query: < 500ms
- Embedding generation: < 100ms per chunk

### Accuracy Metrics
- Retrieval precision: > 85%
- Answer relevance: > 90%
- User satisfaction: > 4.5/5

### Scale Targets
- Documents: 100,000+
- Chunks: 10,000,000+
- Queries/day: 10,000+
- Concurrent users: 1,000+

---

## Security Considerations

1. **Data Privacy**
   - Workspace isolation
   - Encryption at rest
   - Encryption in transit
   - Access control

2. **Content Filtering**
   - PII detection
   - Sensitive data masking
   - Compliance checking

3. **Rate Limiting**
   - API throttling
   - Resource quotas
   - Cost controls

4. **Audit Trail**
   - All actions logged
   - Review history
   - Query tracking

---

## Deployment Strategy

### Infrastructure
```yaml
# docker-compose.yml
services:
  knowledgeiq:
    image: synteraiq/knowledgeiq:latest
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - PINECONE_API_KEY=${PINECONE_API_KEY}
      - DATABASE_URL=${DATABASE_URL}
    ports:
      - "8001:8000"
  
  vector-db:
    image: qdrant/qdrant
    ports:
      - "6333:6333"
  
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
```

### Monitoring
- Prometheus metrics
- Grafana dashboards
- Sentry error tracking
- CloudWatch logs

---

## Success Criteria

1. **GMR Pilot Success**
   - 10,000+ documents ingested
   - 95% query accuracy
   - < 500ms response time
   - 90% user satisfaction

2. **Production Ready**
   - All tests passing
   - Security audit complete
   - Performance benchmarks met
   - Documentation complete

3. **Business Impact**
   - 50% reduction in information search time
   - 30% faster decision making
   - 90% knowledge retention
   - Zero knowledge loss from departing employees

---

This implementation plan provides a complete roadmap for building KnowledgeIQ with all the components integrated into your existing codebase architecture.