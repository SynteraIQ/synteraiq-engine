"""
Budget analytics tools for AI agent.

These tools provide advanced budget analysis capabilities including
fiscal year comparisons, top consumers, and category distributions.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence
from uuid import UUID

from pydantic import Field

from core_platform.dynamic_components import build_dynamic_component
from core_platform.services.finance.capex.budget.analytics_service import BudgetAnalyticsService
from .base import BaseTool, ToolContext, ToolExecutionError, ToolInput, ToolOutput
from .utils import format_inr, get_current_fiscal_year


class CompareFiscalYearsInput(ToolInput):
    """Input for comparing budget across fiscal years."""
    fiscal_years: Optional[List[int]] = Field(
        default=None,
        description="List of fiscal years to compare (e.g., [2025, 2026]). Defaults to current and previous fiscal year if not specified."
    )
    department_id: Optional[UUID] = Field(
        default=None,
        description="Optional department filter for comparison"
    )


class CompareFiscalYearsOutput(ToolOutput):
    """Output for fiscal year comparison."""
    fiscal_years: List[Dict[str, Any]]
    totals: Dict[str, Any]
    year_over_year_change: Dict[str, Any]
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


class CompareFiscalYearsTool(BaseTool):
    """Compare CapEx budget allocations across multiple fiscal years."""

    name = "compare_fiscal_years"
    description = (
        "Compare budget allocations, utilization, and trends across multiple fiscal years. "
        "Use for year-over-year analysis, budget trend insights, and multi-year planning. "
        "Shows budget growth, allocation changes, and utilization patterns."
    )
    required_permissions: Sequence[str] = ()
    input_model = CompareFiscalYearsInput
    output_model = CompareFiscalYearsOutput

    def __init__(self, analytics_service: BudgetAnalyticsService):
        self._analytics_service = analytics_service

    async def run(self, payload: CompareFiscalYearsInput, context: ToolContext) -> CompareFiscalYearsOutput:
        # Default to current and previous year if not specified
        fiscal_years = payload.fiscal_years
        if not fiscal_years:
            current_year = get_current_fiscal_year()
            fiscal_years = [current_year - 1, current_year]

        result = await self._analytics_service.get_fiscal_year_summary(
            account_id=context.account_id,
            fiscal_years=fiscal_years,
            workspace_id=context.workspace_id,
            department_id=payload.department_id,
            budget_type="capex",
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="FISCAL_YEAR_COMPARISON_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        years_data = data.get("fiscal_years", [])
        totals = data.get("totals", {})
        yoy_change = data.get("year_over_year_change", {})

        # Build dynamic component for comparison visualization
        dynamic_components: List[Dict[str, Any]] = []
        if years_data:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="fiscal-year-comparison",
                    data=years_data,
                    totals=totals,
                    year_over_year_change=yoy_change,
                )
            )

        # Generate contextual suggestions
        suggestions = self._generate_suggestions(years_data, yoy_change)

        return CompareFiscalYearsOutput(
            fiscal_years=years_data,
            totals=totals,
            year_over_year_change=yoy_change,
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            suggestions=suggestions,
        )

    def _generate_suggestions(
        self, years_data: List[Dict], yoy_change: Dict[str, Any]
    ) -> List[str]:
        """Generate follow-up suggestions based on comparison data."""
        suggestions = []

        budget_change = yoy_change.get("budget_change_percentage", 0)
        if budget_change > 10:
            suggestions.append("Show top departments driving budget growth")
        elif budget_change < -10:
            suggestions.append("Analyze which departments had budget cuts")

        if len(years_data) >= 2:
            latest = years_data[-1]
            latest_fy = latest.get("fiscal_year", "")
            utilization = latest.get("utilization_percentage", 0)
            if utilization < 50:
                suggestions.append(f"Why is budget utilization low in FY{latest_fy}?" if latest_fy else "Why is budget utilization low?")
            elif utilization > 90:
                suggestions.append(f"Show projects that are over budget in FY{latest_fy}" if latest_fy else "Show projects that are over budget")

        suggestions.append("Show budget breakdown by department")
        return suggestions[:3]

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            return "Here's the fiscal year comparison:"

        # Fallback: full text for clients without component support
        years_data = result.get("fiscal_years") if isinstance(result, dict) else None
        if not years_data:
            return "I couldn't retrieve fiscal year comparison data."

        yoy_change = result.get("year_over_year_change", {})

        lines = ["Fiscal Year Comparison", ""]

        for year in years_data:
            fy = year.get("fiscal_year")
            budget = year.get("total_budget_display", format_inr(year.get("total_budget", 0)))
            allocated = year.get("allocated_display", format_inr(year.get("allocated", 0)))
            utilization = year.get("utilization_percentage", 0)
            projects = year.get("project_count", 0)

            lines.append(f"FY{fy}")
            lines.append(f"  Budget: {budget}")
            lines.append(f"  Allocated: {allocated} ({utilization:.1f}% utilized)")
            lines.append(f"  Projects: {projects}")
            lines.append("")

        # Add YoY insights
        if yoy_change:
            budget_change = yoy_change.get("budget_change_percentage")
            if budget_change is not None:
                lines.append(f"Year-over-year budget change: {budget_change:+.1f}%")

        return "\n".join(lines)


class GetTopBudgetConsumersInput(ToolInput):
    """Input for getting top budget consumers."""
    fiscal_year: Optional[int] = Field(
        default=None,
        description="Fiscal year to analyze (defaults to current year)"
    )
    metric: str = Field(
        default="allocated",
        description="Metric to rank by: 'allocated', 'reserved', 'spent', or 'utilization'"
    )
    entity_type: str = Field(
        default="department",
        description="Entity type to rank: 'department' or 'category'"
    )
    limit: int = Field(
        default=10,
        description="Number of top consumers to return"
    )


class GetTopBudgetConsumersOutput(ToolOutput):
    """Output for top budget consumers."""
    top_consumers: List[Dict[str, Any]]
    total_count: int
    metric: str
    entity_type: str
    fiscal_year: int = Field(default=0, description="Fiscal year for the data")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


class GetTopBudgetConsumersTool(BaseTool):
    """Identify top budget consumers by various metrics."""

    name = "get_top_budget_consumers"
    description = (
        "Identify top budget consumers (departments or categories) ranked by allocation, "
        "spending, or utilization. Use for finding biggest spenders, highest utilizers, "
        "or departments with most reserved budget."
    )
    required_permissions: Sequence[str] = ()
    input_model = GetTopBudgetConsumersInput
    output_model = GetTopBudgetConsumersOutput

    def __init__(self, analytics_service: BudgetAnalyticsService):
        self._analytics_service = analytics_service

    async def run(self, payload: GetTopBudgetConsumersInput, context: ToolContext) -> GetTopBudgetConsumersOutput:
        fiscal_year = payload.fiscal_year or get_current_fiscal_year()

        result = await self._analytics_service.get_top_consumers(
            account_id=context.account_id,
            fiscal_year=fiscal_year,
            workspace_id=context.workspace_id,
            metric=payload.metric,
            entity_type=payload.entity_type,
            limit=payload.limit,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="TOP_CONSUMERS_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        consumers = data.get("top_consumers", [])

        # Build dynamic component
        dynamic_components: List[Dict[str, Any]] = []
        if consumers:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="top-consumers-chart",
                    data=consumers,
                    metric=payload.metric,
                    entity_type=payload.entity_type,
                    fiscal_year=fiscal_year,
                )
            )

        # Generate suggestions
        suggestions = self._generate_suggestions(consumers, payload.metric, payload.entity_type, fiscal_year)

        return GetTopBudgetConsumersOutput(
            top_consumers=consumers,
            total_count=data.get("total_count", len(consumers)),
            metric=payload.metric,
            entity_type=payload.entity_type,
            fiscal_year=fiscal_year,
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            suggestions=suggestions,
        )

    def _generate_suggestions(
        self, consumers: List[Dict], metric: str, entity_type: str, fiscal_year: int
    ) -> List[str]:
        """Generate contextual suggestions."""
        suggestions = []

        if consumers and entity_type == "department":
            top_dept = consumers[0].get("entity_name", "")
            suggestions.append(f"Show detailed budget for {top_dept}")

        if metric == "allocated":
            suggestions.append(f"Show top consumers by utilization percentage in FY{fiscal_year}")
        elif metric == "utilization":
            suggestions.append(f"Show top consumers by absolute spending in FY{fiscal_year}")

        suggestions.append("Compare budget across fiscal years")
        return suggestions[:3]

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            metric = result.get("metric", "allocated")
            entity_type = result.get("entity_type", "department")
            fiscal_year = result.get("fiscal_year", 0)
            current_fy = get_current_fiscal_year()
            if fiscal_year == current_fy:
                fy_text = f" for current fiscal year (FY{fiscal_year})"
            elif fiscal_year:
                fy_text = f" for FY{fiscal_year}"
            else:
                fy_text = ""
            return f"Here are the top {entity_type}s by {metric}{fy_text}:"

        # Fallback: full text for clients without component support
        consumers = result.get("top_consumers") if isinstance(result, dict) else None
        if not consumers:
            return "I couldn't find any budget consumers matching that criteria."

        metric = result.get("metric", "allocated")
        entity_type = result.get("entity_type", "department")
        total_count = result.get("total_count", len(consumers))
        fiscal_year = result.get("fiscal_year", 0)
        current_fy = get_current_fiscal_year()

        metric_labels = {
            "allocated": "allocation",
            "reserved": "reserved amount",
            "spent": "spending",
            "utilization": "utilization",
        }
        metric_label = metric_labels.get(metric, metric)

        if fiscal_year == current_fy:
            fy_text = f" - Current FY{fiscal_year}"
        elif fiscal_year:
            fy_text = f" - FY{fiscal_year}"
        else:
            fy_text = ""
        lines = [
            f"Top {entity_type.title()}s by {metric_label.title()}{fy_text}",
            f"Showing top {len(consumers)} of {total_count} total",
            "",
        ]

        for i, consumer in enumerate(consumers[:10], 1):
            name = consumer.get("entity_name", "Unknown")
            value = consumer.get("value_display", "N/A")
            percentage = consumer.get("percentage_of_total")
            budget = consumer.get("total_budget_display", "")

            if percentage:
                lines.append(f"{i}. {name}: {value} ({percentage:.1f}% of total)")
            else:
                lines.append(f"{i}. {name}: {value}")

            if budget and i <= 3:
                lines.append(f"   Total budget: {budget}")

        return "\n".join(lines)


class GetCategoryDistributionInput(ToolInput):
    """Input for category distribution analysis."""
    fiscal_year: Optional[int] = Field(
        default=None,
        description="Fiscal year to analyze (defaults to current year)"
    )
    department_id: Optional[UUID] = Field(
        default=None,
        description="Optional department filter"
    )


class GetCategoryDistributionOutput(ToolOutput):
    """Output for category distribution."""
    categories: List[Dict[str, Any]]
    chart_data: Dict[str, Any]
    total_budget: float
    total_budget_display: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


class GetCategoryDistributionTool(BaseTool):
    """Show budget distribution across spending categories."""

    name = "get_category_distribution"
    description = (
        "Analyze budget distribution by spending category (IT, Facilities, Equipment, etc.). "
        "Shows how budget is allocated across different investment types. "
        "Useful for understanding spending patterns and category-level planning."
    )
    required_permissions: Sequence[str] = ()
    input_model = GetCategoryDistributionInput
    output_model = GetCategoryDistributionOutput

    def __init__(self, analytics_service: BudgetAnalyticsService):
        self._analytics_service = analytics_service

    async def run(self, payload: GetCategoryDistributionInput, context: ToolContext) -> GetCategoryDistributionOutput:
        fiscal_year = payload.fiscal_year or get_current_fiscal_year()

        result = await self._analytics_service.get_category_distribution(
            account_id=context.account_id,
            fiscal_year=fiscal_year,
            workspace_id=context.workspace_id,
            department_id=payload.department_id,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="CATEGORY_DISTRIBUTION_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}
        categories = data.get("categories", [])
        chart_data = data.get("chart_data", {})
        total_budget = data.get("total_budget", 0)
        total_budget_display = data.get("total_budget_display", format_inr(total_budget))

        # Build dynamic component
        dynamic_components: List[Dict[str, Any]] = []
        if categories:
            dynamic_components.append(
                build_dynamic_component(
                    component_type="category-distribution-chart",
                    data=categories,
                    chart_data=chart_data,
                    total_budget=total_budget,
                    total_budget_display=total_budget_display,
                )
            )

        # Generate suggestions
        suggestions = self._generate_suggestions(categories, fiscal_year)

        return GetCategoryDistributionOutput(
            categories=categories,
            chart_data=chart_data,
            total_budget=total_budget,
            total_budget_display=total_budget_display,
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            suggestions=suggestions,
        )

    def _generate_suggestions(self, categories: List[Dict], fiscal_year: int) -> List[str]:
        """Generate contextual suggestions."""
        suggestions = []

        if categories:
            top_category = categories[0].get("category", "")
            suggestions.append(f"Show projects in {top_category} category for FY{fiscal_year}")

        suggestions.append("Compare category distribution across years")
        suggestions.append(f"Show top departments by spending in FY{fiscal_year}")
        return suggestions[:3]

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            return "Here's the budget distribution by category:"

        # Fallback: full text for clients without component support
        categories = result.get("categories") if isinstance(result, dict) else None
        if not categories:
            return "I couldn't retrieve category distribution data."

        total_display = result.get("total_budget_display", "N/A")

        lines = [
            "Budget Distribution by Category",
            f"Total CapEx Budget: {total_display}",
            "",
        ]

        for category in categories:
            name = category.get("category", "Unknown")
            budget = category.get("total_budget_display", "N/A")
            percentage = category.get("percentage", 0)
            allocated = category.get("allocated_display", "N/A")

            lines.append(f"{name} ({percentage:.1f}%)")
            lines.append(f"  Budget: {budget} | Allocated: {allocated}")
            lines.append("")

        return "\n".join(lines)


class GetBudgetHealthInput(ToolInput):
    """Input for budget health analysis."""
    fiscal_year: Optional[int] = Field(
        default=None,
        description="Fiscal year to analyze (defaults to current year)"
    )
    department_id: Optional[UUID] = Field(
        default=None,
        description="Optional department filter"
    )


class GetBudgetHealthOutput(ToolOutput):
    """Output for budget health status."""
    fiscal_year: int
    status: Dict[str, Any]
    health_score: float
    health_grade: str
    alerts: List[Dict[str, Any]]
    recommendations: List[str]
    metadata: Dict[str, Any] = Field(default_factory=dict)
    dynamic_components: List[Dict[str, Any]] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)


class GetBudgetHealthTool(BaseTool):
    """Assess overall budget health with actionable insights."""

    name = "get_budget_health"
    description = (
        "Assess overall budget health with a health score, alerts, and recommendations. "
        "Identifies potential issues like over-allocation, underutilization, or unusual patterns. "
        "Provides actionable recommendations for budget optimization."
    )
    required_permissions: Sequence[str] = ()
    input_model = GetBudgetHealthInput
    output_model = GetBudgetHealthOutput

    def __init__(self, analytics_service: BudgetAnalyticsService):
        self._analytics_service = analytics_service

    async def run(self, payload: GetBudgetHealthInput, context: ToolContext) -> GetBudgetHealthOutput:
        fiscal_year = payload.fiscal_year or get_current_fiscal_year()

        # Get allocation status summary
        result = await self._analytics_service.get_allocation_status_summary(
            account_id=context.account_id,
            fiscal_year=fiscal_year,
            workspace_id=context.workspace_id,
            department_id=payload.department_id,
        )

        if not result.success:
            raise ToolExecutionError(
                result.message,
                code="BUDGET_HEALTH_ERROR",
                details={"errors": result.errors},
            )

        data = result.data or {}

        # Calculate health score and generate insights
        health_score, health_grade, alerts, recommendations = self._analyze_health(data)

        status = {
            "total_budget": data.get("total_budget", 0),
            "total_budget_display": data.get("total_budget_display"),
            "allocated": data.get("allocated", 0),
            "allocated_display": data.get("allocated_display"),
            "allocated_percentage": data.get("allocated_percentage", 0),
            "reserved": data.get("reserved", 0),
            "reserved_display": data.get("reserved_display"),
            "reserved_percentage": data.get("reserved_percentage", 0),
            "available": data.get("available", 0),
            "available_display": data.get("available_display"),
            "available_percentage": data.get("available_percentage", 0),
        }

        # Build dynamic component
        dynamic_components: List[Dict[str, Any]] = []
        dynamic_components.append(
            build_dynamic_component(
                component_type="budget-health-dashboard",
                fiscal_year=fiscal_year,
                title=f"Budget Health - FY{fiscal_year}",
                status=status,
                health_score=health_score,
                health_grade=health_grade,
                alerts=alerts,
                recommendations=recommendations,
            )
        )

        # Generate follow-up suggestions
        suggestions = self._generate_suggestions(alerts, health_grade, fiscal_year)

        return GetBudgetHealthOutput(
            fiscal_year=fiscal_year,
            status=status,
            health_score=health_score,
            health_grade=health_grade,
            alerts=alerts,
            recommendations=recommendations,
            metadata=result.metadata or {},
            dynamic_components=dynamic_components,
            suggestions=suggestions,
        )

    def _analyze_health(self, data: Dict[str, Any]) -> tuple:
        """Analyze budget data and generate health metrics."""
        allocated_pct = data.get("allocated_percentage", 0)
        reserved_pct = data.get("reserved_percentage", 0)
        available_pct = data.get("available_percentage", 0)

        # Calculate health score (0-100)
        health_score = 100.0
        alerts: List[Dict[str, Any]] = []
        recommendations: List[str] = []

        # Check for over-allocation
        if allocated_pct > 95:
            health_score -= 30
            alerts.append({
                "type": "critical",
                "message": "Budget nearly fully allocated",
                "detail": f"{allocated_pct:.1f}% of budget is allocated, leaving little room for new initiatives"
            })
            recommendations.append("Review pending proposals and defer non-critical ones")

        elif allocated_pct > 85:
            health_score -= 15
            alerts.append({
                "type": "warning",
                "message": "High budget utilization",
                "detail": f"{allocated_pct:.1f}% allocated - approaching capacity"
            })
            recommendations.append("Prioritize remaining proposals carefully")

        # Check for underutilization
        if allocated_pct < 30:
            health_score -= 20
            alerts.append({
                "type": "info",
                "message": "Low budget utilization",
                "detail": f"Only {allocated_pct:.1f}% of budget is allocated"
            })
            recommendations.append("Consider accelerating project approvals")

        # Check reserved amounts
        if reserved_pct > 30:
            health_score -= 10
            alerts.append({
                "type": "warning",
                "message": "High reserved budget",
                "detail": f"{reserved_pct:.1f}% budget is reserved but not committed"
            })
            recommendations.append("Review reserved budgets and release unused reservations")

        # Determine grade (must match UI: Excellent, Good, Fair, Poor)
        if health_score >= 80:
            health_grade = "Excellent"
        elif health_score >= 60:
            health_grade = "Good"
        elif health_score >= 40:
            health_grade = "Fair"
        else:
            health_grade = "Poor"

        if not alerts:
            alerts.append({
                "type": "success",
                "message": "Budget is healthy",
                "detail": "No issues detected with current budget allocation"
            })

        if not recommendations:
            recommendations.append("Continue monitoring budget utilization")

        return health_score, health_grade, alerts, recommendations

    def _generate_suggestions(self, alerts: List[Dict], health_grade: str, fiscal_year: int) -> List[str]:
        """Generate follow-up suggestions."""
        suggestions = []

        if health_grade in ["Poor", "Fair"]:
            suggestions.append(f"Show departments with highest allocation in FY{fiscal_year}")
            suggestions.append("List proposals pending approval")
        else:
            suggestions.append("Compare with previous fiscal year")

        suggestions.append(f"Show budget distribution by category for FY{fiscal_year}")
        suggestions.append(f"View top budget consumers in FY{fiscal_year}")

        return suggestions[:3]

    def render_result(self, result: Dict[str, Any]) -> Optional[str]:
        # If dynamic components exist, return minimal intro text
        if result.get("dynamic_components"):
            fiscal_year = result.get("fiscal_year", get_current_fiscal_year())
            return f"Here's the budget health report for FY{fiscal_year}:"

        # Fallback: full text for clients without component support
        if not isinstance(result, dict):
            return "I couldn't analyze budget health."

        fiscal_year = result.get("fiscal_year", get_current_fiscal_year())
        health_score = result.get("health_score", 0)
        health_grade = result.get("health_grade", "N/A")
        status = result.get("status", {})
        alerts = result.get("alerts", [])
        recommendations = result.get("recommendations", [])

        lines = [
            f"Budget Health Report - FY{fiscal_year}",
            "",
            f"Health Score: {health_score:.0f}/100 (Grade: {health_grade})",
            "",
            "Status",
            f"  Total Budget: {status.get('total_budget_display', 'N/A')}",
            f"  Allocated: {status.get('allocated_display', 'N/A')} ({status.get('allocated_percentage', 0):.1f}%)",
            f"  Reserved: {status.get('reserved_display', 'N/A')} ({status.get('reserved_percentage', 0):.1f}%)",
            f"  Available: {status.get('available_display', 'N/A')} ({status.get('available_percentage', 0):.1f}%)",
            "",
        ]

        if alerts:
            lines.append("Alerts")
            for alert in alerts:
                lines.append(f"  {alert.get('message')}")
                lines.append(f"    {alert.get('detail', '')}")
            lines.append("")

        if recommendations:
            lines.append("Recommendations")
            for rec in recommendations:
                lines.append(f"  {rec}")

        return "\n".join(lines)
