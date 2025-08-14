# rag/ingestion/chunkers/fixed_chunker.py
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

@dataclass
class Chunk:
    text: str
    metadata: Dict[str, Any]

@dataclass
class FixedChunkerConfig:
    chunk_size: int = 1000
    overlap: int = 100
    respect_sentence_boundaries: bool = True
    min_chunk_size: int = 50

    def __post_init__(self):
        """Validate configuration parameters."""
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if self.overlap < 0:
            raise ValueError("overlap cannot be negative")
        if self.overlap >= self.chunk_size:
            raise ValueError("overlap must be less than chunk_size")
        if self.min_chunk_size <= 0:
            raise ValueError("min_chunk_size must be positive")
        if self.min_chunk_size > self.chunk_size:
            raise ValueError("min_chunk_size cannot exceed chunk_size")

class FixedChunker:
    """
    Enhanced fixed-size chunker that preserves metadata and handles content intelligently.

    Features:
    - Preserves table blocks intact
    - Optional sentence boundary respect for better semantic coherence
    - Robust overlap handling with minimum advancement guarantees
    - Input validation and error handling
    - Chunk sequence tracking in metadata
    """

    def __init__(self, cfg: FixedChunkerConfig = FixedChunkerConfig()):
        self.cfg = cfg
        # Compile sentence boundary regex for performance
        self._sentence_pattern = re.compile(r'[.!?]+\s+') if cfg.respect_sentence_boundaries else None

    def chunk(self, blocks: Iterable[Dict[str, Any]]) -> List[Chunk]:
        """
        Chunk input blocks into fixed-size pieces with overlap.

        Args:
            blocks: Iterable of block dictionaries with 'type', 'content', and 'metadata' keys

        Returns:
            List of Chunk objects with text and enriched metadata

        Raises:
            ValueError: If block structure is invalid
        """
        chunks: List[Chunk] = []

        for block_idx, block in enumerate(blocks):
            try:
                block_type = block.get("type", "text")
                metadata = dict(block.get("metadata", {}))
                content = block.get("content", "")

                # Skip empty or whitespace-only content
                if not content or not content.strip():
                    continue

                # Add block-level metadata
                base_metadata = {
                    **metadata,
                    "source_block_index": block_idx,
                    "block_type": block_type
                }

                if block_type == "table":
                    # Tables are kept intact
                    chunks.append(Chunk(
                        text=content.strip(),
                        metadata={
                            **base_metadata,
                            "chunk_index": 0,
                            "is_complete_block": True,
                            "chunk_size": len(content.strip())
                        }
                    ))
                else:
                    # Chunk text content with overlap
                    text_chunks = self._chunk_text(content.strip(), base_metadata)
                    chunks.extend(text_chunks)

            except Exception as e:
                raise ValueError(f"Error processing block {block_idx}: {e}") from e

        return chunks

    def _chunk_text(self, content: str, base_metadata: Dict[str, Any]) -> List[Chunk]:
        """
        Split text content into overlapping chunks with optional sentence boundary respect.

        Args:
            content: Text content to chunk
            base_metadata: Base metadata to include in each chunk

        Returns:
            List of text chunks
        """
        if len(content) <= self.cfg.chunk_size:
            # Content fits in a single chunk
            return [Chunk(
                text=content,
                metadata={
                    **base_metadata,
                    "chunk_index": 0,
                    "is_complete_block": True,
                    "chunk_size": len(content)
                }
            )]

        chunks = []
        chunk_index = 0
        position = 0

        while position < len(content):
            # Determine chunk end position
            chunk_end = min(position + self.cfg.chunk_size, len(content))
            chunk_text = content[position:chunk_end]

            # Adjust for sentence boundaries if enabled and not at end of content
            if (self.cfg.respect_sentence_boundaries and
                chunk_end < len(content) and
                self._sentence_pattern):

                adjusted_text = self._adjust_for_sentence_boundary(
                    chunk_text, content, position, chunk_end
                )
                if adjusted_text:
                    chunk_text = adjusted_text

            # Skip chunks that are too small (except for the last chunk)
            if len(chunk_text.strip()) >= self.cfg.min_chunk_size or chunk_end >= len(content):
                chunks.append(Chunk(
                    text=chunk_text.strip(),
                    metadata={
                        **base_metadata,
                        "chunk_index": chunk_index,
                        "chunk_start_pos": position,
                        "chunk_end_pos": position + len(chunk_text),
                        "is_complete_block": False,
                        "chunk_size": len(chunk_text.strip()),
                        "has_overlap": chunk_index > 0
                    }
                ))
                chunk_index += 1

            # Calculate next position with guaranteed minimum advancement
            advance = max(1, self.cfg.chunk_size - self.cfg.overlap)
            position += advance

        return chunks

    def _adjust_for_sentence_boundary(
        self,
        chunk_text: str,
        full_content: str,
        start_pos: int,
        end_pos: int
    ) -> Optional[str]:
        """
        Adjust chunk boundary to respect sentence endings.

        Args:
            chunk_text: Current chunk text
            full_content: Full text content
            start_pos: Start position in full content
            end_pos: End position in full content

        Returns:
            Adjusted chunk text or None if no good boundary found
        """
        # Look for sentence boundaries in the last 20% of the chunk
        search_start = max(0, len(chunk_text) - len(chunk_text) // 5)
        search_text = chunk_text[search_start:]

        # Find the last sentence boundary
        matches = list(self._sentence_pattern.finditer(search_text))
        if matches:
            last_match = matches[-1]
            # Adjust to end at the sentence boundary
            cut_pos = search_start + last_match.end()
            return chunk_text[:cut_pos].rstrip()

        return None
