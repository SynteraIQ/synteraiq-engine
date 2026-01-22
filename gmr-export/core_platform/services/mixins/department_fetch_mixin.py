"""
Department Fetch Mixin

Provides batch department fetching functionality for services.
"""

from typing import Dict, Set, Any
from uuid import UUID

from core_platform.repositories.core.department import DepartmentRepository
from core_platform.entities.core.department import Department
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class DepartmentFetchMixin:
    """
    Mixin for batch fetching departments.

    Requires:
        - self.session (AsyncSession)

    Provides:
        - batch_fetch_departments() method
    """

    async def batch_fetch_departments(self, department_ids: Set[UUID]) -> Dict[UUID, Department]:
        """
        Batch fetch departments by IDs.

        Returns a dict mapping department_id → Department entity.

        Args:
            department_ids: Set of department IDs to fetch

        Returns:
            Dict mapping department_id → Department entity
        """
        if not department_ids:
            return {}

        dept_repo = DepartmentRepository(self.session)
        departments = await dept_repo.get_many_by_ids(list(department_ids))

        logger.info(f"🔧 Batch department fetch: requested {len(department_ids)} departments, got {len(departments)} departments")

        departments_map = {d.id: d for d in departments}

        # Log missing departments
        missing_departments = department_ids - set(departments_map.keys())
        if missing_departments:
            logger.warning(f"⚠️ Missing departments in DB: {missing_departments}")

        return departments_map

