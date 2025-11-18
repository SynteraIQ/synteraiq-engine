# Autofill Architecture Review - Structure & Intent Flow

## Current Flow

```
1. Structure Phase (DocumentIngestionService)
   ├─ Try strategies: Excel → PowerPoint → PDF → DOCX → TEXT
   ├─ If all fail → Base64FallbackStrategy (encodes binary as base64)
   └─ Returns DocumentPayload objects

2. Intent Phase (AutofillAgent)
   ├─ Build JSON schema from field_config.yaml
   ├─ Call LLM with structured extraction prompt
   ├─ Narrative enrichment if needed
   └─ Map fields with confidence scores
```

## Critical Gaps Identified

### 1. Base64FallbackStrategy Bypasses Structure Extraction

**Issue:** Base64FallbackStrategy encodes binary files as base64 strings without extracting any structure. This violates the "structure first, then intent" principle.

**Current Behavior:**
- If all extraction strategies fail, file is base64-encoded
- Base64 string is sent to LLM as "text"
- LLM receives unstructured binary data
- Results are poor/invalid

**Expected Behavior:**
- Structure extraction must succeed (valid text extracted)
- Only structured text should proceed to intent phase
- Unsupported files should be rejected early

**Location:** `ai_platform/core/document_ingestion/service.py:50-53`

### 2. No Structure Validation Before Intent Processing

**Issue:** There's no validation that structure extraction actually succeeded before sending to LLM.

**Missing Checks:**
- Text is not empty or whitespace-only
- Text is not base64-encoded binary
- Text has meaningful content (minimum length, non-binary patterns)
- Document type is supported (not ENCODED_BINARY)
- Extraction method is valid (not BASE64_FALLBACK)

**Location:** `ai_platform/autofill/agent.py:_extract_with_context`

### 3. LLM Receives Unstructured Base64 Data

**Issue:** Base64-encoded binary is passed to LLM as if it were text, causing:
- Wasted LLM tokens (base64 is 33% larger than original)
- Poor extraction results
- False confidence scores
- Invalid field mappings

**Location:** `ai_platform/autofill/agent.py:305-366`

### 4. Missing Early Rejection for Unsupported Files

**Issue:** Unsupported file types are silently encoded as base64 instead of being rejected with clear error messages.

**Expected:**
- Reject unsupported formats early
- Return clear error: "File type X not supported. Supported formats: PDF, DOCX, XLSX, PPTX, TXT"
- Don't proceed to LLM phase

### 5. Schema Validation Gaps

**Issue:** Schema is built from `field_config.yaml` but:
- No validation that extracted structure matches expected schema format
- No enforcement of required fields
- No type coercion validation before LLM processing
- Schema can have mismatched field types

**Location:** `ai_platform/autofill/agent.py:_build_schema_for_fields`

### 6. Structure-Intent Separation Not Enforced

**Issue:** The two-phase approach (structure → intent) is not enforced:
- Base64 fallback bypasses structure phase
- No clear boundary between phases
- Intent phase can receive unstructured data

## Recommended Fixes

### Phase 1: Remove Base64 Fallback

**File:** `ai_platform/core/document_ingestion/service.py`

```python
async def normalize(
    self,
    files: Sequence[UploadFile],
    additional_context: Optional[str] = None,
) -> List[DocumentPayload]:
    documents: List[DocumentPayload] = []

    for index, file in enumerate(files):
        content_bytes = await file.read()
        await file.seek(0)

        extraction_result = None
        for strategy in self._strategies:
            result = strategy.extract(file, content_bytes)
            if result and result.text:
                extraction_result = result
                break

        # REJECT if no structure extraction succeeded
        if extraction_result is None:
            raise ValueError(
                f"Unsupported file type: {file.filename or 'unknown'}. "
                f"Supported formats: PDF, DOCX, XLSX, PPTX, TXT"
            )

        # VALIDATE structure extraction quality
        if not self._validate_extracted_text(extraction_result.text):
            raise ValueError(
                f"Failed to extract meaningful text from {file.filename}. "
                f"File may be corrupted or in unsupported format."
            )

        # ... rest of method
```

