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
from core_platform.entities.finance.budget_allocation import BudgetAllocation
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.utils.audit_decorator import audit_financial, audit_action
from .fiscal_year_service import FiscalYearService
from .currency_service import CurrencyService
from .budget_calculator import BudgetCalculator

logger = logging.getLogger(__name__)


class BudgetService:
    """Service for managing budget operations."""

    def __init__(self, session: AsyncSession):
        """Initialize budget service."""
        self.session = session
        self.fiscal_year_service = FiscalYearService(session)
        self.currency_service = CurrencyService(session)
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

            # Get currency configuration
            currency = await self.currency_service.get_account_currency(account_id)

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

    @audit_financial("CREATE_BUDGET_ALLOCATION", amount_param="total_budget")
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

    @audit_financial("UPDATE_BUDGET_ALLOCATION", amount_param="total_budget")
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

    @audit_financial("ALLOCATE_BUDGET", amount_param="amount")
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

    async def _calculate_department_budget(
        self,
        department: Department,
        fiscal_year: int,
        budget_type: Optional[str] = None,
        include_details: bool = False
    ) -> Dict[str, Any]:
        """Calculate budget for a specific department."""

        # Mock calculation - would use actual budget allocation tables
        total_budget = 15000000  # Would come from budget allocation

        # Get actual usage from proposals
        query = select(
            func.sum(CapExProposal.amount)
        ).where(
            CapExProposal.department_name == department.name,
            CapExProposal.status.in_(["approved", "pending_approval", "submitted"])
        )

        result = await self.session.execute(query)
        used_budget = float(result.scalar() or 0)

        budget_data = {
            "id": str(department.id),
            "name": department.name,
            "code": department.code,
            "total_budget": total_budget,
            "allocated_budget": used_budget * 1.2,  # Mock: 20% more than used
            "committed_budget": used_budget * 0.3,  # Mock: 30% of used is committed
            "spent_budget": used_budget * 0.7,  # Mock: 70% of used is spent
            "available_budget": total_budget - used_budget,
            "budget_utilization_percentage": round((used_budget / total_budget) * 100, 2) if total_budget > 0 else 0
        }

        if include_details:
            budget_data["details"] = {
                "last_updated": datetime.utcnow().isoformat() + "Z",
                "fiscal_year": fiscal_year,
                "budget_type": budget_type or "all"
            }

        return budget_data

    async def _get_cost_center_breakdown(
        self,
        department_id: UUID,
        fiscal_year: int
    ) -> List[Dict[str, Any]]:
        """Get cost center breakdown for a department."""

        # Mock data - would come from cost center configuration
        return [
            {
                "code": "CC-001",
                "name": "Infrastructure",
                "budget": 8000000,
                "used": 5000000,
                "available": 3000000
            },
            {
                "code": "CC-002",
                "name": "Software",
                "budget": 5000000,
                "used": 3000000,
                "available": 2000000
            },
            {
                "code": "CC-003",
                "name": "Training",
                "budget": 2000000,
                "used": 500000,
                "available": 1500000
            }
        ]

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
        """Calculate budget trends over time."""

        # Mock trend data - would be calculated from historical data
        trends = {
            "period": period,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "data_points": [],
            "summary": {
                "average_utilization": 65.5,
                "peak_utilization": 85.0,
                "lowest_utilization": 45.0,
                "trend_direction": "increasing"
            }
        }

        # Generate mock data points
        current = start_date
        while current <= end_date:
            trends["data_points"].append({
                "date": current.isoformat(),
                "total_budget": 50000000,
                "used_budget": 32500000,
                "utilization_percentage": 65.0
            })

            if period == "monthly":
                current = current.replace(month=current.month % 12 + 1)
            elif period == "quarterly":
                current = current.replace(month=(current.month + 2) % 12 + 1)
            else:  # yearly
                current = current.replace(year=current.year + 1)

        return trends

    async def _get_historical_spending(
        self,
        account_id: UUID,
        workspace_id: UUID,
        months_back: int,
        department: Optional[str] = None,
        budget_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """Get historical spending data for forecasting."""

        # Mock historical data
        return {
            "months": months_back,
            "average_monthly_spend": 4166667,  # 50M / 12
            "growth_rate": 0.05,  # 5% monthly growth
            "current_utilization": 65.0,
            "spending_pattern": "linear"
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
