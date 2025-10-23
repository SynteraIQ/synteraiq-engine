# AI Document Intelligence

**Feature Category:** Document Processing & Automation
**Priority:** High
**Complexity:** Medium-High
**Estimated Timeline:** 3-4 weeks

---

## Overview

AI Document Intelligence automates the extraction of financial data from documents (invoices, receipts, quotes, contracts) and intelligently maps them to proposal fields. This dramatically reduces manual data entry and improves accuracy.

---

## 🎯 Business Value

### Problems Solved
1. **Manual Data Entry:** Users spend 10+ minutes manually entering invoice data
2. **Data Entry Errors:** Human error leads to 15% inaccuracies in financial data
3. **Slow Processing:** Document review and data extraction is a bottleneck
4. **Inconsistent Format:** Vendors provide documents in various formats

### Expected Benefits
- ⏱️ **90% Time Reduction:** From 10 minutes → 1 minute per document
- ✅ **98% Accuracy:** AI validation reduces errors to <2%
- 📄 **Multi-Format Support:** PDF, images, scanned documents
- 🔄 **Automatic Updates:** Extracted data auto-populates proposals

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    User Interface                        │
│  (Upload document → Preview extraction → Confirm)       │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│              Document Intelligence Service               │
│                                                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │  Document    │  │     OCR      │  │   Field      │ │
│  │  Classifier  │→ │   Processor  │→ │  Extractor   │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
│         ↓                  ↓                  ↓         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │   Category   │  │     Text     │  │  Structured  │ │
│  │  Detection   │  │  Extraction  │  │     Data     │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│                  Validation & Storage                    │
│   • Confidence scoring                                   │
│   • Human-in-the-loop for low confidence                │
│   • Store original + extracted data                     │
└─────────────────────────────────────────────────────────┘
```

---

## 🔧 Technical Components

### 1. Document Classifier

**Purpose:** Identify document type (invoice, receipt, quote, contract)

**Technology:**
- Vision-based classification using GPT-4 Vision or Claude Vision
- Fallback: Text-based classification using embeddings

**Input:** PDF or image file
**Output:** Document type + confidence score

```python
class DocumentClassifier:
    async def classify(self, file_path: str) -> DocumentType:
        """
        Classify document type.

        Returns:
            DocumentType(
                type="invoice",
                confidence=0.95,
                vendor_detected=True
            )
        """
```

---

### 2. OCR Processor

**Purpose:** Extract text from scanned documents and images

**Technology Stack:**
- **Primary:** Tesseract OCR (free, self-hosted)
- **Fallback:** Cloud Vision API (Google/AWS) for complex documents
- **Preprocessing:** OpenCV for image enhancement

**Supported Formats:**
- PDF (with embedded text)
- Scanned PDFs
- Images (JPEG, PNG)
- Multi-page documents

```python
class OCRProcessor:
    async def extract_text(self, file_path: str) -> OCRResult:
        """
        Extract text from document.

        Returns:
            OCRResult(
                text="Invoice #12345...",
                confidence=0.92,
                language="en",
                page_count=2
            )
        """
```

---

### 3. Field Extractor

**Purpose:** Extract structured data from unstructured text

**Technology:**
- **Primary:** GPT-4 with structured output prompts
- **Fallback:** Regex patterns + Named Entity Recognition (NER)

**Fields Extracted:**

#### Invoice Fields
- Vendor name
- Invoice number
- Invoice date
- Due date
- Total amount
- Currency
- Line items (description, quantity, unit price, total)
- Tax amount
- Payment terms

#### Receipt Fields
- Vendor name
- Date
- Total amount
- Currency
- Payment method
- Line items

#### Quote/Proposal Fields
- Vendor name
- Quote number
- Valid until date
- Total amount
- Currency
- Line items with specifications

```python
class FieldExtractor:
    async def extract_fields(
        self,
        text: str,
        document_type: str
    ) -> ExtractedFields:
        """
        Extract structured fields from document text.

        Args:
            text: OCR or PDF extracted text
            document_type: invoice, receipt, quote, etc.

        Returns:
            ExtractedFields(
                vendor_name="Acme Corp",
                invoice_number="INV-2025-001",
                date="2025-01-15",
                total_amount=125000.00,
                currency="INR",
                line_items=[...],
                confidence_scores={...}
            )
        """
