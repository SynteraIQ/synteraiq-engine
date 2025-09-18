"""
Page-Aware Semantic Chunker - Chunk text based on semantic similarity while preserving page information.
"""

from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timezone
import logging
import numpy as np

from .base_chunker import BaseChunker, ChunkingResult, ChunkingOptions
from ..parsing.base_parser import ParsedContent

logger = logging.getLogger(__name__)

class PageAwareSemanticChunker(BaseChunker):
    """
    Semantic chunker that preserves page information during chunking.

    This chunker extends semantic chunking to maintain page boundaries and
    track which pages each chunk originates from, enabling accurate citations.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)

        # Semantic chunking settings
        self.similarity_threshold = self.config.get("similarity_threshold", 0.7)
        self.min_sentence_length = self.config.get("min_sentence_length", 20)
        self.max_sentence_length = self.config.get("max_sentence_length", 500)
        self.use_embeddings = self.config.get("use_embeddings", True)

        # Page-aware settings
        self.preserve_page_boundaries = self.config.get("preserve_page_boundaries", False)
        self.max_chunks_per_page = self.config.get("max_chunks_per_page", 3)
        self.cross_page_chunking = self.config.get("cross_page_chunking", True)
        self.page_overlap_sentences = self.config.get("page_overlap_sentences", 2)

        # Fallback settings
        self.fallback_chunk_size = self.config.get("fallback_chunk_size", 512)
        self.fallback_overlap = self.config.get("fallback_overlap", 50)

        # Page mapping for text position to page lookup
        self.page_mapping: List[Tuple[int, int, int]] = []  # (start_pos, end_pos, page_num)

    async def chunk(
        self,
        knowledge_item,
        text_content: str,
        options: Optional[ChunkingOptions] = None
    ) -> ChunkingResult:
        """
        Legacy chunk method for backward compatibility.
        This will fall back to regular semantic chunking without page information.
        """
        logger.warning("Using legacy chunk method without page information. Use chunk_with_structure for page-aware chunking.")

        # Use parent class semantic chunking
        from .semantic_chunker import SemanticChunker
        semantic_chunker = SemanticChunker(self.config)
        return await semantic_chunker.chunk(knowledge_item, text_content, options)

    async def chunk_with_structure(
        self,
        knowledge_item,
        parsed_content: ParsedContent,
        options: Optional[ChunkingOptions] = None
    ) -> ChunkingResult:
        """
        Chunk text based on semantic similarity while preserving page information.

        Args:
            knowledge_item: Knowledge item being chunked
            parsed_content: Parsed content with page structure
            options: Chunking options

        Returns:
            ChunkingResult with page-aware semantic chunks
        """
        start_time = datetime.now(timezone.utc)

        try:
            # Validate input
            if not parsed_content or not parsed_content.text:
                return ChunkingResult(
                    success=False,
                    error="No parsed content provided"
                )

            # Validate options
            validated_options = self.validate_options(options)

            # Build page mapping
            self._build_page_mapping(parsed_content)

            # Extract sentences with page information
            sentences_with_pages = self._extract_sentences_with_pages(parsed_content.text)
            if not sentences_with_pages:
                return ChunkingResult(
                    success=False,
                    error="No sentences found in text content"
                )

            # Filter sentences by length
            filtered_sentences = self._filter_sentences_with_pages(sentences_with_pages)
            if not filtered_sentences:
                return ChunkingResult(
                    success=False,
                    error="No valid sentences found after filtering"
                )

            # Perform page-aware semantic chunking
            if self.use_embeddings and len(filtered_sentences) > 1:
                try:
                    chunks_with_pages = await self._page_aware_semantic_chunking(
                        filtered_sentences, validated_options
                    )
                except Exception as e:
                    logger.warning(f"Page-aware semantic chunking failed, falling back to page-aware fixed chunking: {e}")
                    chunks_with_pages = self._page_aware_fallback_chunking(
                        parsed_content.text, validated_options
                    )
            else:
                # Use fallback chunking for short texts or when embeddings unavailable
                chunks_with_pages = self._page_aware_fallback_chunking(
                    parsed_content.text, validated_options
                )

            # Create chunk entities with page information
            chunk_entities = []
            for i, (chunk_text, page_info) in enumerate(chunks_with_pages):
                # Calculate start and end positions for this chunk
                start_pos = 0  # Default start position
                end_pos = len(chunk_text)  # Default end position

                # Try to find actual positions in the original text if available
                if parsed_content.text:
                    text_pos = parsed_content.text.find(chunk_text)
                    if text_pos != -1:
                        start_pos = text_pos
                        end_pos = text_pos + len(chunk_text)

                chunk_entity = self.create_chunk_with_page_info(
                    knowledge_item=knowledge_item,
                    text=chunk_text,
                    chunk_index=i,
                    start_pos=start_pos,
                    end_pos=end_pos,
                    page_number=page_info.get("primary_page"),
                    section=page_info.get("section"),
                    metadata={
                        "chunking_method": "page_aware_semantic" if self.use_embeddings else "page_aware_fallback",
                        "sentence_count": len(chunk_text.split('.')),
                        "similarity_threshold": self.similarity_threshold,
                        "page_info": page_info,
                        "cross_page": len(page_info.get("pages", [])) > 1
                    }
                )
                chunk_entities.append(chunk_entity)

            # Create metadata
            metadata = {
                "total_sentences": len(sentences_with_pages),
                "filtered_sentences": len(filtered_sentences),
                "chunk_count": len(chunk_entities),
                "chunking_method": "page_aware_semantic" if self.use_embeddings else "page_aware_fallback",
                "similarity_threshold": self.similarity_threshold,
                "preserve_page_boundaries": self.preserve_page_boundaries,
                "cross_page_chunks": sum(1 for chunk in chunk_entities if chunk.chunk_metadata.get("cross_page", False))
            }

            return ChunkingResult(
                success=True,
                chunks=chunk_entities,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata=metadata
            )

        except Exception as e:
            logger.error(f"Page-aware semantic chunking failed: {e}", exc_info=True)
            return ChunkingResult(
                success=False,
                error=f"Page-aware semantic chunking failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )

    def _build_page_mapping(self, parsed_content: ParsedContent) -> None:
        """Build mapping from text position to page number."""
        self.page_mapping = []

        if not parsed_content.pages:
            logger.warning("No page information available in parsed content")
            return

        full_text = parsed_content.text or ""
        current_search_pos = 0

        # Infer separator length between pages when fallback positioning is needed
        def _infer_page_separator_length(default: int = 2) -> int:
            try:
                if not full_text:
                    return default
                pages = parsed_content.pages or []
                if len(pages) <= 1:
                    return 0
                total_pages_len = sum(len((p or {}).get("text", "")) for p in pages)
                sep_total = len(full_text) - total_pages_len
                sep_count = len(pages) - 1
                if sep_total >= 0 and sep_count > 0 and sep_total % sep_count == 0 and sep_total <= 20:
                    return sep_total // sep_count
                return default
            except Exception:
                return default

        inferred_sep_len = _infer_page_separator_length(default=2)

        for page in parsed_content.pages:
            page_num = page.get("page_number", 1)
            page_text = page.get("text", "") or ""
            text_length = len(page_text)

            # Prefer locating exact substring within the combined text for robust mapping
            start_idx = -1
            end_idx = -1
            if full_text and text_length > 0:
                start_idx = full_text.find(page_text, current_search_pos)
                if start_idx != -1:
                    end_idx = start_idx + text_length
                    self.page_mapping.append((start_idx, end_idx, page_num))
                    current_search_pos = end_idx
                    continue

            # Fallback: estimate using cumulative positions with inferred separator length
            start_idx = current_search_pos
            end_idx = start_idx + text_length
            self.page_mapping.append((start_idx, end_idx, page_num))
            current_search_pos = end_idx + inferred_sep_len

    def _extract_sentences_with_pages(self, text: str) -> List[Dict[str, Any]]:
        """Extract sentences with their page information."""
        sentences = self._split_text_by_sentences(text)
        sentences_with_pages = []

        current_pos = 0
        for sentence in sentences:
            start_pos = text.find(sentence, current_pos)
            end_pos = start_pos + len(sentence)

            # Find which page this sentence belongs to
            page_info = self._find_page_for_position(start_pos, end_pos)

            sentences_with_pages.append({
                "text": sentence,
                "start_pos": start_pos,
                "end_pos": end_pos,
                "page": page_info
            })

            current_pos = end_pos

        return sentences_with_pages

    def _find_page_for_position(self, start_pos: int, end_pos: int) -> Dict[str, Any]:
        """Find page information for a given text position."""
        if not self.page_mapping:
            return {"primary_page": 1, "pages": [1]}

        pages = set()
        for start, end, page_num in self.page_mapping:
            # Check if position overlaps with this page
            if start_pos < end and end_pos > start:
                pages.add(page_num)

        if not pages:
            # Fallback to first page if no mapping found
            pages.add(1)

        return {
            "primary_page": min(pages),
            "pages": sorted(list(pages)),
            "cross_page": len(pages) > 1
        }

    def _filter_sentences_with_pages(self, sentences_with_pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Filter sentences by length and quality while preserving page info."""
        filtered = []

        for sentence_data in sentences_with_pages:
            sentence = sentence_data["text"].strip()

            # Check length
            if len(sentence) < self.min_sentence_length:
                continue

            if len(sentence) > self.max_sentence_length:
                continue

            # Check for meaningful content
            if len(sentence.replace('.', '').replace('!', '').replace('?', '').strip()) < 10:
                continue

            filtered.append(sentence_data)

        return filtered

    async def _page_aware_semantic_chunking(
        self,
        sentences_with_pages: List[Dict[str, Any]],
        options: ChunkingOptions
    ) -> List[Tuple[str, Dict[str, Any]]]:
        """Perform semantic chunking while respecting page boundaries."""
        try:
            # Extract just the text for embedding generation
            sentences = [s["text"] for s in sentences_with_pages]

            # Generate embeddings for sentences
            embeddings = await self._generate_sentence_embeddings(sentences)

            # Calculate similarity matrix
            similarity_matrix = self._calculate_similarity_matrix(embeddings)

            # Group sentences based on similarity and page boundaries
            sentence_groups = self._group_sentences_by_similarity_and_page(
                sentences_with_pages, similarity_matrix, options
            )

            # Convert groups to chunks with page information
            chunks_with_pages = []
            for group in sentence_groups:
                chunk_text = " ".join([s["text"] for s in group])

                # Aggregate page information
                all_pages = set()
                for sentence in group:
                    all_pages.update(sentence["page"]["pages"])

                page_info = {
                    "primary_page": min(all_pages),
                    "pages": sorted(list(all_pages)),
                    "cross_page": len(all_pages) > 1,
                    "sentence_count": len(group)
                }

                chunks_with_pages.append((chunk_text, page_info))

            return chunks_with_pages

        except Exception as e:
            logger.error(f"Page-aware semantic chunking failed: {e}")
            raise

    def _group_sentences_by_similarity_and_page(
        self,
        sentences_with_pages: List[Dict[str, Any]],
        similarity_matrix: np.ndarray,
        options: ChunkingOptions
    ) -> List[List[Dict[str, Any]]]:
        """Group sentences based on similarity matrix and page boundaries."""
        groups = []
        used_sentences = set()

        # Special handling for one chunk per page constraint
        if self.max_chunks_per_page == 1:
            return self._group_sentences_one_chunk_per_page(sentences_with_pages, options)

        for i, sentence_data in enumerate(sentences_with_pages):
            if i in used_sentences:
                continue

            # Start new group with current sentence
            current_group = [sentence_data]
            used_sentences.add(i)
            current_page = sentence_data["page"]["primary_page"]

            # Find similar sentences
            for j in range(i + 1, len(sentences_with_pages)):
                if j in used_sentences:
                    continue

                next_sentence_data = sentences_with_pages[j]
                next_page = next_sentence_data["page"]["primary_page"]

                # Check similarity
                similarity = similarity_matrix[i, j]
                if similarity >= self.similarity_threshold:
                    # Check page boundary constraints
                    if self.preserve_page_boundaries and abs(next_page - current_page) > 1:
                        continue  # Don't cross page boundaries

                    current_group.append(next_sentence_data)
                    used_sentences.add(j)

                    # Check if group is getting too large
                    group_text = " ".join([s["text"] for s in current_group])
                    if len(group_text) > options.max_chunk_size:
                        break

                    # Check max chunks per page constraint
                    if self.max_chunks_per_page and len(current_group) >= self.max_chunks_per_page:
                        break

            # Check if group meets minimum size
            group_text = " ".join([s["text"] for s in current_group])
            if len(group_text) >= options.min_chunk_size:
                groups.append(current_group)
            else:
                # Merge with previous group if possible
                if groups:
                    groups[-1].extend(current_group)
                else:
                    groups.append(current_group)

        return groups

    def _group_sentences_one_chunk_per_page(
        self,
        sentences_with_pages: List[Dict[str, Any]],
        options: ChunkingOptions
    ) -> List[List[Dict[str, Any]]]:
        """
        Group sentences ensuring exactly one chunk per page.
        
        This method groups all sentences from each page into a single chunk,
        ensuring that each page produces exactly one chunk regardless of content length.
        """
        groups = []
        
        # Group sentences by page
        page_groups = {}
        for sentence_data in sentences_with_pages:
            page_num = sentence_data["page"]["primary_page"]
            if page_num not in page_groups:
                page_groups[page_num] = []
            page_groups[page_num].append(sentence_data)
        
        # Create one chunk per page
        for page_num in sorted(page_groups.keys()):
            page_sentences = page_groups[page_num]
            
            # Combine all sentences from this page into one chunk
            if page_sentences:
                # Sort sentences by their position in the text to maintain order
                page_sentences.sort(key=lambda s: s.get("start_pos", 0))
                
                # Create a single group for this page
                groups.append(page_sentences)
                
                logger.debug(f"Created one chunk for page {page_num} with {len(page_sentences)} sentences")
        
        return groups

    def _page_aware_fallback_chunking(
        self,
        text_content: str,
        options: ChunkingOptions
    ) -> List[Tuple[str, Dict[str, Any]]]:
        """Fallback to fixed-size chunking with page awareness."""
        chunks_with_pages = []
        
        # Special handling for one chunk per page constraint
        if self.max_chunks_per_page == 1:
            return self._fallback_one_chunk_per_page(text_content, options)
        
        chunk_size = self.fallback_chunk_size
        overlap = self.fallback_overlap

        start = 0
        while start < len(text_content):
            end = start + chunk_size

            # Try to break at sentence boundary
            if end < len(text_content):
                search_start = max(start, end - 100)
                for i in range(end - 1, search_start, -1):
                    if text_content[i] in '.!?':
                        end = i + 1
                        break

            chunk_text = text_content[start:end].strip()
            if chunk_text:
                # Find page information for this chunk
                page_info = self._find_page_for_position(start, end)
                chunks_with_pages.append((chunk_text, page_info))

            # Move start position with overlap
            start = end - overlap
            if start >= len(text_content):
                break

        return chunks_with_pages

    def _fallback_one_chunk_per_page(
        self,
        text_content: str,
        options: ChunkingOptions
    ) -> List[Tuple[str, Dict[str, Any]]]:
        """
        Fallback chunking that creates exactly one chunk per page.
        
        This method splits the text by page boundaries and creates one chunk
        for each page, ensuring the one-chunk-per-page constraint is met.
        """
        chunks_with_pages = []
        
        # If we have page mapping, use it to create one chunk per page
        if self.page_mapping:
            for start_pos, end_pos, page_num in self.page_mapping:
                # Extract text for this page
                page_text = text_content[start_pos:end_pos].strip()
                
                if page_text:
                    page_info = {
                        "primary_page": page_num,
                        "pages": [page_num],
                        "cross_page": False,
                        "sentence_count": len(page_text.split('.'))
                    }
                    chunks_with_pages.append((page_text, page_info))
                    logger.debug(f"Created fallback chunk for page {page_num} with {len(page_text)} characters")
        else:
            # Fallback: if no page mapping, create a single chunk for the entire text
            logger.warning("No page mapping available, creating single chunk for entire text")
            page_info = {
                "primary_page": 1,
                "pages": [1],
                "cross_page": False,
                "sentence_count": len(text_content.split('.'))
            }
            chunks_with_pages.append((text_content.strip(), page_info))
        
        return chunks_with_pages

    def create_chunk_with_page_info(
        self,
        knowledge_item,
        text: str,
        chunk_index: int,
        start_pos: int,
        end_pos: int,
        page_number: Optional[int] = None,
        section: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> 'Chunk':
        """
        Create a chunk entity with page information.

        Args:
            knowledge_item: Parent knowledge item
            text: Chunk text content
            chunk_index: Index of chunk in sequence
            start_pos: Start position in original text
            end_pos: End position in original text
            page_number: Primary page number
            section: Section name (if applicable)
            metadata: Additional chunk metadata

        Returns:
            Chunk entity with page information
        """
        # Create chunk metadata
        chunk_metadata = {
            "chunk_index": chunk_index,
            "start_position": start_pos,
            "end_position": end_pos,
            "text_length": len(text),
            "chunking_strategy": self.get_chunking_strategy(),
            "created_at": datetime.now(timezone.utc).isoformat()
        }

        # Add custom metadata
        if metadata:
            chunk_metadata.update(metadata)

        # Import Chunk entity
        from core_platform.entities.knowledge.chunk import Chunk

        # Create chunk entity with page information
        chunk = Chunk(
            knowledge_item_id=knowledge_item.id,
            chunk_index=chunk_index,
            text=text,
            page=page_number,
            section=section,
            chunk_metadata=chunk_metadata
        )

        return chunk

    # Reuse methods from SemanticChunker
    async def _generate_sentence_embeddings(self, sentences: List[str]) -> np.ndarray:
        """Generate embeddings for sentences."""
        try:
            # Try to use OpenAI embeddings if available
            try:
                import openai
                # This is a placeholder - actual implementation would use OpenAI API
                # For now, return random embeddings
                logger.warning("OpenAI embeddings not implemented, using random embeddings")
                return np.random.rand(len(sentences), 384)  # 384-dim embeddings
            except ImportError:
                logger.warning("OpenAI not available, using random embeddings")
                return np.random.rand(len(sentences), 384)

        except Exception as e:
            logger.error(f"Failed to generate embeddings: {e}")
            raise

    def _calculate_similarity_matrix(self, embeddings: np.ndarray) -> np.ndarray:
        """Calculate cosine similarity matrix between embeddings."""
        try:
            # Normalize embeddings
            normalized_embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)

            # Calculate cosine similarity
            similarity_matrix = np.dot(normalized_embeddings, normalized_embeddings.T)

            return similarity_matrix

        except Exception as e:
            logger.error(f"Failed to calculate similarity matrix: {e}")
            raise

    def get_chunking_strategy(self) -> str:
        """Get the name of the chunking strategy."""
        return "page_aware_semantic"

    def get_supported_features(self) -> List[str]:
        """Get list of supported chunking features."""
        features = [
            "semantic_similarity",
            "sentence_boundary_detection",
            "adaptive_chunk_sizing",
            "page_aware_chunking",
            "cross_page_chunking"
        ]

        if self.use_embeddings:
            features.append("embedding_based_grouping")

        if self.preserve_page_boundaries:
            features.append("page_boundary_preservation")

        return features
