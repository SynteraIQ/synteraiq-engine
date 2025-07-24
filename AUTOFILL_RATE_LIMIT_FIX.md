# Autofill Rate Limit Fix

## Problem
The autofill service was encountering rate limit errors (429) when processing large files because:
- No token limit checking was implemented
- Large Excel files, PDFs, and Word documents could generate millions of tokens
- GPT-4o has a 30,000 TPM (tokens per minute) rate limit
- The service was sending 1,570,781 tokens in a single request

## Solution
Implemented comprehensive token management and rate limit handling:

### 1. Token Counting and Limits
- Added `tiktoken` library for accurate token counting
- Set configurable token limits (default: 100,000 input tokens)
- Implemented intelligent text truncation when limits are exceeded

### 2. File Size and Content Limits
- **File Size**: Maximum 10MB per file (configurable)
- **Excel Files**: Maximum 1,000 rows, 20 columns (configurable)
- **PDF Files**: Maximum 50 pages (configurable)
- **Word Files**: Maximum 500 paragraphs (configurable)

### 3. Model Selection Strategy
- **Small inputs** (< 50,000 tokens): Use GPT-4o
- **Large inputs** (50,000-100,000 tokens): Use GPT-3.5-turbo-16k
- **Rate limit fallback**: Automatically switch to GPT-3.5-turbo-16k if rate limited

### 4. Configuration
All limits are configurable via environment variables:

```bash
# Token limits
AUTOFILL_MAX_INPUT_TOKENS=100000
AUTOFILL_MAX_TOTAL_TOKENS=120000

# File size limits
AUTOFILL_MAX_FILE_SIZE_MB=10

# Content limits
AUTOFILL_MAX_EXCEL_ROWS=1000
AUTOFILL_MAX_EXCEL_COLUMNS=20
AUTOFILL_MAX_PDF_PAGES=50
AUTOFILL_MAX_WORD_PARAGRAPHS=500

# Model selection
AUTOFILL_GPT35_THRESHOLD=50000
AUTOFILL_DEFAULT_MODEL=gpt-4o
AUTOFILL_FALLBACK_MODEL=gpt-3.5-turbo-16k
AUTOFILL_TEMPERATURE=0.3
```

## Files Modified

### Core Service
- `assistants/capex/services/full_autofill_service.py` - Main service with token management
- `assistants/capex/config.py` - Configuration management
- `requirements.txt` - Added tiktoken dependency

### Key Features Added
1. **Token Counting**: Accurate token estimation using tiktoken
2. **Smart Truncation**: Intelligent text truncation with truncation notices
3. **File Processing Limits**: Prevents processing of excessively large files
4. **Model Fallback**: Automatic fallback to cheaper models for large inputs
5. **Rate Limit Handling**: Graceful handling of 429 errors
6. **Detailed Logging**: Comprehensive logging for debugging

## Usage

The service now automatically:
- Counts tokens before processing
- Truncates content if necessary
- Chooses appropriate model based on input size
- Falls back to alternative models if rate limited
- Provides detailed feedback about processing

## Monitoring

The service returns additional information:
```json
{
  "files_processed": 2,
  "text_extracted": true,
  "suggestion": {...},
  "tokens_used": 45000,
  "files_skipped": 1
}
```

## Testing

To test the fix:
1. Upload large files (>10MB or with many rows/pages)
2. Check logs for truncation warnings
3. Verify rate limit errors are handled gracefully
4. Confirm fallback to GPT-3.5-turbo-16k works

## Performance Impact

- **Positive**: Prevents rate limit errors, more reliable processing
- **Minimal**: Token counting adds ~1-2ms per file
- **Configurable**: All limits can be adjusted based on needs 