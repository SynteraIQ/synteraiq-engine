# rag/ingestion/chunkers/semantic_chunker.py
"""
Semantic chunker that preserves meaning and context.

Uses sentence embeddings to find natural breakpoints in text.
"""

from __future__ import annotations
import numpy as np
from typing import List, Optional, Tuple
from dataclasses import dataclass
import logging

from .base_chunker import BaseChunker, Chunk, ChunkerConfig, ChunkMetadata
from ..parsers.base.pdf_parser import ParsedBlock, BlockType

logger = logging.getLogger(__name__)


@dataclass
class SemanticChunkerConfig(ChunkerConfig):
    """Configuration for semantic chunking"""
    similarity_threshold: float = 0.7  # Threshold for semantic similarity
    use_sentence_embeddings: bool = True
    embedding_model: str = "all-MiniLM-L6-v2"  # Sentence transformer model
    min_sentences_per_chunk: int = 3
    max_sentences_per_chunk: int = 20
    preserve_paragraphs: bool = True


class SemanticChunker(BaseChunker):
    """
    Chunks documents based on semantic similarity between sentences.

    Creates chunks at natural semantic boundaries where topic shifts occur.
    """

    def __init__(self, config: Optional[SemanticChunkerConfig] = None):
        """Initialize semantic chunker with sentence transformer"""
        super().__init__(config or SemanticChunkerConfig())
        self.config: SemanticChunkerConfig = self.config

        # Initialize sentence transformer
        self.encoder = None
        if self.config.use_sentence_embeddings:
            try:
                from sentence_transformers import SentenceTransformer
                self.encoder = SentenceTransformer(self.config.embedding_model)
                logger.info(f"Initialized semantic chunker with {self.config.embedding_model}")
            except ImportError:
                logger.warning("sentence-transformers not available, falling back to simple chunking")

    def chunk(self, blocks: List[ParsedBlock]) -> List[Chunk]:
        """
        Chunk blocks using semantic similarity.

        Groups semantically related content together.
        """
        chunks = []
        chunk_index = 0

        # Get document ID
        doc_id = blocks[0].metadata.get('doc_id', 'unknown') if blocks else 'unknown'

        # Group blocks by type
        grouped_blocks = self._group_blocks_by_type(blocks)

        for block_type, block_group in grouped_blocks:
            if block_type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                # Tables are kept as single chunks
                for block in block_group:
                    chunk = self._create_chunk_from_block(block, chunk_index, doc_id)
                    chunks.append(chunk)
                    chunk_index += 1
            else:
                # Apply semantic chunking to text blocks
                text_chunks = self._semantic_chunk_text_blocks(block_group, doc_id, chunk_index)
                chunks.extend(text_chunks)
                chunk_index += len(text_chunks)

        # Add relationships
        chunks = self.add_chunk_relationships(chunks)

        # Merge small chunks if needed
        chunks = self.merge_small_chunks(chunks)

        return chunks

    def _semantic_chunk_text_blocks(self, blocks: List[ParsedBlock],
                                   doc_id: str, start_index: int) -> List[Chunk]:
        """Apply semantic chunking to text blocks"""
        if not self.encoder:
            # Fallback to simple chunking
            return self._simple_chunk_text_blocks(blocks, doc_id, start_index)

        chunks = []
        chunk_index = start_index

        # Combine all text
        all_sentences = []
        sentence_to_block = []  # Track which block each sentence came from

        for block in blocks:
            sentences = self._split_into_sentences(block.content)
            all_sentences.extend(sentences)
            sentence_to_block.extend([block] * len(sentences))

        if not all_sentences:
            return chunks

        # Get embeddings for all sentences
        embeddings = self.encoder.encode(all_sentences)

        # Find semantic boundaries
        boundaries = self._find_semantic_boundaries(embeddings)

        # Create chunks based on boundaries
        current_start = 0
        for boundary in boundaries:
            chunk_sentences = all_sentences[current_start:boundary]
            chunk_text = ' '.join(chunk_sentences)

            # Get metadata from relevant blocks
            relevant_blocks = sentence_to_block[current_start:boundary]
            metadata = self._merge_block_metadata(relevant_blocks, chunk_index, doc_id)

            # Create chunk
            chunk = Chunk(
                text=chunk_text,
                metadata=metadata,
                token_count=self.count_tokens(chunk_text)
            )
            chunks.append(chunk)

            chunk_index += 1
            current_start = boundary

        # Don't forget the last segment
        if current_start < len(all_sentences):
            chunk_sentences = all_sentences[current_start:]
            chunk_text = ' '.join(chunk_sentences)
            relevant_blocks = sentence_to_block[current_start:]
            metadata = self._merge_block_metadata(relevant_blocks, chunk_index, doc_id)

            chunk = Chunk(
                text=chunk_text,
                metadata=metadata,
                token_count=self.count_tokens(chunk_text)
            )
            chunks.append(chunk)

        return chunks

    def _find_semantic_boundaries(self, embeddings: np.ndarray) -> List[int]:
        """
        Find semantic boundaries based on embedding similarity.

        Returns indices where chunks should be split.
        """
        boundaries = []
        current_chunk_start = 0

        while current_chunk_start < len(embeddings):
            # Find the best split point within max chunk size
            max_chunk_end = min(
                current_chunk_start + self.config.max_sentences_per_chunk,
                len(embeddings)
            )

            if max_chunk_end - current_chunk_start <= self.config.min_sentences_per_chunk:
                # Too small, take what we can
                boundaries.append(max_chunk_end)
                current_chunk_start = max_chunk_end
                continue

            # Calculate similarities within window
            best_split = current_chunk_start + self.config.min_sentences_per_chunk
            min_similarity = 1.0

            for i in range(current_chunk_start + self.config.min_sentences_per_chunk, max_chunk_end):
                # Calculate similarity between sentences before and after split
                before = embeddings[current_chunk_start:i].mean(axis=0)
                after = embeddings[i:min(i + 3, max_chunk_end)].mean(axis=0)

                # Cosine similarity
                similarity = np.dot(before, after) / (np.linalg.norm(before) * np.linalg.norm(after))

                if similarity < min_similarity:
                    min_similarity = similarity
                    best_split = i

                # If similarity is below threshold, this is a good boundary
                if similarity < self.config.similarity_threshold:
                    break

            boundaries.append(best_split)
            current_chunk_start = best_split

        return boundaries

    def _simple_chunk_text_blocks(self, blocks: List[ParsedBlock],
                                 doc_id: str, start_index: int) -> List[Chunk]:
        """Fallback simple chunking when embeddings not available"""
        chunks = []
        chunk_index = start_index

        current_text = []
        current_tokens = 0
        current_blocks = []

        for block in blocks:
            block_tokens = self.count_tokens(block.content)

            if current_tokens + block_tokens > self.config.max_tokens and current_text:
                # Create chunk
                chunk_text = '\n\n'.join(current_text)
                metadata = self._merge_block_metadata(current_blocks, chunk_index, doc_id)

                chunk = Chunk(
                    text=chunk_text,
                    metadata=metadata,
                    token_count=current_tokens
                )
                chunks.append(chunk)

                # Start new chunk with overlap
                if self.config.overlap_tokens > 0:
                    overlap_text = current_text[-1] if current_text else ""
                    current_text = [overlap_text, block.content]
                    current_tokens = self.count_tokens(overlap_text) + block_tokens
                    current_blocks = [current_blocks[-1] if current_blocks else block, block]
                else:
                    current_text = [block.content]
                    current_tokens = block_tokens
                    current_blocks = [block]

                chunk_index += 1
            else:
                current_text.append(block.content)
                current_tokens += block_tokens
                current_blocks.append(block)

        # Don't forget the last chunk
        if current_text:
            chunk_text = '\n\n'.join(current_text)
            metadata = self._merge_block_metadata(current_blocks, chunk_index, doc_id)

            chunk = Chunk(
                text=chunk_text,
                metadata=metadata,
                token_count=current_tokens
            )
            chunks.append(chunk)

        return chunks

    def _group_blocks_by_type(self, blocks: List[ParsedBlock]) -> List[Tuple[BlockType, List[ParsedBlock]]]:
        """Group consecutive blocks of the same type"""
        if not blocks:
            return []

        groups = []
        current_type = blocks[0].type
        current_group = [blocks[0]]

        for block in blocks[1:]:
            if block.type == current_type:
                current_group.append(block)
            else:
                groups.append((current_type, current_group))
                current_type = block.type
                current_group = [block]

        groups.append((current_type, current_group))
        return groups

    def _create_chunk_from_block(self, block: ParsedBlock,
                                chunk_index: int, doc_id: str) -> Chunk:
        """Create a chunk from a single block"""
        metadata = self.create_chunk_metadata(block, chunk_index, doc_id)

        return Chunk(
            text=block.content,
            metadata=metadata,
            token_count=self.count_tokens(block.content)
        )

    def _merge_block_metadata(self, blocks: List[ParsedBlock],
                             chunk_index: int, doc_id: str) -> ChunkMetadata:
        """Merge metadata from multiple blocks"""
        if not blocks:
            return ChunkMetadata(
                doc_id=doc_id,
                chunk_id=f"{doc_id}_chunk_{chunk_index:04d}",
                chunk_index=chunk_index,
                source="",
                block_type=BlockType.TEXT
            )

        # Use first block as base
        first_block = blocks[0]
        metadata = self.create_chunk_metadata(first_block, chunk_index, doc_id)

        # Merge page numbers
        all_pages = []
        for block in blocks:
            if block.page_number:
                all_pages.append(block.page_number)
        metadata.page_numbers = sorted(set(all_pages))

        # Check for special content
        metadata.is_financial = any(b.metadata.get('is_financial', False) for b in blocks)
        metadata.contains_table = any(b.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE] for b in blocks)

        return metadata
