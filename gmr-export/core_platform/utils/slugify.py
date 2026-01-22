"""
Utility function to generate URL-safe slugs from text.
"""

import re
import unicodedata


def slugify(text: str, max_length: int = 50) -> str:
    """
    Convert text to URL-safe slug.
    
    Args:
        text: Text to convert to slug
        max_length: Maximum length of slug
        
    Returns:
        URL-safe slug
        
    Examples:
        >>> slugify("Hello World!")
        'hello-world'
        >>> slugify("Acme Corp & Co.")
        'acme-corp-co'
        >>> slugify("  Multiple   Spaces  ")
        'multiple-spaces'
    """
    if not text:
        return ""
    
    # Normalize unicode characters
    text = unicodedata.normalize('NFKD', text)
    text = text.encode('ascii', 'ignore').decode('ascii')
    
    # Convert to lowercase
    text = text.lower()
    
    # Replace non-alphanumeric characters with hyphens
    text = re.sub(r'[^a-z0-9]+', '-', text)
    
    # Remove leading/trailing hyphens
    text = text.strip('-')
    
    # Replace multiple hyphens with single hyphen
    text = re.sub(r'-+', '-', text)
    
    # Truncate to max length
    if len(text) > max_length:
        text = text[:max_length].rsplit('-', 1)[0]
    
    return text or 'untitled'