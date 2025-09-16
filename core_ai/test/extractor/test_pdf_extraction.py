from core_ai.extractor.pdf_extractor.pdf_extractor import PdfExtractor

if __name__ == "__main__":
    print("Extracting pages from test.pdf")

    extractor = PdfExtractor()
    pages = extractor.extract_pages("./test.pdf")
    # print(pages)

    metadata = extractor.extract_metadata("./test.pdf")
    print(metadata)

    text = extractor.extract_text("./test.pdf")
    # print(text)