```

---

## 📊 Data Flow

### End-to-End Processing

```
1. User uploads document
   ↓
2. Document stored in S3/MinIO
   ↓
3. Background job triggered
   ↓
4. Document classified
   ├─ Invoice → Invoice extractor
   ├─ Receipt → Receipt extractor
   ├─ Quote → Quote extractor
   └─ Other → Generic extractor
   ↓
5. OCR (if needed)
   ↓
6. Field extraction
   ↓
7. Validation & confidence scoring
   ↓
8. Store extracted data
   ↓
9. Notify user
   ├─ High confidence (>85%) → Auto-apply
   ├─ Medium confidence (70-85%) → Review required
   └─ Low confidence (<70%) → Manual entry
```

---

## 💻 API Design

### POST /api/v1/finance/documents/analyze

Upload and analyze a document.

**Request:**
```bash
curl -X POST http://localhost:8000/api/v1/finance/documents/analyze \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@invoice.pdf" \
  -F "proposal_id=uuid" \
  -F "auto_apply=true"
```

**Response:**
```json
{
  "success": true,
  "data": {
    "document_id": "doc-uuid",
    "document_type": "invoice",
    "confidence": 0.94,
    "extracted_fields": {
      "vendor_name": "Acme Corporation",
      "invoice_number": "INV-2025-001",
      "invoice_date": "2025-01-15",
      "due_date": "2025-02-15",
      "total_amount": 125000.00,
      "currency": "INR",
      "line_items": [
        {
          "description": "Dell PowerEdge R750 Server",
          "quantity": 2,
          "unit_price": 50000.00,
          "total": 100000.00,
          "confidence": 0.96
        },
        {
          "description": "Installation & Setup",
          "quantity": 1,
          "unit_price": 25000.00,
          "total": 25000.00,
          "confidence": 0.92
        }
      ],
      "tax_amount": 22500.00,
      "subtotal": 125000.00
    },
    "confidence_scores": {
      "vendor_name": 0.98,
      "invoice_number": 0.95,
      "total_amount": 0.99,
      "line_items": 0.94
    },
    "requires_review": false,
    "auto_applied": true
  }
}
```

---

### GET /api/v1/finance/documents/{document_id}/extraction

Get extraction results for a document.

**Response:**
```json
{
  "success": true,
  "data": {
    "document_id": "doc-uuid",
    "original_file": "invoice.pdf",
    "document_type": "invoice",
    "processed_at": "2025-01-20T10:30:00Z",
    "status": "completed",
    "extracted_fields": { /* same as above */ },
    "validation_issues": [
      {
        "field": "due_date",
        "message": "Due date is in the past",
        "severity": "warning"
      }
    ]
  }
}
```

---

### PATCH /api/v1/finance/documents/{document_id}/extraction

Update extracted fields (human-in-the-loop correction).

**Request:**
```json
{
  "extracted_fields": {
    "vendor_name": "Acme Corporation Pvt Ltd",  // Corrected
    "total_amount": 127500.00  // Corrected
  }
}
```

**Response:**
```json
{
  "success": true,
  "message": "Extraction updated successfully",
  "data": {
    "document_id": "doc-uuid",
    "corrections_made": 2,
    "retraining_feedback": "stored"
  }
}
```

---

## 🧠 LLM Prompts

### Invoice Extraction Prompt

```
You are a financial document analyzer. Extract structured data from the following invoice text.

INVOICE TEXT:
{invoice_text}

Extract the following fields in JSON format:
{
  "vendor_name": "string",
  "invoice_number": "string",
  "invoice_date": "YYYY-MM-DD",
  "due_date": "YYYY-MM-DD",
  "total_amount": number,
  "currency": "string (ISO code)",
  "line_items": [
    {
      "description": "string",
      "quantity": number,
      "unit_price": number,
      "total": number
    }
  ],
  "tax_amount": number,
  "subtotal": number,
  "payment_terms": "string"
}

Rules:
1. If a field is not found, use null
2. For dates, use YYYY-MM-DD format
3. For amounts, use numeric values without currency symbols
4. Extract all line items, even if partial information
5. Calculate subtotal if not explicitly mentioned
6. Detect currency from symbols (₹=INR, $=USD, €=EUR, £=GBP)

