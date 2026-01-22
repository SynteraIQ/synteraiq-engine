# Google GenAI Package Upgrade

## Summary

Upgraded from deprecated `google-generativeai` to `google-genai` package to enable File Search support.

## Changes Made

### 1. Requirements
- ✅ Updated `requirements.txt`: `google-generativeai>=0.8.0` → `google-genai>=0.2.0`

### 2. Code Updates

#### `core_platform/services/assistant/service.py`
- Changed import: `google.generativeai` → `google.genai`
- Updated client initialization: `genai.Client(api_key=...)` instead of `genai.configure()`
- Updated API calls to use new `google.genai` format:
  - `client.models.generate_content()` instead of `GenerativeModel.generate_content()`
  - `genai.types.Tool()` and `genai.types.FileSearch()` for File Search
  - `genai.types.GenerateContentConfig()` for generation config

#### `core_platform/services/assistant/retrieval/google_file_search.py`
- Changed import: `google.generativeai` → `google.genai`
- Updated client initialization to use `genai.Client()`
- Updated File Search tool creation:
  ```python
  file_search_tool = genai.types.Tool(
      file_search=genai.types.FileSearch(
          store_name=self._file_search_store_name
      )
  )
  ```
- Updated extraction method to handle new response format

#### `scripts/kb_bootstrap.py`
- Changed import: `google.generativeai` → `google.genai`
- Updated client initialization: `genai.Client(api_key=...)`
- Updated file upload: `client.files.upload_file()` instead of `client.upload_file()`
- Updated store management: `client.file_search_stores.create()` and `add_file()`

## Installation

```bash
# Uninstall old package
pip uninstall google-generativeai

# Install new package
pip install google-genai

# Or update requirements
pip install -r requirements.txt
```

## API Differences

### Old (`google-generativeai`)
```python
import google.generativeai as genai
genai.configure(api_key=api_key)
model = genai.GenerativeModel(model_name)
response = model.generate_content(prompt)
```

### New (`google.genai`)
```python
import google.genai as genai
client = genai.Client(api_key=api_key)
response = client.models.generate_content(
    model=model_name,
    contents=[...],
    tools=[...],
    config=genai.types.GenerateContentConfig(...)
)
```

## File Search Support

The new package natively supports File Search:
```python
file_search_tool = genai.types.Tool(
    file_search=genai.types.FileSearch(
        store_name="your-store-name"
    )
)
```

## Testing

After upgrading:
1. Install the new package: `pip install google-genai`
2. Restart your backend service
3. Test the assistant chat endpoint: `POST /api/v1/assistant/chat`
4. Verify File Search grounding and citations work

## Notes

- The new package is actively maintained and supports all latest Gemini features
- File Search is now fully supported (was not available in old package)
- Response format may differ slightly - extraction methods updated accordingly


