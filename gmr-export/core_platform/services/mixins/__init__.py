"""
Service Mixins

Reusable functionality for services.
Each mixin provides ONE focused capability.

Usage:
    from core_platform.services.mixins import UserFetchMixin, DepartmentFetchMixin

    class MyService(BaseService, UserFetchMixin, DepartmentFetchMixin):
        async def my_method(self):
            users = await self.batch_fetch_users({user_id1, user_id2})
            depts = await self.batch_fetch_departments({dept_id1})
"""

from .user_fetch_mixin import UserFetchMixin
from .department_fetch_mixin import DepartmentFetchMixin

__all__ = [
    'UserFetchMixin',
    'DepartmentFetchMixin',
]

