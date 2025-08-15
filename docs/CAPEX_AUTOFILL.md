# CapEx Autofill Service Documentation

## Overview

The CapEx Autofill Service is an AI-powered document extraction system that automatically populates Capital Expenditure (CapEx) proposal forms from uploaded documents. It uses OpenAI GPT-4 to intelligently extract structured information from various document formats.

## Features

### Core Capabilities
- **Multi-format Support**: PDF, Word (docx/doc), Excel (xlsx/xls), Text files
- **Multiple File Processing**: Upload and merge information from multiple documents
- **Intelligent Field Extraction**: Uses GPT-4 for context-aware extraction
- **Confidence Scoring**: Each extracted field includes a confidence percentage (0-100%)
- **Error Recovery**: Automatic retry with exponential backoff for API failures
- **Smart Merging**: When processing multiple files, selects highest confidence values

### Supported Fields
- Proposal Number
- Project Name
- Description
- Business Justification
- Estimated Cost
- Currency
- Timeline
- Vendor Information
- ROI Analysis (percentage, payback period)
- Risk Factors
- Cost Breakdown

## Architecture

```
┌─────────────────┐
│   API Router    │  ← FastAPI endpoint accepting file uploads
└────────┬────────┘
         │
┌────────▼────────┐
│ CapExAutofill   │  ← Main service orchestrator
│    Service      │
└────────┬────────┘
         │
    ┌────┴────┐
    │         │
┌───▼──┐  ┌──▼────┐
│ Doc  │  │OpenAI │  ← Text extraction + AI processing
│Extract│ │Extract│
└──────┘  └───────┘
```

## API Endpoint

### POST `/api/v1/finance/capex/autofill`

**Request:**
- Method: `POST`
- Content-Type: `multipart/form-data`
- Authentication: Bearer token required

**Parameters:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| files | File[] | Yes | One or more documents (max 10 files, 100MB total) |
| proposal_type | String | Yes | "budgeted" or "unbudgeted" |
| aop_id | String | Conditional | Required for budgeted proposals |
| category | String | No | Project category (infrastructure, software, etc.) |
| priority | String | No | Priority level (high, medium, low) |
| additional_context | String | No | Extra context to help extraction |

**Response:**
```json
{
  "proposal_number": "CAPEX-2025-001",
  "project_name": "Data Center Upgrade",
  "description": "Modernize infrastructure...",
  "justification": "Current capacity at 95%...",
  "estimated_cost": 850000,
  "currency": "USD",
  "timeline": "Q2 2025 - Q4 2025",
  "vendor": "Dell Technologies",
  "confidence_scores": {
    "project_name": 100.0,
    "estimated_cost": 95.5,
    "timeline": 87.5,
    "vendor": 92.0
  },
  "cost_breakdown": {
    "total": 850000
  },
  "roi_analysis": {
    "percentage": 22,
    "payback_months": 36
  },
  "risks": [
    "Service disruption during migration",
    "Integration complexity"
  ],
  "overall_confidence": 91.2,
  "extraction_method": "ai_enhanced",
  "processing_time_ms": 8668,
  "status": "success"
}
```

## Configuration

### Environment Variables

Create a `.env` file in the project root:

```bash
# Required
OPENAI_API_KEY=sk-your-openai-api-key-here

# Optional
OPENAI_MODEL=gpt-4-turbo-preview  # Default model
LOG_LEVEL=INFO                     # Logging level
```

### Service Configuration

The service has configurable parameters in `capex_autofill_service_simple.py`:

```python
class OpenAIExtractor:
    MAX_RETRIES = 3          # Retry attempts for API calls
    RETRY_DELAY = 2          # Initial retry delay (seconds)
    MAX_TOKEN_INPUT = 10000  # Max document size (characters)
    DEFAULT_MODEL = "gpt-4-turbo-preview"
```

## Usage Examples

### Python Test Script

```python
import requests

# 1. Authenticate
response = requests.post(
    "http://localhost:8000/api/v1/auth/login",
    json={"email": "test@example.com", "password": "Test@123"}
)
token = response.json()["access_token"]

# 2. Upload single document
with open("capex_proposal.pdf", "rb") as f:
    response = requests.post(
        "http://localhost:8000/api/v1/finance/capex/autofill",
        headers={"Authorization": f"Bearer {token}"},
        files=[("files", f)],
        data={
            "proposal_type": "budgeted",
            "aop_id": "AOP-2025-IT-001",
            "category": "infrastructure",
            "priority": "high"
        }
    )

result = response.json()
print(f"Extracted: {result['project_name']}")
print(f"Confidence: {result['overall_confidence']}%")
```

### Multiple Files Upload

```python
# Upload multiple related documents
files = [
    ("files", open("main_proposal.pdf", "rb")),
    ("files", open("financial_details.xlsx", "rb")),
    ("files", open("risk_assessment.docx", "rb"))
]

response = requests.post(
    "http://localhost:8000/api/v1/finance/capex/autofill",
    headers={"Authorization": f"Bearer {token}"},
    files=files,
    data={"proposal_type": "budgeted", "aop_id": "AOP-2025-001"}
)
```

### cURL Example

