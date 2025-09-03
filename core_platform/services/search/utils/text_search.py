"""
Text Search Utilities - Handle text search operations
"""

from typing import List, Optional, Any
from sqlalchemy import or_, and_, func
from sqlalchemy.orm import Query
from sqlalchemy.sql import Select
import re


class TextSearchHelper:
    """Helper for text search operations"""
    
    @staticmethod
    def sanitize_search_term(term: str) -> str:
        """
        Sanitize search term for safe SQL operations
        
        Args:
            term: Raw search term
            
        Returns:
            Sanitized search term
        """
        # Remove SQL wildcard characters if not intended
        term = term.replace('%', r'\%').replace('_', r'\_')
        # Remove extra whitespace
        term = ' '.join(term.split())
        return term
    
    @staticmethod
    def prepare_like_pattern(
        term: str,
        pattern_type: str = "contains"
    ) -> str:
        """
        Prepare LIKE pattern based on pattern type
        
        Args:
            term: Search term
            pattern_type: Type of pattern (contains, starts_with, ends_with, exact)
            
        Returns:
            Pattern string for LIKE operation
        """
        sanitized = TextSearchHelper.sanitize_search_term(term)
        
        if pattern_type == "starts_with":
            return f"{sanitized}%"
        elif pattern_type == "ends_with":
            return f"%{sanitized}"
        elif pattern_type == "exact":
            return sanitized
        else:  # contains (default)
            return f"%{sanitized}%"
    
    @staticmethod
    def tokenize_search_term(term: str) -> List[str]:
        """
        Tokenize search term into words for multi-word search
        
        Args:
            term: Search term
            
        Returns:
            List of tokens
        """
        # Split by whitespace and filter empty strings
        tokens = [t.strip() for t in term.split() if t.strip()]
        return tokens
    
    @staticmethod
    def build_text_search_condition(
        model_class: Any,
        fields: List[str],
        search_term: str,
        operator: str = "ilike",
        match_all_tokens: bool = False
    ) -> Any:
        """
        Build SQLAlchemy condition for text search across multiple fields
        
        Args:
            model_class: SQLAlchemy model class
            fields: List of field names to search
            search_term: Search term
            operator: Search operator (like, ilike)
            match_all_tokens: If True, all tokens must match (AND), else any token (OR)
            
        Returns:
            SQLAlchemy condition
        """
        if not fields or not search_term:
            return None
        
        # Prepare search pattern
        pattern = TextSearchHelper.prepare_like_pattern(search_term)
        
        # Build conditions for each field
        field_conditions = []
        for field_name in fields:
            if hasattr(model_class, field_name):
                field = getattr(model_class, field_name)
                if operator == "ilike":
                    field_conditions.append(field.ilike(pattern))
                else:
                    field_conditions.append(field.like(pattern))
        
        if not field_conditions:
            return None
        
        # Combine field conditions with OR (search term can match any field)
        if len(field_conditions) == 1:
            return field_conditions[0]
        else:
            return or_(*field_conditions)
    
    @staticmethod
    def build_multi_token_search(
        model_class: Any,
        fields: List[str],
        search_term: str,
        operator: str = "ilike",
        match_all: bool = False
    ) -> Any:
        """
        Build search condition for multiple tokens
        
        Args:
            model_class: SQLAlchemy model class
            fields: List of field names to search
            search_term: Search term (will be tokenized)
            operator: Search operator
            match_all: If True, all tokens must match
            
        Returns:
            SQLAlchemy condition
        """
        tokens = TextSearchHelper.tokenize_search_term(search_term)
        if not tokens:
            return None
        
        token_conditions = []
        for token in tokens:
            condition = TextSearchHelper.build_text_search_condition(
                model_class, fields, token, operator
            )
            if condition is not None:
                token_conditions.append(condition)
        
        if not token_conditions:
            return None
        
        # Combine token conditions
        if len(token_conditions) == 1:
            return token_conditions[0]
        elif match_all:
            return and_(*token_conditions)
        else:
            return or_(*token_conditions)
    
    @staticmethod
    def highlight_matches(
        text: str,
        search_term: str,
        highlight_format: str = "<mark>{}</mark>"
    ) -> str:
        """
        Highlight search term matches in text
        
        Args:
            text: Text to highlight in
            search_term: Term to highlight
            highlight_format: Format string for highlighting
            
        Returns:
            Text with highlighted matches
        """
        if not text or not search_term:
            return text
        
        # Case-insensitive replacement
        pattern = re.compile(re.escape(search_term), re.IGNORECASE)
        
        def replace_func(match):
            return highlight_format.format(match.group())
        
        return pattern.sub(replace_func, text)
    
    @staticmethod
    def calculate_relevance_score(
        text: str,
        search_term: str,
        boost_exact_match: bool = True
    ) -> float:
        """
        Calculate simple relevance score for search result
        
        Args:
            text: Text to score
            search_term: Search term
            boost_exact_match: Give higher score to exact matches
            
        Returns:
            Relevance score (0.0 to 1.0)
        """
        if not text or not search_term:
            return 0.0
        
        text_lower = text.lower()
        term_lower = search_term.lower()
        
        # Exact match gets highest score
        if text_lower == term_lower:
            return 1.0 if boost_exact_match else 0.9
        
        # Calculate based on occurrences
        occurrences = text_lower.count(term_lower)
        if occurrences == 0:
            return 0.0
        
        # Normalize score based on text length
        score = min(occurrences * len(search_term) / len(text), 0.8)
        
        # Boost if term appears at the beginning
        if text_lower.startswith(term_lower):
            score = min(score + 0.1, 0.9)
        
        return score