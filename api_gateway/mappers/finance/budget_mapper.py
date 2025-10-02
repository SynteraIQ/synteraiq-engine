"""
Budget Mapper

Transforms budget service data to API response format with display-friendly values.
All currency formatting is done here, frontend receives ready-to-display strings.
"""

from typing import Dict, Any, Optional, List
from decimal import Decimal

from api_gateway.mappers.base_display_mapper import BaseDisplayMapper


class BudgetMapper(BaseDisplayMapper):
    """
    Mapper for transforming budget data to response format.
    
    Provides consistent currency formatting for all budget-related responses.
    Frontend receives display-ready strings, no transformation needed.
    """
    
    @classmethod
    def to_overview_response(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform budget overview data with formatted display values.
        
        Args:
            data: Raw budget overview data from service
            
        Returns:
            Response dict with display-formatted values
        """
        # Extract currency code from currency object or use as-is if it's a string
        currency_data = data.get("currency", "INR")
        if isinstance(currency_data, dict):
            currency = currency_data.get("code", "INR")
        else:
            currency = currency_data
        budget = data.get("budget", {})
        
        # Format all currency values for display
        formatted_budget = {
            "total_budget": budget.get("total_budget", 0),
            "total_budget_display": cls.format_currency_full(
                budget.get("total_budget", 0), currency
            ),
            "allocated_budget": budget.get("allocated_budget", 0),
            "allocated_budget_display": cls.format_currency_full(
                budget.get("allocated_budget", 0), currency
            ),
            "available_budget": budget.get("available_budget", 0),
            "available_budget_display": cls.format_currency_full(
                budget.get("available_budget", 0), currency
            ),
            "fiscal_year": budget.get("fiscal_year"),
            "fiscal_year_display": cls.get_fiscal_year_display(budget.get("fiscal_year")),
            "start_date": budget.get("start_date"),
            "end_date": budget.get("end_date")
        }
        
        # Format breakdown if present
        breakdown = data.get("breakdown", {})
        if breakdown:
            formatted_breakdown = {}
            for status, amount in breakdown.items():
                formatted_breakdown[status] = {
                    "amount": amount,
                    "display": cls.format_currency(amount, currency)
                }
            data["breakdown"] = formatted_breakdown
        
        # Format departments if present
        departments = data.get("departments", [])
        if departments:
            formatted_departments = []
            for dept in departments:
                formatted_dept = {
                    **dept,
                    "total_budget_display": cls.format_currency(
                        dept.get("total_budget", 0), currency
                    ),
                    "allocated_display": cls.format_currency(
                        dept.get("allocated", 0), currency
                    ),
                    "available_display": cls.format_currency(
                        dept.get("available", 0), currency
                    )
                }
                formatted_departments.append(formatted_dept)
            data["departments"] = formatted_departments
        
        # Format categories if present
        categories = data.get("categories", {})
        if categories:
            # Check if categories is a dictionary (new format) or list (old format)
            if isinstance(categories, dict):
                # New format: categories is a dict with "allocated" and "available" keys
                formatted_categories = {}
                for key, cat_data in categories.items():
                    if isinstance(cat_data, dict):
                        formatted_categories[key] = {
                            **cat_data,
                            "amount_display": cls.format_currency(
                                cat_data.get("amount", 0), currency
                            )
                        }
                    else:
                        formatted_categories[key] = cat_data
                data["categories"] = formatted_categories
            elif isinstance(categories, list):
                # Old format: categories is a list
                formatted_categories = []
                for cat in categories:
                    if isinstance(cat, dict):
                        formatted_cat = {
                            **cat,
                            "budget_display": cls.format_currency(
                                cat.get("budget", 0), currency
                            ),
                            "spent_display": cls.format_currency(
                                cat.get("spent", 0), currency
                            )
                        }
                        formatted_categories.append(formatted_cat)
                    else:
                        formatted_categories.append(cat)
                data["categories"] = formatted_categories
        
        return {
            **data,
            "currency": currency,
            "budget": formatted_budget
        }
    
    @classmethod
    def to_allocation_response(cls, allocation: Any, currency: str = "INR") -> Dict[str, Any]:
        """
        Transform budget allocation entity to response format.
        
        Args:
            allocation: BudgetAllocation entity
            currency: Currency code
            
        Returns:
            Response dict with display-formatted values
        """
        total_budget = float(allocation.total_budget) if allocation.total_budget else 0
        allocated = float(allocation.allocated_amount) if allocation.allocated_amount else 0
        committed = float(allocation.committed_amount) if allocation.committed_amount else 0
        spent = float(allocation.spent_amount) if allocation.spent_amount else 0
        available = total_budget - allocated
        
        return {
            "id": str(allocation.id),
            "fiscal_year": allocation.fiscal_year,
            "fiscal_year_display": cls.get_fiscal_year_display(allocation.fiscal_year),
            "department_id": str(allocation.department_id) if allocation.department_id else None,
            "department_name": allocation.department.name if allocation.department else None,
            "category": allocation.category,
            "budget_type": allocation.budget_type,
            
            # Raw values for calculations
            "total_budget": total_budget,
            "allocated_amount": allocated,
            "committed_amount": committed,
            "spent_amount": spent,
            "available_amount": available,
            
            # Display values for UI
            "total_budget_display": cls.format_currency_full(total_budget, currency),
            "allocated_amount_display": cls.format_currency_full(allocated, currency),
            "committed_amount_display": cls.format_currency_full(committed, currency),
            "spent_amount_display": cls.format_currency_full(spent, currency),
            "available_amount_display": cls.format_currency_full(available, currency),
            
            # Utilization metrics
            "utilization_percentage": round((allocated / total_budget * 100), 2) if total_budget > 0 else 0,
            "spend_percentage": round((spent / total_budget * 100), 2) if total_budget > 0 else 0,
            
            # Status
            "is_active": allocation.is_active,
            "is_locked": allocation.is_locked,
            "lock_reason": allocation.lock_reason if hasattr(allocation, 'lock_reason') else None,
            
            # Metadata
            "notes": allocation.notes,
            "currency": currency,
            "workspace_id": str(allocation.workspace_id),
            "account_id": str(allocation.account_id),
            
            # Timestamps with display format
            "created_at": allocation.created_at.isoformat() if allocation.created_at else None,
            "created_at_display": cls.format_display_date(allocation.created_at),
            "updated_at": allocation.updated_at.isoformat() if allocation.updated_at else None,
            "updated_at_display": cls.format_display_date(allocation.updated_at),
            
            # User info
            "created_by": str(allocation.created_by) if allocation.created_by else None,
            "updated_by": str(allocation.updated_by) if allocation.updated_by else None
        }
    
    @classmethod
    def to_insights_response(cls, data: Dict[str, Any], currency: str = "INR") -> Dict[str, Any]:
        """
        Transform budget insights data with formatted display values.
        
        Args:
            data: Raw insights data
            currency: Currency code
            
        Returns:
            Response dict with display-formatted values
        """
        # Format summary values
        summary = data.get("summary", {})
        if summary:
            formatted_summary = {}
            for key, value in summary.items():
                formatted_summary[key] = {
                    "amount": value,
                    "display": cls.format_currency_full(value, currency)
                }
            data["summary"] = formatted_summary
        
        # Format department insights
        departments = data.get("departments", [])
        if departments:
            formatted_depts = []
            for dept in departments:
                formatted_dept = {
                    **dept,
                    "budget_display": cls.format_currency(
                        dept.get("budget", 0), currency
                    ),
                    "spent_display": cls.format_currency(
                        dept.get("spent", 0), currency
                    ),
                    "available_display": cls.format_currency(
                        dept.get("available", 0), currency
                    )
                }
                formatted_depts.append(formatted_dept)
            data["departments"] = formatted_depts
        
        # Format trends
        trends = data.get("trends", [])
        if trends:
            formatted_trends = []
            for trend in trends:
                formatted_trend = {
                    **trend,
                    "amount_display": cls.format_currency(
                        trend.get("amount", 0), currency
                    )
                }
                formatted_trends.append(formatted_trend)
            data["trends"] = formatted_trends
        
        return {
            **data,
            "currency": currency
        }
    
    @classmethod
    def to_department_budget_response(cls, dept_data: Dict[str, Any], currency: str = "INR") -> Dict[str, Any]:
        """
        Transform department budget data with formatted display values.
        
        Args:
            dept_data: Raw department budget data
            currency: Currency code
            
        Returns:
            Response dict with display-formatted values
        """
        return {
            **dept_data,
            "total_budget_display": cls.format_currency_full(
                dept_data.get("total_budget", 0), currency
            ),
            "allocated_budget_display": cls.format_currency_full(
                dept_data.get("allocated_budget", 0), currency
            ),
            "committed_budget_display": cls.format_currency_full(
                dept_data.get("committed_budget", 0), currency
            ),
            "spent_budget_display": cls.format_currency_full(
                dept_data.get("spent_budget", 0), currency
            ),
            "available_budget_display": cls.format_currency_full(
                dept_data.get("available_budget", 0), currency
            ),
            "currency": currency
        }
    
    @classmethod
    def format_budget_alert(cls, alert: Dict[str, Any], currency: str = "INR") -> Dict[str, Any]:
        """
        Format budget alert with display values.
        
        Args:
            alert: Raw alert data
            currency: Currency code
            
        Returns:
            Formatted alert with display values
        """
        return {
            **alert,
            "threshold_display": cls.format_currency(
                alert.get("threshold", 0), currency
            ) if "threshold" in alert else None,
            "current_display": cls.format_currency(
                alert.get("current", 0), currency
            ) if "current" in alert else None
        }