Return ONLY valid JSON, no additional text.
```

---

## 🎯 Use Cases

### Use Case 1: Invoice Upload for Capital Expenditure

**Scenario:** Engineering team receives a $125,000 invoice for new servers.

**Flow:**
1. User creates CapEx proposal
2. User uploads invoice PDF
3. AI extracts:
   - Vendor: Dell Technologies
   - Amount: $125,000
   - Line items: 2x PowerEdge R750 servers
   - Date: Jan 15, 2025
4. System auto-populates proposal fields
5. User reviews and confirms
6. Proposal submitted for approval

**Time Saved:** 10 minutes → 1 minute (90% reduction)

---

### Use Case 2: Multi-Page Quote Processing

**Scenario:** Vendor sends 5-page detailed quote for construction equipment.

**Flow:**
1. User uploads 5-page PDF
2. AI processes all pages
3. Extracts 15 line items with specifications
4. Groups related items
5. Calculates totals per category
6. Maps to budget categories
7. Creates detailed proposal

**Accuracy:** 98% field detection rate

---

### Use Case 3: Scanned Receipt OCR

**Scenario:** Manager submits scanned paper receipt for petty cash reimbursement.

**Flow:**
1. User uploads photo of receipt (poor quality)
2. Image preprocessing (contrast, rotation correction)
3. OCR extracts text
4. AI identifies:
   - Vendor: Local Stationery Shop
   - Amount: ₹2,500
   - Date: Jan 18, 2025
   - Items: Office supplies
5. Creates expense entry

**Challenge:** Low-quality scans, handwritten amounts
**Solution:** Multiple OCR passes, confidence thresholds

---

## 🔍 Validation & Quality Assurance

### Confidence Scoring

**High Confidence (>85%):** Auto-apply extraction
- Clear, typed text
- Standard invoice format
- All required fields detected

**Medium Confidence (70-85%):** Flag for review
- Some fields unclear
- Non-standard format
- Partial information

**Low Confidence (<70%):** Manual entry required
- Poor scan quality
- Handwritten content
- Unrecognized format

### Validation Rules

1. **Amount Validation**
   - Subtotal + Tax = Total
   - Line item totals sum to subtotal
   - Currency consistency

2. **Date Validation**
   - Invoice date not in future
   - Due date after invoice date
   - Reasonable date range (within 2 years)

3. **Vendor Validation**
   - Cross-check with existing vendor database
   - Suggest vendor if similar name found

4. **Format Validation**
   - Invoice number format check
   - Required fields present
   - Data type validation

---

## 📈 Performance Metrics

### Target KPIs

| Metric | Target | Measurement |
|--------|--------|-------------|
| **Extraction Accuracy** | 95%+ | Correct fields / Total fields |
| **Processing Time** | <10 seconds | Upload to extraction complete |
| **OCR Accuracy** | 98%+ | Character recognition rate |
| **Auto-Apply Rate** | 70%+ | High confidence extractions |
| **User Corrections** | <5% | Fields requiring manual edit |

### Monitoring Dashboard

```
Document Intelligence Metrics
├── Daily Upload Volume: 150 documents
├── Average Processing Time: 7.2 seconds
├── Extraction Accuracy: 96.3%
├── Auto-Applied: 72% (108/150)
├── Requires Review: 23% (35/150)
└── Failed: 5% (7/150)
```

---

## 🛠️ Implementation Steps

### Phase 1: Foundation (Week 1)
- [ ] Set up document storage (S3/MinIO integration)
- [ ] Create DocumentIntelligenceService base class
- [ ] Implement document upload endpoint
- [ ] Configure background job processing (Celery/RQ)

### Phase 2: OCR Integration (Week 1-2)
- [ ] Install and configure Tesseract OCR
- [ ] Implement image preprocessing (OpenCV)
- [ ] Create OCRProcessor class
- [ ] Test with various document types
- [ ] Add confidence scoring

### Phase 3: LLM Field Extraction (Week 2)
- [ ] Configure OpenAI/Anthropic API
- [ ] Create field extraction prompts
- [ ] Implement FieldExtractor class
- [ ] Test structured output parsing
- [ ] Handle API errors and retries

### Phase 4: Validation & Review (Week 3)
- [ ] Implement validation rules
- [ ] Build confidence scoring algorithm
- [ ] Create review UI for medium confidence
- [ ] Add human-in-the-loop corrections
- [ ] Store feedback for model improvement

### Phase 5: Integration (Week 3-4)
- [ ] Integrate with proposal creation flow
- [ ] Auto-populate proposal fields
- [ ] Add document-proposal linking
- [ ] Implement approval workflow integration
- [ ] Create audit trail

### Phase 6: Testing & Optimization (Week 4)
- [ ] End-to-end testing with real documents
- [ ] Load testing (concurrent uploads)
- [ ] Accuracy testing (100+ document samples)
- [ ] Performance optimization
- [ ] User acceptance testing

---

## 💾 Database Schema

### `document_extractions` Table

```sql
CREATE TABLE document_extractions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Document info
    document_id UUID NOT NULL REFERENCES documents(id),
    proposal_id UUID REFERENCES capex_proposals(id),
    document_type VARCHAR(50) NOT NULL, -- invoice, receipt, quote, etc.

    -- Extraction results
    extracted_data JSONB NOT NULL, -- Structured extracted fields
    raw_text TEXT, -- OCR/PDF extracted text

    -- Confidence & validation
    overall_confidence DECIMAL(3,2), -- 0.00 to 1.00
    field_confidence JSONB, -- Per-field confidence scores
    validation_issues JSONB, -- Array of validation warnings/errors

    -- Processing metadata
    status VARCHAR(20) NOT NULL, -- pending, processing, completed, failed
    processing_started_at TIMESTAMPTZ,
    processing_completed_at TIMESTAMPTZ,
    processing_duration_ms INTEGER,

    -- Review & corrections
    requires_review BOOLEAN DEFAULT false,
    reviewed_by UUID REFERENCES users(id),
    reviewed_at TIMESTAMPTZ,
    corrections JSONB, -- Human corrections made

    -- Auto-apply
    auto_applied BOOLEAN DEFAULT false,
    applied_at TIMESTAMPTZ,

    -- Audit
    account_id UUID NOT NULL,
    workspace_id UUID NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,

    INDEX idx_extraction_proposal (proposal_id),
    INDEX idx_extraction_status (status),
    INDEX idx_extraction_account (account_id),
    INDEX idx_extraction_requires_review (requires_review)
);
```

---

## 🧪 Testing Strategy

### Unit Tests
- OCR text extraction accuracy
- Field extraction parsing
- Validation rule logic
- Confidence scoring calculation

### Integration Tests
- End-to-end document upload → extraction
- Proposal auto-population
- Review workflow
- API endpoint responses

### Accuracy Testing
- **Test Dataset:** 100 diverse invoices
  - 30 standard typed invoices
  - 30 scanned invoices
  - 20 receipts
  - 20 quotes/estimates
- **Metrics:** Field-level accuracy, overall accuracy
- **Threshold:** 95% accuracy required for production

---

## 🚨 Error Handling

### Common Errors

1. **OCR Failure**
   - Retry with enhanced preprocessing
   - Fallback to cloud OCR
   - Manual upload prompt

2. **LLM API Timeout**
   - Retry with exponential backoff
   - Queue for later processing
   - User notification

3. **Low Confidence Extraction**
   - Flag for human review
   - Show extracted fields with confidence
   - Allow manual correction

4. **Invalid Document Format**
   - Reject unsupported formats
   - Clear error message
   - Supported format list

---

## 📚 Related Documentation

- [Proposal Assistant](./proposal-assistant.md) - Uses extracted data for suggestions
- [Intelligent Insights](./intelligent-insights.md) - Analyzes extracted spending patterns
- [API Reference](./api-reference.md) - Complete API documentation

---

**Next Steps:**
1. Review and approve this specification
2. Create detailed technical design document
3. Set up development environment
4. Begin Phase 1 implementation

**Estimated ROI:**
- Development Cost: $40,000 (4 weeks × $10K/week)
- Annual Savings: $150,000 (reduced manual entry time)
- **Payback Period: 3.2 months**

---

**Last Updated:** October 23, 2025
**Status:** Planned
