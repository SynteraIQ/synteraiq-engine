import math
import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from api.entities.core.enums import ProjectType
from api.entities.assistants.capex import (
    AOPProject,
    ApprovalStatus,
    CapExApproval,
    CapExApprovalThreshold,
    CapExBudgetAllocation,
    CapExFinancialModel,
    CapExProject,
    CapExProposal,
    ProjectStatus,
    RiskLevel,
)

# WorkflowType
# WorkflowStatus
from api.entities.integrations.assistant import Assistant, AssistantType
# from api.entities.assistants.approval_workflow import ApprovalRequest  # No longer needed
from api.schemas.domains.capex.capex import (
    CapExApprovalThresholdCreate,
    CapExApprovalThresholdResponse,
    CapExBudgetAllocationCreate,
    CapExBudgetAllocationResponse,
    CapExFinancialModelCreate,
    CapExFinancialModelResponse,
    CapExProjectCreate,
    CapExProjectResponse,
    CapExProjectUpdate,
)


class CapExService:
    """Service class for CapEx project management and financial analysis"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # CapEx Project Management
    def create_capex_project(
        self,
        project_data: CapExProjectCreate,
        workflow_id: Optional[UUID] = None,
        created_by: Optional[UUID] = None,
    ) -> CapExProject:
        """Create a new CapEx project"""  # Create project
        db_project = CapExProject(
            id=uuid.uuid4(),
            account_id=project_data.account_id,
            organization_id=project_data.organization_id,
            # Note: CapExProject doesn't have workflow_id field
            # This might need to be added if workflow tracking is needed
            project_name=project_data.project_name,
            project_description=project_data.project_description,
            project_category=project_data.project_category,
            business_case=project_data.business_case,
            total_cost=project_data.total_cost,
            currency=project_data.currency,
            expected_roi=project_data.expected_roi,
            payback_period_months=project_data.payback_period_months,
            annual_savings=project_data.annual_savings,
            start_date=project_data.start_date,
            end_date=project_data.end_date,
            timeline_months=project_data.timeline_months,
            risk_level=project_data.risk_level,
            risk_assessment=project_data.risk_assessment,
            mitigation_strategy=project_data.mitigation_strategy,
            status=ProjectStatus.DRAFT,
            attachments=project_data.attachments,
            metadata=project_data.metadata,
            created_by=created_by,
        )

        self.db.add(db_project)
        self.db.commit()
        self.db.refresh(db_project)

        return db_project

    def get_capex_project_by_id(
        self, project_id: UUID, account_id: UUID, organization_id: UUID
    ) -> Optional[CapExProject]:
        """Get CapEx project by ID within account and organization scope"""
        return (
            self.db.query(CapExProject)
            .filter(
                and_(
                    CapExProject.id == project_id,
                    CapExProject.account_id == account_id,
                    CapExProject.organization_id == organization_id,
                )
            )
            .first()
        )

    def get_capex_projects(
        self,
        account_id: UUID,
        organization_id: UUID,
        category: Optional[ProjectType] = None,
        status: Optional[ProjectStatus] = None,
        min_amount: Optional[Decimal] = None,
        max_amount: Optional[Decimal] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[CapExProject]:
        """Get CapEx projects with optional filtering and pagination"""
        query = self.db.query(CapExProject).filter(
            and_(
                CapExProject.account_id == account_id,
                CapExProject.organization_id == organization_id,
            )
        )  # Apply filters
        if category:
            query = query.filter(CapExProject.project_category == category)

        if status:
            query = query.filter(CapExProject.status == status)

        if min_amount:
            query = query.filter(CapExProject.total_cost >= min_amount)

        if max_amount:
            query = query.filter(
                CapExProject.total_cost <= max_amount
            )  # Apply pagination
        query = query.order_by(CapExProject.created_at.desc())
        query = query.offset(skip).limit(limit)

        return query.all()

    def update_capex_project(
        self,
        project_id: UUID,
        account_id: UUID,
        organization_id: UUID,
        project_data: CapExProjectUpdate,
        updated_by: Optional[UUID] = None,
    ) -> Optional[CapExProject]:
        """Update an existing CapEx project"""
        db_project = self.get_capex_project_by_id(
            project_id, account_id, organization_id
        )

        if not db_project:
            return None  # Update fields
        update_data = project_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_project, field, value)  # Update timestamp
        db_project.updated_at = datetime.utcnow()

        self.db.commit()
        self.db.refresh(db_project)

        return db_project

    # Financial Analysis
    def calculate_financial_metrics(
        self, project_id: UUID, account_id: UUID, organization_id: UUID
    ) -> Dict[str, Any]:
        """Calculate NPV, IRR, and payback period for a project"""
        project = self.get_capex_project_by_id(project_id, account_id, organization_id)
        if not project:
            return {}  # Get financial model for the organization
        financial_model = (
            self.db.query(CapExFinancialModel)
            .filter(
                and_(
                    CapExFinancialModel.account_id == account_id,
                    CapExFinancialModel.organization_id == organization_id,
                )
            )
            .first()
        )

        if not financial_model:  # Use default values
            discount_rate = Decimal("0.10")  # 10%
            tax_rate = Decimal("0.25")  # 25%
            cash_flow_years = 5
        else:
            discount_rate = financial_model.discount_rate / Decimal("100")
            tax_rate = (
                financial_model.tax_rate / Decimal("100")
                if financial_model.tax_rate
                else Decimal("0.25")
            )
            cash_flow_years = financial_model.cash_flow_years

        # Calculate cash flows
        initial_investment = -project.total_cost
        annual_cash_flow = project.annual_savings or Decimal("0")

        # Calculate NPV
        npv = initial_investment
        for year in range(1, cash_flow_years + 1):
            cash_flow = annual_cash_flow * (1 - tax_rate)  # After-tax cash flow
            npv += cash_flow / ((1 + discount_rate) ** year)

        # Calculate IRR (simplified - using trial and error)
        irr = self._calculate_irr(initial_investment, annual_cash_flow, cash_flow_years)

        # Calculate payback period
        payback_period = self._calculate_payback_period(
            project.total_cost, annual_cash_flow
        )

        # Update project with calculated values
        project.npv = npv
        project.irr = irr
        project.payback_period = payback_period

        self.db.commit()

        return {
            "npv": float(npv),
            "irr": float(irr) if irr else None,
            "payback_period": float(payback_period) if payback_period else None,
            "discount_rate": float(discount_rate * 100),
            "cash_flow_years": cash_flow_years,
        }

    def _calculate_irr(
        self, initial_investment: Decimal, annual_cash_flow: Decimal, years: int
    ) -> Optional[Decimal]:
        """Calculate IRR using trial and error method"""
        if annual_cash_flow <= 0:
            return None

        # Simple IRR calculation (for demonstration)
        # In production, you'd use a more sophisticated method
        try:
            # Using the formula: IRR = (Annual Cash Flow / Initial Investment) ^ (1/years) - 1
            irr = (annual_cash_flow / abs(initial_investment)) ** (1 / years) - 1
            return irr * 100  # Convert to percentage
        except:
            return None

    def _calculate_payback_period(
        self, initial_investment: Decimal, annual_cash_flow: Decimal
    ) -> Optional[Decimal]:
        """Calculate payback period in years"""
        if annual_cash_flow <= 0:
            return None

        return initial_investment / annual_cash_flow

    # Budget Allocation Management
    def add_budget_allocation(
        self,
        allocation_data: CapExBudgetAllocationCreate,
        created_by: Optional[UUID] = None,
    ) -> CapExBudgetAllocation:
        """Add budget allocation to a project"""  # Validate project exists
        project = self.get_capex_project_by_id(
            allocation_data.project_id,
            allocation_data.account_id,
            allocation_data.organization_id,
        )
        if not project:
            raise ValueError("Project not found")  # Create budget allocation
        db_allocation = CapExBudgetAllocation(
            id=uuid.uuid4(),
            account_id=allocation_data.account_id,
            organization_id=allocation_data.organization_id,
            project_id=allocation_data.project_id,
            budget_category=allocation_data.budget_category,
            allocated_amount=allocation_data.allocated_amount,
            description=allocation_data.description,
            created_by=created_by,
        )

        self.db.add(db_allocation)
        self.db.commit()
        self.db.refresh(db_allocation)

        return db_allocation

    def get_project_budget_allocations(
        self, project_id: UUID, account_id: UUID, organization_id: UUID
    ) -> List[CapExBudgetAllocation]:
        """Get all budget allocations for a project"""
        return (
            self.db.query(CapExBudgetAllocation)
            .filter(
                and_(
                    CapExBudgetAllocation.project_id == project_id,
                    CapExBudgetAllocation.account_id == account_id,
                    CapExBudgetAllocation.organization_id == organization_id,
                )
            )
            .all()
        )

    # Approval Threshold Management
    def get_approval_threshold(
        self, amount: Decimal, account_id: UUID, organization_id: UUID
    ) -> Optional[CapExApprovalThreshold]:
        """Get the appropriate approval threshold for a given amount"""
        return (
            self.db.query(CapExApprovalThreshold)
            .filter(
                and_(
                    CapExApprovalThreshold.account_id == account_id,
                    CapExApprovalThreshold.organization_id == organization_id,
                    CapExApprovalThreshold.min_amount <= amount,
                    or_(
                        CapExApprovalThreshold.max_amount.is_(None),
                        CapExApprovalThreshold.max_amount >= amount,
                    ),
                )
            )
            .order_by(CapExApprovalThreshold.min_amount.desc())
            .first()
        )

    def create_approval_threshold(
        self,
        threshold_data: CapExApprovalThresholdCreate,
        created_by: Optional[UUID] = None,
    ) -> CapExApprovalThreshold:
        """Create a new approval threshold"""  # Check for overlapping thresholds
        existing_threshold = (
            self.db.query(CapExApprovalThreshold)
            .filter(
                and_(
                    CapExApprovalThreshold.account_id == threshold_data.account_id,
                    CapExApprovalThreshold.organization_id
                    == threshold_data.organization_id,
                    or_(
                        and_(
                            CapExApprovalThreshold.min_amount
                            <= threshold_data.min_amount,
                            or_(
                                CapExApprovalThreshold.max_amount.is_(None),
                                CapExApprovalThreshold.max_amount
                                >= threshold_data.min_amount,
                            ),
                        ),
                        and_(
                            threshold_data.max_amount.is_(None) == False,
                            CapExApprovalThreshold.min_amount
                            <= threshold_data.max_amount,
                            or_(
                                CapExApprovalThreshold.max_amount.is_(None),
                                CapExApprovalThreshold.max_amount
                                >= threshold_data.max_amount,
                            ),
                        ),
                    ),
                )
            )
            .first()
        )

        if existing_threshold:
            raise ValueError(
                "Approval threshold overlaps with existing threshold"
            )  # Create threshold
        db_threshold = CapExApprovalThreshold(
            id=uuid.uuid4(),
            account_id=threshold_data.account_id,
            organization_id=threshold_data.organization_id,
            min_amount=threshold_data.min_amount,
            max_amount=threshold_data.max_amount,
            currency=threshold_data.currency,
            required_approvals=threshold_data.required_approvals,
            auto_approve=threshold_data.auto_approve,
            requires_financial_analysis=threshold_data.requires_financial_analysis,
            requires_risk_assessment=threshold_data.requires_risk_assessment,
            requires_business_case=threshold_data.requires_business_case,
            created_by=created_by,
        )

        self.db.add(db_threshold)
        self.db.commit()
        self.db.refresh(db_threshold)

        return db_threshold

    # Statistics and Analytics
    def get_capex_stats(
        self, account_id: UUID, organization_id: UUID
    ) -> Dict[str, Any]:
        """Get CapEx statistics for the organization"""  # Total projects
        total_projects = (
            self.db.query(CapExProject)
            .filter(
                and_(
                    CapExProject.account_id == account_id,
                    CapExProject.organization_id == organization_id,
                )
            )
            .count()
        )  # Projects by status
        status_counts = {}
        for status in ProjectStatus:
            count = (
                self.db.query(CapExProject)
                .filter(
                    and_(
                        CapExProject.account_id == account_id,
                        CapExProject.organization_id == organization_id,
                        CapExProject.status == status,
                    )
                )
                .count()
            )
            status_counts[status.value] = count  # Projects by category
        category_counts = {}
        for category in ProjectType:
            count = (
                self.db.query(CapExProject)
                .filter(
                    and_(
                        CapExProject.account_id == account_id,
                        CapExProject.organization_id == organization_id,
                        CapExProject.project_category == category,
                    )
                )
                .count()
            )
            category_counts[category.value] = count  # Total investment
        total_investment = (
            self.db.query(CapExProject)
            .filter(
                and_(
                    CapExProject.account_id == account_id,
                    CapExProject.organization_id == organization_id,
                    CapExProject.status.in_(
                        [
                            ProjectStatus.APPROVED,
                            ProjectStatus.IN_PROGRESS,
                            ProjectStatus.COMPLETED,
                        ]
                    ),
                )
            )
            .with_entities(CapExProject.total_cost)
            .all()
        )

        total_investment_sum = (
            sum([row[0] for row in total_investment])
            if total_investment
            else Decimal("0")
        )

        return {
            "total_projects": total_projects,
            "status_counts": status_counts,
            "category_counts": category_counts,
            "total_investment": float(total_investment_sum),
            "average_project_value": (
                float(total_investment_sum / total_projects)
                if total_projects > 0
                else 0
            ),
        }
