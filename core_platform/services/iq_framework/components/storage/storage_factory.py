"""
Storage Factory - Factory for creating storage backends.
"""

from typing import Any, Dict, Optional, Type
import logging

from .base_storage import BaseStorage
from .filesystem_storage import FileSystemStorage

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
    def create_storage(
        self,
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
            # Normalize storage type
            normalized_type = storage_type.lower().strip()
            
            # Get storage class
            storage_class = self._storages.get(normalized_type)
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
        self,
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
            storage_type = self._determine_storage_type(requirements)
            if not storage_type:
                logger.warning(f"No suitable storage found for requirements: {requirements}")
                return None
            
            # Merge requirements into config
            storage_config = config or {}
            storage_config.update(requirements)
            
            return self.create_storage(storage_type, storage_config)
            
        except Exception as e:
            logger.error(f"Failed to create storage for requirements {requirements}: {e}")
            return None
    
    @classmethod
    def get_available_types(self) -> list[str]:
        """Get list of available storage types."""
        return list(self._storages.keys())
    
    @classmethod
    def get_storage_capabilities(self) -> Dict[str, list[str]]:
        """Get capabilities of each storage type."""
        return {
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
    
    @classmethod
    def register_storage(
        self,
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
        
        self._storages[storage_type] = storage_class
        logger.info(f"Registered {storage_class.__name__} for type: {storage_type}")
    
    @classmethod
    def get_storage_info(self) -> Dict[str, Any]:
        """Get information about available storage backends."""
        info = {
            "available_types": self.get_available_types(),
            "capabilities": self.get_storage_capabilities(),
            "storage_count": len(self._storages),
            "storages": {}
        }
        
        # Get info for each storage
        for storage_type, storage_class in self._storages.items():
            try:
                # Create temporary instance to get info
                temp_storage = storage_class()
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
    def _determine_storage_type(self, requirements: Dict[str, Any]) -> Optional[str]:
        """Determine the best storage type based on requirements."""
        # Check for specific requirements
        if requirements.get("local_storage") or requirements.get("filesystem"):
            return "filesystem"
        elif requirements.get("cloud_storage") or requirements.get("s3"):
            # TODO: Implement S3 storage
            return "filesystem"  # Fallback to filesystem for now
        
        # Default to filesystem
        return "filesystem"
