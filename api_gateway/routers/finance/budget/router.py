"""
Budget Router

Main budget API router that aggregates all budget-related endpoints.
"""

from fastapi import APIRouter
from .overview import router as overview_router
from .departments import router as departments_router
from .trends import router as trends_router
from .allocation import router as allocation_router
from .insights import router as insights_router

# Create main budget router
router = APIRouter(
    prefix="/budget",
    tags=["Budget"],
    responses={404: {"description": "Not found"}},
)

# Include sub-routers
router.include_router(overview_router)
router.include_router(departments_router)
router.include_router(trends_router)
router.include_router(allocation_router)
router.include_router(insights_router)