#!/usr/bin/env python3
"""
Index BeezOps Website Documents into Pinecone

This script indexes documents from kb_docs/ into Pinecone vector database
for use with the RAG retrieval adapter.

Usage:
    python scripts/index_beezops_docs.py [--docs-dir ./kb_docs] [--namespace beezops_website]
"""

import os
import sys
import asyncio
import logging
from pathlib import Path
from typing import List, Dict, Any
from dotenv import load_dotenv

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Load environment variables
load_dotenv(project_root / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def load_documents(docs_dir: Path) -> List[Dict[str, Any]]:
    """
    Load documents from the docs directory.

    Args:
        docs_dir: Directory containing documents

    Returns:
        List of document dictionaries with 'path', 'name', and 'content'
    """
    documents = []

    if not docs_dir.exists():
        logger.error(f"Directory does not exist: {docs_dir}")
        return documents

    # Supported file extensions
    supported_extensions = {'.pdf', '.docx', '.txt', '.md', '.rtf'}

    for file_path in docs_dir.rglob('*'):
        # Check if file has any supported extension (handles .docx.rtf case)
        file_ext = file_path.suffix.lower()
        if file_path.is_file() and (file_ext in supported_extensions or any(ext in supported_extensions for ext in file_path.suffixes)):
            try:
                # Skip hidden files and manifest files
                if file_path.name.startswith('.') or file_path.name == '.kb_manifest.json':
                    continue

                # Read file content based on type
                content = None
                if file_path.suffix.lower() == '.txt' or file_path.suffix.lower() == '.md':
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                elif file_path.suffix.lower() == '.docx':
                    # Use python-docx if available
                    try:
                        from docx import Document
                        doc = Document(file_path)
                        content = '\n'.join([para.text for para in doc.paragraphs])
                    except ImportError:
                        logger.warning(f"python-docx not installed, skipping {file_path.name}")
                        continue
                    except Exception as e:
                        # File might be RTF (has .docx extension but is actually RTF)
                        logger.warning(f"Failed to read {file_path.name} as .docx (error: {e}), trying RTF parser")
                        try:
                            # Try to parse as RTF
                            import re
                            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                                rtf_content = f.read()

                            # Simple RTF to text conversion: remove RTF codes and extract text
                            # Remove RTF control words and groups
                            rtf_content = re.sub(r'\\[a-z]+\d*\s?', '', rtf_content)
                            rtf_content = re.sub(r'\{[^}]*\}', '', rtf_content)
                            rtf_content = re.sub(r'\\[{}]', '', rtf_content)

                            # Extract readable text (remove excessive whitespace and special chars)
                            content = ' '.join(rtf_content.split())

                            # Filter out chunks that are mostly non-text (like all zeros)
                            if len(content) < 100 or content.count('0') > len(content) * 0.8:
                                logger.warning(f"RTF file {file_path.name} appears to be mostly formatting codes, skipping")
                                continue

                        except Exception as e2:
                            logger.error(f"Failed to read {file_path.name} as RTF: {e2}")
                            continue
                elif file_path.suffix.lower() == '.rtf':
                    # Parse RTF file using striprtf library
                    try:
                        from striprtf.striprtf import rtf_to_text
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                            rtf_content = f.read()

                        # Use striprtf to convert RTF to plain text
                        content = rtf_to_text(rtf_content)

                        # Clean up extra whitespace
                        content = ' '.join(content.split())

                        # Filter out files that are mostly non-text or too short
                        if len(content) < 100:
                            logger.warning(f"RTF file {file_path.name} has insufficient text ({len(content)} chars), skipping")
                            continue

                        # Check for corrupted content (mostly non-alphabetic)
                        alpha_ratio = sum(1 for c in content if c.isalpha()) / max(len(content), 1)
                        if alpha_ratio < 0.3:  # Less than 30% alphabetic characters
                            logger.warning(f"RTF file {file_path.name} appears to be mostly non-text (alpha ratio: {alpha_ratio:.2f}), skipping")
                            continue

                    except ImportError:
                        logger.warning(f"striprtf not installed. Install with: pip install striprtf")
                        logger.warning(f"Skipping RTF file {file_path.name}")
                        continue
                    except Exception as e:
                        logger.error(f"Error reading RTF file {file_path.name}: {e}")
                        continue
                elif file_path.suffix.lower() == '.pdf':
                    # Use PyPDF2 or pdfplumber if available
                    try:
                        import PyPDF2
                        with open(file_path, 'rb') as f:
                            pdf_reader = PyPDF2.PdfReader(f)
                            content = '\n'.join([page.extract_text() for page in pdf_reader.pages])
                    except ImportError:
                        logger.warning(f"PyPDF2 not installed, skipping {file_path.name}")
                        continue
                    except Exception as e:
                        logger.error(f"Failed to read {file_path.name} as PDF: {e}")
                        continue

                if content:
                    documents.append({
                        'path': str(file_path),
                        'name': file_path.name,
                        'content': content,
                        'size': len(content)
                    })
                    logger.info(f"Loaded: {file_path.name} ({len(content)} chars)")

            except Exception as e:
                logger.error(f"Error loading {file_path}: {e}")
                continue

    logger.info(f"Loaded {len(documents)} documents")
    return documents


async def chunk_documents(documents: List[Dict[str, Any]], chunk_size: int = 1000, overlap: int = 200) -> List[Dict[str, Any]]:
    """
    Chunk documents into smaller pieces using simple sliding window.

    Args:
        documents: List of documents
        chunk_size: Size of each chunk in characters
        overlap: Overlap between chunks in characters

    Returns:
        List of chunks with metadata
    """
    all_chunks = []

    for doc_idx, doc in enumerate(documents):
        try:
            text = doc['content']
            chunks = []

            # Simple sliding window chunking
            start = 0
            chunk_idx = 0

            while start < len(text):
                end = start + chunk_size
                chunk_text = text[start:end]

                # Try to break at sentence boundary if possible
                if end < len(text):
                    # Look for sentence endings
                    for punct in ['. ', '.\n', '! ', '!\n', '? ', '?\n']:
                        last_punct = chunk_text.rfind(punct)
                        if last_punct > chunk_size * 0.7:  # Only break if we're past 70% of chunk size
                            chunk_text = chunk_text[:last_punct + len(punct)]
                            end = start + len(chunk_text)
                            break

                if chunk_text.strip():  # Only add non-empty chunks
                    chunks.append(chunk_text.strip())

                # Move start position (with overlap)
                start = end - overlap
                chunk_idx += 1

            # Create chunk metadata
            for chunk_idx, chunk_text in enumerate(chunks):
                all_chunks.append({
                    'text': chunk_text,
                    'document_name': doc['name'],
                    'document_path': doc['path'],
                    'chunk_index': chunk_idx,
                    'total_chunks': len(chunks),
                    'document_index': doc_idx
                })

            logger.info(f"Chunked {doc['name']} into {len(chunks)} chunks")

        except Exception as e:
            logger.error(f"Error chunking {doc['name']}: {e}")
            continue

    logger.info(f"Created {len(all_chunks)} total chunks")
    return all_chunks


async def generate_embeddings(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Generate embeddings for chunks.

    Args:
        chunks: List of chunks

    Returns:
        List of chunks with embeddings added
    """
    from core_platform.services.iq_framework.components.embedding.embedder_factory import EmbedderFactory

    embedder = EmbedderFactory.create_embedder("openai", {
        "model": "text-embedding-3-small",
        "dimensions": 1536
    })

    if not embedder:
        raise RuntimeError("Failed to create embedder")

    # Generate embeddings for each chunk individually
    chunks_with_embeddings = []
    total_chunks = len(chunks)

    for i, chunk in enumerate(chunks):
        if (i + 1) % 50 == 0 or i == 0:
            logger.info(f"Generating embeddings: {i + 1}/{total_chunks} chunks")

        # Generate embedding for this chunk
        chunk_embed_result = await embedder.embed_text(chunk['text'], {"type": "document"})

        if chunk_embed_result.success and chunk_embed_result.embeddings:
            chunk['embedding'] = chunk_embed_result.embeddings[0]
            chunks_with_embeddings.append(chunk)
        else:
            logger.warning(f"Failed to embed chunk {chunk['chunk_index']} from {chunk['document_name']}: {chunk_embed_result.error if hasattr(chunk_embed_result, 'error') else 'Unknown error'}")

        # Small delay to avoid rate limits (every 10 chunks)
        if (i + 1) % 10 == 0:
            await asyncio.sleep(0.1)

    logger.info(f"Generated embeddings for {len(chunks_with_embeddings)} chunks")
    return chunks_with_embeddings


async def index_to_pinecone(chunks: List[Dict[str, Any]], namespace: str = "beezops_website"):
    """
    Index chunks into Pinecone.

    Args:
        chunks: List of chunks with embeddings
        namespace: Pinecone namespace
    """
    from core_platform.services.vector import PineconeVectorService

    pinecone = PineconeVectorService()

    # Prepare vectors for Pinecone
    vectors = []
    for chunk_idx, chunk in enumerate(chunks):
        if 'embedding' not in chunk:
            continue

        vector_id = f"{namespace}_{chunk['document_name']}_{chunk['chunk_index']}"

        # Prepare metadata (Pinecone-compatible)
        metadata = {
            'title': chunk['document_name'],
            'source': chunk['document_path'],
            'text': chunk['text'][:1000],  # Limit for metadata
            'chunk_index': chunk['chunk_index'],
            'document_name': chunk['document_name']
        }

        vectors.append({
            'id': vector_id,
            'values': chunk['embedding'],
            'metadata': metadata
        })

    # Upsert in batches
    batch_size = 100
    total_batches = (len(vectors) + batch_size - 1) // batch_size

    for i in range(0, len(vectors), batch_size):
        batch = vectors[i:i + batch_size]
        logger.info(f"Upserting batch {i//batch_size + 1}/{total_batches} ({len(batch)} vectors)")

        success = await pinecone.upsert_vectors(batch, namespace=namespace)
        if success:
            logger.info(f"Successfully indexed batch {i//batch_size + 1}")
        else:
            logger.error(f"Failed to index batch {i//batch_size + 1}")

    logger.info(f"Indexed {len(vectors)} chunks into Pinecone namespace '{namespace}'")


async def main():
    """Main indexing function."""
    import argparse

    parser = argparse.ArgumentParser(description="Index BeezOps documents into Pinecone")
    parser.add_argument(
        "--docs-dir",
        type=str,
        default="./kb_docs",
        help="Directory containing documents to index"
    )
    parser.add_argument(
        "--namespace",
        type=str,
        default="beezops_website",
        help="Pinecone namespace for documents"
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=1000,
        help="Chunk size in characters"
    )
    parser.add_argument(
        "--overlap",
        type=int,
        default=200,
        help="Overlap between chunks in characters"
    )

    args = parser.parse_args()

    docs_dir = Path(args.docs_dir)
    namespace = args.namespace

    logger.info(f"Starting indexing process...")
    logger.info(f"Documents directory: {docs_dir}")
    logger.info(f"Namespace: {namespace}")

    # Step 1: Load documents
    logger.info("Step 1: Loading documents...")
    documents = await load_documents(docs_dir)

    if not documents:
        logger.error("No documents found to index")
        return

    # Step 2: Chunk documents
    logger.info("Step 2: Chunking documents...")
    chunks = await chunk_documents(documents, chunk_size=args.chunk_size, overlap=args.overlap)

    if not chunks:
        logger.error("No chunks created")
        return

    # Step 3: Generate embeddings
    logger.info("Step 3: Generating embeddings...")
    chunks_with_embeddings = await generate_embeddings(chunks)

    if not chunks_with_embeddings:
        logger.error("No embeddings generated")
        return

    # Step 4: Index to Pinecone
    logger.info("Step 4: Indexing to Pinecone...")
    await index_to_pinecone(chunks_with_embeddings, namespace=namespace)

    logger.info("✅ Indexing complete!")
    logger.info(f"Indexed {len(chunks_with_embeddings)} chunks from {len(documents)} documents")


if __name__ == "__main__":
    asyncio.run(main())

