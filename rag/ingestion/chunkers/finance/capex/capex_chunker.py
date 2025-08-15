# rag/ingestion/chunkers/capex_chunker.py
"""
CapEx-aware chunker that preserves financial document structure.

Optimized for CapEx proposals, invoices, and financial documents.
"""

from typing import List, Optional, Dict, Any
from dataclasses import dataclass
import logging
import re

from .base_chunker import BaseChunker, Chunk, ChunkerConfig, ChunkMetadata
from ..parsers.base.pdf_parser import ParsedBlock, BlockType

logger = logging.getLogger(__name__)


@dataclass
class CapExChunkerConfig(ChunkerConfig):
    """Configuration for CapEx chunking"""
    # Financial content handling
    keep_financial_tables_intact: bool = True
    group_budget_sections: bool = True
    preserve_roi_sections: bool = True

    # Section priorities (higher = keep together)
    section_priorities: Dict[str, int] = None

    def __post_init__(self):
        if self.section_priorities is None:
            self.section_priorities = {
                'executive_summary': 10,
                'budget': 9,
                'roi': 9,
                'financial': 8,
                'timeline': 7,
                'risks': 7,
                'vendor': 6,
                'technical': 5,
                'appendix': 3
            }


class CapExChunker(BaseChunker):
    """
    Specialized chunker for CapEx and financial documents.

    Preserves financial context and relationships between related sections.
    """

    def __init__(self, config: Optional[CapExChunkerConfig] = None):
        super().__init__(config or CapExChunkerConfig())
        self.config: CapExChunkerConfig = self.config

    def chunk(self, blocks: List[ParsedBlock]) -> List[Chunk]:
        """
        Chunk blocks with CapEx document awareness.

        Keeps related financial information together.
        """
        chunks = []
        chunk_index = 0

        # Get document ID and type
        doc_id = blocks[0].metadata.get('doc_id', 'unknown') if blocks else 'unknown'
        doc_type = self._detect_document_type(blocks)

        # Identify and group sections
        sections = self._identify_sections(blocks)

        # Process each section based on priority
        for section_name, section_blocks in sections.items():
            section_priority = self.config.section_priorities.get(
                section_name.lower(), 5
            )

            # High priority sections should stay together if possible
            if section_priority >= 8:
                section_chunks = self._chunk_high_priority_section(
                    section_blocks, doc_id, chunk_index, section_name
                )
            else:
                section_chunks = self._chunk_normal_section(
                    section_blocks, doc_id, chunk_index, section_name
                )

            chunks.extend(section_chunks)
            chunk_index += len(section_chunks)

        # Add relationships
        chunks = self.add_chunk_relationships(chunks)

        # Post-process for financial documents
        if doc_type in ['proposal', 'invoice', 'budget']:
            chunks = self._enhance_financial_chunks(chunks)

        return chunks

    def _identify_sections(self, blocks: List[ParsedBlock]) -> Dict[str, List[ParsedBlock]]:
        """
        Identify document sections based on headers and content.

        Returns dict of section_name -> blocks
        """
        sections = {}
        current_section = "introduction"
        current_blocks = []

        for block in blocks:
            # Check if this is a section header
            section_name = self._detect_section_header(block)

            if section_name:
                # Save previous section
                if current_blocks:
                    sections[current_section] = current_blocks

                # Start new section
                current_section = section_name
                current_blocks = []
            else:
                current_blocks.append(block)

        # Don't forget the last section
        if current_blocks:
            sections[current_section] = current_blocks

        return sections

    def _detect_section_header(self, block: ParsedBlock) -> Optional[str]:
        """Detect if block is a section header"""
        if block.type != BlockType.HEADER:
            return None

        text_lower = block.content.lower()

        # Section patterns
        section_patterns = {
            'executive_summary': r'executive\s+summary|summary|overview',
            'budget': r'budget|cost\s+breakdown|financial\s+plan',
            'roi': r'roi|return\s+on\s+investment|financial\s+analysis',
            'timeline': r'timeline|schedule|milestones|project\s+plan',
            'risks': r'risk|mitigation|challenges',
            'vendor': r'vendor|supplier|contractor',
            'technical': r'technical|specification|requirements|architecture',
            'approval': r'approval|sign[- ]?off|authorization',
            'appendix': r'appendix|attachment|exhibit'
        }

        for section_name, pattern in section_patterns.items():
            if re.search(pattern, text_lower):
                return section_name

        return None

    def _chunk_high_priority_section(self, blocks: List[ParsedBlock],
                                    doc_id: str, start_index: int,
                                    section_name: str) -> List[Chunk]:
        """
        Chunk high-priority sections, keeping related content together.

        For budget, ROI, and executive summary sections.
        """
        chunks = []

        # Try to keep entire section in one chunk if possible
        total_tokens = sum(self.count_tokens(b.content) for b in blocks)

        if total_tokens <= self.config.max_tokens * 1.5:  # Allow some flexibility
            # Keep as single chunk
            chunk_text = '\n\n'.join(b.content for b in blocks)
            metadata = self._create_section_metadata(
                blocks, start_index, doc_id, section_name
            )

            chunk = Chunk(
                text=chunk_text,
                metadata=metadata,
                token_count=total_tokens
            )
            chunks.append(chunk)
        else:
            # Split intelligently
            chunks = self._intelligent_split(blocks, doc_id, start_index, section_name)

        return chunks

    def _chunk_normal_section(self, blocks: List[ParsedBlock],
                             doc_id: str, start_index: int,
                             section_name: str) -> List[Chunk]:
        """Chunk normal priority sections"""
        chunks = []
        chunk_index = start_index

        current_text = []
        current_tokens = 0
        current_blocks = []

        for block in blocks:
            block_tokens = self.count_tokens(block.content)

            # Special handling for tables
            if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
                # Save current chunk if any
                if current_text:
                    chunk_text = '\n\n'.join(current_text)
                    metadata = self._create_section_metadata(
                        current_blocks, chunk_index, doc_id, section_name
                    )

                    chunks.append(Chunk(
                        text=chunk_text,
                        metadata=metadata,
                        token_count=current_tokens
                    ))
                    chunk_index += 1
                    current_text = []
                    current_tokens = 0
                    current_blocks = []

                # Add table as separate chunk
                metadata = self._create_section_metadata(
                    [block], chunk_index, doc_id, section_name
                )
                metadata.contains_table = True

                chunks.append(Chunk(
                    text=block.content,
                    metadata=metadata,
                    token_count=block_tokens
                ))
                chunk_index += 1

            elif current_tokens + block_tokens > self.config.max_tokens and current_text:
                # Create chunk
                chunk_text = '\n\n'.join(current_text)
                metadata = self._create_section_metadata(
                    current_blocks, chunk_index, doc_id, section_name
                )

                chunks.append(Chunk(
                    text=chunk_text,
                    metadata=metadata,
                    token_count=current_tokens
                ))

                # Start new chunk
                chunk_index += 1
                current_text = [block.content]
                current_tokens = block_tokens
                current_blocks = [block]
            else:
                current_text.append(block.content)
                current_tokens += block_tokens
                current_blocks.append(block)

        # Don't forget the last chunk
        if current_text:
            chunk_text = '\n\n'.join(current_text)
            metadata = self._create_section_metadata(
                current_blocks, chunk_index, doc_id, section_name
            )

            chunks.append(Chunk(
                text=chunk_text,
                metadata=metadata,
                token_count=current_tokens
            ))

        return chunks

    def _intelligent_split(self, blocks: List[ParsedBlock],
                          doc_id: str, start_index: int,
                          section_name: str) -> List[Chunk]:
        """
        Intelligently split large sections.

        Tries to keep related paragraphs together.
        """
        chunks = []
        chunk_index = start_index

        # Group related blocks
        related_groups = self._group_related_blocks(blocks)

        for group in related_groups:
            group_tokens = sum(self.count_tokens(b.content) for b in group)

            if group_tokens <= self.config.max_tokens:
                # Keep group as single chunk
                chunk_text = '\n\n'.join(b.content for b in group)
                metadata = self._create_section_metadata(
                    group, chunk_index, doc_id, section_name
                )

                chunks.append(Chunk(
                    text=chunk_text,
                    metadata=metadata,
                    token_count=group_tokens
                ))
                chunk_index += 1
            else:
                # Split group
                group_chunks = self._chunk_normal_section(
                    group, doc_id, chunk_index, section_name
                )
                chunks.extend(group_chunks)
                chunk_index += len(group_chunks)

        return chunks

    def _group_related_blocks(self, blocks: List[ParsedBlock]) -> List[List[ParsedBlock]]:
        """Group related blocks based on content similarity"""
        groups = []
        current_group = []

        for block in blocks:
            if not current_group:
                current_group.append(block)
            elif self._blocks_are_related(current_group[-1], block):
                current_group.append(block)
            else:
                groups.append(current_group)
                current_group = [block]

        if current_group:
            groups.append(current_group)

        return groups

    def _blocks_are_related(self, block1: ParsedBlock, block2: ParsedBlock) -> bool:
        """Check if two blocks are related"""
        # Same type blocks are usually related
        if block1.type == block2.type:
            return True

        # Check for continuation patterns
        text2_lower = block2.content[:100].lower()
        continuation_patterns = [
            r'^(furthermore|moreover|additionally|also|in addition)',
            r'^(however|but|although|nevertheless)',
            r'^(therefore|thus|consequently|as a result)',
            r'^(for example|for instance|such as)',
            r'^\d+\.',  # Numbered lists
            r'^[a-z]\)',  # Lettered lists
        ]

        for pattern in continuation_patterns:
            if re.match(pattern, text2_lower):
                return True

        return False

    def _create_section_metadata(self, blocks: List[ParsedBlock],
                                chunk_index: int, doc_id: str,
                                section_name: str) -> ChunkMetadata:
        """Create metadata for a section chunk"""
        if not blocks:
            metadata = ChunkMetadata(
                doc_id=doc_id,
                chunk_id=f"{doc_id}_chunk_{chunk_index:04d}",
                chunk_index=chunk_index,
                source="",
                block_type=BlockType.TEXT
            )
        else:
            # Use first block as base
            metadata = self.create_chunk_metadata(blocks[0], chunk_index, doc_id)

            # Add section information
            metadata.parent_doc_type = section_name

            # Merge page numbers
            all_pages = []
            for block in blocks:
                if block.page_number:
                    all_pages.append(block.page_number)
            metadata.page_numbers = sorted(set(all_pages))

            # Check for special content
            metadata.is_financial = any(
                b.metadata.get('is_financial', False) or
                b.type == BlockType.FINANCIAL_TABLE
                for b in blocks
            )
            metadata.contains_table = any(
                b.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]
                for b in blocks
            )

        return metadata

    def _detect_document_type(self, blocks: List[ParsedBlock]) -> str:
        """Detect the type of document"""
        # Check metadata first
        for block in blocks:
            if block.type == BlockType.METADATA:
                doc_type = block.metadata.get('document_type')
                if doc_type:
                    return doc_type

        # Check content
        text_sample = ' '.join(b.content[:200] for b in blocks[:5]
                              if b.type == BlockType.TEXT).lower()

        if 'proposal' in text_sample:
            return 'proposal'
        elif 'invoice' in text_sample:
            return 'invoice'
        elif 'budget' in text_sample:
            return 'budget'
        elif 'contract' in text_sample:
            return 'contract'

        return 'unknown'

    def _enhance_financial_chunks(self, chunks: List[Chunk]) -> List[Chunk]:
        """
        Enhance chunks for financial documents.

        Adds financial context and cross-references.
        """
        # Find chunks with financial data
        financial_chunks = [
            (i, c) for i, c in enumerate(chunks)
            if c.metadata.is_financial or c.metadata.contains_table
        ]

        # Add cross-references
        for i, chunk in financial_chunks:
            related_indices = []

            # Find related financial chunks
            for j, other_chunk in financial_chunks:
                if i != j and abs(i - j) <= 3:  # Nearby chunks
                    related_indices.append(other_chunk.metadata.chunk_id)

            chunk.metadata.overlaps_with = related_indices

        return chunks
