from abc import ABC, abstractmethod
from typing import Union, Path, List, Set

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
    
    @abstractmethod
    def extract_text(self, document: Union[str, Path]) -> str:
        raise NotImplementedError