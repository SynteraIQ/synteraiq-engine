"""
Attachment Mapper - Transforms attachment data to response dictionaries

Clean architecture implementation:
- Converts attachment metadata to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from uuid import UUID


class AttachmentMapper:
    """Maps attachment data to response dictionaries"""
    
    @staticmethod
    def to_attachment_dict(attachment: Any) -> Dict[str, Any]:
        """
        Transform attachment to response dictionary.
        
        Args:
            attachment: Attachment entity or dict
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(attachment, dict):
            return {
                "id": str(attachment.get("id")) if attachment.get("id") else None,
                "filename": attachment.get("filename"),
                "original_filename": attachment.get("original_filename"),
                "file_type": attachment.get("file_type"),
                "mime_type": attachment.get("mime_type"),
                "file_size": attachment.get("file_size"),
                "storage_path": attachment.get("storage_path"),
                "url": attachment.get("url"),
                "thumbnail_url": attachment.get("thumbnail_url"),
                "entity_type": attachment.get("entity_type"),
                "entity_id": str(attachment.get("entity_id")) if attachment.get("entity_id") else None,
                "category": attachment.get("category"),
                "description": attachment.get("description"),
                "uploaded_by": str(attachment.get("uploaded_by")) if attachment.get("uploaded_by") else None,
                "uploaded_at": AttachmentMapper._format_datetime(attachment.get("uploaded_at")),
                "metadata": attachment.get("metadata", {}),
                "is_public": attachment.get("is_public", False),
                "is_deleted": attachment.get("is_deleted", False)
            }
        else:
            return {
                "id": str(attachment.id) if hasattr(attachment, 'id') else None,
                "filename": attachment.filename if hasattr(attachment, 'filename') else None,
                "original_filename": attachment.original_filename if hasattr(attachment, 'original_filename') else attachment.filename if hasattr(attachment, 'filename') else None,
                "file_type": attachment.file_type if hasattr(attachment, 'file_type') else None,
                "mime_type": attachment.mime_type if hasattr(attachment, 'mime_type') else None,
                "file_size": attachment.file_size if hasattr(attachment, 'file_size') else None,
                "storage_path": attachment.storage_path if hasattr(attachment, 'storage_path') else None,
                "url": attachment.url if hasattr(attachment, 'url') else None,
                "thumbnail_url": attachment.thumbnail_url if hasattr(attachment, 'thumbnail_url') else None,
                "entity_type": attachment.entity_type if hasattr(attachment, 'entity_type') else None,
                "entity_id": str(attachment.entity_id) if hasattr(attachment, 'entity_id') and attachment.entity_id else None,
                "category": attachment.category if hasattr(attachment, 'category') else None,
                "description": attachment.description if hasattr(attachment, 'description') else None,
                "uploaded_by": str(attachment.uploaded_by) if hasattr(attachment, 'uploaded_by') and attachment.uploaded_by else None,
                "uploaded_at": AttachmentMapper._format_datetime(attachment.created_at if hasattr(attachment, 'created_at') else None),
                "metadata": attachment.metadata if hasattr(attachment, 'metadata') else {},
                "is_public": attachment.is_public if hasattr(attachment, 'is_public') else False,
                "is_deleted": False
            }
    
    @staticmethod
    def to_upload_response_dict(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform upload result to response dictionary.
        
        Args:
            result: Dict[str, Any]ionary with upload result
            
        Returns:
            Dictionary formatted for upload response
        """
        return {
            "success": result.get("success", False),
            "attachment_id": str(result.get("attachment_id")) if result.get("attachment_id") else None,
            "filename": result.get("filename"),
            "file_size": result.get("file_size"),
            "mime_type": result.get("mime_type"),
            "url": result.get("url"),
            "storage_path": result.get("storage_path"),
            "message": result.get("message", "File uploaded successfully"),
            "metadata": result.get("metadata", {})
        }
    
    @staticmethod
    def to_presigned_url_dict(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform presigned URL result to response dictionary.
        
        Args:
            result: Dict[str, Any]ionary with presigned URL data
            
        Returns:
            Dictionary formatted for presigned URL response
        """
        return {
            "upload_url": result.get("upload_url"),
            "download_url": result.get("download_url"),
            "expires_at": AttachmentMapper._format_datetime(result.get("expires_at")),
            "expires_in_seconds": result.get("expires_in_seconds", 3600),
            "fields": result.get("fields", {}),
            "conditions": result.get("conditions", {}),
            "max_file_size": result.get("max_file_size"),
            "allowed_mime_types": result.get("allowed_mime_types", [])
        }
    
    @staticmethod
    def to_list_response_dict(attachments: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of attachments to list response dictionary.
        
        Args:
            attachments: List of attachment entities or dicts
            total: Total count for pagination
            
        Returns:
            Dictionary with attachments list and metadata
        """
        return {
            "items": [AttachmentMapper.to_attachment_dict(attachment) for attachment in attachments],
            "total": total,
            "count": len(attachments),
            "total_size": sum(
                a.get("file_size", 0) if isinstance(a, dict) else 
                (a.file_size if hasattr(a, 'file_size') else 0) 
                for a in attachments
            )
        }
    
    @staticmethod
    def to_validation_result_dict(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform file validation result to response dictionary.
        
        Args:
            result: Dict[str, Any]ionary with validation result
            
        Returns:
            Dictionary formatted for validation response
        """
        return {
            "is_valid": result.get("is_valid", False),
            "filename": result.get("filename"),
            "file_size": result.get("file_size"),
            "mime_type": result.get("mime_type"),
            "errors": result.get("errors", []),
            "warnings": result.get("warnings", []),
            "allowed_types": result.get("allowed_types", []),
            "max_size": result.get("max_size"),
            "metadata": result.get("metadata", {})
        }
    
    @staticmethod
    def to_delete_response_dict(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform delete result to response dictionary.
        
        Args:
            result: Dict[str, Any]ionary with delete result
            
        Returns:
            Dictionary formatted for delete response
        """
        return {
            "success": result.get("success", False),
            "attachment_id": str(result.get("attachment_id")) if result.get("attachment_id") else None,
            "message": result.get("message", "Attachment deleted successfully"),
            "deleted_at": AttachmentMapper._format_datetime(result.get("deleted_at"))
        }
    
    @staticmethod
    def _format_datetime(dt: Any) -> Optional[str]:
        """Format datetime to ISO string"""
        if dt is None:
            return None
        if isinstance(dt, str):
            return dt
        if isinstance(dt, datetime):
            return dt.isoformat()
        return str(dt)