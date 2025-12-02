"""
Reusable search utilities for SQLAlchemy queries.
"""

from typing import List, Optional

from sqlalchemy import or_, and_
from sqlalchemy.sql.elements import ColumnElement


def build_tokenized_search(
    search_term: str,
    columns: List[ColumnElement],
    match_all: bool = True
) -> Optional[ColumnElement]:
    """
    Build SQLAlchemy filter for multi-word tokenized search.

    Splits the search term into individual words and matches records
    where each word appears in at least one of the specified columns.

    Args:
        search_term: User's search input (e.g., "laptop procurement")
        columns: List of SQLAlchemy columns to search (e.g., [Model.name, Model.description])
        match_all: True = AND logic (all words must match), False = OR logic (any word matches)

    Returns:
        SQLAlchemy filter expression, or None if search_term is empty

    Example:
        Search: "laptop procurement"

        Old SQL:
            WHERE name ILIKE '%laptop procurement%'

        New SQL (match_all=True):
            WHERE (name ILIKE '%laptop%' OR description ILIKE '%laptop%')
              AND (name ILIKE '%procurement%' OR description ILIKE '%procurement%')
    """
    if not search_term or not search_term.strip():
        return None

    # Tokenize: split by whitespace, filter empty strings
    words = [w.strip() for w in search_term.split() if w.strip()]

    if not words:
        return None

    # Build condition for each word
    word_conditions = []
    for word in words:
        pattern = f"%{word}%"
        # Word must appear in ANY of the columns (case-insensitive)
        column_conditions = [col.ilike(pattern) for col in columns]
        word_conditions.append(or_(*column_conditions))

    # Combine word conditions
    if match_all:
        return and_(*word_conditions)  # ALL words must match
    else:
        return or_(*word_conditions)   # ANY word matches
