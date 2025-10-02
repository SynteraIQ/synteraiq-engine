"""
Budget Router Module

Handles all budget-related API endpoints for the finance module.
This is a cross-cutting concern used by capex, opex, and other financial modules.
"""

from .router import router

__all__ = ["router"]