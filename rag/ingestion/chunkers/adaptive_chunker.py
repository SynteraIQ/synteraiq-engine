# rag/ingestion/chunkers/adaptive_chunker.py
"""
Adaptive chunker that adjusts strategy based on content type.

Optimized for CapEx documents and financial content.
"""

from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import List, Optional

from .base_chunker import BaseChunker, Chunk, ChunkerConfig
from ..parsers.base.pdf_parser import ParsedBlock, BlockType

logger = logging.getLogger(__name__)


@dataclass
class AdaptiveChunkerConfig(ChunkerConfig):
    """Configuration for adaptive chunker"""
    # Adaptive strategies
    use_semantic_for_text: bool = True
    use_fixed_for_tables: bool = False  # Tables usually kept whole
    
    # Financial document optimization
    group_financial_sections: bool = True
    preserve_roi_calculations: bool = True
    keep_budget_tables_intact: bool = True
    
    # Chunking strategies per block type
    text_max_tokens: int = 512
    header_max_tokens: int = 256
    list_max_tokens: int = 384
    table_max_tokens: int = 768  # Tables can be larger
    
    # Semantic boundaries
    respect_headers: bool = True
    respect_paragraphs: bool = True
    respect_lists: bool = True


class AdaptiveChunker(BaseChunker):
    """
    Adaptive chunker that uses different strategies based on content type.
    
    Features:
    - Preserves document structure
    - Optimizes for financial content
    - Maintains semantic coherence
    - Handles mixed content types
    """
    
    def __init__(self, config: Optional[AdaptiveChunkerConfig] = None):
        """Initialize adaptive chunker"""
        super().__init__(config or AdaptiveChunkerConfig())
        self.config: AdaptiveChunkerConfig = self.config
        
        # Track statistics
        self.stats = {
            'total_blocks': 0,
            'total_chunks': 0,
            'preserved_tables': 0,
            'merged_small_chunks': 0,
            'financial_blocks': 0
        }
    
    def chunk(self, blocks: List[ParsedBlock]) -> List[Chunk]:
        """
        Adaptively chunk blocks based on their type and content.
        
        Args:
            blocks: List of ParsedBlock objects
            
        Returns:
            List of optimized chunks
        """
        if not blocks:
            return []
        
        # Reset statistics
        self.stats = {
            'total_blocks': len(blocks),
            'total_chunks': 0,
            'preserved_tables': 0,
            'merged_small_chunks': 0,
            'financial_blocks': 0
        }
        
        # Extract document ID
        doc_id = blocks[0].metadata.get('doc_id', 'unknown')
        
        chunks = []
        chunk_index = 0
        
        # Group related blocks if needed
        if self.config.group_financial_sections:
            blocks = self._group_financial_blocks(blocks)
        
        # Process each block with appropriate strategy
        for block in blocks:
            block_chunks = self._chunk_block(block, doc_id, chunk_index)
            chunks.extend(block_chunks)
            chunk_index += len(block_chunks)
            
            # Update statistics
            if block.type in [BlockType.FINANCIAL_TABLE, BlockType.TABLE]:
                self.stats['preserved_tables'] += 1
            if block.metadata.get('is_financial'):
                self.stats['financial_blocks'] += 1
        
        # Post-processing
        chunks = self._post_process_chunks(chunks)
        
        self.stats['total_chunks'] = len(chunks)
        logger.info(f"Created {len(chunks)} chunks from {len(blocks)} blocks")
        logger.debug(f"Chunking stats: {self.stats}")
        
        return chunks
    
    def _chunk_block(self, block: ParsedBlock, doc_id: str, 
                    start_index: int) -> List[Chunk]:
        """
        Chunk a single block based on its type.
        
        Args:
            block: Block to chunk
            doc_id: Document ID
            start_index: Starting chunk index
            
        Returns:
            List of chunks from this block
        """
        chunks = []
        
        # Determine chunking strategy based on block type
        if block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE]:
            # Tables are typically kept intact
            chunks = self._chunk_table(block, doc_id, start_index)
            
        elif block.type == BlockType.HEADER:
            # Headers are kept intact or grouped with following content
            chunks = self._chunk_header(block, doc_id, start_index)
            
        elif block.type == BlockType.LIST:
            # Lists are chunked semantically
            chunks = self._chunk_list(block, doc_id, start_index)
            
        elif block.type == BlockType.CODE:
            # Code blocks are kept intact if possible
            chunks = self._chunk_code(block, doc_id, start_index)
            
        elif block.type == BlockType.METADATA:
            # Metadata blocks are typically small and kept intact
            chunks = self._chunk_metadata(block, doc_id, start_index)
            
        else:  # TEXT and other types
            # Use semantic chunking for text
            chunks = self._chunk_text(block, doc_id, start_index)
        
        return chunks
    
    def _chunk_table(self, block: ParsedBlock, doc_id: str, 
                    start_index: int) -> List[Chunk]:
        """Chunk table blocks (usually kept intact)"""
        content = block.content
        
        # Check if table is too large
        token_count = self.count_tokens(content)
        
        if token_count <= self.config.table_max_tokens or self.config.keep_budget_tables_intact:
            # Keep table intact
            metadata = self.create_chunk_metadata(block, start_index, doc_id)
            chunk = Chunk(
                text=content,
                metadata=metadata,
                token_count=token_count
            )
            return [chunk]
        else:
            # Split large table by rows (if possible)
            return self._split_large_table(block, doc_id, start_index)
    
    def _chunk_text(self, block: ParsedBlock, doc_id: str, 
                   start_index: int) -> List[Chunk]:
        """Chunk text blocks semantically"""
        content = block.content
        
        # Use token-based splitting with semantic awareness
        if self.config.use_semantic_for_text:
            text_chunks = self._semantic_split(content, self.config.text_max_tokens)
        else:
            text_chunks = self.split_text_by_tokens(
                content, 
                self.config.text_max_tokens,
                self.config.overlap_tokens
            )
        
        # Create chunk objects
        chunks = []
        for i, text in enumerate(text_chunks):
            metadata = self.create_chunk_metadata(block, start_index + i, doc_id)
            chunk = Chunk(
                text=text,
                metadata=metadata,
                token_count=self.count_tokens(text)
            )
            chunks.append(chunk)
        
        return chunks
    
    def _chunk_header(self, block: ParsedBlock, doc_id: str, 
                     start_index: int) -> List[Chunk]:
        """Chunk header blocks (usually kept with following content)"""
        # Headers are typically short and kept intact
        metadata = self.create_chunk_metadata(block, start_index, doc_id)
        chunk = Chunk(
            text=block.content,
            metadata=metadata,
            token_count=self.count_tokens(block.content)
        )
        return [chunk]
    
    def _chunk_list(self, block: ParsedBlock, doc_id: str, 
                   start_index: int) -> List[Chunk]:
        """Chunk list blocks (try to keep items together)"""
        content = block.content
        
        # Try to split by list items
        items = self._split_list_items(content)
        
        if not items:
            # Fallback to text chunking
            return self._chunk_text(block, doc_id, start_index)
        
        # Group items into chunks
        chunks = []
        current_items = []
        current_tokens = 0
        
        for item in items:
            item_tokens = self.count_tokens(item)
            
            if current_tokens + item_tokens > self.config.list_max_tokens and current_items:
                # Create chunk from current items
                metadata = self.create_chunk_metadata(block, start_index + len(chunks), doc_id)
                chunk = Chunk(
                    text='\n'.join(current_items),
                    metadata=metadata,
                    token_count=current_tokens
                )
                chunks.append(chunk)
                
                # Start new chunk
                current_items = [item]
                current_tokens = item_tokens
            else:
                current_items.append(item)
                current_tokens += item_tokens
        
        # Don't forget last chunk
        if current_items:
            metadata = self.create_chunk_metadata(block, start_index + len(chunks), doc_id)
            chunk = Chunk(
                text='\n'.join(current_items),
                metadata=metadata,
                token_count=current_tokens
            )
            chunks.append(chunk)
        
        return chunks
    
    def _chunk_code(self, block: ParsedBlock, doc_id: str, 
                   start_index: int) -> List[Chunk]:
        """Chunk code blocks (try to keep intact)"""
        # Code blocks are typically kept intact
        metadata = self.create_chunk_metadata(block, start_index, doc_id)
        chunk = Chunk(
            text=block.content,
            metadata=metadata,
            token_count=self.count_tokens(block.content)
        )
        return [chunk]
    
    def _chunk_metadata(self, block: ParsedBlock, doc_id: str, 
                       start_index: int) -> List[Chunk]:
        """Chunk metadata blocks (always kept intact)"""
        metadata = self.create_chunk_metadata(block, start_index, doc_id)
        chunk = Chunk(
            text=block.content,
            metadata=metadata,
            token_count=self.count_tokens(block.content)
        )
        return [chunk]
    
    def _semantic_split(self, text: str, max_tokens: int) -> List[str]:
        """
        Split text semantically, respecting natural boundaries.
        
        Args:
            text: Text to split
            max_tokens: Maximum tokens per chunk
            
        Returns:
            List of text chunks
        """
        # Split by paragraphs first
        paragraphs = text.split('\n\n')
        
        chunks = []
        current_chunk = []
        current_tokens = 0
        
        for para in paragraphs:
            para_tokens = self.count_tokens(para)
            
            if para_tokens > max_tokens:
                # Paragraph itself is too large, split by sentences
                if current_chunk:
                    chunks.append('\n\n'.join(current_chunk))
                    current_chunk = []
                    current_tokens = 0
                
                # Split large paragraph
                sentences = self._split_into_sentences(para)
                for sentence in sentences:
                    sent_tokens = self.count_tokens(sentence)
                    
                    if current_tokens + sent_tokens > max_tokens and current_chunk:
                        chunks.append(' '.join(current_chunk))
                        current_chunk = [sentence]
                        current_tokens = sent_tokens
                    else:
                        current_chunk.append(sentence)
                        current_tokens += sent_tokens
                        
            elif current_tokens + para_tokens > max_tokens and current_chunk:
                # Save current chunk
                chunks.append('\n\n'.join(current_chunk))
                current_chunk = [para]
                current_tokens = para_tokens
            else:
                current_chunk.append(para)
                current_tokens += para_tokens
        
        # Don't forget last chunk
        if current_chunk:
            chunks.append('\n\n'.join(current_chunk) if len(current_chunk) > 1 
                         else ' '.join(current_chunk))
        
        return chunks
    
    def _split_list_items(self, text: str) -> List[str]:
        """Split text into list items"""
        # Common list patterns
        patterns = [
            r'^\d+\.\s+',  # 1. item
            r'^\d+\)\s+',  # 1) item
            r'^[a-z]\)\s+',  # a) item
            r'^[•◦▪▫◆]\s+',  # bullet points
            r'^[-*]\s+'  # - or * items
        ]
        
        lines = text.split('\n')
        items = []
        current_item = []
        
        for line in lines:
            is_item_start = any(re.match(pattern, line) for pattern in patterns)
            
            if is_item_start and current_item:
                items.append(' '.join(current_item))
                current_item = [line]
            else:
                current_item.append(line)
        
        if current_item:
            items.append(' '.join(current_item))
        
        return items
    
    def _split_large_table(self, block: ParsedBlock, doc_id: str, 
                          start_index: int) -> List[Chunk]:
        """Split a large table into multiple chunks"""
        # This is a simplified implementation
        # In production, you'd parse the table structure
        
        lines = block.content.split('\n')
        
        if len(lines) < 3:
            # Too small to split meaningfully
            metadata = self.create_chunk_metadata(block, start_index, doc_id)
            return [Chunk(text=block.content, metadata=metadata)]
        
        # Assume first line is header
        header = lines[0]
        chunks = []
        
        # Split rows into chunks
        chunk_size = 20  # rows per chunk
        for i in range(1, len(lines), chunk_size):
            chunk_lines = [header] + lines[i:i+chunk_size]
            chunk_text = '\n'.join(chunk_lines)
            
            metadata = self.create_chunk_metadata(block, start_index + len(chunks), doc_id)
            metadata.contains_table = True
            
            chunk = Chunk(
                text=chunk_text,
                metadata=metadata,
                token_count=self.count_tokens(chunk_text)
            )
            chunks.append(chunk)
        
        return chunks
    
    def _group_financial_blocks(self, blocks: List[ParsedBlock]) -> List[ParsedBlock]:
        """
        Group related financial blocks together.
        
        This helps maintain context for financial calculations.
        """
        if not self.config.group_financial_sections:
            return blocks
        
        grouped = []
        i = 0
        
        while i < len(blocks):
            block = blocks[i]
            
            # Check if this is a financial header
            if (block.type == BlockType.HEADER and 
                any(keyword in block.content.lower() 
                    for keyword in ['budget', 'roi', 'financial', 'cost', 'investment'])):
                
                # Group with following related blocks
                group = [block]
                j = i + 1
                
                while j < len(blocks) and j < i + 5:  # Look ahead up to 5 blocks
                    next_block = blocks[j]
                    
                    # Stop at next header
                    if next_block.type == BlockType.HEADER:
                        break
                    
                    # Include if it's financial or related
                    if (next_block.metadata.get('is_financial') or
                        next_block.type in [BlockType.TABLE, BlockType.FINANCIAL_TABLE] or
                        any(keyword in next_block.content.lower()[:200] 
                            for keyword in ['budget', 'cost', 'roi', 'total'])):
                        group.append(next_block)
                        j += 1
                    else:
                        break
                
                # Merge group if beneficial
                if len(group) > 1:
                    merged_content = '\n\n'.join(b.content for b in group)
                    if self.count_tokens(merged_content) <= self.config.table_max_tokens:
                        # Create merged block
                        merged_block = ParsedBlock(
                            type=BlockType.TEXT,
                            content=merged_content,
                            metadata={
                                **block.metadata,
                                'merged_blocks': len(group),
                                'is_financial': True
                            }
                        )
                        grouped.append(merged_block)
                        i = j
                        continue
                
            grouped.append(block)
            i += 1
        
        return grouped
    
    def _post_process_chunks(self, chunks: List[Chunk]) -> List[Chunk]:
        """
        Post-process chunks for quality.
        
        - Merge small chunks
        - Add relationships
        - Deduplicate
        """
        if not chunks:
            return chunks
        
        # Merge small chunks
        original_count = len(chunks)
        chunks = self.merge_small_chunks(chunks, self.config.min_tokens)
        self.stats['merged_small_chunks'] = original_count - len(chunks)
        
        # Add relationships
        chunks = self.add_chunk_relationships(chunks)
        
        # Remove duplicates (keep first occurrence)
        seen_hashes = set()
        unique_chunks = []
        for chunk in chunks:
            chunk_hash = chunk.chunk_hash
            if chunk_hash not in seen_hashes:
                seen_hashes.add(chunk_hash)
                unique_chunks.append(chunk)
        
        return unique_chunks


