import asyncio
from core_ai.embedding.bedrock.bedrock_embedding import BedrockEmbedding
from core_ai.extractor.pdf_extractor.pdf_extractor import PdfExtractor
from core_ai.extractor.metadata_extractor.metadata_extractor import MetadataExtractor

if __name__ == "__main__":
    # embedding = BedrockEmbedding()
    # print(embedding.get_model_info())
    # result = asyncio.run(embedding.embed_text("Hello, world!"))
    # print(result)

    file_path = "./SOP222.docx"

    metadata_extractor = MetadataExtractor()
    document_metadata = metadata_extractor.extract_metadata(file_path)
    print("DocumentMetadata:")
    print(document_metadata.file_info.model_dump())

    pdf_extractor = PdfExtractor()
    pdf_metadata = pdf_extractor.extract_metadata(file_path, document_metadata)
    print("\nPDFMetadata:")
    print(pdf_metadata.model_dump())

    pages = asyncio.run(pdf_extractor.extract_pages(file_path, document_metadata))

    embedding = BedrockEmbedding()
    print(embedding.get_model_info())
    result = asyncio.run(embedding.embed_batch(pages))
    print("Batch embedding result:", result.success)
    print("Batch embedding embeddings:", len(result.embeddings))

