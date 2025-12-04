from abc import ABC, abstractmethod
from typing import Union, List, Set, Dict, Any
from collections.abc import Iterable
import json
from pathlib import Path


class BaseExtractor(ABC):
    """Base class for document extractors"""
    
    def __init__(self, supported_extensions: List[str]):
        """
        Keyword arguments:
        supported_extensions -- List of supported file extensions
        """
        self.supported_extensions = {ext.lower() for ext in supported_extensions}
    
    def supports_extension(self, extension: str) -> bool:
        """check if an extension is supported by an extractor"""
        return extension.lower() in self.supported_extensions

    def get_supported_extensions(self) -> Set[str]:
        """return set of supported extensions"""
        return self.supported_extensions
    
    @staticmethod
    def load_supported_extensions(extractor_name: str = "all") -> List[str]:
        """
        Load supported file extensions for a specific extractor from JSON configuration.
        
        Args:
            extractor_name: Name of the extractor (e.g., 'metadata_extractor', 'pdf_extractor', 'all')
            
        Returns:
            List of supported file extensions
            
        Raises:
            FileNotFoundError: If the supported_extensions.json file is not found
            KeyError: If the extractor_name is not found in the configuration
        """
        # Get the path to the supported_extensions.json file
        current_dir = Path(__file__).parent
        json_file_path = current_dir / "supported_extensions.json"
        
        if not json_file_path.exists():
            raise FileNotFoundError(f"Supported extensions file not found: {json_file_path}")
        
        try:
            with open(json_file_path, 'r', encoding='utf-8') as f:
                extensions_config = json.load(f)
            
            if extractor_name not in extensions_config:
                available_extractors = list(extensions_config.keys())
                raise KeyError(f"Extractor '{extractor_name}' not found. Available extractors: {available_extractors}")
            
            return extensions_config[extractor_name]
            
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in supported_extensions.json: {e}")
        except Exception as e:
            raise RuntimeError(f"Error loading supported extensions: {e}")
    
    @staticmethod
    def get_all_supported_extensions() -> List[str]:
        """
        Get all supported file extensions across all extractors.
        
        Returns:
            List of all unique supported file extensions
        """
        try:
            current_dir = Path(__file__).parent
            with open(current_dir / "supported_extensions.json", 'r', encoding='utf-8') as f:
                extensions_config = json.load(f)
            
            all_extensions = set()
            for extractor_extensions in extensions_config.values():
                all_extensions.update(extractor_extensions)
            
            return sorted(list(all_extensions))
            
        except Exception as e:
            raise RuntimeError(f"Error loading all supported extensions: {e}")
    
    @staticmethod
    def get_extractor_info() -> Dict[str, Any]:
        """
        Get information about all available extractors and their supported extensions.
        
        Returns:
            Dictionary with extractor names as keys and their supported extensions as values
        """
        try:
            current_dir = Path(__file__).parent
            with open(current_dir / "supported_extensions.json", 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            raise RuntimeError(f"Error loading extractor info: {e}")
    
    @abstractmethod
    def extract_text(self, document: Union[str, Path]) -> str:
        raise NotImplementedError

    @abstractmethod
    def extract_pages(self, document: Union[str, Path]) -> Iterable[str]:
        raise NotImplementedError
    
    @abstractmethod
    def extract_metadata(self, document: Union[str, Path]) -> Dict[str, Any]:
        raise NotImplementedError