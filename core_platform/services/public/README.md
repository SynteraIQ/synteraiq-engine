# BeezOps Chat Service - Gemini Knowledge Base Setup

## Quick MVP Setup

### 1. Get Your Knowledge Base ID from Google AI Studio

1. Go to [Google AI Studio](https://aistudio.google.com/)
2. Sign in and select your project
3. Navigate to **"Knowledge Base"** or **"Grounding"** section
4. Find your knowledge base (the one with your website files)
5. Click on it to view details
6. Copy the **Knowledge Base ID** - it will look like one of these formats:
   - Full format: `projects/{project-id}/locations/{location}/knowledgeBases/{kb-id}`
   - Short format: Just the `{kb-id}` part

### 2. Set Environment Variables

Add these to your `.env` file or environment:

```bash
# Your existing Gemini API key
GEMINI_API_KEY=your_api_key_here

# Knowledge Base ID from Google AI Studio
GEMINI_KNOWLEDGE_BASE_ID=your_kb_id_here

# Optional: Model name (default: gemini-1.5-flash)
GEMINI_MODEL=gemini-1.5-flash
```

### 3. Install Required Package

```bash
pip install google-generativeai
```

### 4. How It Works

- **With Knowledge Base**: If `GEMINI_KNOWLEDGE_BASE_ID` is set, the service uses Gemini API with knowledge base grounding
- **Fallback**: If KB ID is not set or Gemini fails, it falls back to your existing LLM gateway (OpenAI)

### 5. Testing

The service will automatically:
- Use Gemini + Knowledge Base if both `GEMINI_API_KEY` and `GEMINI_KNOWLEDGE_BASE_ID` are set
- Fall back to LLM gateway if Gemini is unavailable
- Log which method was used for debugging

### Notes

- Knowledge base grounding in Gemini API may require Vertex AI format for full support
- If you encounter issues, check the logs for "used_gemini_kb" to see which path was taken
- The service maintains conversation history in memory (ephemeral)


