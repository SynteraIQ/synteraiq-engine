"""
SQLAlchemy helpers for department column scoping.

`department_ids=[]` means the user has no accessible departments (non-admin with no
memberships). Callers must return zero rows — not ``if department_ids`` which is False
for an empty list and incorrectly skips filtering.
"""

from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from sqlalchemy import ColumnElement, false


def department_scope_clause(
    column,
    department_id: Optional[UUID],
    department_ids: Optional[List[UUID]],
) -> Optional[ColumnElement]:
    """
    Build a WHERE fragment for department scoping.

    - ``department_id`` set: filter to that department.
    - ``department_ids`` is ``None``: no department filter (admin / unspecified).
    - ``department_ids`` is ``[]``: no accessible departments — match nothing.
    - ``department_ids`` non-empty: ``IN (...)``.
    """
    if department_id is not None:
        return column == department_id
    if department_ids is not None:
        if len(department_ids) == 0:
            return false()
        return column.in_(department_ids)
    return None
