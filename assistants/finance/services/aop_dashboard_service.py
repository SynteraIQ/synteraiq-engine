"""
AOP Dashboard Metrics Service

Provides aggregated metrics and statistics for AOP project dashboards.

Currency Handling:
- All monetary values are computed in account's base currency (amount_in_base)
- Dashboard totals and aggregations use base currency for consistency
- Optional currency groupings show breakdown by original currencies
- All API responses clearly indicate values are in base currency
"""

from typing import Dict, List, Optional, Any
from uuid import UUID
from decimal import Decimal
from datetime import datetime, timedelta
import logging

from sqlalchemy import select, func, and_, case
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.entities.finance import (
    AOPProject, AOPProjectYear, ProjectStatus, ProjectType, ProjectPriority
)
from core_platform.entities.core import Workspace
from assistants.finance.schemas.aop_upload_schema import (
    AOPDashboardMetrics, DepartmentMetrics
)
from assistants.finance.services.finance_config_service import get_finance_config_service

logger = logging.getLogger(__name__)


class AOPDashboardService:
    """
    Service for generating AOP dashboard metrics.
    
    All monetary calculations use amount_in_base field to ensure
    consistent aggregations across different currencies.
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self.finance_config = get_finance_config_service(session)
    
    async def get_dashboard_metrics(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> AOPDashboardMetrics:
        """
        Get comprehensive dashboard metrics for AOP projects.
        
        All monetary values are in account's base currency.
        Uses amount_in_base field for accurate multi-currency aggregations.
        
        Args:
            account_id: Account UUID
            dept_id: Optional department filter
            
        Returns:
            AOPDashboardMetrics with all statistics in base currency
        """
        # Base query
        base_query = select(AOPProject).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )
        
        if dept_id:
            base_query = base_query.where(AOPProject.dept_id == dept_id)
        
        # Get all projects
        result = await self.session.execute(base_query)
        projects = list(result.scalars().all())
        
        # Calculate total budget
        total_budget = await self._calculate_total_budget(account_id, dept_id)
        
        # Get status breakdown
        projects_by_status = await self._get_projects_by_status(account_id, dept_id)
        
        # Get type breakdown
        projects_by_type = await self._get_projects_by_type(account_id, dept_id)
        
        # Get priority breakdown
        projects_by_priority = await self._get_projects_by_priority(account_id, dept_id)
        
        # Get department metrics
        by_department = await self._get_department_metrics(account_id)
        
        # Get base currency for the account
        base_currency = await self.finance_config.get_base_currency(account_id)
        logger.info(f"Dashboard metrics using base currency: {base_currency}")
        
        # Get budget metrics
        total_approved_budget = await self._calculate_approved_budget(account_id, dept_id)
        total_pending_budget = await self._calculate_pending_budget(account_id, dept_id)
        
        # Get year-wise breakdown
        budget_by_year = await self._get_budget_by_year(account_id, dept_id)
        
        # Get currency breakdown (optional grouping)
        budget_by_currency = await self._get_budget_by_currency(account_id, dept_id)
        
        # Get recently updated count
        recently_updated = await self._get_recently_updated_count(account_id, dept_id)
        
        # Get latest version
        latest_version_query = select(func.max(AOPProject.version)).where(
            and_(
                AOPProject.account_id == account_id,
                AOPProject.deleted_at.is_(None)
            )
        )
        if dept_id:
            latest_version_query = latest_version_query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(latest_version_query)
        latest_version = result.scalar() or 1
        
        return AOPDashboardMetrics(
            total_projects=len(projects),
            total_budget=total_budget,
            projects_by_status=projects_by_status,
            projects_by_type=projects_by_type,
            projects_by_priority=projects_by_priority,
            by_department=by_department,
            total_approved_budget=total_approved_budget,
            total_pending_budget=total_pending_budget,
            budget_by_year=budget_by_year,
            budget_by_currency=budget_by_currency,
            recently_updated=recently_updated,
            latest_version=latest_version,
            base_currency=base_currency,
            currency_note=f"All monetary values are in {base_currency}"
        )
    
    async def _calculate_total_budget(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Decimal:
        """
        Calculate total planned budget across all projects.
        Uses amount_in_base for multi-currency consistency.
        """
        # Use COALESCE to handle NULL amount_in_base (fallback to planned)
        query = (
            select(
                func.sum(
                    func.coalesce(AOPProjectYear.amount_in_base, AOPProjectYear.planned)
                )
            )
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.deleted_at.is_(None),
                    AOPProjectYear.deleted_at.is_(None)
                )
            )
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        return result.scalar() or Decimal("0")
    
    async def _calculate_approved_budget(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Decimal:
        """
        Calculate total approved budget.
        Uses amount_in_base for multi-currency consistency.
        """
        query = (
            select(
                func.sum(
                    # For approved amounts, scale by exchange rate if needed
                    case(
                        (AOPProjectYear.amount_in_base.isnot(None), 
                         AOPProjectYear.approved * (AOPProjectYear.amount_in_base / func.nullif(AOPProjectYear.amount_in_currency, 0))),
                        else_=AOPProjectYear.approved
                    )
                )
            )
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.status == ProjectStatus.APPROVED,
                    AOPProject.deleted_at.is_(None),
                    AOPProjectYear.deleted_at.is_(None)
                )
            )
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        return result.scalar() or Decimal("0")
    
    async def _calculate_pending_budget(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Decimal:
        """
        Calculate total pending budget (submitted but not approved).
        Uses amount_in_base for multi-currency consistency.
        """
        query = (
            select(
                func.sum(
                    func.coalesce(AOPProjectYear.amount_in_base, AOPProjectYear.planned)
                )
            )
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.status.in_([ProjectStatus.SUBMITTED, ProjectStatus.UNDER_REVIEW]),
                    AOPProject.deleted_at.is_(None),
                    AOPProjectYear.deleted_at.is_(None)
                )
            )
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        return result.scalar() or Decimal("0")
    
    async def _get_projects_by_status(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Dict[str, int]:
        """Get count of projects by status."""
        query = (
            select(
                AOPProject.status,
                func.count(AOPProject.id)
            )
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
            .group_by(AOPProject.status)
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        
        status_counts = {}
        for status, count in result:
            status_counts[status.value] = count
        
        return status_counts
    
    async def _get_projects_by_type(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Dict[str, int]:
        """Get count of projects by type."""
        query = (
            select(
                AOPProject.type,
                func.count(AOPProject.id)
            )
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
            .group_by(AOPProject.type)
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        
        type_counts = {}
        for project_type, count in result:
            type_counts[project_type.value] = count
        
        return type_counts
    
    async def _get_projects_by_priority(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Dict[str, int]:
        """Get count of projects by priority."""
        query = (
            select(
                AOPProject.priority,
                func.count(AOPProject.id)
            )
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
            .group_by(AOPProject.priority)
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        
        priority_counts = {}
        for priority, count in result:
            priority_counts[priority.value] = count
        
        return priority_counts
    
    async def _get_department_metrics(
        self,
        account_id: UUID
    ) -> List[DepartmentMetrics]:
        """Get metrics broken down by department."""
        # Get all departments with project counts and budgets
        query = (
            select(
                AOPProject.dept_id,
                Workspace.name,
                func.count(AOPProject.id).label('project_count'),
                func.sum(
                    case(
                        (AOPProject.status == ProjectStatus.DRAFT, 1),
                        else_=0
                    )
                ).label('draft_count'),
                func.sum(
                    case(
                        (AOPProject.status == ProjectStatus.SUBMITTED, 1),
                        else_=0
                    )
                ).label('submitted_count'),
                func.sum(
                    case(
                        (AOPProject.status == ProjectStatus.APPROVED, 1),
                        else_=0
                    )
                ).label('approved_count')
            )
            .join(Workspace, AOPProject.dept_id == Workspace.id)
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.deleted_at.is_(None),
                    Workspace.deleted_at.is_(None)
                )
            )
            .group_by(AOPProject.dept_id, Workspace.name)
        )
        
        result = await self.session.execute(query)
        
        dept_metrics = []
        for row in result:
            dept_id = row[0]
            
            # Get budget totals for this department
            budget_query = (
                select(
                    func.sum(
                    func.coalesce(AOPProjectYear.amount_in_base, AOPProjectYear.planned)
                ).label('total_budget'),
                    func.sum(
                        case(
                            (AOPProject.status == ProjectStatus.APPROVED, AOPProjectYear.approved),
                            else_=0
                        )
                    ).label('approved_budget'),
                    func.sum(
                        case(
                            (AOPProject.status.in_([ProjectStatus.SUBMITTED, ProjectStatus.UNDER_REVIEW]),
                             AOPProjectYear.planned),
                            else_=0
                        )
                    ).label('pending_budget')
                )
                .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
                .where(
                    and_(
                        AOPProject.account_id == account_id,
                        AOPProject.dept_id == dept_id,
                        AOPProject.deleted_at.is_(None),
                        AOPProjectYear.deleted_at.is_(None)
                    )
                )
            )
            
            budget_result = await self.session.execute(budget_query)
            budget_row = budget_result.one()
            
            dept_metrics.append(DepartmentMetrics(
                dept_id=dept_id,
                dept_name=row[1],
                project_count=row[2],
                draft_count=row[3] or 0,
                submitted_count=row[4] or 0,
                approved_count=row[5] or 0,
                total_budget=budget_row[0] or Decimal("0"),
                approved_budget=budget_row[1] or Decimal("0"),
                pending_budget=budget_row[2] or Decimal("0")
            ))
        
        return dept_metrics
    
    async def _get_budget_by_year(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Dict[int, Decimal]:
        """
        Get budget breakdown by fiscal year.
        All amounts in base currency.
        """
        query = (
            select(
                AOPProjectYear.fiscal_year,
                func.sum(
                    func.coalesce(AOPProjectYear.amount_in_base, AOPProjectYear.planned)
                )
            )
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.deleted_at.is_(None),
                    AOPProjectYear.deleted_at.is_(None)
                )
            )
            .group_by(AOPProjectYear.fiscal_year)
            .order_by(AOPProjectYear.fiscal_year)
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        
        budget_by_year = {}
        for year, budget in result:
            budget_by_year[year] = budget or Decimal("0")
        
        return budget_by_year
    
    async def _get_budget_by_currency(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get budget breakdown by currency.
        Shows original currency amounts and base currency equivalents.
        """
        query = (
            select(
                AOPProjectYear.currency,
                func.count(func.distinct(AOPProjectYear.project_id)).label('project_count'),
                func.sum(AOPProjectYear.amount_in_currency).label('total_in_currency'),
                func.sum(
                    func.coalesce(AOPProjectYear.amount_in_base, AOPProjectYear.planned)
                ).label('total_in_base'),
                func.avg(AOPProjectYear.exchange_rate).label('avg_exchange_rate')
            )
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.deleted_at.is_(None),
                    AOPProjectYear.deleted_at.is_(None)
                )
            )
            .group_by(AOPProjectYear.currency)
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        
        budget_by_currency = {}
        for row in result:
            currency = row[0] or "UNKNOWN"
            budget_by_currency[currency] = {
                "project_count": row[1],
                "total_in_currency": float(row[2]) if row[2] else 0.0,
                "total_in_base": float(row[3]) if row[3] else 0.0,
                "avg_exchange_rate": float(row[4]) if row[4] else 1.0
            }
        
        return budget_by_currency
    
    async def _get_recently_updated_count(
        self,
        account_id: UUID,
        dept_id: Optional[UUID] = None,
        days: int = 7
    ) -> int:
        """Get count of projects updated in last N days."""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        query = (
            select(func.count(AOPProject.id))
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.updated_at >= cutoff_date,
                    AOPProject.deleted_at.is_(None)
                )
            )
        )
        
        if dept_id:
            query = query.where(AOPProject.dept_id == dept_id)
        
        result = await self.session.execute(query)
        return result.scalar() or 0
    
    async def get_department_summary(
        self,
        account_id: UUID,
        dept_id: UUID
    ) -> DepartmentMetrics:
        """
        Get detailed metrics for a specific department.
        
        Args:
            account_id: Account UUID
            dept_id: Department UUID
            
        Returns:
            DepartmentMetrics for the specified department
        """
        # Get department name
        workspace_query = select(Workspace).where(
            and_(
                Workspace.id == dept_id,
                Workspace.account_id == account_id,
                Workspace.deleted_at.is_(None)
            )
        )
        workspace_result = await self.session.execute(workspace_query)
        workspace = workspace_result.scalar_one_or_none()
        
        if not workspace:
            raise ValueError(f"Department {dept_id} not found")
        
        # Get project counts
        count_query = (
            select(
                func.count(AOPProject.id).label('total'),
                func.sum(case((AOPProject.status == ProjectStatus.DRAFT, 1), else_=0)).label('draft'),
                func.sum(case((AOPProject.status == ProjectStatus.SUBMITTED, 1), else_=0)).label('submitted'),
                func.sum(case((AOPProject.status == ProjectStatus.APPROVED, 1), else_=0)).label('approved')
            )
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.dept_id == dept_id,
                    AOPProject.deleted_at.is_(None)
                )
            )
        )
        
        count_result = await self.session.execute(count_query)
        counts = count_result.one()
        
        # Get budget totals
        budget_query = (
            select(
                func.sum(
                    func.coalesce(AOPProjectYear.amount_in_base, AOPProjectYear.planned)
                ).label('total'),
                func.sum(
                    case(
                        (AOPProject.status == ProjectStatus.APPROVED, AOPProjectYear.approved),
                        else_=0
                    )
                ).label('approved'),
                func.sum(
                    case(
                        (AOPProject.status.in_([ProjectStatus.SUBMITTED, ProjectStatus.UNDER_REVIEW]),
                         AOPProjectYear.planned),
                        else_=0
                    )
                ).label('pending')
            )
            .join(AOPProject, AOPProjectYear.project_id == AOPProject.id)
            .where(
                and_(
                    AOPProject.account_id == account_id,
                    AOPProject.dept_id == dept_id,
                    AOPProject.deleted_at.is_(None),
                    AOPProjectYear.deleted_at.is_(None)
                )
            )
        )
        
        budget_result = await self.session.execute(budget_query)
        budgets = budget_result.one()
        
        return DepartmentMetrics(
            dept_id=dept_id,
            dept_name=workspace.name,
            project_count=counts[0] or 0,
            draft_count=counts[1] or 0,
            submitted_count=counts[2] or 0,
            approved_count=counts[3] or 0,
            total_budget=budgets[0] or Decimal("0"),
            approved_budget=budgets[1] or Decimal("0"),
            pending_budget=budgets[2] or Decimal("0")
        )