# Example usage
if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    
    # Example blocks (would come from parser)
    from ..parsers.base.pdf_parser import ParsedBlock, BlockType
    
    blocks = [
        ParsedBlock(
            type=BlockType.HEADER,
            content="Capital Investment Proposal",
            metadata={"doc_id": "doc123", "source": "proposal.pdf"}
        ),
        ParsedBlock(
            type=BlockType.TEXT,
            content="This proposal outlines a significant capital investment in new manufacturing equipment. " * 50,
            metadata={"doc_id": "doc123", "source": "proposal.pdf"}
        ),
        ParsedBlock(
            type=BlockType.FINANCIAL_TABLE,
            content="Budget Item,Amount\nEquipment,$500,000\nInstallation,$50,000\nTraining,$25,000\nTotal,$575,000",
            metadata={"doc_id": "doc123", "source": "proposal.pdf", "is_financial": True}
        )
    ]
    
    # Initialize chunker
    config = AdaptiveChunkerConfig(
        max_tokens=256,
        min_tokens=50,
        group_financial_sections=True,
        keep_budget_tables_intact=True
    )
    chunker = AdaptiveChunker(config)
    
    # Chunk the blocks
    chunks = chunker.chunk(blocks)
    
    print(f"Created {len(chunks)} chunks from {len(blocks)} blocks")
    print(f"Statistics: {chunker.stats}")
    
    for i, chunk in enumerate(chunks):
        print(f"\nChunk {i+1}:")
        print(f"  Type: {chunk.metadata.block_type.value}")
        print(f"  Tokens: {chunk.token_count}")
        print(f"  Text preview: {chunk.text[:100]}...")
        print(f"  Is financial: {chunk.metadata.is_financial}")