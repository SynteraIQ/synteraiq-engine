# File Search API Issue

## Problem

The `google-generativeai` package (which we're currently using) is **deprecated** and does not support File Search tools in the REST API. The API returns:

```
Unknown name "store_name" at 'tools[0].file_search': Cannot find field.
```

## Root Cause

File Search is only available in the newer `google.genai` package, not in the deprecated `google-generativeai` package.

## Solutions

### Option 1: Upgrade to `google.genai` (Recommended)

1. Update `requirements.txt`:
   ```bash
   pip uninstall google-generativeai
   pip install google-genai
   ```

2. Update imports in:
   - `core_platform/services/assistant/service.py`
   - `core_platform/services/assistant/retrieval/google_file_search.py`
   - `scripts/kb_bootstrap.py`

3. Update API calls to use the new SDK format.

### Option 2: Use REST API with Correct Format (If Available)

File Search might be available in a newer API version. Check:
- API endpoint: `v1beta` vs `v1`
- Tool format: May need different structure

### Option 3: Temporary Workaround

For MVP, you can:
1. Skip File Search retrieval
2. Use regular Gemini responses without KB grounding
3. Upgrade later when ready

## Current Status

- ✅ File Search store created successfully
- ✅ Files uploaded to store
- ❌ File Search tool not working with `google-generativeai` package
- ⚠️ Need to upgrade to `google.genai` for File Search support

## Next Steps

1. **Quick MVP**: Comment out File Search, use regular Gemini responses
2. **Full Solution**: Upgrade to `google.genai` package (recommended)


