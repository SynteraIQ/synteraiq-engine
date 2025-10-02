"""
Storage Factory - Factory for creating storage backends.
"""

from typing import Any, Dict, Optional, Type
import logging

from .base_storage import BaseStorage
from .filesystem_storage import FileSystemStorage

try:
    from .s3_storage import S3Storage
    S3_AVAILABLE = True
except ImportError:
    S3Storage = None
    S3_AVAILABLE = False

logger = logging.getLogger(__name__)

class StorageFactory:
    """Factory for creating storage backends based on type."""
    
    # Registry of available storage backends
    _storages: Dict[str, Type[BaseStorage]] = {
        "filesystem": FileSystemStorage,
        "local": FileSystemStorage,  # Alias for filesystem
        "default": FileSystemStorage
    }
    
    @classmethod
    def _initialize_storages(cls):
        """Initialize available storage backends."""
        # Add S3 storage if available
        if S3_AVAILABLE and S3Storage:
            cls._storages.update({
                "s3": S3Storage,
                "aws": S3Storage,  # Alias for S3
                "cloud": S3Storage  # Alias for S3
            })
            logger.info("S3 storage backend registered")
        else:
            logger.warning("S3 storage not available - boto3 not installed")
    
    @classmethod
    def create_storage(
        cls,
        storage_type: str,
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseStorage]:
        """
        Create a storage backend for the given type.
        
        Args:
            storage_type: Type of storage to create
            config: Storage configuration
            
        Returns:
            Storage instance or None if not supported
        """
        try:
            # Initialize storages if not already done
            cls._initialize_storages()
            
            # Normalize storage type
            normalized_type = storage_type.lower().strip()
            
            # Get storage class
            storage_class = cls._storages.get(normalized_type)
            if not storage_class:
                logger.warning(f"No storage available for type: {storage_type}")
                return None
            
            # Create storage instance
            storage = storage_class(config or {})
            logger.info(f"Created {storage_class.__name__} for type: {storage_type}")
            
            return storage
            
        except Exception as e:
            logger.error(f"Failed to create storage for {storage_type}: {e}")
            return None
    
    @classmethod
    def create_storage_by_requirements(
        cls,
        requirements: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None
    ) -> Optional[BaseStorage]:
        """
        Create a storage backend based on requirements.
        
        Args:
            requirements: Requirements dict with keys like 'local_storage', 'cloud_storage', etc.
            config: Storage configuration
            
        Returns:
            Storage instance or None if no suitable storage found
        """
        try:
            # Determine storage type based on requirements
            storage_type = cls._determine_storage_type(requirements)
            if not storage_type:
                logger.warning(f"No suitable storage found for requirements: {requirements}")
                return None
            
            # Merge requirements into config
            storage_config = config or {}
            storage_config.update(requirements)
            
            return cls.create_storage(storage_type, storage_config)
            
        except Exception as e:
            logger.error(f"Failed to create storage for requirements {requirements}: {e}")
            return None
    
    @classmethod
    def get_available_types(cls) -> list[str]:
        """Get list of available storage types."""
        return list(cls._storages.keys())
    
    @classmethod
    def get_storage_capabilities(cls) -> Dict[str, list[str]]:
        """Get capabilities of each storage type."""
        capabilities = {
            "filesystem": [
                "file_storage",
                "file_retrieval",
                "file_deletion",
                "file_listing",
                "directory_management",
                "permission_control",
                "path_validation"
            ]
        }
        
        if S3_AVAILABLE:
            capabilities["s3"] = [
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
        
        return capabilities
    
    @classmethod
    def register_storage(
        cls,
        storage_type: str,
        storage_class: Type[BaseStorage]
    ) -> None:
        """
        Register a new storage backend for a type.
        
        Args:
            storage_type: Type name to register
            storage_class: Storage class to register
        """
        if not issubclass(storage_class, BaseStorage):
            raise ValueError(f"Storage class must inherit from BaseStorage")
        
        cls._storages[storage_type] = storage_class
        logger.info(f"Registered {storage_class.__name__} for type: {storage_type}")
    
    @classmethod
    def get_storage_info(cls) -> Dict[str, Any]:
        """Get information about available storage backends."""
        info = {
            "available_types": cls.get_available_types(),
            "capabilities": cls.get_storage_capabilities(),
            "storage_count": len(cls._storages),
            "storages": {}
        }
        
        # Get info for each storage
        for storage_type, storage_class in cls._storages.items():
            try:
                # Create temporary instance to get info
                temp_storage = storage_class({})  # Pass empty config
                info["storages"][storage_type] = {
                    "class": storage_class.__name__,
                    "type": temp_storage.get_storage_type(),
                    "supported_features": temp_storage.get_supported_features(),
                    "storage_info": temp_storage.get_storage_info()
                }
            except Exception as e:
                logger.warning(f"Failed to get info for {storage_class.__name__}: {e}")
                info["storages"][storage_type] = {
                    "class": storage_class.__name__,
                    "error": str(e)
                }
        
        return info
    
    @classmethod
    def _determine_storage_type(cls, requirements: Dict[str, Any]) -> Optional[str]:
        """Determine the best storage type based on requirements."""
        # Check for specific requirements
        if requirements.get("local_storage") or requirements.get("filesystem"):
            return "filesystem"
        elif requirements.get("cloud_storage") or requirements.get("s3"):
            return "s3" if S3_AVAILABLE else "filesystem"
        
        # Default to filesystem
        return "filesystem"
