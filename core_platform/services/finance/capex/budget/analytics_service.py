from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Optional, Dict, Any, List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.utils.currency_utils import format_currency as _fmt_currency


def _format_lacs(value, currency: str = "INR") -> str:
    return _fmt_currency(value, currency, value_is_display_unit=True)
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository

logger = logging.getLogger(__name__)


class BudgetAnalyticsService(BaseService):
    """
    Budget analytics and aggregation service.
    Provides multi-dimensional budget summaries, trends, and rankings.
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._budget_repo = BudgetAllocationRepository(session)

    def get_service_name(self) -> str:
        return "BudgetAnalyticsService"

    async def get_fiscal_year_summary(
        self,
        *,
        account_id: UUID,
        fiscal_years: List[int],
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        budget_type: str = "capex"
    ) -> ServiceResult:
        """
        Get budget summary across multiple fiscal years for comparison.

        Args:
            account_id: Account ID
            fiscal_years: List of fiscal years to compare
            workspace_id: Optional workspace filter
            department_id: Optional department filter
            budget_type: Budget type filter (default: "capex")

        Returns:
            ServiceResult with:
            {
                "fiscal_years": [
                    {
                        "fiscal_year": 2024,
                        "total_budget": 1000000,
                        "allocated": 500000,
                        "reserved": 100000,
                        "available": 400000,
                        "utilization_percentage": 50.0,
                        "department_count": 10,
                        "project_count": 25
                    },
                    ...
                ],
                "totals": {
                    "total_budget": 3000000,
                    "allocated": 1500000,
                    "reserved": 300000,
                    "available": 1200000
                },
                "year_over_year_change": {
                    "budget_change_percentage": 10.5,
                    "allocation_change_percentage": 15.2
                }
            }
        """
        try:
            logger.info(
                "Fetching fiscal year summary",
                extra={
                    "account_id": str(account_id),
                    "fiscal_years": fiscal_years,
                    "department_id": str(department_id) if department_id else None,
                    "budget_type": budget_type,
                },
            )

            year_summaries: List[Dict[str, Any]] = []
            overall_totals = {
                "total_budget": Decimal("0"),
                "allocated": Decimal("0"),
                "reserved": Decimal("0"),
                "available": Decimal("0"),
            }

            # Fetch allocations for each fiscal year
            for fiscal_year in sorted(fiscal_years):
                allocations, _ = await self._budget_repo.list_by_filters(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    fiscal_year=fiscal_year,
                    budget_type=budget_type,
                    entity_id=department_id if department_id else None,
                    is_active=True,
                    limit=10000,  # High limit to get all allocations
                    offset=0,
                )

                # Calculate totals for this year
                year_total_budget = Decimal("0")
                year_allocated = Decimal("0")
                year_reserved = Decimal("0")
                year_available = Decimal("0")
                department_ids = set()
                project_ids = set()

                for allocation in allocations:
                    year_total_budget += allocation.total_budget
                    year_allocated += allocation.allocated_amount
                    year_reserved += allocation.reserved
                    year_available += allocation.available_budget

                    if allocation.department_id:
                        department_ids.add(allocation.department_id)
                    if allocation.aop_project_id:
                        project_ids.add(allocation.aop_project_id)

                # Calculate utilization percentage
                utilization_percentage = float(
                    (year_allocated / year_total_budget * 100) if year_total_budget > 0 else 0
                )

                year_summary = {
                    "fiscal_year": fiscal_year,
                    "total_budget": float(year_total_budget),
                    "total_budget_display": _format_lacs(year_total_budget),
                    "allocated": float(year_allocated),
                    "allocated_display": _format_lacs(year_allocated),
                    "reserved": float(year_reserved),
                    "reserved_display": _format_lacs(year_reserved),
                    "available": float(year_available),
                    "available_display": _format_lacs(year_available),
                    "utilization_percentage": round(utilization_percentage, 2),
                    "department_count": len(department_ids),
                    "project_count": len(project_ids),
                    "allocation_count": len(allocations),
                }

                year_summaries.append(year_summary)

                # Add to overall totals
                overall_totals["total_budget"] += year_total_budget
                overall_totals["allocated"] += year_allocated
                overall_totals["reserved"] += year_reserved
                overall_totals["available"] += year_available

            # Calculate year-over-year change if we have multiple years
            year_over_year_change = {}
            if len(year_summaries) >= 2:
                first_year = year_summaries[0]
                last_year = year_summaries[-1]

                if first_year["total_budget"] > 0:
                    budget_change = (
                        (last_year["total_budget"] - first_year["total_budget"])
                        / first_year["total_budget"] * 100
                    )
                    year_over_year_change["budget_change_percentage"] = round(budget_change, 2)

                if first_year["allocated"] > 0:
                    allocation_change = (
                        (last_year["allocated"] - first_year["allocated"])
                        / first_year["allocated"] * 100
                    )
                    year_over_year_change["allocation_change_percentage"] = round(allocation_change, 2)

            result_data = {
                "fiscal_years": year_summaries,
                "totals": {
                    "total_budget": float(overall_totals["total_budget"]),
                    "total_budget_display": _format_lacs(overall_totals["total_budget"]),
                    "allocated": float(overall_totals["allocated"]),
                    "allocated_display": _format_lacs(overall_totals["allocated"]),
                    "reserved": float(overall_totals["reserved"]),
                    "reserved_display": _format_lacs(overall_totals["reserved"]),
                    "available": float(overall_totals["available"]),
                    "available_display": _format_lacs(overall_totals["available"]),
                },
                "year_over_year_change": year_over_year_change,
                "currency": "INR",
            }

            return ServiceResult.success_result(
                data=result_data,
                message=f"Retrieved fiscal year summary for {len(fiscal_years)} year(s)",
                metadata={"fiscal_years": fiscal_years, "query_timestamp": datetime.utcnow().isoformat()},
            )

        except Exception as exc:
            logger.error(
                f"Error fetching fiscal year summary: {exc}",
                exc_info=True,
                extra={"account_id": str(account_id), "fiscal_years": fiscal_years},
            )
            return ServiceResult.error_result(
                message=f"Failed to fetch fiscal year summary: {str(exc)}",
            )

    async def get_department_breakdown(
        self,
        *,
        account_id: UUID,
        fiscal_year: int,
        workspace_id: Optional[UUID] = None,
        department_ids: Optional[List[UUID]] = None,
        min_budget: Optional[Decimal] = None,
        max_budget: Optional[Decimal] = None,
        sort_by: str = "total_budget",
        sort_order: str = "desc",
        limit: int = 50
    ) -> ServiceResult:
        """
        Get department-level budget breakdown with ranking.

        Args:
            account_id: Account ID
            fiscal_year: Fiscal year to query
            workspace_id: Optional workspace filter
            min_budget: Minimum total budget filter
            max_budget: Maximum total budget filter
            sort_by: Sort field (total_budget, allocated, available, utilization)
            sort_order: Sort order (asc, desc)
            limit: Maximum number of departments to return

        Returns:
            ServiceResult with department breakdown data
        """
        try:
            logger.info(
                "Fetching department breakdown",
                extra={
                    "account_id": str(account_id),
                    "fiscal_year": fiscal_year,
                    "sort_by": sort_by,
                    "limit": limit,
                },
            )

            # Use repository's department aggregation method
            department_allocations = await self._budget_repo.get_department_allocations(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
            )

            # Restrict to accessible departments for non-admin users ([] => none)
            if department_ids is not None:
                if len(department_ids) == 0:
                    department_allocations = []
                else:
                    dept_id_strings = {str(d) for d in department_ids}
                    department_allocations = [
                        a for a in department_allocations
                        if str(a.get("department_id") or a.get("id", "")) in dept_id_strings
                    ]

            # Filter by amount if specified
            if min_budget is not None or max_budget is not None:
                filtered_allocations = []
                for alloc in department_allocations:
                    if min_budget is not None and alloc["total_budget"] < min_budget:
                        continue
                    if max_budget is not None and alloc["total_budget"] > max_budget:
                        continue
                    filtered_allocations.append(alloc)
                department_allocations = filtered_allocations

            # Calculate totals and format data
            departments: List[Dict[str, Any]] = []
            total_budget_sum = Decimal("0")
            total_allocated_sum = Decimal("0")
            total_reserved_sum = Decimal("0")
            total_available_sum = Decimal("0")

            for dept_alloc in department_allocations:
                total_budget = Decimal(str(dept_alloc.get("total_budget", 0)))
                allocated = Decimal(str(dept_alloc.get("allocated_amount", 0)))
                # Repository may return 'committed_amount' instead of 'reserved'
                reserved = Decimal(str(dept_alloc.get("reserved", dept_alloc.get("committed_amount", 0))))
                # Repository may return 'available' instead of 'available_budget'
                available = Decimal(str(dept_alloc.get("available_budget", dept_alloc.get("available", 0))))

                utilization = float((allocated / total_budget * 100) if total_budget > 0 else 0)

                # Handle different key names from repository
                dept_id = dept_alloc.get("department_id") or dept_alloc.get("id", "")
                dept_name = dept_alloc.get("department_name") or dept_alloc.get("name", "Unknown")

                departments.append({
                    "department_id": str(dept_id),
                    "department_name": dept_name,
                    "total_budget": float(total_budget),
                    "total_budget_display": _format_lacs(total_budget),
                    "allocated_amount": float(allocated),
                    "allocated_display": _format_lacs(allocated),
                    "reserved": float(reserved),
                    "reserved_display": _format_lacs(reserved),
                    "available_budget": float(available),
                    "available_display": _format_lacs(available),
                    "utilization_percentage": round(utilization, 2),
                    "allocation_count": dept_alloc.get("allocation_count", 1),
                })

                total_budget_sum += total_budget
                total_allocated_sum += allocated
                total_reserved_sum += reserved
                total_available_sum += available

            # Sort departments
            sort_key_map = {
                "total_budget": "total_budget",
                "allocated": "allocated_amount",
                "available": "available_budget",
                "utilization": "utilization_percentage",
            }
            actual_sort_key = sort_key_map.get(sort_by, "total_budget")
            departments.sort(
                key=lambda d: d[actual_sort_key],
                reverse=(sort_order == "desc")
            )

            # Apply limit
            departments = departments[:limit]

            result_data = {
                "departments": departments,
                "totals": {
                    "total_budget": float(total_budget_sum),
                    "total_budget_display": _format_lacs(total_budget_sum),
                    "allocated": float(total_allocated_sum),
                    "allocated_display": _format_lacs(total_allocated_sum),
                    "reserved": float(total_reserved_sum),
                    "reserved_display": _format_lacs(total_reserved_sum),
                    "available": float(total_available_sum),
                    "available_display": _format_lacs(total_available_sum),
                },
                "department_count": len(departments),
                "currency": "INR",
            }

            return ServiceResult.success_result(
                data=result_data,
                message=f"Retrieved breakdown for {len(departments)} department(s)",
                metadata={"fiscal_year": fiscal_year, "query_timestamp": datetime.utcnow().isoformat()},
            )

        except Exception as exc:
            logger.error(
                f"Error fetching department breakdown: {exc}",
                exc_info=True,
                extra={"account_id": str(account_id), "fiscal_year": fiscal_year},
            )
            return ServiceResult.error_result(
                message=f"Failed to fetch department breakdown: {str(exc)}",
            )

    async def get_top_consumers(
        self,
        *,
        account_id: UUID,
        fiscal_year: int,
        workspace_id: Optional[UUID] = None,
        metric: str = "allocated",
        entity_type: str = "department",
        limit: int = 10
    ) -> ServiceResult:
        """
        Get top N consumers by specified metric.

        Args:
            account_id: Account ID
            fiscal_year: Fiscal year to query
            workspace_id: Optional workspace filter
            metric: Metric to rank by (allocated, spent, reserved, utilization)
            entity_type: Entity type to rank (department, project, category)
            limit: Number of top consumers to return

        Returns:
            ServiceResult with ranked list and percentage of total
        """
        try:
            logger.info(
                "Fetching top consumers",
                extra={
                    "account_id": str(account_id),
                    "fiscal_year": fiscal_year,
                    "metric": metric,
                    "entity_type": entity_type,
                    "limit": limit,
                },
            )

            if entity_type == "department":
                # Use department aggregation
                aggregated_data = await self._budget_repo.get_department_allocations(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    fiscal_year=fiscal_year,
                )
                # Repository returns "id" and "name" keys
                entity_name_key = "name"
                entity_id_key = "id"

            elif entity_type == "category":
                # Use category aggregation
                aggregated_data = await self._budget_repo.get_category_allocations(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    fiscal_year=fiscal_year,
                    budget_type="capex",
                )
                entity_name_key = "category"
                entity_id_key = "category"

            else:
                return ServiceResult.error_result(
                    message=f"Unsupported entity_type: {entity_type}",
                )

            # Calculate metric values and sort
            consumers: List[Dict[str, Any]] = []
            total_metric_value = Decimal("0")

            metric_key_map = {
                "allocated": "allocated_amount",
                "reserved": "reserved",
                "spent": "spent_amount",
                "utilization": "utilization_percentage",
            }
            actual_metric_key = metric_key_map.get(metric, "allocated_amount")

            for item in aggregated_data:
                if actual_metric_key == "utilization_percentage":
                    total_budget = Decimal(str(item["total_budget"]))
                    allocated = Decimal(str(item["allocated_amount"]))
                    metric_value = float((allocated / total_budget * 100) if total_budget > 0 else 0)
                else:
                    metric_value = Decimal(str(item.get(actual_metric_key, 0)))
                    total_metric_value += metric_value

                consumers.append({
                    "entity_id": str(item[entity_id_key]),
                    "entity_name": item[entity_name_key],
                    "entity_type": entity_type,
                    "metric": metric,
                    "value": float(metric_value),
                    "value_display": _format_lacs(metric_value) if metric != "utilization" else f"{metric_value:.2f}%",
                    "total_budget": float(item["total_budget"]),
                    "total_budget_display": _format_lacs(item["total_budget"]),
                })

            # Sort by metric value, with total_budget as secondary sort
            consumers.sort(key=lambda x: (x["value"], x["total_budget"]), reverse=True)

            # Apply limit and calculate percentages
            top_consumers = consumers[:limit]
            if metric != "utilization" and total_metric_value > 0:
                for consumer in top_consumers:
                    percentage = (Decimal(str(consumer["value"])) / total_metric_value * 100)
                    consumer["percentage_of_total"] = round(float(percentage), 2)

            result_data = {
                "top_consumers": top_consumers,
                "total_count": len(consumers),
                "limit": limit,
                "metric": metric,
                "entity_type": entity_type,
                "currency": "INR",
                "fiscal_year": fiscal_year,
            }

            return ServiceResult.success_result(
                data=result_data,
                message=f"Retrieved top {len(top_consumers)} {entity_type}(s) by {metric}",
                metadata={"fiscal_year": fiscal_year, "query_timestamp": datetime.utcnow().isoformat()},
            )

        except Exception as exc:
            logger.error(
                f"Error fetching top consumers: {exc}",
                exc_info=True,
                extra={"account_id": str(account_id), "fiscal_year": fiscal_year},
            )
            return ServiceResult.error_result(
                message=f"Failed to fetch top consumers: {str(exc)}",
            )

    async def get_category_distribution(
        self,
        *,
        account_id: UUID,
        fiscal_year: int,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None
    ) -> ServiceResult:
        """
        Get budget distribution by category (formatted for pie/donut charts).

        Args:
            account_id: Account ID
            fiscal_year: Fiscal year to query
            workspace_id: Optional workspace filter
            department_id: Optional department filter

        Returns:
            ServiceResult with category distribution data formatted for charts
        """
        try:
            logger.info(
                "Fetching category distribution",
                extra={
                    "account_id": str(account_id),
                    "fiscal_year": fiscal_year,
                    "department_id": str(department_id) if department_id else None,
                },
            )

            # Get category allocations
            category_allocations = await self._budget_repo.get_category_allocations(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                budget_type="capex",
            )

            # Filter by department if specified
            if department_id:
                # Would need to fetch individual allocations and filter
                # For now, we'll document this limitation
                pass

            categories: List[Dict[str, Any]] = []
            total_budget_sum = Decimal("0")

            for category_alloc in category_allocations:
                total_budget = Decimal(str(category_alloc["total_budget"]))
                allocated = Decimal(str(category_alloc["allocated_amount"]))
                available = Decimal(str(category_alloc["available_budget"]))

                categories.append({
                    "category": category_alloc["category"],
                    "total_budget": float(total_budget),
                    "total_budget_display": _format_lacs(total_budget),
                    "allocated": float(allocated),
                    "allocated_display": _format_lacs(allocated),
                    "available": float(available),
                    "available_display": _format_lacs(available),
                })

                total_budget_sum += total_budget

            # Calculate percentages
            for category in categories:
                if total_budget_sum > 0:
                    percentage = (Decimal(str(category["total_budget"])) / total_budget_sum * 100)
                    category["percentage"] = round(float(percentage), 2)
                else:
                    category["percentage"] = 0.0

            # Sort by total budget descending
            categories.sort(key=lambda c: c["total_budget"], reverse=True)

            # Format for pie chart
            chart_data = {
                "type": "pie",
                "labels": [cat["category"] for cat in categories],
                "data": [cat["total_budget"] for cat in categories],
                "percentages": [cat["percentage"] for cat in categories],
            }

            result_data = {
                "categories": categories,
                "chart_data": chart_data,
                "total_budget": float(total_budget_sum),
                "total_budget_display": _format_lacs(total_budget_sum),
                "category_count": len(categories),
                "currency": "INR",
            }

            return ServiceResult.success_result(
                data=result_data,
                message=f"Retrieved distribution for {len(categories)} category(ies)",
                metadata={"fiscal_year": fiscal_year, "query_timestamp": datetime.utcnow().isoformat()},
            )

        except Exception as exc:
            logger.error(
                f"Error fetching category distribution: {exc}",
                exc_info=True,
                extra={"account_id": str(account_id), "fiscal_year": fiscal_year},
            )
            return ServiceResult.error_result(
                message=f"Failed to fetch category distribution: {str(exc)}",
            )

    async def get_allocation_status_summary(
        self,
        *,
        account_id: UUID,
        fiscal_year: int,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None
    ) -> ServiceResult:
        """
        Get summary of allocation status (allocated vs reserved vs available).

        Args:
            account_id: Account ID
            fiscal_year: Fiscal year to query
            workspace_id: Optional workspace filter
            department_id: Optional department filter

        Returns:
            ServiceResult with allocation status breakdown
        """
        try:
            logger.info(
                "Fetching allocation status summary",
                extra={
                    "account_id": str(account_id),
                    "fiscal_year": fiscal_year,
                    "department_id": str(department_id) if department_id else None,
                },
            )

            # Fetch all allocations
            allocations, _ = await self._budget_repo.list_by_filters(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                budget_type="capex",
                entity_id=department_id if department_id else None,
                is_active=True,
                limit=10000,
                offset=0,
            )

            # Calculate totals
            total_budget = Decimal("0")
            total_allocated = Decimal("0")
            total_reserved = Decimal("0")
            total_available = Decimal("0")

            for allocation in allocations:
                total_budget += allocation.total_budget
                total_allocated += allocation.allocated_amount
                total_reserved += allocation.reserved
                total_available += allocation.available_budget

            # Calculate percentages
            allocated_percentage = float((total_allocated / total_budget * 100) if total_budget > 0 else 0)
            reserved_percentage = float((total_reserved / total_budget * 100) if total_budget > 0 else 0)
            available_percentage = float((total_available / total_budget * 100) if total_budget > 0 else 0)

            # Format for stacked bar chart
            chart_data = {
                "type": "bar",
                "labels": ["Budget Status"],
                "datasets": [
                    {
                        "label": "Allocated",
                        "data": [float(total_allocated)],
                        "backgroundColor": "#3b82f6",
                        "percentage": round(allocated_percentage, 2),
                    },
                    {
                        "label": "Reserved",
                        "data": [float(total_reserved)],
                        "backgroundColor": "#f59e0b",
                        "percentage": round(reserved_percentage, 2),
                    },
                    {
                        "label": "Available",
                        "data": [float(total_available)],
                        "backgroundColor": "#10b981",
                        "percentage": round(available_percentage, 2),
                    },
                ],
            }

            result_data = {
                "total_budget": float(total_budget),
                "total_budget_display": _format_lacs(total_budget),
                "allocated": float(total_allocated),
                "allocated_display": _format_lacs(total_allocated),
                "allocated_percentage": round(allocated_percentage, 2),
                "reserved": float(total_reserved),
                "reserved_display": _format_lacs(total_reserved),
                "reserved_percentage": round(reserved_percentage, 2),
                "available": float(total_available),
                "available_display": _format_lacs(total_available),
                "available_percentage": round(available_percentage, 2),
                "chart_data": chart_data,
                "currency": "INR",
            }

            return ServiceResult.success_result(
                data=result_data,
                message="Retrieved allocation status summary",
                metadata={"fiscal_year": fiscal_year, "query_timestamp": datetime.utcnow().isoformat()},
            )

        except Exception as exc:
            logger.error(
                f"Error fetching allocation status summary: {exc}",
                exc_info=True,
                extra={"account_id": str(account_id), "fiscal_year": fiscal_year},
            )
            return ServiceResult.error_result(
                message=f"Failed to fetch allocation status summary: {str(exc)}",
            )