**Add validation method:**
```python
def _validate_extracted_text(self, text: str) -> bool:
    """Validate that extracted text is meaningful."""
    if not text or not text.strip():
        return False

    # Reject if text is likely base64
    if self._is_base64_encoded(text[:100]):
        return False

    # Require minimum meaningful length
    if len(text.strip()) < 10:
        return False

    # Reject if text is mostly non-printable characters
    printable_ratio = sum(c.isprintable() for c in text[:1000]) / min(len(text), 1000)
    if printable_ratio < 0.5:
        return False

    return True

def _is_base64_encoded(self, text: str) -> bool:
    """Check if text is base64-encoded binary."""
    try:
        import base64
        decoded = base64.b64decode(text, validate=True)
        # If decoded bytes are mostly non-printable, it's binary
        printable = sum(32 <= b <= 126 for b in decoded[:100])
        return printable < len(decoded[:100]) * 0.3
    except Exception:
        return False
```

### Phase 2: Add Structure Validation in Intent Phase

**File:** `ai_platform/autofill/agent.py`

```python
async def _extract_with_context(
    self,
    document: Dict[str, Any],
    schema: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    content = document.get("content", "")
    extraction_method = document.get("extraction_method")
    doc_type = document.get("type", "unknown")

    # REJECT if structure extraction didn't succeed
    if extraction_method == ExtractionMethod.BASE64_FALLBACK.value:
        logger.error(f"Received base64-encoded binary for {document.get('filename')}")
        raise ValueError("Document structure extraction failed - unsupported format")

    if doc_type == DocumentType.ENCODED_BINARY.value:
        logger.error(f"Received encoded binary document: {document.get('filename')}")
        raise ValueError("Unsupported document type")

    # VALIDATE extracted text quality
    if not self._validate_text_for_llm(content):
        logger.warning(f"Extracted text quality too low for {document.get('filename')}")
        return None

    # ... rest of method

def _validate_text_for_llm(self, text: str) -> bool:
    """Validate text quality before sending to LLM."""
    if not text or len(text.strip()) < 50:
        return False

    # Check for meaningful content (not just whitespace/special chars)
    words = text.split()
    if len(words) < 10:
        return False

    return True
```

### Phase 3: Enforce Supported File Types

**File:** `api_gateway/routers/finance/capex/autofill.py`

```python
SUPPORTED_FORMATS = {
    "application/pdf": "PDF",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "XLSX",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "PPTX",
    "text/plain": "TXT",
}

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".pptx", ".txt"}

@router.post("", ...)
async def autofill(...):
    # Validate file types BEFORE processing
    for file in files:
        filename = file.filename or ""
        content_type = file.content_type or ""

        # Check extension
        file_ext = Path(filename).suffix.lower()
        if file_ext not in SUPPORTED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: {file_ext}. Supported: {SUPPORTED_EXTENSIONS}"
            )

        # Check content type (if provided)
        if content_type and content_type not in SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported content type: {content_type}"
            )

    # ... rest of handler
```

### Phase 4: Schema Enforcement

**File:** `ai_platform/autofill/agent.py`

```python
def _build_schema_for_fields(
    self,
    field_ids: List[str],
    use_narrative_keys: bool = False
) -> Dict[str, Any]:
    """Build JSON schema with strict validation."""
    properties: Dict[str, Any] = {}
    required: List[str] = []

    for field_id in field_ids:
        config = self.field_config_map.get(field_id, {})
        key = self.narrative_keys.get(field_id, field_id) if use_narrative_keys else field_id

        field_schema = self._schema_for_field(config)
        properties[key] = field_schema

        # Mark high-priority fields as required
        if config.get("priority") == "high":
            required.append(key)

    schema = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "type": "object",
        "properties": properties,
        "required": required,  # Enforce required fields
        "additionalProperties": False,  # Reject unknown fields
    }

    return schema
```

## Summary of Required Changes

1. **Remove Base64FallbackStrategy** from DocumentIngestionService
2. **Add structure validation** - reject files if extraction fails
3. **Add text quality checks** - validate before LLM processing
4. **Early file type validation** - reject unsupported formats at router level
5. **Enforce schema strictness** - required fields, no additional properties
6. **Clear error messages** - tell users exactly what formats are supported
7. **Document phase boundaries** - make structure→intent separation explicit

## Testing Checklist

- [ ] Unsupported file types are rejected early
- [ ] Base64-encoded files are rejected
- [ ] Empty/corrupted files are rejected
- [ ] Only valid extracted text reaches LLM
- [ ] Schema validation enforces required fields
- [ ] Error messages are clear and actionable
- [ ] All supported formats (PDF, DOCX, XLSX, PPTX, TXT) work correctly

