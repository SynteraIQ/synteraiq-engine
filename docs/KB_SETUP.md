# Knowledge Base Setup Guide

This guide explains how to set up and bootstrap a Gemini File Search knowledge base for the BeezOps website chat.

## Overview

The knowledge base allows the BeezOps chat assistant to answer questions using your website content and documentation. The bootstrap script automates the process of:

1. Creating a File Search store (if needed)
2. Uploading documents from a local folder
3. Configuring the store for use with the chat service

## Prerequisites

1. **Gemini API Key**: Get your API key from [Google AI Studio](https://aistudio.google.com/)
2. **Python Dependencies**: Ensure `google-generativeai` is installed
3. **Documents**: Prepare your website files/documentation in a folder

## Quick Start

### 1. Install Dependencies

```bash
pip install google-generativeai
```

Or if using requirements.txt:

```bash
pip install -r requirements.txt
```

### 2. Set Environment Variable

```bash
export GEMINI_API_KEY=your_api_key_here
```

Or add to your `.env` file:

```bash
GEMINI_API_KEY=your_api_key_here
```

### 3. Prepare Documents

Create a folder with your website files/documentation:

```bash
mkdir -p kb_docs
# Copy your files into kb_docs/
cp -r website_content/* kb_docs/
```

**Supported file types:**
- `.txt`, `.md` - Text files
- `.pdf` - PDF documents
- `.docx`, `.doc` - Word documents
- `.html`, `.htm` - HTML files
- `.csv`, `.json`, `.xml` - Data files

### 4. Run Bootstrap Script

```bash
python scripts/kb_bootstrap.py --folder ./kb_docs
```

**Options:**
- `--folder PATH`: Path to folder with documents (default: `./kb_docs`)
- `--store-name NAME`: Custom store name (optional, auto-generated if not provided)
- `--api-key KEY`: Gemini API key (optional, uses `GEMINI_API_KEY` env var if not provided)

### 5. Configure Backend

After bootstrap completes, the script will attempt to create a File Search store programmatically.
You'll see a store name like `beezops-kb-20241227-143022`.

Add it to your `.env` file:

```bash
FILE_SEARCH_STORE_NAME=beezops-kb-20241227-143022
```

**Note**: File Search stores are created programmatically (there's no UI in Google AI Studio).
The script will attempt to create the store automatically. If creation fails, the store name
will still be generated and you can use it - Google may auto-create stores when files are
first used with the File Search tool.

### 6. Restart Backend

Restart your FastAPI backend to load the new configuration:

```bash
# If using uvicorn directly
uvicorn api_gateway.main:app --reload

# Or if using a process manager
systemctl restart synteraiq-engine
```

## Detailed Usage

### Basic Usage

```bash
# Use default folder (./kb_docs)
python scripts/kb_bootstrap.py

# Specify custom folder
python scripts/kb_bootstrap.py --folder /path/to/documents

# Specify store name
python scripts/kb_bootstrap.py --folder ./kb_docs --store-name my-custom-store
```

### Idempotency

The script is **safe to rerun**:

- **Skips duplicates**: Files already uploaded are skipped (tracked via `.kb_manifest.json`)
- **Continues on errors**: Individual file failures don't stop the process
- **Resumable**: Can be interrupted and resumed

### Manifest File

The script creates a `.kb_manifest.json` file in your documents folder to track uploaded files:

```json
{
  "store_name": "beezops-kb-20241227-143022",
  "created_at": "2024-12-27T14:30:22",
  "last_updated": "2024-12-27T14:35:10",
  "uploaded_files": [
    "index.html",
    "about.html",
    "services.pdf"
  ]
}
```

## Output Example

```
============================================================
🚀 Starting Knowledge Base Bootstrap
============================================================
✅ Gemini client initialized
📦 Using File Search store: beezops-kb-20241227-143022
📁 Found 15 files to process in ./kb_docs

📤 Starting file upload process...
📤 Uploading: index.html
✅ Uploaded successfully: index.html
📤 Uploading: about.html
✅ Uploaded successfully: about.html
...
⏭️  Skipping (already uploaded): services.pdf

============================================================
📊 BOOTSTRAP SUMMARY
============================================================
Store Name: beezops-kb-20241227-143022
Files Processed: 15
✅ Succeeded: 14
⏭️  Skipped: 1
❌ Failed: 0

💡 NEXT STEPS:
1. Set FILE_SEARCH_STORE_NAME=beezops-kb-20241227-143022 in your .env file
2. Restart your backend service
3. Test the knowledge base in your chat interface
============================================================
```

## Troubleshooting

### Error: "GEMINI_API_KEY not set"

**Solution**: Set the API key as an environment variable:

```bash
export GEMINI_API_KEY=your_key_here
```

Or add to `.env` file in the project root.

### Error: "Folder does not exist"

**Solution**: Create the folder and add your documents:

```bash
mkdir -p kb_docs
# Add your files
cp your_files/* kb_docs/
```

### Error: "google-generativeai not installed"

**Solution**: Install the package:

```bash
pip install google-generativeai
```

### Files Not Being Found

**Solution**: Check that:
1. Files are in the specified folder
2. Files have supported extensions (`.txt`, `.pdf`, `.html`, etc.)
3. Files are readable (check permissions)

### Upload Failures

**Common causes:**
- **File too large**: Some file types have size limits
- **Rate limiting**: Too many requests too quickly (script includes delays)
- **Invalid file format**: Ensure file is not corrupted
- **Network issues**: Check internet connection

**Solution**: Check the error messages in the summary. Failed files are listed with specific error messages.

## Advanced Usage

### Custom Store Name

If you want to use a specific store name:

```bash
python scripts/kb_bootstrap.py --store-name beezops-website-kb
```

### Updating Existing Knowledge Base

To add new files to an existing store:

1. Add new files to your `kb_docs` folder
2. Run the bootstrap script again (it will skip existing files)
3. New files will be uploaded automatically

### Checking Upload Status

The manifest file (`.kb_manifest.json`) tracks all uploaded files. You can check it:

```bash
cat kb_docs/.kb_manifest.json
```

## Integration with Chat Service

Once the knowledge base is set up:

1. The `BeezOpsChatService` will automatically use the File Search store
2. When users ask questions, Gemini will search your knowledge base
3. Answers will be grounded in your website content

**How it works:**
- User asks: "What services do you offer?"
- Gemini searches your knowledge base for relevant content
- Response is generated using both the knowledge base and the system prompt
- Answer includes information from your uploaded documents

## Best Practices

1. **Organize files**: Use clear filenames and folder structure
2. **Keep files updated**: Re-run bootstrap when content changes
3. **Monitor uploads**: Check the summary for any failures
4. **Test regularly**: Verify knowledge base is working in chat
5. **Backup manifest**: Keep `.kb_manifest.json` for tracking

## Support

For issues or questions:
- Check the script output for specific error messages
- Review the troubleshooting section above
- Check Gemini API documentation for file search store limits
- Verify your API key has proper permissions

