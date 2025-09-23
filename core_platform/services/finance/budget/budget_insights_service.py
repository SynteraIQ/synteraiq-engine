"""
Budget Insights Service

Handles budget insights and analytics operations.
All database queries for insights are contained here.
"""

from typing import Optional, Dict, Any, List
from uuid import UUID
import logging
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from sqlalchemy.exc import SQLAlchemyError

from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus

logger = logging.getLogger(__name__)


class BudgetInsightsService:
    """Service for budget insights and analytics."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_budget_summary(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: Optional[int] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get budget summary with utilization metrics.

        Args:
            account_id: Account identifier
            workspace_id: Workspace identifier
            fiscal_year: Fiscal year (optional)

        Returns:
            ServiceResult with budget summary data
        """
        try:
            # Build and execute query for budget summary
            allocation_query = select(
                func.sum(BudgetAllocation.total_budget).label('total_budget'),
                func.sum(BudgetAllocation.allocated_amount).label('allocated'),
                func.sum(BudgetAllocation.committed_amount).label('committed'),
                func.sum(BudgetAllocation.spent_amount).label('spent')
            ).where(
                BudgetAllocation.account_id == account_id,
                BudgetAllocation.workspace_id == workspace_id,
                BudgetAllocation.is_active == True
            )

            if fiscal_year:
                allocation_query = allocation_query.where(
                    BudgetAllocation.fiscal_year == fiscal_year
                )

            result = await self.session.execute(allocation_query)
            summary = result.one()

            total_budget = float(summary.total_budget or 0)
            allocated = float(summary.allocated or 0)
            committed = float(summary.committed or 0)
            spent = float(summary.spent or 0)
            available = total_budget - committed

            # Calculate utilization metrics
            utilization_rate = (committed / total_budget * 100) if total_budget > 0 else 0
            spend_rate = (spent / total_budget * 100) if total_budget > 0 else 0

            # Determine status
            if utilization_rate > 90:
                status = "critical"
                status_message = "Budget nearly exhausted"
            elif utilization_rate > 75:
                status = "warning"
                status_message = "High budget utilization"
            elif utilization_rate > 50:
                status = "normal"
                status_message = "Budget on track"
            else:
                status = "good"
                status_message = "Budget healthy"

            # Generate recommendations
            recommendations = []
            if utilization_rate > 80:
                recommendations.append("Review and prioritize pending proposals")
            if spend_rate < 30 and utilization_rate > 60:
                recommendations.append("Monitor committed vs actual spending gap")
            if available < total_budget * 0.1:
                recommendations.append("Limited budget remaining - careful allocation needed")

            summary_data = {
                "total_budget": total_budget,
                "allocated": allocated,
                "committed": committed,
                "spent": spent,
                "available": available,
                "metrics": {
                    "utilization_rate": round(utilization_rate, 2),
                    "spend_rate": round(spend_rate, 2),
                    "commitment_coverage": round((committed / allocated * 100), 2) if allocated > 0 else 0
                },
                "status": {
                    "level": status,
                    "message": status_message
                },
                "recommendations": recommendations[:3]  # Top 3 recommendations
            }

            return ServiceResult.success_result(
                data=summary_data,
                message="Budget summary retrieved successfully"
            )

        except SQLAlchemyError as e:
            logger.error(f"Database error in get_budget_summary: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Database error while retrieving budget summary"
            )
        except Exception as e:
            logger.error(f"Unexpected error in get_budget_summary: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve budget summary"
            )

    async def get_budget_trends(
        self,
        account_id: UUID,
        workspace_id: UUID,
        months: int = 6
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get month-over-month budget trends.

        Args:
            account_id: Account identifier
            workspace_id: Workspace identifier
            months: Number of months to analyze

        Returns:
            ServiceResult with budget trends data
        """
        try:
            end_date = datetime.utcnow()
            start_date = end_date - timedelta(days=months * 30)

            # Get monthly spending from approved proposals
            query = select(
                func.date_trunc('month', CapExProposal.created_at).label('month'),
                func.sum(CapExProposal.amount).label('amount'),
                func.count(CapExProposal.id).label('count')
            ).where(
                CapExProposal.account_id == account_id,
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.status == 'approved',
                CapExProposal.created_at >= start_date,
                CapExProposal.created_at <= end_date
            ).group_by(
                func.date_trunc('month', CapExProposal.created_at)
            ).order_by('month')

            result = await self.session.execute(query)
            monthly_data = result.all()

            trends = []
            for i, row in enumerate(monthly_data):
                month_data = {
                    "month": row.month.strftime("%Y-%m"),
                    "amount": float(row.amount or 0),
                    "proposal_count": row.count
                }

                # Calculate change from previous month
                if i > 0:
                    prev_amount = trends[i-1]['amount']
                    if prev_amount > 0:
                        month_data['change_percentage'] = round(
                            ((month_data['amount'] - prev_amount) / prev_amount) * 100, 2
                        )
                    else:
                        month_data['change_percentage'] = 0
                else:
                    month_data['change_percentage'] = 0

                trends.append(month_data)

            # Analyze trend direction
            if len(trends) >= 2:
                recent_trend = trends[-1]['change_percentage']
                if recent_trend > 20:
                    trend_status = "increasing_rapidly"
                elif recent_trend > 5:
                    trend_status = "increasing"
                elif recent_trend > -5:
                    trend_status = "stable"
                else:
                    trend_status = "decreasing"
            else:
                trend_status = "insufficient_data"

            trends_data = {
                "period": f"Last {months} months",
                "trends": trends,
                "summary": {
                    "total_spending": sum(t['amount'] for t in trends),
                    "average_monthly": sum(t['amount'] for t in trends) / len(trends) if trends else 0,
                    "trend_direction": trend_status
                }
            }

            return ServiceResult.success_result(
                data=trends_data,
                message="Budget trends retrieved successfully"
            )

        except SQLAlchemyError as e:
            logger.error(f"Database error in get_budget_trends: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Database error while retrieving budget trends"
            )
        except Exception as e:
            logger.error(f"Unexpected error in get_budget_trends: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve budget trends"
            )

    async def get_budget_alerts(
        self,
        account_id: UUID,
        workspace_id: UUID
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get budget alerts based on rules.

        Args:
            account_id: Account identifier
            workspace_id: Workspace identifier

        Returns:
            ServiceResult with list of alerts
        """
        try:
            alerts = []

            # Check overall budget utilization
            allocation_query = select(
                func.sum(BudgetAllocation.total_budget).label('total'),
                func.sum(BudgetAllocation.committed_amount).label('committed')
            ).where(
                BudgetAllocation.account_id == account_id,
                BudgetAllocation.workspace_id == workspace_id,
                BudgetAllocation.is_active == True
            )

            result = await self.session.execute(allocation_query)
            budget_data = result.one()

            if budget_data.total and budget_data.committed:
                utilization = (float(budget_data.committed) / float(budget_data.total)) * 100

                if utilization > 90:
                    alerts.append({
                        "type": "budget_critical",
                        "severity": "high",
                        "message": f"Budget utilization at {utilization:.1f}% - immediate action required"
                    })
                elif utilization > 75:
                    alerts.append({
                        "type": "budget_warning",
                        "severity": "medium",
                        "message": f"Budget utilization at {utilization:.1f}% - monitor closely"
                    })

            # Check department-level utilization
            dept_query = select(
                BudgetAllocation.department_id,
                BudgetAllocation.total_budget,
                BudgetAllocation.committed_amount
            ).where(
                BudgetAllocation.account_id == account_id,
                BudgetAllocation.workspace_id == workspace_id,
                BudgetAllocation.is_active == True,
                BudgetAllocation.department_id.isnot(None)
            )

            dept_result = await self.session.execute(dept_query)

            for dept in dept_result.all():
                if dept.total_budget and dept.committed_amount:
                    dept_util = (float(dept.committed_amount) / float(dept.total_budget)) * 100
                    if dept_util > 95:
                        alerts.append({
                            "type": "department_budget_critical",
                            "severity": "high",
                            "message": f"Department budget nearly exhausted",
                            "department_id": str(dept.department_id)
                        })

            # Check for rapid spending increase
            current_month_query = select(
                func.sum(CapExProposal.amount)
            ).where(
                CapExProposal.account_id == account_id,
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.status == 'approved',
                CapExProposal.created_at >= datetime.utcnow() - timedelta(days=30)
            )

            prev_month_query = select(
                func.sum(CapExProposal.amount)
            ).where(
                CapExProposal.account_id == account_id,
                CapExProposal.workspace_id == workspace_id,
                CapExProposal.status == 'approved',
                CapExProposal.created_at >= datetime.utcnow() - timedelta(days=60),
                CapExProposal.created_at < datetime.utcnow() - timedelta(days=30)
            )

            current_result = await self.session.execute(current_month_query)
            prev_result = await self.session.execute(prev_month_query)

            current_spending = float(current_result.scalar() or 0)
            prev_spending = float(prev_result.scalar() or 0)

            if prev_spending > 0:
                increase = ((current_spending - prev_spending) / prev_spending) * 100
                if increase > 50:
                    alerts.append({
                        "type": "spending_spike",
                        "severity": "medium",
                        "message": f"Spending increased {increase:.1f}% this month"
                    })

            return ServiceResult.success_result(
                data=alerts[:10],  # Limit to 10 most important alerts
                message="Budget alerts retrieved successfully"
            )

        except SQLAlchemyError as e:
            logger.error(f"Database error in get_budget_alerts: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Database error while retrieving budget alerts"
            )
        except Exception as e:
            logger.error(f"Unexpected error in get_budget_alerts: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to retrieve budget alerts"
            )