```bash
# Single file
curl -X POST http://localhost:8000/api/v1/finance/capex/autofill \
  -H "Authorization: Bearer $TOKEN" \
  -F "files=@proposal.pdf" \
  -F "proposal_type=budgeted" \
  -F "aop_id=AOP-2025-001"

# Multiple files
curl -X POST http://localhost:8000/api/v1/finance/capex/autofill \
  -H "Authorization: Bearer $TOKEN" \
  -F "files=@main.pdf" \
  -F "files=@financial.xlsx" \
  -F "files=@risks.docx" \
  -F "proposal_type=budgeted" \
  -F "aop_id=AOP-2025-001"
```

## Testing

### Test Scripts Available

1. **Basic Test**: `test_capex_autofill.py`
   - Single file upload
   - Basic extraction validation
   
2. **Multi-file Test**: `test_capex_autofill_multi.py`
   - Multiple file upload
   - Comparison of single vs multi-file extraction
   - Confidence score validation

### Postman Collection

Import `postman_collections/CapEx_Autofill_Collection.postman_collection.json`:

1. **Authentication**
   - Login endpoint
   - Quick test token (dev only)
   
2. **Autofill Endpoints**
   - Single file upload
   - Multiple file upload
   - Various proposal types

3. **Environment Variables**
   - Auto-saves authentication token
   - Configurable base URL

## Error Handling

### Common Errors and Solutions

| Error | Cause | Solution |
|-------|-------|----------|
| `OPENAI_API_KEY not found` | Missing API key | Set environment variable or add to .env |
| `File size exceeds limit` | File >50MB or total >100MB | Reduce file size or split documents |
| `Unsupported file type` | Invalid format | Use PDF, Word, Excel, or Text files |
| `Rate limit exceeded` | Too many OpenAI requests | Service auto-retries with backoff |
| `Low confidence scores` | Poor document quality | Ensure clear, structured documents |

### Logging

The service provides comprehensive logging:

```python
# Set log level in code or environment
export LOG_LEVEL=DEBUG

# Log locations
- INFO: Normal operations, extraction success
- WARNING: Retries, partial failures
- ERROR: Critical failures, API errors
- DEBUG: Detailed extraction steps
```

Example log output:
```
INFO: Starting CapEx extraction for document a3f2b891, length: 5234 chars
DEBUG: OpenAI API call attempt 1/3
INFO: Extraction successful for document a3f2b891, confidence: 92.5%
INFO: Multi-document autofill completed in 8.67s
```

## Performance Optimization

### Current Implementation (MVP)
- **LLM-only approach**: Direct document → OpenAI GPT-4
- **Document limit**: 10,000 characters (~2,500 tokens)
- **Processing time**: 5-15 seconds per document
- **Cost**: ~$0.01-0.03 per document

### Future Enhancements (Post-MVP)
- **RAG Integration**: For documents >10,000 chars
- **Vector Database**: Historical proposal reference
- **Caching**: Reduce repeated extractions
- **Batch Processing**: Multiple proposals simultaneously

## Confidence Scoring

Confidence scores indicate extraction reliability:

| Score | Meaning | Action |
|-------|---------|--------|
| 90-100% | Explicitly stated in document | Auto-populate field |
| 70-89% | Strongly implied/clear context | Auto-populate with review flag |
| 40-69% | Weakly implied/partial info | Suggest value, require confirmation |
| 0-39% | Not found/very uncertain | Leave blank for manual entry |

### How Scores are Calculated
1. **Individual fields**: GPT-4 assigns confidence based on clarity
2. **Overall score**: Average of all field confidences
3. **Multi-file merging**: Highest confidence wins

## Security Considerations

1. **API Key Protection**
   - Never commit API keys to version control
   - Use environment variables or secrets management
   - Rotate keys regularly

2. **Document Handling**
   - Temporary files are deleted after processing
   - No permanent storage of uploaded documents
   - Documents are not logged or cached

3. **Data Privacy**
   - OpenAI API calls use secure HTTPS
   - No customer data is stored by OpenAI (per their API policy)
   - Consider on-premise LLM for sensitive data (future)

## Troubleshooting

### Debug Mode
```python
# Enable debug logging
import logging
logging.getLogger("core_platform.services.finance").setLevel(logging.DEBUG)
```

### Common Issues

**1. Slow Extraction**
- Check document size (may be truncated at 10K chars)
- Verify OpenAI API response time
- Consider processing documents separately

**2. Poor Extraction Quality**
- Ensure documents are well-structured
- Provide additional context parameter
- Check if document text extraction succeeded

**3. Multiple File Merging Issues**
- Verify files contain complementary information
- Check individual file extraction results
- Review confidence scores for each field

## Best Practices

### Document Preparation
1. **Structure**: Use clear headings and sections
2. **Format**: Prefer text-based PDFs over scanned images
3. **Content**: Include explicit field labels (e.g., "Project Name:", "Total Cost:")
4. **Multiple Files**: Split by logical sections (main proposal, financials, risks)

### API Usage
1. **Batch Related Documents**: Upload complementary files together
2. **Provide Context**: Use additional_context for specific requirements
3. **Check Confidence**: Review low-confidence fields manually
4. **Handle Errors**: Implement retry logic in client applications

## Support

For issues or questions:
1. Check logs for detailed error messages
2. Verify environment configuration
3. Test with sample documents first
4. Review this documentation

## License

This service is part of the SynteraIQ Engine platform.
© 2024 SynteraIQ. All rights reserved.