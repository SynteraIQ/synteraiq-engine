# Storage Components

This directory contains storage backends for file management in the SynteraIQ platform.

## Available Storage Backends

### 1. FileSystem Storage (`filesystem`)
- **Description**: Local file system storage
- **Use Case**: Development, testing, single-server deployments
- **Path Structure**: `./public/storage/{service_type}/{workspace_id}/{entity_id}/filename`

### 2. S3 Storage (`s3`, `aws`, `cloud`)
- **Description**: AWS S3 cloud storage
- **Use Case**: Production, scalable deployments, multi-server environments
- **Path Structure**: `s3://bucket/{account_id}/{workspace_id}/{service_type}/{entity_id}/filename`

## S3 Storage Configuration

### Environment Variables

Set these environment variables to configure S3 storage:

```bash
# Required
export AWS_ACCESS_KEY_ID="your-access-key"
export AWS_SECRET_ACCESS_KEY="your-secret-key"

# Optional (with defaults)
export AWS_DEFAULT_REGION="us-east-1"
export SYNTERAIQ_S3_BUCKET_NAME="synteraiq"
export SYNTERAIQ_S3_ACCOUNT_ID="your-account-id"

# Advanced S3 settings (optional)
export SYNTERAIQ_S3_USE_SSL="true"
export SYNTERAIQ_S3_ENDPOINT_URL=""  # For S3-compatible services
export SYNTERAIQ_S3_CREATE_BUCKET="false"
export SYNTERAIQ_S3_ENABLE_ENCRYPTION="true"
export SYNTERAIQ_S3_STORAGE_CLASS="STANDARD"
```

### Programmatic Configuration

```python
from core_platform.services.iq_framework.components.storage import StorageFactory
from core_platform.services.iq_framework.components.storage.s3_config import S3Config

# Method 1: Using environment variables
storage = StorageFactory.create_storage("s3", {})

# Method 2: Using explicit configuration
s3_config = S3Config(
    bucket_name="synteraiq",
    account_id="my-account",
    region="us-west-2",
    aws_access_key_id="your-key",
    aws_secret_access_key="your-secret"
)
storage = StorageFactory.create_storage("s3", s3_config.to_dict())
```

## Usage Examples

### Basic File Operations

```python
import asyncio
from uuid import UUID, uuid4
from core_platform.services.iq_framework.components.storage import StorageFactory

async def example_usage():
    # Create storage instance
    storage = StorageFactory.create_storage("s3", {})
    
    workspace_id = UUID("12345678-1234-5678-9012-123456789012")
    knowledge_item_id = uuid4()
    
    # Upload file
    upload_result = await storage.store_file(
        file_content=b"Hello, world!",
        filename="example.txt",
        workspace_id=workspace_id,
        knowledge_item_id=knowledge_item_id,
        metadata={"content_type": "text/plain"},
        service_type="knowledge"
    )
    
    if upload_result.success:
        print(f"File uploaded: {upload_result.file_url}")
        
        # Retrieve file
        retrieval_result = await storage.retrieve_file(
            upload_result.file_path, 
            workspace_id
        )
        
        if retrieval_result.success:
            content = retrieval_result.metadata["file_content"]
            print(f"Retrieved content: {content}")
            
        # Delete file
        delete_result = await storage.delete_file(
            upload_result.file_path,
            workspace_id
        )
        
        if delete_result.success:
            print("File deleted successfully")

# Run the example
asyncio.run(example_usage())
```

### Integration with KnowledgeIQ

The KnowledgeIQ service automatically uses S3 storage when available:

```python
from core_platform.services.knowledge.knowledge_iq import KnowledgeIQ

# KnowledgeIQ will automatically:
# 1. Try to create S3 storage using environment configuration
# 2. Fall back to filesystem storage if S3 is not available
# 3. Use account_id from the workspace for S3 path structure

knowledge_service = KnowledgeIQ(
    session=session,
    current_user_id=user_id,
    workspace_id=workspace_id
)

# Upload document (will use S3 if configured)
upload_result = await knowledge_service.upload_document(
    file=uploaded_file,
    metadata={"title": "My Document"}
)
```

## Path Structure

### S3 Path Structure
```
s3://synteraiq/{account_id}/{workspace_id}/{service_type}/{entity_id}/{timestamp}_{filename}

Example:
s3://synteraiq/acme-corp/workspace-123/knowledge/doc-456/20240101_120000_document.pdf
```

### Filesystem Path Structure
```
./public/storage/{service_type}/{workspace_id}/{entity_id}/{timestamp}_{filename}

Example:
./public/storage/knowledge/workspace-123/doc-456/20240101_120000_document.pdf
```

## Testing

Run the test script to validate your S3 configuration:

```bash
# Set environment variables
export AWS_ACCESS_KEY_ID="your-access-key"
export AWS_SECRET_ACCESS_KEY="your-secret-key"
export SYNTERAIQ_S3_BUCKET_NAME="your-test-bucket"

# Run tests
python test_s3_storage.py
```

## Features

### S3 Storage Features
- ✅ Multi-tenant path structure with account isolation
- ✅ Server-side encryption (AES256)
- ✅ Multipart upload for large files
- ✅ Metadata support
- ✅ Access control validation
- ✅ Automatic retry and error handling
- ✅ Configurable storage classes (STANDARD, GLACIER, etc.)

### FileSystem Storage Features
- ✅ Local file storage
- ✅ Directory management
- ✅ Permission control
- ✅ Path validation
- ✅ Fast access for development

## Production Considerations

### S3 Storage
- **Scalability**: Handles unlimited file storage
- **Durability**: 99.999999999% (11 9's) durability
- **Availability**: 99.99% availability SLA
- **Security**: Server-side encryption, access control
- **Cost**: Pay per use, multiple storage classes available
- **Backup**: Built-in versioning and cross-region replication

### FileSystem Storage
- **Scalability**: Limited by server disk space
- **Durability**: Depends on server hardware and backup strategy
- **Availability**: Single point of failure
- **Security**: Depends on server security configuration
- **Cost**: Fixed server costs
- **Backup**: Manual backup strategy required

## Migration

To migrate from filesystem to S3 storage:

1. Set up S3 configuration (environment variables)
2. Test with `test_s3_storage.py`
3. Deploy with S3 environment variables
4. The system will automatically use S3 for new uploads
5. Existing filesystem files remain accessible
6. Optional: Run migration script to move existing files to S3

## Troubleshooting

### Common Issues

1. **ImportError: boto3 not installed**
   ```bash
   pip install boto3>=1.34.0
   ```

2. **S3 access denied**
   - Check AWS credentials
   - Verify bucket permissions
   - Ensure bucket exists (or set `SYNTERAIQ_S3_CREATE_BUCKET=true`)

3. **Storage fallback to filesystem**
   - Check environment variables
   - Verify AWS credentials
   - Check network connectivity to S3

4. **Invalid bucket name**
   - Bucket names must be globally unique
   - Must be 3-63 characters long
   - Can only contain lowercase letters, numbers, hyphens, and periods
   - Cannot be formatted as IP address

### Debug Mode

Enable debug logging to troubleshoot issues:

```python
import logging
logging.getLogger('core_platform.services.iq_framework.components.storage').setLevel(logging.DEBUG)
```
