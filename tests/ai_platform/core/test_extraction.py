from ai_platform.core.extraction.base_extractor import BaseExtractor


def test_supported_extensions_loads_expected_sets():
    pdf_exts = BaseExtractor.load_supported_extensions("pdf_extractor")
    docx_exts = BaseExtractor.load_supported_extensions("docx_extractor")

    assert "pdf" in pdf_exts
    assert {"doc", "docx"} <= set(docx_exts)


def test_all_supported_extensions_includes_known_types():
    all_exts = BaseExtractor.get_all_supported_extensions()
    for ext in ("pdf", "docx", "txt", "csv"):
        assert ext in all_exts
