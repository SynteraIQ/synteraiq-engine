from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List
from collections import defaultdict

from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.utils.currency_utils import format_currency


def _format_lacs(value: Any, currency: str = "INR") -> str:
    """Format a value already in display units (lacs for INR) for display."""
    return format_currency(value, currency, value_is_display_unit=True)


class BudgetAggregator:
    """
    Shared aggregation helpers for budget data.
    Used by both API endpoints and AI tools to ensure consistency.
    """

    @staticmethod
    def aggregate_by_department(
        allocations: List[BudgetAllocation],
        currency: str = "INR"
    ) -> List[Dict[str, Any]]:
        """
        Aggregate budget allocations by department.

        Args:
            allocations: List of BudgetAllocation entities
            currency: Currency code for display formatting

        Returns:
            List of department-level aggregated data
        """
        department_map: Dict[str, Dict[str, Any]] = defaultdict(
            lambda: {
                "total_budget": Decimal("0"),
                "allocated_amount": Decimal("0"),
                "reserved": Decimal("0"),
                "available_budget": Decimal("0"),
                "allocation_count": 0,
            }
        )

        # Aggregate by department
        for allocation in allocations:
            if not allocation.department:
                continue

            dept_id = str(allocation.department_id)
            dept_data = department_map[dept_id]

            # Store department info on first encounter
            if "department_id" not in dept_data:
                dept_data["department_id"] = dept_id
                dept_data["department_name"] = allocation.department.name

            # Aggregate amounts
            dept_data["total_budget"] += allocation.total_budget
            dept_data["allocated_amount"] += allocation.allocated_amount
            dept_data["reserved"] += allocation.reserved
            dept_data["available_budget"] += allocation.available_budget
            dept_data["allocation_count"] += 1

        # Convert to list and format
        departments: List[Dict[str, Any]] = []
        for dept_data in department_map.values():
            total_budget = dept_data["total_budget"]
            allocated = dept_data["allocated_amount"]
            utilization = float((allocated / total_budget * 100) if total_budget > 0 else 0)

            departments.append({
                "department_id": dept_data["department_id"],
                "department_name": dept_data["department_name"],
                "total_budget": float(total_budget),
                "total_budget_display": _format_lacs(total_budget, currency=currency),
                "allocated_amount": float(allocated),
                "allocated_display": _format_lacs(allocated, currency=currency),
                "reserved": float(dept_data["reserved"]),
                "reserved_display": _format_lacs(dept_data["reserved"], currency=currency),
                "available_budget": float(dept_data["available_budget"]),
                "available_display": _format_lacs(dept_data["available_budget"], currency=currency),
                "utilization_percentage": round(utilization, 2),
                "allocation_count": dept_data["allocation_count"],
            })

        # Sort by total budget descending
        departments.sort(key=lambda d: d["total_budget"], reverse=True)

        return departments

    @staticmethod
    def aggregate_by_category(
        allocations: List[BudgetAllocation],
        currency: str = "INR"
    ) -> List[Dict[str, Any]]:
        """
        Aggregate budget allocations by category.

        Args:
            allocations: List of BudgetAllocation entities
            currency: Currency code for display formatting

        Returns:
            List of category-level aggregated data
        """
        category_map: Dict[str, Dict[str, Decimal]] = defaultdict(
            lambda: {
                "total_budget": Decimal("0"),
                "allocated_amount": Decimal("0"),
                "reserved": Decimal("0"),
                "available_budget": Decimal("0"),
            }
        )

        # Aggregate by category
        for allocation in allocations:
            category = allocation.category or "Uncategorized"
            cat_data = category_map[category]

            cat_data["total_budget"] += allocation.total_budget
            cat_data["allocated_amount"] += allocation.allocated_amount
            cat_data["reserved"] += allocation.reserved
            cat_data["available_budget"] += allocation.available_budget

        # Convert to list and format
        categories: List[Dict[str, Any]] = []
        for category_name, cat_data in category_map.items():
            total_budget = cat_data["total_budget"]

            categories.append({
                "category": category_name,
                "total_budget": float(total_budget),
                "total_budget_display": _format_lacs(total_budget, currency=currency),
                "allocated": float(cat_data["allocated_amount"]),
                "allocated_display": _format_lacs(cat_data["allocated_amount"], currency=currency),
                "reserved": float(cat_data["reserved"]),
                "reserved_display": _format_lacs(cat_data["reserved"], currency=currency),
                "available": float(cat_data["available_budget"]),
                "available_display": _format_lacs(cat_data["available_budget"], currency=currency),
            })

        # Sort by total budget descending
        categories.sort(key=lambda c: c["total_budget"], reverse=True)

        return categories

    @staticmethod
    def aggregate_by_fiscal_year(
        allocations: List[BudgetAllocation],
        currency: str = "INR"
    ) -> List[Dict[str, Any]]:
        """
        Aggregate budget allocations by fiscal year.

        Args:
            allocations: List of BudgetAllocation entities
            currency: Currency code for display formatting

        Returns:
            List of fiscal year-level aggregated data
        """
        year_map: Dict[int, Dict[str, Any]] = defaultdict(
            lambda: {
                "total_budget": Decimal("0"),
                "allocated_amount": Decimal("0"),
                "reserved": Decimal("0"),
                "available_budget": Decimal("0"),
                "department_ids": set(),
                "project_ids": set(),
                "allocation_count": 0,
            }
        )

        # Aggregate by fiscal year
        for allocation in allocations:
            year = allocation.fiscal_year
            year_data = year_map[year]

            year_data["total_budget"] += allocation.total_budget
            year_data["allocated_amount"] += allocation.allocated_amount
            year_data["reserved"] += allocation.reserved
            year_data["available_budget"] += allocation.available_budget
            year_data["allocation_count"] += 1

            if allocation.department_id:
                year_data["department_ids"].add(allocation.department_id)
            if allocation.aop_project_id:
                year_data["project_ids"].add(allocation.aop_project_id)

        # Convert to list and format
        fiscal_years: List[Dict[str, Any]] = []
        for year, year_data in sorted(year_map.items()):
            total_budget = year_data["total_budget"]
            allocated = year_data["allocated_amount"]
            utilization = float((allocated / total_budget * 100) if total_budget > 0 else 0)

            fiscal_years.append({
                "fiscal_year": year,
                "total_budget": float(total_budget),
                "total_budget_display": _format_lacs(total_budget, currency=currency),
                "allocated": float(allocated),
                "allocated_display": _format_lacs(allocated, currency=currency),
                "reserved": float(year_data["reserved"]),
                "reserved_display": _format_lacs(year_data["reserved"], currency=currency),
                "available": float(year_data["available_budget"]),
                "available_display": _format_lacs(year_data["available_budget"], currency=currency),
                "utilization_percentage": round(utilization, 2),
                "department_count": len(year_data["department_ids"]),
                "project_count": len(year_data["project_ids"]),
                "allocation_count": year_data["allocation_count"],
            })

        return fiscal_years

    @staticmethod
    def calculate_summary_totals(
        allocations: List[BudgetAllocation],
        currency: str = "INR"
    ) -> Dict[str, Any]:
        """
        Calculate summary totals across all allocations.

        Args:
            allocations: List of BudgetAllocation entities
            currency: Currency code for display formatting

        Returns:
            Dictionary with total amounts and display values
        """
        total_budget = Decimal("0")
        total_allocated = Decimal("0")
        total_reserved = Decimal("0")
        total_available = Decimal("0")

        for allocation in allocations:
            total_budget += allocation.total_budget
            total_allocated += allocation.allocated_amount
            total_reserved += allocation.reserved
            total_available += allocation.available_budget

        return {
            "total_budget": float(total_budget),
            "total_budget_display": _format_lacs(total_budget, currency=currency),
            "total_allocated": float(total_allocated),
            "total_allocated_display": _format_lacs(total_allocated, currency=currency),
            "total_reserved": float(total_reserved),
            "total_reserved_display": _format_lacs(total_reserved, currency=currency),
            "total_available": float(total_available),
            "total_available_display": _format_lacs(total_available, currency=currency),
            "currency": currency,
        }

    @staticmethod
    def format_for_chart(
        data: List[Dict[str, Any]],
        chart_type: str,
        group_by: str,
        metrics: List[str]
    ) -> Dict[str, Any]:
        """
        Format aggregated data for chart rendering.

        Args:
            data: Aggregated data list
            chart_type: Chart type (bar, pie, line)
            group_by: Grouping field (department_name, category, fiscal_year)
            metrics: List of metric fields to include (total_budget, allocated, available)

        Returns:
            Chart data structure ready for frontend consumption
        """
        if chart_type == "pie":
            # Pie chart: single metric, multiple categories
            metric = metrics[0] if metrics else "total_budget"
            return {
                "type": "pie",
                "labels": [item.get(group_by, "Unknown") for item in data],
                "data": [item.get(metric, 0) for item in data],
            }

        elif chart_type == "bar":
            # Bar chart: multiple metrics, multiple categories
            labels = [str(item.get(group_by, "Unknown")) for item in data]
            datasets = []

            color_map = {
                "total_budget": "#3b82f6",
                "allocated": "#8b5cf6",
                "allocated_amount": "#8b5cf6",
                "reserved": "#f59e0b",
                "available": "#10b981",
                "available_budget": "#10b981",
            }

            for metric in metrics:
                label = metric.replace("_", " ").title()
                datasets.append({
                    "label": label,
                    "data": [item.get(metric, 0) for item in data],
                    "backgroundColor": color_map.get(metric, "#6b7280"),
                })

            return {
                "type": "bar",
                "labels": labels,
                "datasets": datasets,
            }

        elif chart_type == "line":
            # Line chart: time series
            labels = [str(item.get(group_by, "Unknown")) for item in data]
            datasets = []

            color_map = {
                "total_budget": "#3b82f6",
                "allocated": "#8b5cf6",
                "allocated_amount": "#8b5cf6",
                "available": "#10b981",
                "available_budget": "#10b981",
            }

            for metric in metrics:
                label = metric.replace("_", " ").title()
                datasets.append({
                    "label": label,
                    "data": [item.get(metric, 0) for item in data],
                    "borderColor": color_map.get(metric, "#6b7280"),
                    "fill": False,
                })

            return {
                "type": "line",
                "labels": labels,
                "datasets": datasets,
            }

        else:
            raise ValueError(f"Unsupported chart type: {chart_type}")
