# Proposal Attachment Download Implementation

## Overview

Implemented a complete proposal attachment download system that supports both S3 presigned URLs (for cloud storage) and direct file downloads (for local storage). This provides a seamless, secure way for users to download proposal attachments from the chat interface and proposal detail views.

## Architecture

### Backend Components

#### 1. S3 Storage Service Enhancement
**File**: `core_platform/services/iq_framework/components/storage/s3_storage.py`

Added `generate_presigned_url()` method to generate temporary, secure download URLs for S3 objects:

```python
def generate_presigned_url(
    self,
    file_path: str,
    expiration: int = 3600,
    http_method: str = "GET"
) -> Optional[str]:
    """
    Generate a presigned URL for temporary access to an S3 object.

    Args:
        file_path: Path to the file in S3 (without bucket name)
        expiration: URL expiration time in seconds (default 1 hour)
        http_method: HTTP method for the URL (GET for download, PUT for upload)

    Returns:
        Presigned URL string, or None if generation fails
    """
```

**Features**:
- Configurable expiration time (5 minutes to 24 hours)
- Support for both GET (download) and PUT (upload) operations
- Automatic path normalization
- Comprehensive error handling and logging

#### 2. Attachment Service Method
**File**: `core_platform/services/finance/capex/proposal/attachment_service.py`

Added `generate_download_url()` method to handle download URL generation with proper authorization:

```python
async def generate_download_url(
    self,
    attachment_id: UUID,
    account_id: UUID,
    workspace_id: UUID,
    expiration: int = 3600
) -> ServiceResult:
```

**Features**:
- Account/workspace-level authorization
- Automatic detection of storage type (S3 vs local)
- Fallback to local file path for backward compatibility
- Detailed metadata in response (filename, content type, file size, expiration)

**Response Format**:
```python
{
    "download_url": "https://s3.amazonaws.com/...",  # For S3
    "file_path": "/path/to/file",                    # For local
    "filename": "document.pdf",
    "content_type": "application/pdf",
    "file_size": 12345,
    "expires_in": 3600,
    "storage_type": "s3" | "local"
}
```

#### 3. API Router Endpoint
**File**: `api_gateway/routers/finance/capex/attachment.py`

Updated `/playbooks/{playbook_slug}/attachments/{attachment_id}/download` endpoint:

**Endpoint**: `GET /api/v1/finance/capex/playbooks/{playbook_slug}/attachments/{attachment_id}/download`

**Query Parameters**:
- `expiration` (optional): URL expiration in seconds (300-86400, default: 3600)

**Response Types**:

1. **S3 Storage (JSON)**:
```json
{
  "download_url": "https://s3.amazonaws.com/...",
  "filename": "document.pdf",
  "content_type": "application/pdf",
  "file_size": 12345,
  "expires_in_seconds": 3600,
  "storage_type": "s3"
}
```

2. **Local Storage**: `FileResponse` with binary content

**Error Codes**:
- `404`: `ATTACHMENT_NOT_FOUND`, `FILE_NOT_FOUND`
- `403`: `UNAUTHORIZED`
- `500`: `PRESIGNED_URL_GENERATION_FAILED`, `STORAGE_UNAVAILABLE`

### Frontend Components

#### 1. Download Hook
**File**: `apps/admin/src/features/capex/proposals/api/useProposalAttachments.ts`

Created three utilities:

**a) `useProposalAttachments(proposalId)`**
- Fetches list of attachments for a proposal
- React Query hook with 5-minute cache
- Returns attachment metadata

**b) `downloadProposalAttachment(attachmentId, playbookSlug)`**
- Downloads a single attachment
- Handles both S3 presigned URLs (opens in new tab) and local files (downloads via blob)
- Automatic filename extraction from Content-Disposition header
- Promise-based for easy async handling

**c) `useDownloadProposalAttachments(playbookSlug)`**
- Downloads all attachments for a proposal
- Sequential downloads with 300ms delay between files
- Toast notifications for success/failure
- Error handling for individual file failures

#### 2. ProposalDetailsCard Integration
**File**: `apps/admin/src/features/dynamic-components/components/ProposalDetailsCard/ProposalDetailsCard.tsx`

Wired the "Download docs" button to trigger attachment downloads:

```typescript
const { downloadAll } = useDownloadProposalAttachments(playbookSlug);

<button onClick={async () => {
  if (!proposalId) return;
  await downloadAll(proposalId);
}}>
  Download docs
</button>
```

## Usage Flow

### For S3-Stored Attachments

1. User clicks "Download docs" in proposal card
2. Frontend calls `/attachments/{id}/download`
3. Backend generates presigned S3 URL (1-hour expiration)
4. Frontend receives JSON with `download_url`
5. Browser opens URL in new tab, S3 serves file directly
6. URL expires after 1 hour for security

