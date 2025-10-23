from core_ai.extractor.pdf_extractor.pdf_extractor import PdfExtractor
from core_ai.extractor.metadata_extractor.metadata_extractor import MetadataExtractor

if __name__ == "__main__":
    print("Extracting pages from test.pdf")

    # First get DocumentMetadata from MetadataExtractor
    metadata_extractor = MetadataExtractor()
    document_metadata = metadata_extractor.extract_metadata("./test.docx")
    
    # Then use PDF extractor with the DocumentMetadata
    pdf_extractor = PdfExtractor()
    pages = pdf_extractor.extract_pages("./test.docx", document_metadata)
    print(f"Extracted {len(pages)} pages")

    # Extract PDF metadata (this will convert DOCX to PDF internally)
    pdf_metadata = pdf_extractor.extract_metadata("./test.docx", document_metadata)
    print(f"PDF metadata: {pdf_metadata.page_count} pages")

    # Extract text (this will convert DOCX to PDF internally)
    text = pdf_extractor.extract_text("./test.docx", document_metadata)
    print(f"Extracted text length: {len(text)} characters")
    print(f"Text preview: {text[:200]}...")