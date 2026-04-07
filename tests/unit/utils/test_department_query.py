"""Tests for department_scope_clause (empty list must not mean 'no filter')."""

from uuid import uuid4

import pytest
from sqlalchemy import column
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from core_platform.utils.department_query import department_scope_clause


@pytest.mark.unit
def test_empty_department_ids_matches_nothing():
    col = column("dept", PGUUID(as_uuid=True))
    clause = department_scope_clause(col, None, [])
    assert clause is not None


@pytest.mark.unit
def test_none_department_ids_means_no_clause():
    col = column("dept", PGUUID(as_uuid=True))
    assert department_scope_clause(col, None, None) is None


@pytest.mark.unit
def test_single_department_id():
    col = column("dept", PGUUID(as_uuid=True))
    d = uuid4()
    clause = department_scope_clause(col, d, None)
    assert clause is not None
