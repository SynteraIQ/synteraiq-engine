1# rag/ingestion/chunkers/recursive_chunker.py
"""
Recursive chunker that splits documents hierarchically.

Preserves document structure while creating optimal chunk sizes.
"""

from typing import List, Optional
from dataclasses import dataclass
import logging

from .base_chunker import BaseChunker, Chunk, ChunkerConfig, ChunkMetadata
from ..parsers.base.pdf_parser import ParsedBlock, BlockType

logger = logging.getLogger(__name__)


@dataclass
class RecursiveChunkerConfig(ChunkerConfig):
    """Configuration for recursive chunking"""
    separators: List[str] = None  # Separators in order of preference

    def __post_init__(self):
        if self.separators is None:
            self.separators = [
                "\n\n\n",  # Multiple newlines (section breaks)
                "\n\n",    # Paragraph breaks
                "\n",      # Line breaks
                ". ",      # Sentences
                ", ",      # Clauses
                " ",       # Words
            ]


class RecursiveChunker(BaseChunker):
    """
    Recursively splits text using a hierarchy of separators.

    Similar to LangChain's RecursiveCharacterTextSplitter but optimized
    for financial documents.
    """

    def __init__(self, config: Optional[RecursiveChunkerConfig] = None):
        super().__init__(config or RecursiveChunkerConfig())
        self.config: RecursiveChunkerConfig = self.config

    def chunk(self, blocks: List[ParsedBlock]) -> List[Chunk]:
        """
        Recursively chunk blocks.

        Tries to split at natural boundaries.
        """
        chunks = []
        chunk_index = 0

        # Get document ID
        doc_id = blocks[0].metadata.get('doc_id', 'unknown') if blocks else 'unknown'

        for block in blocks:
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                # Keep tables intact
                metadata = self.create_chunk_metadata(block, chunk_index, doc_id)
                chunk = Chunk(
                    text=block.content,
                    metadata=metadata,
                    token_count=self.count_tokens(block.content)
                )
                chunks.append(chunk)
                chunk_index += 1
            else:
                # Apply recursive splitting
                block_chunks = self._recursive_split(
                    block.content,
                    block,
                    doc_id,
                    chunk_index
                )
                chunks.extend(block_chunks)
                chunk_index += len(block_chunks)

        # Add relationships
        chunks = self.add_chunk_relationships(chunks)

        # Merge small chunks
        chunks = self.merge_small_chunks(chunks)

        return chunks

    def _recursive_split(self, text: str, source_block: ParsedBlock,
                        doc_id: str, start_index: int) -> List[Chunk]:
        """
        Recursively split text using separators.

        Tries each separator in order until chunks are small enough.
        """
        chunks = []

        # Check if text is already small enough
        token_count = self.count_tokens(text)
        if token_count <= self.config.max_tokens:
            metadata = self.create_chunk_metadata(source_block, start_index, doc_id)
            chunk = Chunk(
                text=text,
                metadata=metadata,
                token_count=token_count
            )
            return [chunk]

        # Try splitting with each separator
        for separator in self.config.separators:
            if separator in text:
                splits = self._split_by_separator(text, separator)

                # Check if any split is small enough
                if any(self.count_tokens(s) <= self.config.max_tokens for s in splits):
                    # Recursively process each split
                    chunk_index = start_index
                    for split_text in splits:
                        split_chunks = self._recursive_split(
                            split_text,
                            source_block,
                            doc_id,
                            chunk_index
                        )
                        chunks.extend(split_chunks)
                        chunk_index += len(split_chunks)
                    return chunks

        # If no separator worked, force split by tokens
        return self._force_split(text, source_block, doc_id, start_index)

    def _split_by_separator(self, text: str, separator: str) -> List[str]:
        """Split text by separator, handling overlap"""
        parts = text.split(separator)

        if self.config.overlap_tokens == 0:
            # No overlap, just rejoin with separator
            return [part + separator for part in parts[:-1]] + [parts[-1]]

        # With overlap
        result = []
        for i, part in enumerate(parts):
            if i == 0:
                result.append(part + separator if i < len(parts) - 1 else part)
            else:
                # Add overlap from previous part
                overlap = parts[i-1][-self.config.overlap_chars:] if i > 0 else ""
                result.append(overlap + separator + part +
                            (separator if i < len(parts) - 1 else ""))

        return result

    def _force_split(self, text: str, source_block: ParsedBlock,
                    doc_id: str, start_index: int) -> List[Chunk]:
        """Force split when text is too long and no good separator found"""
        chunks = []
        chunk_index = start_index

        # Split by max tokens
        text_chunks = self.split_text_by_tokens(
            text,
            self.config.max_tokens,
            self.config.overlap_tokens
        )

        for chunk_text in text_chunks:
            metadata = self.create_chunk_metadata(source_block, chunk_index, doc_id)
            chunk = Chunk(
                text=chunk_text,
                metadata=metadata,
                token_count=self.count_tokens(chunk_text)
            )
            chunks.append(chunk)
            chunk_index += 1

        return chunks
