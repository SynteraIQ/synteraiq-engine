"""
S3 Storage - AWS S3 storage implementation.
"""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone
import logging
import os
import hashlib
from pathlib import Path

try:
    import boto3
    from botocore.exceptions import ClientError, NoCredentialsError
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    boto3 = None
    ClientError = Exception
    NoCredentialsError = Exception

from .base_storage import BaseStorage, StorageResult

logger = logging.getLogger(__name__)

class S3Storage(BaseStorage):
    """AWS S3 storage implementation."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        if not BOTO3_AVAILABLE:
            raise ImportError("boto3 is required for S3 storage. Install with: pip install boto3")
            
        
        # S3-specific settings
        self.bucket_name = self.config.get("bucket_name", "synteraiq")
        self.account_id = self.config.get("account_id", "default")
        self.region = self.config.get("region", "us-east-1")
        self.aws_access_key_id = self.config.get("aws_access_key_id") or os.environ.get("AWS_ACCESS_KEY_ID")
        self.aws_secret_access_key = self.config.get("aws_secret_access_key") or os.environ.get("AWS_SECRET_ACCESS_KEY")
        self.aws_session_token = self.config.get("aws_session_token") or os.environ.get("AWS_SESSION_TOKEN")
        
        
        # S3 client configuration
        self.use_ssl = self.config.get("use_ssl", True)
        self.endpoint_url = self.config.get("endpoint_url")  # For S3-compatible services
        self.signature_version = self.config.get("signature_version", "s3v4")
        
        # Performance settings - optimized for parallel uploads
        self.multipart_threshold = self.config.get("multipart_threshold", 16 * 1024 * 1024)  # 16MB threshold
        self.multipart_chunksize = self.config.get("multipart_chunksize", 1 * 1024 * 1024)   # 8MB chunks
        self.max_concurrency = self.config.get("max_concurrency", 15)  # 5 concurrent uploads for better performance
        
        # Initialize S3 client
        self._initialize_s3_client()
    
    def _initialize_s3_client(self):
        """Initialize S3 client with configuration."""
        try:
            # Build session configuration
            session_config = {}
            if self.aws_access_key_id and self.aws_secret_access_key:
                session_config.update({
                    'aws_access_key_id': self.aws_access_key_id,
                    'aws_secret_access_key': self.aws_secret_access_key,
                })
                if self.aws_session_token:
                    session_config['aws_session_token'] = self.aws_session_token
            
            # Create session
            session = boto3.Session(**session_config)
            
            # Build client configuration with timeouts
            client_config = {
                'region_name': self.region,
                'use_ssl': self.use_ssl,
                'config': boto3.session.Config(
                    signature_version=self.signature_version,
                    s3={
                        'addressing_style': 'virtual'
                    },
                    # Add timeout configurations
                    connect_timeout=60,  # 60 seconds to establish connection
                    read_timeout=300,    # 5 minutes to read response
                    retries={
                        'max_attempts': 3,
                        'mode': 'adaptive'
                    }
                )
            }
            
            if self.endpoint_url:
                client_config['endpoint_url'] = self.endpoint_url
            
            # Create S3 client
            self.s3_client = session.client('s3', **client_config)
            
            # Test connection
            self._test_connection()
            
            logger.info(f"S3 client initialized for bucket: {self.bucket_name}")
            
        except NoCredentialsError:
            logger.error("AWS credentials not found. Please configure AWS credentials.")
            raise
        except Exception as e:
            logger.error(f"Failed to initialize S3 client: {e}")
            raise
    
    def _test_connection(self):
        """Test S3 connection and bucket access."""
        try:
            # Try to head the bucket
            self.s3_client.head_bucket(Bucket=self.bucket_name)
            logger.info(f"Successfully connected to S3 bucket: {self.bucket_name}")
            logger.info(f"Parallel upload config: {self.max_concurrency} concurrent {self.multipart_chunksize / (1024*1024):.1f}MB chunks, threshold {self.multipart_threshold / (1024*1024):.1f}MB")
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == '404':
                logger.warning(f"Bucket {self.bucket_name} does not exist")
                # Optionally create bucket if it doesn't exist
                if self.config.get("create_bucket_if_not_exists", False):
                    self._create_bucket()
                else:
                    raise
            elif error_code in ['403', 'AccessDenied']:
                logger.error(f"Access denied to bucket {self.bucket_name}")
                raise
            else:
                logger.error(f"Error accessing bucket {self.bucket_name}: {e}")
                raise
    
    def _create_bucket(self):
        """Create S3 bucket if it doesn't exist."""
        try:
            if self.region == 'us-east-1':
                # us-east-1 doesn't need LocationConstraint
                self.s3_client.create_bucket(Bucket=self.bucket_name)
            else:
                self.s3_client.create_bucket(
                    Bucket=self.bucket_name,
                    CreateBucketConfiguration={'LocationConstraint': self.region}
                )
            logger.info(f"Created S3 bucket: {self.bucket_name}")
        except ClientError as e:
            logger.error(f"Failed to create bucket {self.bucket_name}: {e}")
            raise
    
    def generate_s3_key(
        self,
        filename: str,
        workspace_id: UUID,
        knowledge_item_id: Optional[UUID] = None,
        service_type: Optional[str] = None
    ) -> str:
        """
        Generate S3 key following the pattern: account_id/workspace_id/service_type/entity_id/filename
        
        Args:
            filename: Original filename
            workspace_id: Workspace ID
            knowledge_item_id: Optional knowledge item ID
            service_type: Optional service type (defaults to 'knowledge')
            
        Returns:
            Generated S3 key
        """
        # Create safe filename with timestamp prefix
        safe_filename = self._sanitize_filename(filename)
        
        # Add timestamp prefix to filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        timestamped_filename = f"{timestamp}_{safe_filename}"
        
        # Generate key structure: account_id/workspace_id/service_type/entity_id/filename
        service = service_type or "knowledge"
        
        if knowledge_item_id:
            return f"{self.account_id}/{workspace_id}/{service}/{knowledge_item_id}/{timestamped_filename}"
        else:
            return f"{self.account_id}/{workspace_id}/{service}/temp/{timestamped_filename}"
    
    async def store_file(
        self,
        file_content: bytes,
        filename: str,
        workspace_id: UUID,
        knowledge_item_id: Optional[UUID] = None,
        metadata: Optional[Dict[str, Any]] = None,
        service_type: Optional[str] = None
    ) -> StorageResult:
        """
        Store a file in S3.
        
        Args:
            file_content: File content as bytes
            filename: Original filename
            workspace_id: Workspace ID for organization
            knowledge_item_id: Optional knowledge item ID
            metadata: Optional file metadata
            service_type: Optional service type
            
        Returns:
            StorageResult with storage information
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            logger.info(f"Starting S3 upload for file: {filename}, size: {len(file_content)} bytes")
            
            # Validate file
            is_valid, error_message = self.validate_file(filename, file_content)
            if not is_valid:
                logger.error(f"File validation failed: {error_message}")
                return StorageResult(
                    success=False,
                    error=error_message,
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Generate S3 key
            s3_key = self.generate_s3_key(filename, workspace_id, knowledge_item_id, service_type)
            logger.info(f"Generated S3 key: {s3_key}")
            
            # Generate file hash
            logger.info("Generating file hash...")
            file_hash = hashlib.sha256(file_content).hexdigest()
            logger.info(f"File hash generated: {file_hash}")
            
            # Prepare S3 metadata
            s3_metadata = {
                'workspace-id': str(workspace_id),
                'original-filename': filename,
                'file-hash': file_hash,
                'uploaded-at': datetime.now(timezone.utc).isoformat(),
                'service-type': service_type or 'knowledge'
            }
            
            if knowledge_item_id:
                s3_metadata['knowledge-item-id'] = str(knowledge_item_id)
            
            # Add custom metadata
            if metadata:
                for key, value in metadata.items():
                    # S3 metadata keys must be lowercase and use hyphens
                    safe_key = key.lower().replace('_', '-').replace(' ', '-')
                    if isinstance(value, (str, int, float)):
                        s3_metadata[f'custom-{safe_key}'] = str(value)
            
            # Determine content type
            content_type = self._get_content_type(filename)
            
            # Upload to S3
            upload_args = {
                'Bucket': self.bucket_name,
                'Key': s3_key,
                'Body': file_content,
                'ContentType': content_type,
                'Metadata': s3_metadata,
                'ServerSideEncryption': 'AES256'  # Enable server-side encryption
            }
            
            # Upload to S3 - use different methods based on file size
            logger.info(f"Starting S3 upload. File size: {len(file_content)}, threshold: {self.multipart_threshold}")
            
            # Add timeout wrapper for S3 operations
            import asyncio
            
            async def upload_with_timeout():
                def sync_upload():
                    if len(file_content) > self.multipart_threshold:
                        logger.info(f"Using parallel multipart upload for large file ({len(file_content) / (1024*1024):.1f}MB)")
                        logger.info(f"Upload configuration: {self.max_concurrency} concurrent chunks of {self.multipart_chunksize / (1024*1024):.1f}MB each")
                        
                        # Use managed upload for large files (handles multipart automatically)
                        import boto3.s3.transfer as s3transfer
                        
                        # Create optimized transfer config for parallel uploads
                        transfer_config = s3transfer.TransferConfig(
                            multipart_threshold=self.multipart_threshold,
                            multipart_chunksize=self.multipart_chunksize,
                            max_concurrency=self.max_concurrency,
                            use_threads=True,
                            max_io_queue=100,  # Allow more queued operations
                            io_chunksize=1024 * 1024,  # 1MB I/O chunks
                            num_download_attempts=3,  # Retry failed chunks
                            max_bandwidth=None  # No bandwidth limit
                        )
                        
                        # Create a BytesIO object from file content
                        from io import BytesIO
                        file_obj = BytesIO(file_content)
                        
                        # Calculate expected number of parts for logging
                        expected_parts = (len(file_content) + self.multipart_chunksize - 1) // self.multipart_chunksize
                        logger.info(f"Starting parallel multipart upload to S3 ({expected_parts} parts)...")
                        
                        try:
                            # Use upload_fileobj with optimized transfer config
                            self.s3_client.upload_fileobj(
                                Fileobj=file_obj,
                                Bucket=self.bucket_name,
                                Key=s3_key,
                                ExtraArgs={
                                    'ContentType': content_type,
                                    'Metadata': s3_metadata,
                                    'ServerSideEncryption': 'AES256'
                                },
                                Config=transfer_config
                            )
                            logger.info("Parallel multipart upload completed successfully")
                        except Exception as upload_error:
                            logger.error(f"Parallel multipart upload failed: {upload_error}")
                            logger.error(f"Upload details - Bucket: {self.bucket_name}, Key: {s3_key}, Size: {len(file_content)}")
                            raise
                    else:
                        logger.info(f"Using simple upload for small file ({len(file_content) / (1024*1024):.1f}MB)")
                        try:
                            # Use simple put_object for smaller files
                            self.s3_client.put_object(**upload_args)
                            logger.info("Simple upload completed successfully")
                        except Exception as upload_error:
                            logger.error(f"Simple upload failed: {upload_error}")
                            logger.error(f"Upload details - Bucket: {self.bucket_name}, Key: {s3_key}, Size: {len(file_content)}")
                            raise
                
                # Run the synchronous upload in a thread pool with extended timeout for large files
                upload_timeout = min(600.0, max(120.0, len(file_content) / (1024 * 1024) * 10))  # 10 seconds per MB, min 2min, max 10min
                logger.info(f"Upload timeout set to {upload_timeout:.0f} seconds")
                
                loop = asyncio.get_event_loop()
                await asyncio.wait_for(
                    loop.run_in_executor(None, sync_upload),
                    timeout=upload_timeout
                )
            
            # Generate file URL
            file_url = f"s3://{self.bucket_name}/{s3_key}"
            
            logger.info(f"File stored successfully in S3: {s3_key}")
            
            return StorageResult(
                success=True,
                file_url=file_url,
                file_path=s3_key,
                file_size=len(file_content),
                file_hash=file_hash,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "bucket": self.bucket_name,
                    "s3_key": s3_key,
                    "workspace_id": str(workspace_id),
                    "knowledge_item_id": str(knowledge_item_id) if knowledge_item_id else None,
                    "original_filename": filename,
                    "content_type": content_type,
                    "stored_at": datetime.now(timezone.utc).isoformat(),
                    "s3_metadata": s3_metadata,
                    **(metadata or {})
                }
            )
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            logger.error(f"S3 upload failed with error {error_code}: {e}")
            return StorageResult(
                success=False,
                error=f"S3 upload failed: {error_code} - {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
        except Exception as e:
            logger.error(f"File storage failed: {e}", exc_info=True)
            return StorageResult(
                success=False,
                error=f"File storage failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def retrieve_file(
        self,
        file_path: str,
        workspace_id: UUID
    ) -> StorageResult:
        """
        Retrieve a file from S3.
        
        Args:
            file_path: S3 key of the file
            workspace_id: Workspace ID for access control
            
        Returns:
            StorageResult with file content
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate that the file path belongs to the workspace
            expected_prefix = f"{self.account_id}/{workspace_id}/"
            if not file_path.startswith(expected_prefix):
                return StorageResult(
                    success=False,
                    error="Access denied: file does not belong to workspace",
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Get object from S3
            response = self.s3_client.get_object(Bucket=self.bucket_name, Key=file_path)
            
            # Read file content
            file_content = response['Body'].read()
            
            # Get object metadata
            s3_metadata = response.get('Metadata', {})
            
            logger.info(f"File retrieved successfully from S3: {file_path}")
            
            return StorageResult(
                success=True,
                file_path=file_path,
                file_size=len(file_content),
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "bucket": self.bucket_name,
                    "s3_key": file_path,
                    "file_content": file_content,
                    "content_type": response.get('ContentType'),
                    "last_modified": response.get('LastModified').isoformat() if response.get('LastModified') else None,
                    "etag": response.get('ETag'),
                    "s3_metadata": s3_metadata
                }
            )
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == 'NoSuchKey':
                return StorageResult(
                    success=False,
                    error="File not found",
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            else:
                logger.error(f"S3 retrieval failed with error {error_code}: {e}")
                return StorageResult(
                    success=False,
                    error=f"S3 retrieval failed: {error_code} - {str(e)}",
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
        except Exception as e:
            logger.error(f"File retrieval failed: {e}", exc_info=True)
            return StorageResult(
                success=False,
                error=f"File retrieval failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def delete_file(
        self,
        file_path: str,
        workspace_id: UUID
    ) -> StorageResult:
        """
        Delete a file from S3.
        
        Args:
            file_path: S3 key of the file
            workspace_id: Workspace ID for access control
            
        Returns:
            StorageResult with deletion status
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Validate that the file path belongs to the workspace
            expected_prefix = f"{self.account_id}/{workspace_id}/"
            if not file_path.startswith(expected_prefix):
                return StorageResult(
                    success=False,
                    error="Access denied: file does not belong to workspace",
                    processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
            
            # Delete object from S3
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=file_path)
            
            logger.info(f"File deleted successfully from S3: {file_path}")
            
            return StorageResult(
                success=True,
                file_path=file_path,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={
                    "bucket": self.bucket_name,
                    "s3_key": file_path,
                    "deleted_at": datetime.now(timezone.utc).isoformat()
                }
            )
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            logger.error(f"S3 deletion failed with error {error_code}: {e}")
            return StorageResult(
                success=False,
                error=f"S3 deletion failed: {error_code} - {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
        except Exception as e:
            logger.error(f"File deletion failed: {e}", exc_info=True)
            return StorageResult(
                success=False,
                error=f"File deletion failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def list_files(
        self,
        workspace_id: UUID,
        knowledge_item_id: Optional[UUID] = None,
        prefix: Optional[str] = None
    ) -> StorageResult:
        """
        List files in S3.
        
        Args:
            workspace_id: Workspace ID for access control
            knowledge_item_id: Optional knowledge item ID filter
            prefix: Optional path prefix filter
            
        Returns:
            StorageResult with file list
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Build S3 prefix for listing
            if knowledge_item_id:
                list_prefix = f"{self.account_id}/{workspace_id}/knowledge/{knowledge_item_id}/"
            else:
                list_prefix = f"{self.account_id}/{workspace_id}/"
            
            # Add custom prefix if provided
            if prefix:
                list_prefix = f"{list_prefix}{prefix}"
            
            # List objects in S3
            paginator = self.s3_client.get_paginator('list_objects_v2')
            page_iterator = paginator.paginate(Bucket=self.bucket_name, Prefix=list_prefix)
            
            files = []
            for page in page_iterator:
                if 'Contents' in page:
                    for obj in page['Contents']:
                        # Extract filename from key
                        filename = obj['Key'].split('/')[-1]
                        
                        files.append({
                            "filename": filename,
                            "path": obj['Key'],
                            "size": obj['Size'],
                            "last_modified": obj['LastModified'].isoformat(),
                            "etag": obj['ETag'],
                            "storage_class": obj.get('StorageClass', 'STANDARD'),
                            "url": f"s3://{self.bucket_name}/{obj['Key']}"
                        })
            
            logger.info(f"Listed {len(files)} files for workspace {workspace_id}")
            
            return StorageResult(
                success=True,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                metadata={"files": files, "count": len(files), "prefix": list_prefix}
            )
            
        except ClientError as e:
            error_code = e.response['Error']['Code']
            logger.error(f"S3 listing failed with error {error_code}: {e}")
            return StorageResult(
                success=False,
                error=f"S3 listing failed: {error_code} - {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
        except Exception as e:
            logger.error(f"File listing failed: {e}", exc_info=True)
            return StorageResult(
                success=False,
                error=f"File listing failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    def _get_content_type(self, filename: str) -> str:
        """Get content type based on file extension."""
        import mimetypes
        content_type, _ = mimetypes.guess_type(filename)
        return content_type or 'application/octet-stream'
    
    def get_storage_type(self) -> str:
        """Get the type of storage."""
        return "s3"
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported storage features."""
        return [
            "file_storage",
            "file_retrieval",
            "file_deletion",
            "file_listing",
            "multipart_upload",
            "server_side_encryption",
            "metadata_support",
            "access_control",
            "versioning"
        ]
    
    def get_bucket_info(self) -> Dict[str, Any]:
        """Get S3 bucket information."""
        try:
            # Get bucket location
            location = self.s3_client.get_bucket_location(Bucket=self.bucket_name)
            
            return {
                "bucket_name": self.bucket_name,
                "region": location.get('LocationConstraint') or 'us-east-1',
                "account_id": self.account_id,
                "endpoint_url": self.endpoint_url,
                "use_ssl": self.use_ssl
            }
        except Exception as e:
            logger.warning(f"Failed to get bucket info: {e}")
            return {
                "bucket_name": self.bucket_name,
                "region": self.region,
                "account_id": self.account_id,
                "error": str(e)
            }
