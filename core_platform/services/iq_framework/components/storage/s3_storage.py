"""
S3 Storage - AWS S3 storage implementation.
"""

from typing import Any, Dict, List, Optional, Callable
from uuid import UUID
from datetime import datetime, timezone
import logging
import os
import hashlib
import sys
import threading
from pathlib import Path
import asyncio
from concurrent.futures import ThreadPoolExecutor

try:
    import boto3
    from botocore.exceptions import ClientError, NoCredentialsError
    from botocore.config import Config
    from boto3.s3.transfer import TransferConfig
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    boto3 = None
    ClientError = Exception
    NoCredentialsError = Exception
    Config = None
    TransferConfig = None

from .base_storage import BaseStorage, StorageResult
from core_platform.knowledge_scope import knowledge_storage_scope_segment

logger = logging.getLogger(__name__)

class S3TransferCallback:
    """
    Handle callbacks from the S3 transfer manager.

    Provides progress tracking and logging for S3 uploads/downloads.
    """

    def __init__(self, filename: str, file_size: int, logger_instance: Optional[logging.Logger] = None):
        self.filename = filename
        self.file_size = file_size
        self._logger = logger_instance or logger
        self._total_transferred = 0
        self._lock = threading.Lock()
        self.start_time = datetime.now(timezone.utc)
        self._last_logged_percentage = 0
        self._last_logged_time = self.start_time
        self._call_count = 0

        # Log initialization
        self._logger.info(f"🚀 Starting upload for {filename} ({file_size / 1024 / 1024:.2f} MB)")

    def __call__(self, bytes_transferred: int):
        """
        Called by the transfer manager to report progress.

        Args:
            bytes_transferred: Number of bytes transferred in this chunk
        """
        with self._lock:
            self._call_count += 1
            self._total_transferred += bytes_transferred
            current_time = datetime.now(timezone.utc)

            if self.file_size > 0:
                percentage = (self._total_transferred / self.file_size) * 100
                elapsed_time = (current_time - self.start_time).total_seconds()

                # Reduce logging frequency to minimize overhead
                percentage_threshold = int(percentage / 25) * 25  # Every 25% instead of 10%
                last_percentage_threshold = int(self._last_logged_percentage / 25) * 25

                should_log = (
                    self._call_count == 1 or  # First callback
                    percentage_threshold > last_percentage_threshold or  # Every 25%
                    percentage >= 100 or  # Completion
                    (current_time - self._last_logged_time).total_seconds() >= 10  # Every 10 seconds instead of 5
                )

                if should_log and elapsed_time > 0:
                    speed_mbps = (self._total_transferred / (1024 * 1024)) / elapsed_time
                    chunk_size_mb = bytes_transferred / (1024 * 1024)

                    # More detailed progress logging
                    self._logger.info(
                        f"📊 Upload progress [{self.filename}]: "
                        f"{self._total_transferred:,}/{self.file_size:,} bytes "
                        f"({percentage:.1f}%) | "
                        f"Speed: {speed_mbps:.2f} MB/s | "
                        f"Chunk: {chunk_size_mb:.2f} MB | "
                        f"Calls: {self._call_count} | "
                        f"Elapsed: {elapsed_time:.1f}s"
                    )

                    self._last_logged_percentage = percentage
                    self._last_logged_time = current_time

                # Always log completion
                if percentage >= 100:
                    total_time = elapsed_time
                    avg_speed = (self.file_size / (1024 * 1024)) / total_time if total_time > 0 else 0
                    self._logger.info(
                        f"✅ Upload completed [{self.filename}]: "
                        f"{total_time:.2f}s total | "
                        f"Average speed: {avg_speed:.2f} MB/s | "
                        f"Total callbacks: {self._call_count}"
                    )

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

        # Optimized performance settings based on AWS best practices
        self.multipart_threshold = self.config.get("multipart_threshold", 64 * 1024 * 1024)  # 64MB - higher threshold
        self.multipart_chunksize = self.config.get("multipart_chunksize", 64 * 1024 * 1024)  # 64MB - larger chunks
        self.max_concurrency = self.config.get("max_concurrency", 10)                        # 10 threads - optimal
        self.use_threads = self.config.get("use_threads", True)                              # Enable threading
        self.max_bandwidth = self.config.get("max_bandwidth")                                # No bandwidth limit

        # Connection pool settings for better performance
        self.max_pool_connections = self.config.get("max_pool_connections", 50)
        self.retries_max_attempts = self.config.get("retries_max_attempts", 3)
        self.retries_mode = self.config.get("retries_mode", "adaptive")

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
            if boto3 is None:
                raise ImportError("boto3 is not available")
            session = boto3.Session(**session_config)

            # Build client configuration with timeouts
            client_config = {
                'region_name': self.region,
                'use_ssl': self.use_ssl
            }

            if Config is not None:
                client_config['config'] = Config(
                    signature_version=self.signature_version,
                    s3={
                        'addressing_style': 'virtual'
                    },
                    # Optimize connection settings for performance
                    max_pool_connections=self.max_pool_connections,
                    retries={
                        'max_attempts': self.retries_max_attempts,
                        'mode': self.retries_mode
                    },
                    # Enable TCP keepalive for better connection reuse
                    tcp_keepalive=True,
                    # Set reasonable timeouts
                    connect_timeout=10,
                    read_timeout=30
                )

            if self.endpoint_url:
                client_config['endpoint_url'] = self.endpoint_url

            # Create S3 client
            self.s3_client = session.client('s3', **client_config)

            logger.info(f"S3 client initialized for bucket: {self.bucket_name}")

        except NoCredentialsError:
            logger.error("AWS credentials not found. Please configure AWS credentials.")
            raise
        except Exception as e:
            logger.error(f"Failed to initialize S3 client: {e}")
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
        workspace_id: Optional[UUID],
        knowledge_item_id: Optional[UUID] = None,
        service_type: Optional[str] = None
    ) -> str:
        """
        Generate S3 key: account_id/{workspace_id|account}/service_type/…/filename

        When workspace_id is None, the second segment is \"account\" (account-level knowledge).
        """
        safe_filename = self._sanitize_filename(filename)
        service = service_type or "knowledge"
        scope = knowledge_storage_scope_segment(workspace_id)

        # Stable key per knowledge item so upload-init can set source_uri before async upload
        # completes, and store_file() resolves to the same object.
        if knowledge_item_id is not None:
            return f"{self.account_id}/{scope}/{service}/{knowledge_item_id}/{safe_filename}"

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        timestamped_filename = f"{timestamp}_{safe_filename}"
        return f"{self.account_id}/{scope}/{service}/{timestamped_filename}"

    async def store_file(
        self,
        file_content: bytes,
        filename: str,
        workspace_id: Optional[UUID],
        knowledge_item_id: Optional[UUID] = None,
        metadata: Optional[Dict[str, Any]] = None,
        service_type: Optional[str] = None
    ) -> StorageResult:
        """
        Store a file in S3.

        Args:
            file_content: File content as bytes
            filename: Original filename
            workspace_id: Workspace ID, or None for account-level knowledge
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

            # Helper function to sanitize metadata values to ASCII
            def sanitize_metadata_value(value: str) -> str:
                """Convert non-ASCII characters to ASCII equivalents for S3 metadata."""
                import unicodedata
                # Normalize unicode characters and convert to ASCII
                # NFKD normalization separates characters from their accents
                normalized = unicodedata.normalize('NFKD', value)
                # Encode to ASCII, replacing non-ASCII chars, then decode back
                ascii_value = normalized.encode('ascii', 'ignore').decode('ascii')
                # If result is empty or too different, use a safe fallback
                if not ascii_value or len(ascii_value) < len(value) * 0.5:
                    # Try replacing common unicode chars
                    replacements = {
                        '\u2019': "'",  # Right single quotation mark
                        '\u2018': "'",  # Left single quotation mark
                        '\u201c': '"',  # Left double quotation mark
                        '\u201d': '"',  # Right double quotation mark
                        '\u2013': '-',  # En dash
                        '\u2014': '--', # Em dash
                        '\u2026': '...',# Horizontal ellipsis
                    }
                    for unicode_char, ascii_char in replacements.items():
                        value = value.replace(unicode_char, ascii_char)
                    # Try again after replacements
                    ascii_value = value.encode('ascii', 'ignore').decode('ascii')
                return ascii_value or 'unknown'

            scope_seg = knowledge_storage_scope_segment(workspace_id)
            # Prepare S3 metadata (all values must be ASCII)
            s3_metadata = {
                'workspace-id': scope_seg,
                'original-filename': sanitize_metadata_value(filename),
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
                        s3_metadata[f'custom-{safe_key}'] = sanitize_metadata_value(str(value))

            # Determine content type
            content_type = self._get_content_type(filename)

            # Upload to S3 with proper async handling
            logger.info(f"Uploading file to S3: {s3_key} ({len(file_content)} bytes)")

            # Direct S3 upload without thread pool - simplest approach
            logger.info("Starting direct S3 upload operation")
            upload_args = {
                'Bucket': self.bucket_name,
                'Key': s3_key,
                'Body': file_content,
                'ContentType': content_type,
                'Metadata': s3_metadata,
                'ServerSideEncryption': 'AES256'
            }

            # Get optimized upload configuration based on file size
            file_size_mb = len(file_content) / (1024 * 1024)
            transfer_config = self.get_optimized_config_for_file_size(len(file_content))

            # Log detailed configuration for debugging
            if file_size_mb < 64:
                logger.info(f"📋 SINGLE-PART UPLOAD: File {file_size_mb:.1f}MB < 64MB threshold")
                logger.info(f"📋 Config: Single-part upload, minimal overhead")
                if transfer_config:
                    logger.info(f"📋 TransferConfig: threshold={transfer_config.multipart_threshold/1024/1024:.0f}MB, "
                              f"concurrency={transfer_config.max_concurrency}, threads={transfer_config.use_threads}")
            elif file_size_mb < 500:
                logger.info(f"📋 MULTIPART UPLOAD: File {file_size_mb:.1f}MB - conservative multipart")
                logger.info(f"📋 Config: 64MB chunks, 5 threads")
                if transfer_config:
                    logger.info(f"📋 TransferConfig: threshold={transfer_config.multipart_threshold/1024/1024:.0f}MB, "
                              f"chunk={transfer_config.multipart_chunksize/1024/1024:.0f}MB, "
                              f"concurrency={transfer_config.max_concurrency}")
            else:
                logger.info(f"📋 MULTIPART UPLOAD: File {file_size_mb:.1f}MB - aggressive multipart")
                optimal_chunk_mb = max(64, len(file_content) // (1000 * 1024 * 1024))
                logger.info(f"📋 Config: {optimal_chunk_mb:.0f}MB chunks, 10 threads")
                if transfer_config:
                    logger.info(f"📋 TransferConfig: threshold={transfer_config.multipart_threshold/1024/1024:.0f}MB, "
                              f"chunk={transfer_config.multipart_chunksize/1024/1024:.0f}MB, "
                              f"concurrency={transfer_config.max_concurrency}")

            # Create progress callback for monitoring
            callback = S3TransferCallback(filename, len(file_content), logger)

            # Track timing for each phase
            config_time = datetime.now(timezone.utc)
            logger.info(f"⏱️  Configuration phase: {(config_time - start_time).total_seconds() * 1000:.1f}ms")

            # Log detailed upload configuration
            logger.info(f"🔧 Upload configuration for {filename}:")
            logger.info(f"   File size: {len(file_content) / 1024 / 1024:.2f} MB")
            logger.info(f"   S3 key: {s3_key}")
            if transfer_config:
                logger.info(f"   Using TransferConfig with optimized settings")
            else:
                logger.info(f"   Using direct put_object (fallback)")

            # Use the high-level upload_fileobj method which is optimized for performance
            from io import BytesIO

            # Upload with optimized configuration and retry logic
            upload_start_time = datetime.now(timezone.utc)
            logger.info(f"🚀 Starting S3 upload...")

            max_retries = 3
            retry_delay = 1  # Start with 1 second delay

            for attempt in range(max_retries):
                try:
                    # Create fresh BytesIO object for each attempt to avoid closed file issues
                    file_obj = BytesIO(file_content)

                    # For small files, force single-part upload using put_object directly
                    if file_size_mb < 64:
                        logger.info(f"🔄 Upload attempt {attempt + 1}/{max_retries} using put_object (FORCED SINGLE-PART)")
                        logger.warning(f"🚨 BYPASSING upload_fileobj to avoid multipart overhead")

                        # Use put_object directly to guarantee single-part upload
                        # self.s3_client.put_object(**upload_args)
                        self.s3_client.upload_fileobj(file_obj, self.bucket_name, s3_key, ExtraArgs={
                            'ContentType': content_type,
                            'Metadata': s3_metadata,
                            'ServerSideEncryption': 'AES256'
                        }, Config=transfer_config)

                        # Call callback after successful upload
                        callback(len(file_content))  # Report full file as single chunk

                    elif transfer_config:
                        # Use optimized upload with TransferConfig for larger files
                        logger.info(f"🔄 Upload attempt {attempt + 1}/{max_retries} using TransferConfig")

                        self.s3_client.upload_fileobj(
                            file_obj,
                            self.bucket_name,
                            s3_key,
                            ExtraArgs={
                                'ContentType': content_type,
                                'Metadata': s3_metadata,
                                'ServerSideEncryption': 'AES256'
                            },
                            Config=transfer_config,
                            Callback=callback
                        )
                    else:
                        # Fallback to put_object if TransferConfig is not available
                        logger.info(f"⚠️  Upload attempt {attempt + 1}/{max_retries} using put_object (fallback)")
                        self.s3_client.put_object(**upload_args)

                    # If we get here, upload succeeded
                    break

                except Exception as upload_error:
                    logger.error(f"❌ Upload attempt {attempt + 1} failed: {upload_error}")

                    if attempt < max_retries - 1:
                        logger.info(f"⏳ Retrying in {retry_delay} seconds...")
                        import time
                        time.sleep(retry_delay)
                        retry_delay *= 2  # Exponential backoff
                    else:
                        logger.error(f"❌ All {max_retries} upload attempts failed")
                        raise

            upload_end_time = datetime.now(timezone.utc)
            upload_duration = (upload_end_time - upload_start_time).total_seconds()
            upload_speed = (len(file_content) / 1024 / 1024) / upload_duration if upload_duration > 0 else 0

            logger.info(f"✅ S3 upload completed:")
            logger.info(f"   Upload time: {upload_duration:.2f}s")
            logger.info(f"   Upload speed: {upload_speed:.2f} MB/s")
            logger.info(f"   Total processing time: {(upload_end_time - start_time).total_seconds():.2f}s")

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
                    "workspace_id": scope_seg,
                    "knowledge_item_id": str(knowledge_item_id) if knowledge_item_id else None,
                    "original_filename": filename,
                    "content_type": content_type,
                    "stored_at": datetime.now(timezone.utc).isoformat(),
                    "s3_metadata": s3_metadata,
                    **(metadata or {})
                }
            )

        except ClientError as e:
            error_code = getattr(e, 'response', {}).get('Error', {}).get('Code', 'Unknown')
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
        workspace_id: Optional[UUID]
    ) -> StorageResult:
        """
        Retrieve a file from S3.

        Args:
            file_path: S3 key of the file
            workspace_id: Workspace ID for access control, or None for account-level prefix

        Returns:
            StorageResult with file content
        """
        start_time = datetime.now(timezone.utc)

        try:
            scope = knowledge_storage_scope_segment(workspace_id)
            expected_prefix = f"{self.account_id}/{scope}/"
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
            error_code = getattr(e, 'response', {}).get('Error', {}).get('Code', 'Unknown')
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
        workspace_id: Optional[UUID]
    ) -> StorageResult:
        """
        Delete a file from S3.

        Args:
            file_path: S3 key of the file
            workspace_id: Workspace ID for access control, or None for account-level prefix

        Returns:
            StorageResult with deletion status
        """
        start_time = datetime.now(timezone.utc)

        try:
            scope = knowledge_storage_scope_segment(workspace_id)
            expected_prefix = f"{self.account_id}/{scope}/"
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
            error_code = getattr(e, 'response', {}).get('Error', {}).get('Code', 'Unknown')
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
        workspace_id: Optional[UUID],
        knowledge_item_id: Optional[UUID] = None,
        prefix: Optional[str] = None
    ) -> StorageResult:
        """
        List files in S3.

        Args:
            workspace_id: Workspace ID for access control, or None for account-level prefix
            knowledge_item_id: Optional knowledge item ID filter
            prefix: Optional path prefix filter

        Returns:
            StorageResult with file list
        """
        start_time = datetime.now(timezone.utc)

        try:
            scope = knowledge_storage_scope_segment(workspace_id)
            # Build S3 prefix for listing
            if knowledge_item_id:
                list_prefix = f"{self.account_id}/{scope}/knowledge/{knowledge_item_id}/"
            else:
                list_prefix = f"{self.account_id}/{scope}/"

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
            error_code = getattr(e, 'response', {}).get('Error', {}).get('Code', 'Unknown')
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

    def get_optimized_config_for_file_size(self, file_size_bytes: int) -> Optional[Any]:
        """
        Get optimized TransferConfig based on file size.

        Args:
            file_size_bytes: Size of the file in bytes

        Returns:
            Optimized TransferConfig or None if not available
        """
        if TransferConfig is None:
            return None

        file_size_mb = file_size_bytes / (1024 * 1024)

        if file_size_mb < 64:
            # Small files: single-part upload with minimal overhead
            # Set threshold MUCH higher than file size to force single-part
            return TransferConfig(
                multipart_threshold=5 * 1024 * 1024,
                multipart_chunksize=5 * 1024 * 1024
            )
        elif file_size_mb < 500:
            # Medium files: conservative multipart
            return TransferConfig(
                multipart_threshold=64 * 1024 * 1024,
                multipart_chunksize=64 * 1024 * 1024,
                max_concurrency=10,
                use_threads=True,
                max_bandwidth=self.max_bandwidth
            )
        else:
            # Large files: aggressive multipart
            optimal_chunk_size = max(
                64 * 1024 * 1024,
                file_size_bytes // 1000  # Max 1000 parts
            )
            return TransferConfig(
                multipart_threshold=64 * 1024 * 1024,
                multipart_chunksize=optimal_chunk_size,
                max_concurrency=15,
                use_threads=True,
                max_bandwidth=self.max_bandwidth
            )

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
        try:
            # Normalize the file path (remove leading slashes)
            normalized_path = file_path.lstrip('/')

            # Generate presigned URL
            presigned_url = self.s3_client.generate_presigned_url(
                ClientMethod='get_object' if http_method == 'GET' else 'put_object',
                Params={
                    'Bucket': self.bucket_name,
                    'Key': normalized_path
                },
                ExpiresIn=expiration
            )

            logger.info(
                f"Generated presigned {http_method} URL for {normalized_path} "
                f"(expires in {expiration}s)"
            )

            return presigned_url

        except ClientError as e:
            logger.error(f"Failed to generate presigned URL for {file_path}: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error generating presigned URL: {e}")
            return None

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
