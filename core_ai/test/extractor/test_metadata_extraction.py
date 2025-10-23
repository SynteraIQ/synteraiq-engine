from core_ai.extractor.metadata_extractor.metadata_extractor import MetadataExtractor

if __name__ == "__main__":
    extractor = MetadataExtractor()
    metadata = extractor.extract_metadata("./test.pdf")
    print(metadata)