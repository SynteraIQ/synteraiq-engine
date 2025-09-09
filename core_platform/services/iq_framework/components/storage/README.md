# Storage Components

General-purpose file storage system for all IQ services.

## Features

- **Multi-service support**: Organized by service type (knowledge, finance, workflow, etc.)
- **Flexible configuration**: Customizable paths, file types, and size limits
- **Security**: Path validation and file sanitization
- **Extensible**: Easy to add new storage backends (S3, etc.)

## Usage Examples

### KnowledgeIQ Service
```python
from core_platform.services.iq_framework.components import StorageFactory

# Create storage for knowledge documents
storage = StorageFactory.create_storage("filesystem", {
    "base_path": "./public",
    "max_file_size": 50 * 1024 * 1024  # 50MB
})

# Store a document
result = await storage.store_file(
    file_content=pdf_bytes,
    filename="sop_document.pdf",
    workspace_id=workspace_id,
    knowledge_item_id=item_id,
    service_type="knowledge"
)
```

### FinanceIQ Service
```python
# Create storage for financial documents
storage = StorageFactory.create_storage("filesystem", {
    "base_path": "./public",
    "max_file_size": 100 * 1024 * 1024  # 100MB
})

# Store a proposal attachment
result = await storage.store_file(
    file_content=excel_bytes,
    filename="budget_analysis.xlsx",
    workspace_id=workspace_id,
    knowledge_item_id=proposal_id,
    service_type="finance"
)
```

### WorkflowIQ Service
```python
# Create storage for workflow assets
storage = StorageFactory.create_storage("filesystem", {
    "base_path": "./public",
    "max_file_size": 25 * 1024 * 1024  # 25MB
})

# Store a workflow template
result = await storage.store_file(
    file_content=json_bytes,
    filename="workflow_template.json",
    workspace_id=workspace_id,
    knowledge_item_id=template_id,
    service_type="workflow"
)
```

## File Organization

```
./public/
├── knowledge/
│   └── {workspace_id}/
│       ├── {knowledge_item_id}/
│       │   └── document.pdf
│       └── temp/
│           └── temporary_files
├── finance/
│   └── {workspace_id}/
│       ├── {proposal_id}/
│       │   └── budget.xlsx
│       └── temp/
└── workflow/
    └── {workspace_id}/
        ├── {template_id}/
        │   └── template.json
        └── temp/
```

## Configuration Options

- `base_path`: Root storage directory (default: "./public")
- `max_file_size`: Maximum file size in bytes (default: 100MB)
- `allowed_extensions`: List of allowed file extensions
- `allowed_mime_types`: List of allowed MIME types
- `file_permissions`: File permissions (default: 0o644)
- `directory_permissions`: Directory permissions (default: 0o755)

## Supported File Types

- **Documents**: PDF, Word, Text, Markdown
- **Data**: JSON, CSV, Excel
- **Media**: Images (PNG, JPG, GIF, SVG), Video (MP4), Audio (MP3)
