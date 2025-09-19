"""
S3 Configuration - Configuration management for S3 storage.
"""

import os
from typing import Any, Dict, Optional
from dataclasses import dataclass
from uuid import UUID

@dataclass
class S3Config:
    """S3 storage configuration."""
    
    # Required settings
    bucket_name: str = "synteraiq"
    account_id: str = "default"
    region: str = "us-east-2"
    
    # AWS Credentials (optional - can use environment variables)
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    aws_session_token: Optional[str] = None
    
    # Connection settings
    use_ssl: bool = True
    endpoint_url: Optional[str] = None  # For S3-compatible services
    signature_version: str = "s3v4"
    
    # Performance settings - Optimized for faster uploads
    multipart_threshold: int = 5 * 1024 * 1024   # 5MB - Use multipart for files > 5MB
    multipart_chunksize: int = 8 * 1024 * 1024  # 8MB - Larger chunks reduce overhead
    max_concurrency: int = 20                    # More concurrent uploads
    use_threads: bool = True                     # Enable threading for better performance
    max_bandwidth: Optional[int] = None          # No bandwidth limit by default
    
    # Storage settings
    max_file_size: int = 100 * 1024 * 1024  # 100MB
    create_bucket_if_not_exists: bool = False
    enable_server_side_encryption: bool = True
    storage_class: str = "STANDARD"  # STANDARD, REDUCED_REDUNDANCY, GLACIER, etc.
    
    @classmethod
    def from_dict(cls, config_dict: Dict[str, Any]) -> 'S3Config':
        """Create S3Config from dictionary."""
        return cls(**{k: v for k, v in config_dict.items() if k in cls.__dataclass_fields__})
    
    @classmethod
    def from_environment(cls, prefix: str = "SYNTERAIQ_S3_") -> 'S3Config':
        """Create S3Config from environment variables."""
        config = {}
        
        # Map environment variables to config fields
        env_mappings = {
            f"{prefix}BUCKET_NAME": "bucket_name",
            f"{prefix}ACCOUNT_ID": "account_id",
            f"{prefix}REGION": "region",
            f"{prefix}USE_SSL": "use_ssl",
            f"{prefix}ENDPOINT_URL": "endpoint_url",
            f"{prefix}SIGNATURE_VERSION": "signature_version",
            f"{prefix}MULTIPART_THRESHOLD": "multipart_threshold",
            f"{prefix}MULTIPART_CHUNKSIZE": "multipart_chunksize",
            f"{prefix}MAX_CONCURRENCY": "max_concurrency",
            f"{prefix}USE_THREADS": "use_threads",
            f"{prefix}MAX_BANDWIDTH": "max_bandwidth",
            f"{prefix}MAX_FILE_SIZE": "max_file_size",
            f"{prefix}CREATE_BUCKET": "create_bucket_if_not_exists",
            f"{prefix}ENABLE_ENCRYPTION": "enable_server_side_encryption",
            f"{prefix}STORAGE_CLASS": "storage_class",
            # AWS credentials
            "AWS_ACCESS_KEY_ID": "aws_access_key_id",
            "AWS_SECRET_ACCESS_KEY": "aws_secret_access_key",
            "AWS_SESSION_TOKEN": "aws_session_token",
        }
        
        for env_var, config_key in env_mappings.items():
            value = os.environ.get(env_var)
            if value is not None:
                # Type conversion for specific fields
                if config_key in ["use_ssl", "create_bucket_if_not_exists", "enable_server_side_encryption"]:
                    config[config_key] = value.lower() in ("true", "1", "yes", "on")
                elif config_key in ["use_threads"]:
                    config[config_key] = value.lower() in ("true", "1", "yes", "on")
                elif config_key in ["multipart_threshold", "multipart_chunksize", "max_concurrency", "max_file_size", "max_bandwidth"]:
                    config[config_key] = int(value) if value.isdigit() else None
                else:
                    config[config_key] = value
        
        return cls(**config)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert S3Config to dictionary."""
        return {
            "bucket_name": self.bucket_name,
            "account_id": self.account_id,
            "region": self.region,
            "aws_access_key_id": self.aws_access_key_id,
            "aws_secret_access_key": self.aws_secret_access_key,
            "aws_session_token": self.aws_session_token,
            "use_ssl": self.use_ssl,
            "endpoint_url": self.endpoint_url,
            "signature_version": self.signature_version,
            "multipart_threshold": self.multipart_threshold,
            "multipart_chunksize": self.multipart_chunksize,
            "max_concurrency": self.max_concurrency,
            "use_threads": self.use_threads,
            "max_bandwidth": self.max_bandwidth,
            "max_file_size": self.max_file_size,
            "create_bucket_if_not_exists": self.create_bucket_if_not_exists,
            "enable_server_side_encryption": self.enable_server_side_encryption,
            "storage_class": self.storage_class
        }
    
    def get_storage_config(self) -> Dict[str, Any]:
        """Get configuration dict for StorageFactory."""
        return self.to_dict()
    
    def generate_s3_path(
        self,
        workspace_id: UUID,
        service_type: str = "knowledge",
        entity_id: Optional[UUID] = None,
        filename: Optional[str] = None
    ) -> str:
        """
        Generate S3 path following the pattern: account_id/workspace_id/service_type/entity_id/filename
        
        Args:
            workspace_id: Workspace ID
            service_type: Service type (e.g., 'knowledge', 'finance', 'workflow')
            entity_id: Optional entity ID (e.g., knowledge_item_id)
            filename: Optional filename
            
        Returns:
            Generated S3 path
        """
        path_parts = [self.account_id, str(workspace_id), service_type]
        
        if entity_id:
            path_parts.append(str(entity_id))
        else:
            path_parts.append("temp")
        
        if filename:
            path_parts.append(filename)
        
        return "/".join(path_parts)
    
    def validate_config(self) -> tuple[bool, Optional[str]]:
        """
        Validate S3 configuration.
        
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not self.bucket_name:
            return False, "bucket_name is required"
        
        if not self.account_id:
            return False, "account_id is required"
        
        if not self.region:
            return False, "region is required"
        
        # Validate bucket name format
        if not self._is_valid_bucket_name(self.bucket_name):
            return False, f"Invalid bucket name: {self.bucket_name}"
        
        # Validate file size limits
        if self.max_file_size <= 0:
            return False, "max_file_size must be positive"
        
        if self.multipart_threshold <= 0:
            return False, "multipart_threshold must be positive"
        
        if self.multipart_chunksize <= 0:
            return False, "multipart_chunksize must be positive"
        
        return True, None
    
    def _is_valid_bucket_name(self, bucket_name: str) -> bool:
        """Validate S3 bucket name format."""
        import re
        
        # S3 bucket naming rules
        if len(bucket_name) < 3 or len(bucket_name) > 63:
            return False
        
        # Must start and end with lowercase letter or number
        if not re.match(r'^[a-z0-9].*[a-z0-9]$', bucket_name):
            return False
        
        # Can only contain lowercase letters, numbers, hyphens, and periods
        if not re.match(r'^[a-z0-9.-]+$', bucket_name):
            return False
        
        # Cannot have consecutive periods
        if '..' in bucket_name:
            return False
        
        # Cannot be formatted as IP address
        if re.match(r'^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$', bucket_name):
            return False
        
        return True

def get_default_s3_config(account_id: str = "default") -> S3Config:
    """Get default S3 configuration with account ID."""
    return S3Config(
        bucket_name="synteraiq",
        account_id=account_id,
        region=os.environ.get("AWS_DEFAULT_REGION", "us-east-2"),
        create_bucket_if_not_exists=False,
        enable_server_side_encryption=True
    )

def get_s3_config_from_env(account_id: Optional[str] = None) -> S3Config:
    """Get S3 configuration from environment variables."""
    config = S3Config.from_environment()
    
    if account_id:
        config.account_id = account_id
    
    return config