### For Locally-Stored Attachments

1. User clicks "Download docs" in proposal card
2. Frontend calls `/attachments/{id}/download`
3. Backend serves file via `FileResponse`
4. Frontend receives binary data
5. Creates blob URL and triggers browser download
6. Cleans up blob URL after download

## Security Features

1. **Authentication Required**: All endpoints require valid JWT token
2. **Authorization Checks**: Verifies account_id and workspace_id match attachment
3. **Presigned URL Expiration**: S3 URLs expire after configurable time (default 1 hour)
4. **No Direct S3 Access**: Users never see raw S3 keys or bucket names
5. **Content-Type Validation**: File types are validated before serving

## Error Handling

### Backend
- Graceful fallback from S3 to local storage
- Detailed error codes for different failure scenarios
- Comprehensive logging for debugging
- Service-level exception handling

### Frontend
- Toast notifications for user feedback
- Individual file error handling in batch downloads
- Console logging for debugging
- Network error recovery

## Testing Checklist

### Backend
- [ ] S3 presigned URL generation
- [ ] Local file download fallback
- [ ] Authorization for different accounts/workspaces
- [ ] Invalid attachment ID handling
- [ ] Missing file handling
- [ ] Expiration parameter validation

### Frontend
- [ ] Single attachment download (S3)
- [ ] Single attachment download (local)
- [ ] Multiple attachments download
- [ ] Empty attachments list handling
- [ ] Network error handling
- [ ] Toast notifications display

## Configuration

### Environment Variables

```bash
# S3 Configuration
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_REGION=us-east-1
S3_BUCKET_NAME=synteraiq

# Local Storage (fallback)
ATTACHMENT_STORAGE_PATH=./public/uploads/capex
```

## Future Enhancements

1. **Bulk Download as ZIP**: Package multiple attachments into a single ZIP file
2. **Download Progress**: Show progress bar for large files
3. **Virus Scanning**: Scan files before generating download URLs
4. **Download Analytics**: Track which attachments are downloaded most
5. **Thumbnail Preview**: Generate and cache thumbnails for quick preview
6. **Inline Viewing**: Render PDFs/images inline instead of downloading
7. **CDN Integration**: Use CloudFront for faster global distribution

## Related Documentation

- [S3 Storage Implementation](./architecture/storage/S3_STORAGE.md)
- [Attachment Service Guide](./ai_platform/AGENT_TOOLING_IMPLEMENTATION_GUIDE.md)
- [Dynamic Components](./ai_platform/DYNAMIC_COMPONENTS.md)

## API Examples

### Download Single Attachment (S3)

```bash
curl -X GET \
  "https://api.synteraiq.com/api/v1/finance/capex/playbooks/capex/attachments/123e4567-e89b-12d3-a456-426614174000/download?expiration=7200" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**Response**:
```json
{
  "download_url": "https://synteraiq.s3.amazonaws.com/attachments/2024/12/file.pdf?X-Amz-Algorithm=...",
  "filename": "proposal_quote.pdf",
  "content_type": "application/pdf",
  "file_size": 245678,
  "expires_in_seconds": 7200,
  "storage_type": "s3"
}
```

### List Proposal Attachments

```bash
curl -X GET \
  "https://api.synteraiq.com/api/v1/finance/capex/proposals/789e4567-e89b-12d3-a456-426614174000/attachments" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**Response**:
```json
{
  "items": [
    {
      "id": "123e4567-e89b-12d3-a456-426614174000",
      "filename": "proposal_quote.pdf",
      "file_type": "application/pdf",
      "file_size": 245678,
      "uploaded_at": "2024-12-01T10:00:00Z"
    }
  ],
  "total": 1
}
```

## Performance Considerations

1. **S3 Presigned URLs**: Near-instant generation (< 10ms)
2. **Local File Downloads**: Limited by disk I/O (typically < 100ms for small files)
3. **Batch Downloads**: 300ms delay between files to avoid browser throttling
4. **Cache Strategy**: Attachment list cached for 5 minutes via React Query

## Deployment Notes

1. Ensure S3 bucket has correct CORS configuration for presigned URLs
2. Verify IAM role has `s3:GetObject` permission
3. Configure appropriate CloudWatch alarms for failed downloads
4. Monitor presigned URL generation rate for potential abuse
5. Set up S3 lifecycle policies for old attachments

## Changelog

### v1.0.0 (2024-12-XX)
- Initial implementation of attachment download system
- S3 presigned URL generation
- Local file download fallback
- Frontend UI integration
- Error handling and logging

