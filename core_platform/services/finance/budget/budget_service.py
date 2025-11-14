"""
Budget Service

Core service for budget management and calculations.
Handles budget overview, department budgets, and budget analytics.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import date, datetime, timedelta
from decimal import Decimal
import logging
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.exc import SQLAlchemyError

from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.entities.core.department import Department
from core_platform.entities.core.account import Account
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.constants.currency import CURRENCY_CONFIG
# Removed deprecated audit_decorator imports - use @audit_event from core_platform.services.audit if needed
from .fiscal_year_service import FiscalYearService
from .budget_calculator import BudgetCalculator

logger = logging.getLogger(__name__)


class BudgetService:
    """Service for managing budget operations."""

    def __init__(self, session: AsyncSession):
        """Initialize budget service."""
        self.session = session
        self.fiscal_year_service = FiscalYearService(session)
        self.calculator = BudgetCalculator()
        self._budget_repo = BudgetAllocationRepository(session)

    async def get_budget_overview(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        fiscal_year: Optional[str] = None,
        department: Optional[str] = None,
        budget_type: Optional[str] = None,
        project_id: Optional[UUID] = None,
        cost_center: Optional[str] = None,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get comprehensive budget overview.

        Returns budget summary with breakdown by status and categories.
        """
        try:
            # If no workspace_id provided, get the default workspace for the account
            if not workspace_id:
                from core_platform.entities.core.workspace import Workspace
                stmt = select(Workspace).where(
                    Workspace.account_id == account_id,
                    Workspace.is_active == True
                ).order_by(Workspace.created_at)
                result = await self.session.execute(stmt)
                workspace = result.scalar()
                if workspace:
                    workspace_id = workspace.id
                    logger.info(f"Using default workspace {workspace_id} for account {account_id}")
                else:
                    logger.warning(f"No workspace found for account {account_id}")
                    return ServiceResult.error_result(
                        message="No workspace found for account",
                        errors=["NO_WORKSPACE"]
                    )

            # Get fiscal year details
            if not fiscal_year:
                fiscal_year_str = await self.fiscal_year_service.get_current_fiscal_year(account_id)
                # Convert string format "2025-2026" to integer 2025
                fiscal_year = int(fiscal_year_str.split('-')[0]) if fiscal_year_str else None

            fy_details = await self.fiscal_year_service.get_fiscal_year_details(
                account_id, fiscal_year
            )

            # Get currency configuration from account
            stmt = select(Account).where(Account.id == account_id)
            result = await self.session.execute(stmt)
            account = result.scalar_one_or_none()
            currency_code = account.currency if account and account.currency else "INR"
            currency = CURRENCY_CONFIG.get(currency_code, CURRENCY_CONFIG["INR"])

            # Calculate budget figures
            budget_data = await self._calculate_budget_overview(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                fy_details=fy_details,
                department=department,
                budget_type=budget_type,
                project_id=project_id,
                cost_center=cost_center
            )

            # Get department breakdown
            departments = await self._get_department_breakdown(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                budget_type=budget_type
            )

            # Prepare response
            overview = {
                "currency": currency,
                "budget": {
                    "total_budget": budget_data["total_budget"],
                    "allocated_budget": budget_data["allocated_budget"],
                    "available_budget": budget_data["available_budget"],
                    "fiscal_year": fiscal_year,
                    "start_date": fy_details["start_date"].isoformat(),
                    "end_date": fy_details["end_date"].isoformat()
                },
                "breakdown": budget_data["breakdown"],
                "categories": budget_data["categories"],
                "departments": departments,
                "metadata": {
                    "last_updated": datetime.utcnow().isoformat() + "Z",
                    "calculation_method": "fiscal_year_based",
                    "includes_commitments": True
                }
            }

            return ServiceResult.success_result(
                message="Budget overview retrieved successfully",
                data=overview
            )

        except SQLAlchemyError as e:
            logger.error(f"Database error in get_budget_overview: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Database error while retrieving budget overview",
                errors=["DB_ERROR", str(e)]
            )
        except ValueError as e:
            logger.warning(f"Validation error in get_budget_overview: {str(e)}")
            return ServiceResult.error_result(
                message="Invalid input parameters",
                errors=["VALIDATION_ERROR", str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in get_budget_overview: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get budget overview",
                errors=["UNEXPECTED_ERROR", str(e)]
            )

    async def get_department_budgets(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        fiscal_year: Optional[str] = None,
        budget_type: Optional[str] = None,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get budget breakdown by departments.
        """
        try:
            # If no workspace_id provided, get the default workspace for the account
            if not workspace_id:
                from core_platform.entities.core.workspace import Workspace
                stmt = select(Workspace).where(
                    Workspace.account_id == account_id,
                    Workspace.is_active == True
                ).order_by(Workspace.created_at)
                result = await self.session.execute(stmt)
                workspace = result.scalar()
                if workspace:
                    workspace_id = workspace.id
                    logger.info(f"Using default workspace {workspace_id} for account {account_id}")
                else:
                    logger.warning(f"No workspace found for account {account_id}")
                    return ServiceResult.error_result(
                        message="No workspace found for account",
                        errors=["NO_WORKSPACE"]
                    )

            logger.info(f"Getting department budgets for account {account_id}, workspace {workspace_id}")

            if not fiscal_year:
                fiscal_year_str = await self.fiscal_year_service.get_current_fiscal_year(account_id)
                # Convert string format "2025-2026" to integer 2025
                fiscal_year = int(fiscal_year_str.split('-')[0]) if fiscal_year_str else None
                logger.debug(f"Using current fiscal year: {fiscal_year}")

            # Get all departments
            stmt = select(Department).where(
                Department.account_id == account_id,
                Department.is_active == True
            )
            result = await self.session.execute(stmt)
            departments = result.scalars().all()

            department_budgets = []
            total_budget = 0
            total_allocated = 0
            total_available = 0

            for dept in departments:
                dept_budget = await self._calculate_department_budget(
                    department=dept,
                    fiscal_year=fiscal_year,
                    budget_type=budget_type
                )
                department_budgets.append(dept_budget)

                total_budget += dept_budget["total_budget"]
                total_allocated += dept_budget["allocated_budget"]
                total_available += dept_budget["available_budget"]

            response = {
                "departments": department_budgets,
                "summary": {
                    "total_budget": total_budget,
                    "total_allocated": total_allocated,
                    "total_available": total_available
                }
            }

            return ServiceResult.success_result(
                message="Department budgets retrieved successfully",
                data=response
            )

        except SQLAlchemyError as e:
            logger.error(f"Database error in get_department_budgets: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Database error while retrieving department budgets",
                errors=["DB_ERROR", str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in get_department_budgets: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get department budgets",
                errors=["UNEXPECTED_ERROR", str(e)]
            )

    async def get_department_budget_details(
        self,
        department_id: UUID,
        account_id: UUID,
        fiscal_year: Optional[str] = None,
        include_cost_centers: bool = True,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get detailed budget information for a specific department.
        """
        try:
            # Get department
            stmt = select(Department).where(
                Department.id == department_id,
                Department.account_id == account_id
            )
            result = await self.session.execute(stmt)
            department = result.scalar_one_or_none()

            if not department:
                return ServiceResult.not_found_result(
                    message="Department not found"
                )

            if not fiscal_year:
                fiscal_year_str = await self.fiscal_year_service.get_current_fiscal_year(account_id)
                # Convert string format "2025-2026" to integer 2025
                fiscal_year = int(fiscal_year_str.split('-')[0]) if fiscal_year_str else None

            # Calculate detailed budget
            budget_details = await self._calculate_department_budget(
                department=department,
                fiscal_year=fiscal_year,
                budget_type="all",
                include_details=True
            )

            if include_cost_centers:
                budget_details["cost_centers"] = await self._get_cost_center_breakdown(
                    department_id=department_id,
                    fiscal_year=fiscal_year
                )

            return ServiceResult.success_result(
                message="Department budget details retrieved successfully",
                data=budget_details
            )

        except SQLAlchemyError as e:
            logger.error(f"Database error in get_department_budget_details for dept {department_id}: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Database error while retrieving department budget details",
                errors=["DB_ERROR", str(e)]
            )
        except Exception as e:
            logger.error(f"Unexpected error in get_department_budget_details for dept {department_id}: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get department budget details",
                errors=["UNEXPECTED_ERROR", str(e)]
            )

    async def get_budget_trends(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        period: str = "monthly",
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        department: Optional[str] = None,
        budget_type: Optional[str] = None,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get budget trends and historical data.
        """
        try:
            # If no workspace_id provided, get the default workspace for the account
            if not workspace_id:
                from core_platform.entities.core.workspace import Workspace
                stmt = select(Workspace).where(
                    Workspace.account_id == account_id,
                    Workspace.is_active == True
                ).order_by(Workspace.created_at)
                result = await self.session.execute(stmt)
                workspace = result.scalar()
                if workspace:
                    workspace_id = workspace.id
                    logger.info(f"Using default workspace {workspace_id} for account {account_id}")
                else:
                    logger.warning(f"No workspace found for account {account_id}")
                    return ServiceResult.error_result(
                        message="No workspace found for account",
                        errors=["NO_WORKSPACE"]
                    )

            logger.info(f"Getting budget trends for account {account_id}, period: {period}")

            # Validate period
            valid_periods = ["monthly", "quarterly", "yearly"]
            if period not in valid_periods:
                raise ValueError(f"Invalid period: {period}. Must be one of {valid_periods}")

            # Default date range if not provided
            if not end_date:
                end_date = date.today()
            if not start_date:
                if period == "monthly":
                    start_date = end_date - timedelta(days=365)
                elif period == "quarterly":
                    start_date = end_date - timedelta(days=365 * 2)
                else:  # yearly
                    start_date = end_date - timedelta(days=365 * 5)

            logger.debug(f"Trend analysis range: {start_date} to {end_date}")

            # Get trend data
            trends = await self._calculate_budget_trends(
                account_id=account_id,
                workspace_id=workspace_id,
                period=period,
                start_date=start_date,
                end_date=end_date,
                department=department,
                budget_type=budget_type
            )

            return ServiceResult.success_result(
                message="Budget trends retrieved successfully",
                data=trends
            )

        except Exception as e:
            return ServiceResult.error_result(
                message=f"Failed to get budget trends: {str(e)}",
                errors=[str(e)]
            )

    async def get_budget_forecast(
        self,
        account_id: UUID,
        workspace_id: UUID,
        months_ahead: int = 3,
        department: Optional[str] = None,
        budget_type: Optional[str] = None,
        user_id: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get budget forecast based on current spending patterns.
        """
        try:
            # Get historical data for forecasting
            historical_data = await self._get_historical_spending(
                account_id=account_id,
                workspace_id=workspace_id,
                months_back=6,
                department=department,
                budget_type=budget_type
            )

            # Calculate forecast
            forecast = self.calculator.calculate_forecast(
                historical_data=historical_data,
                months_ahead=months_ahead
            )

            # Get recommendations
            recommendations = self._generate_budget_recommendations(
                forecast=forecast,
                current_utilization=historical_data.get("current_utilization", 0)
            )

            response = {
                "forecast": forecast,
                "recommendations": recommendations,
                "confidence_level": self._calculate_forecast_confidence(historical_data),
                "generated_at": datetime.utcnow().isoformat() + "Z"
            }

            return ServiceResult.success_result(
                message="Budget forecast generated successfully",
                data=response
            )

        except Exception as e:
            return ServiceResult.error_result(
                message=f"Failed to generate budget forecast: {str(e)}",
                errors=[str(e)]
            )

    # Private helper methods

    async def _calculate_budget_overview(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        fy_details: Dict,
        department: Optional[str] = None,
        budget_type: Optional[str] = None,
        project_id: Optional[UUID] = None,
        cost_center: Optional[str] = None
    ) -> Dict[str, Any]:
        """Calculate budget overview with breakdown using real budget allocation data."""

        # Get total budget from budget allocations
        budget_summary = await self._budget_repo.get_total_budget(
            account_id=account_id,
            workspace_id=workspace_id,
            fiscal_year=fiscal_year,
            budget_type=budget_type
        )

        # If no budget allocations exist, create default ones
        if budget_summary['total_budget'] == 0:
            await self._budget_repo.create_default_allocations(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                total_budget=Decimal("50000000"),  # 50M default
                created_by=None  # System created
            )

            # Refresh budget summary
            budget_summary = await self._budget_repo.get_total_budget(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                budget_type=budget_type
            )

        # Build query for actual proposal spending
        query = select(
            CapExProposal.status,
            func.sum(CapExProposal.amount).label('total_amount'),
            func.count(CapExProposal.id).label('count')
        ).where(
            CapExProposal.account_id == account_id,
            CapExProposal.workspace_id == workspace_id,
            CapExProposal.created_at >= fy_details["start_date"],
            CapExProposal.created_at <= fy_details["end_date"]
        )

        # Apply filters
        if department:
            query = query.where(CapExProposal.department_name == department)

        if project_id:
            query = query.where(CapExProposal.project_id == project_id)

        if cost_center:
            query = query.where(CapExProposal.cost_center == cost_center)

        query = query.group_by(CapExProposal.status)

        result = await self.session.execute(query)
        status_breakdown = result.all()

        # Process breakdown
        breakdown = {
            "approved": {"amount": 0, "count": 0, "percentage": 0},
            "pending": {"amount": 0, "count": 0, "percentage": 0},
            "rejected": {"amount": 0, "count": 0, "percentage": 0},
            "on_hold": {"amount": 0, "count": 0, "percentage": 0},
            "draft": {"amount": 0, "count": 0, "percentage": 0}
        }

        total_proposals_amount = 0
        for row in status_breakdown:
            status = row.status
            amount = float(row.total_amount or 0)
            count = row.count or 0

            if status == "approved":
                breakdown["approved"]["amount"] = amount
                breakdown["approved"]["count"] = count
            elif status in ["pending_approval", "submitted"]:
                breakdown["pending"]["amount"] = amount
                breakdown["pending"]["count"] = count
            elif status == "rejected":
                breakdown["rejected"]["amount"] = amount
                breakdown["rejected"]["count"] = count
            elif status == "on_hold":
                breakdown["on_hold"]["amount"] = amount
                breakdown["on_hold"]["count"] = count
            elif status == "draft":
                breakdown["draft"]["amount"] = amount
                breakdown["draft"]["count"] = count

            # Count all amounts for percentage calculation
            if status in ["approved", "pending_approval", "submitted", "on_hold"]:
                total_proposals_amount += amount

        # Calculate percentages based on total budget
        total_budget = budget_summary['total_budget']
        for key in breakdown:
            if total_budget > 0:
                breakdown[key]["percentage"] = round(
                    (breakdown[key]["amount"] / total_budget) * 100, 2
                )

        # Calculate categories based on budget allocations
        allocated_amount = budget_summary['allocated_amount']
        available_amount = budget_summary['available_budget']

        categories = {
            "allocated": {
                "amount": allocated_amount,
                "percentage": round((allocated_amount / total_budget * 100), 2) if total_budget > 0 else 0
            },
            "available": {
                "amount": available_amount,
                "percentage": round((available_amount / total_budget * 100), 2) if total_budget > 0 else 0
            }
        }

        return {
            "total_budget": total_budget,
            "allocated_budget": budget_summary['allocated_amount'],
            "committed_budget": budget_summary['committed_amount'],
            "spent_budget": budget_summary['spent_amount'],
            "available_budget": available_amount,
            "breakdown": breakdown,
            "categories": categories
        }

    async def _get_department_breakdown(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        budget_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get budget breakdown by departments using real budget allocation data."""

        # Get department allocations from budget allocation table
        departments = await self._budget_repo.get_department_allocations(
            account_id=account_id,
            workspace_id=workspace_id,
            fiscal_year=fiscal_year
        )

        return departments

    async def create_budget_allocation(
        self,
        account_id: UUID,
        workspace_id: UUID,
        fiscal_year: int,
        department_id: Optional[UUID],
        category: str,
        total_budget: Decimal,
        budget_type: str = "capex",
        description: Optional[str] = None,
        created_by: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Create a new budget allocation."""

        try:
            # Check if allocation already exists
            existing = await self._budget_repo.get_by_fiscal_year(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                department_id=department_id,
                budget_type=budget_type
            )

            # Check for duplicate
            duplicate = next((
                a for a in existing
                if a.category == category and a.department_id == department_id
            ), None)

            if duplicate:
                return ServiceResult.error_result(
                    "Budget allocation already exists for this department and category"
                )

            # Create new allocation
            allocation = BudgetAllocation(
                account_id=account_id,
                workspace_id=workspace_id,
                fiscal_year=fiscal_year,
                department_id=department_id,
                category=category,
                budget_type=budget_type,
                total_budget=total_budget,
                description=description,
                created_by=created_by,
                updated_by=created_by
            )

            self.session.add(allocation)
            await self.session.commit()

            return ServiceResult.success({
                "id": str(allocation.id),
                "fiscal_year": allocation.fiscal_year,
                "category": allocation.category,
                "total_budget": float(allocation.total_budget),
                "available_budget": float(allocation.available_budget)
            })

        except Exception as e:
            await self.session.rollback()
            return ServiceResult.error_result(f"Failed to create budget allocation: {str(e)}")

    async def update_budget_allocation(
        self,
        allocation_id: UUID,
        account_id: UUID,
        total_budget: Optional[Decimal] = None,
        description: Optional[str] = None,
        is_locked: Optional[bool] = None,
        updated_by: Optional[UUID] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """Update an existing budget allocation."""

        try:
            allocation = await self._budget_repo.get_by_id(allocation_id)

            if not allocation or allocation.account_id != account_id:
                return ServiceResult.not_found_result("Budget allocation not found")

            if allocation.is_locked and is_locked is not False:
                return ServiceResult.error_result("Cannot modify locked budget allocation")

            # Update fields
            if total_budget is not None:
                if total_budget < allocation.committed_amount:
                    return ServiceResult.error_result(
                        f"Cannot set budget below committed amount: {allocation.committed_amount}"
                    )
                allocation.total_budget = total_budget

            if description is not None:
                allocation.description = description

            if is_locked is not None:
                allocation.is_locked = is_locked

            if updated_by is not None:
                allocation.updated_by = updated_by

            await self.session.commit()

            return ServiceResult.success({
                "id": str(allocation.id),
                "total_budget": float(allocation.total_budget),
                "committed_budget": float(allocation.committed_amount),
                "available_budget": float(allocation.available_budget),
                "is_locked": allocation.is_locked
            })

        except Exception as e:
            await self.session.rollback()
            return ServiceResult.error_result(f"Failed to update budget allocation: {str(e)}")

    async def check_budget_availability(
        self,
        account_id: UUID,
        workspace_id: UUID,
        department_id: UUID,
        fiscal_year: int,
        category: str,
        amount: Decimal
    ) -> ServiceResult[Dict[str, Any]]:
        """Check if budget is available for a proposal."""

        try:
            available, message = await self._budget_repo.check_budget_availability(
                account_id=account_id,
                workspace_id=workspace_id,
                department_id=department_id,
                fiscal_year=fiscal_year,
                category=category,
                amount=amount
            )

            result = {
                "available": available,
                "message": message,
                "amount_requested": float(amount)
            }

            if available:
                return ServiceResult.success(result)
            else:
                return ServiceResult.error_result(message, data=result)

        except Exception as e:
            return ServiceResult.error_result(f"Failed to check budget availability: {str(e)}")

    async def get_budget_allocation(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        fiscal_year: Optional[int] = None,
        aop_project_id: Optional[UUID] = None,
        category: Optional[str] = None,
        budget_type: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get budget allocation matching the given filters.

        Handles duplicate allocations gracefully by returning the first match.
        This is the proper way to access budget allocations instead of direct repository queries.

        Args:
            account_id: Account ID (required)
            workspace_id: Workspace ID (optional)
            department_id: Department ID (optional)
            fiscal_year: Fiscal year (optional)
            aop_project_id: AOP Project ID (optional)
            category: Budget category (optional)
            budget_type: Budget type like 'capex', 'opex' (optional)

        Returns:
            ServiceResult with budget allocation data or error
        """
        try:
            # Build filter kwargs
            filter_kwargs = {"account_id": account_id, "is_active": True}

            if workspace_id is not None:
                filter_kwargs["workspace_id"] = workspace_id
            if department_id is not None:
                filter_kwargs["department_id"] = department_id
            if fiscal_year is not None:
                filter_kwargs["fiscal_year"] = fiscal_year
            if aop_project_id is not None:
                filter_kwargs["aop_project_id"] = aop_project_id
            if category is not None:
                filter_kwargs["category"] = category
            if budget_type is not None:
                filter_kwargs["budget_type"] = budget_type

            # Try to find single allocation
            try:
                allocation = await self._budget_repo.find_one(**filter_kwargs)
            except Exception as exc:
                logger.warning(
                    f"⚠️ Multiple budget allocations found, using first one. Error: {exc}",
                    extra={"filters": {k: str(v) for k, v in filter_kwargs.items()}}
                )
                # If multiple found, query directly to get the first one
                stmt = select(BudgetAllocation).filter_by(**filter_kwargs).limit(1)
                result = await self._budget_repo.session.execute(stmt)
                allocation = result.scalar_one_or_none()

            if not allocation:
                return ServiceResult.not_found_result(
                    message="Budget allocation not found",
                    data={"filters": {k: str(v) for k, v in filter_kwargs.items()}}
                )

            # Return allocation data
            return ServiceResult.success_result(
                message="Budget allocation retrieved successfully",
                data={
                    "id": str(allocation.id),
                    "account_id": str(allocation.account_id),
                    "workspace_id": str(allocation.workspace_id) if allocation.workspace_id else None,
                    "department_id": str(allocation.department_id) if allocation.department_id else None,
                    "fiscal_year": allocation.fiscal_year,
                    "category": allocation.category,
                    "budget_type": allocation.budget_type,
                    "total_budget": float(allocation.total_budget),
                    "allocated_amount": float(allocation.allocated_amount or 0),
                    "committed_amount": float(allocation.committed_amount or 0),
                    "spent_amount": float(allocation.spent_amount or 0),
                    "available_budget": float(allocation.available_budget),
                    "is_locked": allocation.is_locked,
                    "aop_project_id": str(allocation.aop_project_id) if allocation.aop_project_id else None
                }
            )

        except Exception as e:
            logger.error(f"Failed to get budget allocation: {str(e)}", exc_info=True)
            return ServiceResult.error_result(
                message=f"Failed to get budget allocation: {str(e)}",
                errors=["UNEXPECTED_ERROR", str(e)]
            )

    async def allocate_budget(
        self,
        account_id: UUID,
        workspace_id: UUID,
        department_id: UUID,
        fiscal_year: int,
        category: str,
        amount: Decimal,
        operation: str = "commit"  # commit, spend, uncommit, unspend
    ) -> ServiceResult[Dict[str, Any]]:
        """Allocate budget (commit or spend)."""

        try:
            if operation == "commit":
                success = await self._budget_repo.update_committed_amount(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    department_id=department_id,
                    fiscal_year=fiscal_year,
                    category=category,
                    amount=amount,
                    operation="add"
                )
            elif operation == "spend":
                success = await self._budget_repo.update_spent_amount(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    department_id=department_id,
                    fiscal_year=fiscal_year,
                    category=category,
                    amount=amount,
                    operation="add"
                )
            elif operation == "uncommit":
                success = await self._budget_repo.update_committed_amount(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    department_id=department_id,
                    fiscal_year=fiscal_year,
                    category=category,
                    amount=amount,
                    operation="subtract"
                )
            elif operation == "unspend":
                success = await self._budget_repo.update_spent_amount(
                    account_id=account_id,
                    workspace_id=workspace_id,
                    department_id=department_id,
                    fiscal_year=fiscal_year,
                    category=category,
                    amount=amount,
                    operation="subtract"
                )
            else:
                return ServiceResult.error_result("Invalid operation. Use: commit, spend, uncommit, unspend")

            if success:
                return ServiceResult.success({
                    "operation": operation,
                    "amount": float(amount),
                    "message": f"Budget {operation} successful"
                })
            else:
                return ServiceResult.error_result("Budget allocation not found or locked")

        except Exception as e:
            return ServiceResult.error_result(f"Failed to allocate budget: {str(e)}")

    async def _get_all_child_department_ids(
        self,
        department_id: UUID,
        account_id: UUID
    ) -> List[UUID]:
        """
        Get all child department IDs recursively for hierarchy rollup.

        Args:
            department_id: Parent department ID
            account_id: Account ID for filtering

        Returns:
            List of all child department IDs (including the parent department itself)
        """
        department_ids = [department_id]

        # Get direct children
        stmt = select(Department).where(
            Department.parent_id == department_id,
            Department.account_id == account_id,
            Department.is_active == True
        )
        result = await self.session.execute(stmt)
        children = result.scalars().all()

        # Recursively get all descendants
        for child in children:
            child_ids = await self._get_all_child_department_ids(child.id, account_id)
            department_ids.extend(child_ids)

        return department_ids

    async def _calculate_department_budget(
        self,
        department: Department,
        fiscal_year: int,
        budget_type: Optional[str] = None,
        include_details: bool = False,
        include_children: bool = True
    ) -> Dict[str, Any]:
        """
        Calculate budget for a specific department using REAL data from BudgetAllocation table.
        Supports department hierarchy rollup - parent departments include child department budgets.

        Args:
            department: Department entity
            fiscal_year: Fiscal year (integer)
            budget_type: Optional filter by budget type (capex, opex)
            include_details: Whether to include detailed breakdown
            include_children: Whether to include child department budgets in rollup (default: True)

        Returns:
            Dictionary with budget calculations including child departments if applicable
        """

        # Get all department IDs (including children for hierarchy rollup)
        if include_children:
            department_ids = await self._get_all_child_department_ids(
                department.id,
                department.account_id
            )
        else:
            department_ids = [department.id]

        # Get actual budget allocations for this department (and children) from BudgetAllocation table
        stmt = select(BudgetAllocation).where(
            BudgetAllocation.department_id.in_(department_ids),
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.is_active == True
        )

        if budget_type and budget_type != "all":
            stmt = stmt.where(BudgetAllocation.budget_type == budget_type)

        result = await self.session.execute(stmt)
        allocations = result.scalars().all()

        # Aggregate all allocations for this department
        total_budget = sum(Decimal(str(alloc.total_budget or 0)) for alloc in allocations)
        allocated_budget = sum(Decimal(str(alloc.allocated_amount or 0)) for alloc in allocations)
        committed_budget = sum(Decimal(str(alloc.committed_amount or 0)) for alloc in allocations)
        spent_budget = sum(Decimal(str(alloc.spent_amount or 0)) for alloc in allocations)

        # Calculate available budget
        available_budget = total_budget - allocated_budget

        # Calculate utilization percentage
        budget_utilization = round(
            (float(spent_budget) / float(total_budget) * 100) if total_budget > 0 else 0,
            2
        )

        budget_data = {
            "id": str(department.id),
            "name": department.name,
            "code": department.code,
            "total_budget": float(total_budget),
            "allocated_budget": float(allocated_budget),
            "committed_budget": float(committed_budget),
            "spent_budget": float(spent_budget),
            "available_budget": float(available_budget),
            "budget_utilization_percentage": budget_utilization,
            "allocation_count": len(allocations),
            "includes_children": include_children and len(department_ids) > 1,
            "child_department_count": len(department_ids) - 1 if include_children else 0
        }

        if include_details:
            # Add detailed breakdown by category and budget type
            categories = {}
            budget_types = {}

            for alloc in allocations:
                # Group by category
                cat = alloc.category or "Uncategorized"
                if cat not in categories:
                    categories[cat] = {
                        "total_budget": 0,
                        "allocated": 0,
                        "committed": 0,
                        "spent": 0,
                        "available": 0
                    }

                categories[cat]["total_budget"] += float(alloc.total_budget or 0)
                categories[cat]["allocated"] += float(alloc.allocated_amount or 0)
                categories[cat]["committed"] += float(alloc.committed_amount or 0)
                categories[cat]["spent"] += float(alloc.spent_amount or 0)
                categories[cat]["available"] += float((alloc.total_budget or 0) - (alloc.allocated_amount or 0))

                # Group by budget type
                btype = alloc.budget_type or "unspecified"
                if btype not in budget_types:
                    budget_types[btype] = {
                        "total_budget": 0,
                        "allocated": 0,
                        "committed": 0,
                        "spent": 0
                    }

                budget_types[btype]["total_budget"] += float(alloc.total_budget or 0)
                budget_types[btype]["allocated"] += float(alloc.allocated_amount or 0)
                budget_types[btype]["committed"] += float(alloc.committed_amount or 0)
                budget_types[btype]["spent"] += float(alloc.spent_amount or 0)

            budget_data["details"] = {
                "last_updated": datetime.utcnow().isoformat() + "Z",
                "fiscal_year": fiscal_year,
                "budget_type": budget_type or "all",
                "by_category": categories,
                "by_budget_type": budget_types
            }

        return budget_data

    async def _get_cost_center_breakdown(
        self,
        department_id: UUID,
        fiscal_year: int
    ) -> List[Dict[str, Any]]:
        """
        Get cost center breakdown for a department using REAL data from BudgetAllocation.

        Groups budget allocations by cost_center field and aggregates totals.

        Args:
            department_id: Department ID
            fiscal_year: Fiscal year

        Returns:
            List of cost center budget breakdowns
        """

        # Get all budget allocations for this department with cost center specified
        stmt = select(BudgetAllocation).where(
            BudgetAllocation.department_id == department_id,
            BudgetAllocation.fiscal_year == fiscal_year,
            BudgetAllocation.is_active == True,
            BudgetAllocation.cost_center.isnot(None)  # Only allocations with cost center
        )

        result = await self.session.execute(stmt)
        allocations = result.scalars().all()

        # Group by cost center
        cost_centers = {}

        for alloc in allocations:
            cc_code = alloc.cost_center
            if not cc_code:
                continue

            if cc_code not in cost_centers:
                cost_centers[cc_code] = {
                    "code": cc_code,
                    "name": cc_code,  # Using code as name until we have CostCenter entity
                    "total_budget": 0,
                    "allocated": 0,
                    "committed": 0,
                    "spent": 0,
                    "available": 0,
                    "utilization_percentage": 0
                }

            cost_centers[cc_code]["total_budget"] += float(alloc.total_budget or 0)
            cost_centers[cc_code]["allocated"] += float(alloc.allocated_amount or 0)
            cost_centers[cc_code]["committed"] += float(alloc.committed_amount or 0)
            cost_centers[cc_code]["spent"] += float(alloc.spent_amount or 0)

        # Calculate available and utilization for each cost center
        for cc_code, cc_data in cost_centers.items():
            cc_data["available"] = cc_data["total_budget"] - cc_data["allocated"]
            if cc_data["total_budget"] > 0:
                cc_data["utilization_percentage"] = round(
                    (cc_data["spent"] / cc_data["total_budget"]) * 100,
                    2
                )

        # Convert to list and sort by total budget descending
        cost_center_list = sorted(
            cost_centers.values(),
            key=lambda x: x["total_budget"],
            reverse=True
        )

        # If no cost centers found, return empty list (not mock data)
        return cost_center_list

    async def _calculate_budget_trends(
        self,
        account_id: UUID,
        workspace_id: UUID,
        period: str,
        start_date: date,
        end_date: date,
        department: Optional[str] = None,
        budget_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Calculate budget trends over time using REAL historical data from proposals.

        Analyzes actual spending from CapExProposal table grouped by time period.

        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            period: Time period (monthly, quarterly, yearly)
            start_date: Start date
            end_date: End date
            department: Optional department filter
            budget_type: Optional budget type filter

        Returns:
            Dictionary with trend data and summary statistics
        """
        from dateutil.relativedelta import relativedelta
        from sqlalchemy import extract

        data_points = []
        current = start_date

        # Generate date ranges based on period
        while current <= end_date:
            if period == "monthly":
                period_start = current
                period_end = current + relativedelta(months=1) - relativedelta(days=1)
                next_current = current + relativedelta(months=1)
            elif period == "quarterly":
                period_start = current
                period_end = current + relativedelta(months=3) - relativedelta(days=1)
                next_current = current + relativedelta(months=3)
            else:  # yearly
                period_start = current
                period_end = current + relativedelta(years=1) - relativedelta(days=1)
                next_current = current + relativedelta(years=1)

            # Ensure we don't go beyond end_date
            if period_end > end_date:
                period_end = end_date

            # Query actual budget allocations for this period
            budget_stmt = select(
                func.sum(BudgetAllocation.total_budget).label('total_budget'),
                func.sum(BudgetAllocation.spent_amount).label('spent')
            ).where(
                BudgetAllocation.account_id == account_id,
                BudgetAllocation.is_active == True
            )

            if department:
                # Join with Department to filter by name
                budget_stmt = budget_stmt.join(Department).where(Department.name == department)

            if budget_type and budget_type != "all":
                budget_stmt = budget_stmt.where(BudgetAllocation.budget_type == budget_type)

            budget_result = await self.session.execute(budget_stmt)
            budget_row = budget_result.first()

            total_budget = float(budget_row.total_budget or 0) if budget_row else 0
            spent_budget = float(budget_row.spent or 0) if budget_row else 0

            # Query approved/spent proposals in this period
            proposal_stmt = select(
                func.sum(CapExProposal.amount).label('period_spend')
            ).where(
                CapExProposal.account_id == account_id,
                CapExProposal.approved_at >= period_start,
                CapExProposal.approved_at <= period_end,
                CapExProposal.status == "APPROVED"
            )

            if department:
                proposal_stmt = proposal_stmt.where(CapExProposal.department_name == department)

            proposal_result = await self.session.execute(proposal_stmt)
            period_spend = float(proposal_result.scalar() or 0)

            utilization = round((spent_budget / total_budget * 100) if total_budget > 0 else 0, 2)

            data_points.append({
                "date": period_start.isoformat(),
                "period_start": period_start.isoformat(),
                "period_end": period_end.isoformat(),
                "total_budget": total_budget,
                "spent_budget": spent_budget,
                "period_spend": period_spend,
                "utilization_percentage": utilization
            })

            current = next_current

        # Calculate summary statistics from real data
        utilizations = [dp["utilization_percentage"] for dp in data_points if dp["utilization_percentage"] > 0]

        if utilizations:
            avg_util = round(sum(utilizations) / len(utilizations), 2)
            peak_util = round(max(utilizations), 2)
            lowest_util = round(min(utilizations), 2)

            # Determine trend direction
            if len(utilizations) >= 2:
                first_half_avg = sum(utilizations[:len(utilizations)//2]) / (len(utilizations)//2)
                second_half_avg = sum(utilizations[len(utilizations)//2:]) / (len(utilizations) - len(utilizations)//2)
                trend = "increasing" if second_half_avg > first_half_avg else "decreasing"
            else:
                trend = "stable"
        else:
            avg_util = 0
            peak_util = 0
            lowest_util = 0
            trend = "no_data"

        return {
            "period": period,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "data_points": data_points,
            "summary": {
                "average_utilization": avg_util,
                "peak_utilization": peak_util,
                "lowest_utilization": lowest_util,
                "trend_direction": trend,
                "total_data_points": len(data_points),
                "data_points_with_spending": len([dp for dp in data_points if dp["spent_budget"] > 0])
            }
        }

    async def _get_historical_spending(
        self,
        account_id: UUID,
        workspace_id: UUID,
        months_back: int,
        department: Optional[str] = None,
        budget_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get historical spending data for forecasting using REAL proposal data.

        Analyzes actual spending patterns from approved proposals.

        Args:
            account_id: Account ID
            workspace_id: Workspace ID
            months_back: Number of months to look back
            department: Optional department filter
            budget_type: Optional budget type filter

        Returns:
            Dictionary with historical spending metrics
        """
        from datetime import datetime, timezone
        from dateutil.relativedelta import relativedelta

        # Calculate date range
        end_date = datetime.now(timezone.utc)
        start_date = end_date - relativedelta(months=months_back)

        # Query approved proposals in the historical period
        stmt = select(
            func.count(CapExProposal.id).label('proposal_count'),
            func.sum(CapExProposal.amount).label('total_spent'),
            func.avg(CapExProposal.amount).label('avg_amount'),
            func.extract('month', CapExProposal.approved_at).label('month'),
            func.extract('year', CapExProposal.approved_at).label('year')
        ).where(
            CapExProposal.account_id == account_id,
            CapExProposal.status == "APPROVED",
            CapExProposal.approved_at >= start_date,
            CapExProposal.approved_at <= end_date
        )

        if department:
            stmt = stmt.where(CapExProposal.department_name == department)

        # Group by month and year
        stmt = stmt.group_by(
            func.extract('year', CapExProposal.approved_at),
            func.extract('month', CapExProposal.approved_at)
        )

        result = await self.session.execute(stmt)
        monthly_data = result.fetchall()

        # Calculate metrics
        if monthly_data:
            monthly_spends = [float(row.total_spent or 0) for row in monthly_data]
            avg_monthly_spend = sum(monthly_spends) / len(monthly_spends) if monthly_spends else 0

            # Calculate growth rate (comparing first half vs second half)
            if len(monthly_spends) >= 2:
                mid_point = len(monthly_spends) // 2
                first_half_avg = sum(monthly_spends[:mid_point]) / mid_point
                second_half_avg = sum(monthly_spends[mid_point:]) / (len(monthly_spends) - mid_point)

                if first_half_avg > 0:
                    growth_rate = (second_half_avg - first_half_avg) / first_half_avg
                else:
                    growth_rate = 0
            else:
                growth_rate = 0

            # Determine spending pattern
            if abs(growth_rate) < 0.1:  # Less than 10% change
                spending_pattern = "stable"
            elif growth_rate > 0:
                spending_pattern = "increasing"
            else:
                spending_pattern = "decreasing"

            total_spent = sum(monthly_spends)
        else:
            avg_monthly_spend = 0
            growth_rate = 0
            spending_pattern = "no_data"
            total_spent = 0

        # Get current budget allocation to calculate utilization
        budget_stmt = select(
            func.sum(BudgetAllocation.total_budget).label('total_budget'),
            func.sum(BudgetAllocation.spent_amount).label('spent')
        ).where(
            BudgetAllocation.account_id == account_id,
            BudgetAllocation.is_active == True
        )

        if department:
            budget_stmt = budget_stmt.join(Department).where(Department.name == department)

        if budget_type and budget_type != "all":
            budget_stmt = budget_stmt.where(BudgetAllocation.budget_type == budget_type)

        budget_result = await self.session.execute(budget_stmt)
        budget_row = budget_result.first()

        total_budget = float(budget_row.total_budget or 0) if budget_row else 0
        spent_amount = float(budget_row.spent or 0) if budget_row else 0

        current_utilization = round(
            (spent_amount / total_budget * 100) if total_budget > 0 else 0,
            2
        )

        return {
            "months": months_back,
            "average_monthly_spend": round(avg_monthly_spend, 2),
            "growth_rate": round(growth_rate, 4),
            "current_utilization": current_utilization,
            "spending_pattern": spending_pattern,
            "total_historical_spend": round(total_spent, 2),
            "months_with_data": len(monthly_data),
            "total_budget": round(total_budget, 2),
            "spent_to_date": round(spent_amount, 2)
        }

    def _generate_budget_recommendations(
        self,
        forecast: Dict[str, Any],
        current_utilization: float
    ) -> List[Dict[str, Any]]:
        """Generate budget recommendations based on forecast."""

        recommendations = []

        if current_utilization > 80:
            recommendations.append({
                "type": "warning",
                "message": "Budget utilization is high. Consider requesting additional budget.",
                "priority": "high"
            })

        if forecast.get("projected_overrun", False):
            recommendations.append({
                "type": "alert",
                "message": "Projected to exceed budget based on current spending pattern.",
                "priority": "critical"
            })

        recommendations.append({
            "type": "info",
            "message": "Review unbudgeted items to optimize allocation.",
            "priority": "medium"
        })

        return recommendations

    def _calculate_forecast_confidence(self, historical_data: Dict[str, Any]) -> str:
        """Calculate confidence level of forecast."""

        months = historical_data.get("months", 0)
        if months >= 12:
            return "high"
        elif months >= 6:
            return "medium"
        else:
            return "low"
