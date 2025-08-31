"""
Approval Matrix Service

Manages dynamic approval workflow generation based on business rules.
Determines approval steps, hierarchy, and routing based on amount thresholds.
"""

from typing import Any, Dict, List, Optional, Type
from uuid import UUID
from decimal import Decimal
from datetime import datetime, timedelta
import logging
import time

from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from sqlalchemy import select, and_
from sqlalchemy.exc import SQLAlchemyError

from core_platform.entities.finance import ApprovalThreshold
from core_platform.entities.core import User, Role
from core_platform.exceptions.workflow_exceptions import (
    WorkflowNotFoundException,
    WorkflowValidationException,
    ThresholdExceededException
)
from core_platform.utils.logging import get_logger, log_timing

logger = get_logger(__name__)


class ApprovalMatrixService:
    """
    Service for managing approval matrix and dynamic workflow generation.
    
    Handles:
    - Dynamic approval step generation based on amount
    - Approval hierarchy determination
    - Approver assignment based on roles
    - Threshold-based routing
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        
    @log_timing("generate_approval_steps")
    async def generate_approval_steps(
        self,
        amount: Decimal,
        currency: str,
        account_id: UUID,
        workspace_id: UUID,
        department_id: Optional[UUID] = None,
        proposal_type: str = "capex",
        is_budgeted: bool = True,
        allocated_budget: Optional[Decimal] = None
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Generate approval steps dynamically based on amount and rules.
        
        Args:
            amount: Proposal amount in base currency
            currency: Currency code
            account_id: Account ID for tenant scoping
            workspace_id: Workspace ID
            department_id: Optional department for routing
            proposal_type: Type[Any]of proposal (capex, opex, etc.)
            is_budgeted: Whether project is budgeted
            allocated_budget: Allocated budget if known
            
        Returns:
            List of approval step definitions
        """
        start_time = time.time()
        logger.info(
            "Generating approval steps",
            extra={
                "amount": float(amount),
                "currency": currency,
                "account_id": str(account_id),
                "workspace_id": str(workspace_id),
                "is_budgeted": is_budgeted,
                "proposal_type": proposal_type,
                "has_department": department_id is not None
            }
        )
        
        try:
            # Import here to avoid circular dependency
            from core_platform.services.workflow.management.definition_service import WorkflowDefinitionService
            
            # Get the appropriate workflow definition
            workflow_service = WorkflowDefinitionService(self.session)
            workflow_def = await workflow_service.get_appropriate_workflow(
                account_id=account_id,
                workspace_id=workspace_id,
                amount=amount,
                is_budgeted=is_budgeted,
                has_allocated_budget=(allocated_budget is not None),
                allocated_budget=allocated_budget
            )
            
            if not workflow_def:
                # Fallback to hardcoded if no definition found
                logger.warning(
                    "No workflow definition found, using hardcoded matrix",
                    extra={
                        "account_id": str(account_id),
                        "workspace_id": str(workspace_id),
                        "fallback": "hardcoded"
                    }
                )
                return await self._generate_hardcoded_steps(amount, currency, account_id, department_id)
        except Exception as e:
            logger.error(
                f"Error getting workflow definition: {e}",
                extra={
                    "error_type": type(e).__name__,
                    "account_id": str(account_id)
                },
                exc_info=True
            )
            # Fallback to hardcoded on any error
            return await self._generate_hardcoded_steps(amount, currency, account_id, department_id)
        
        # Extract approval levels from workflow definition
        approval_levels = workflow_service.extract_approval_levels(workflow_def, amount)
        
        # Convert to step format
        steps = []
        for idx, level in enumerate(approval_levels, 1):
            step = await self._create_approval_step(
                step_number=idx,
                role_code=level["role"],
                role_name=level["name"],
                account_id=account_id,
                department_id=department_id if level["role"] in ["GM", "HOD"] else None,
                timeout_hours=level.get("timeout_hours", 48),
                is_required=True,
                threshold_amount=0,  # Already filtered by workflow
                is_parallel=False
            )
            steps.append(step)
        
        # Add parallel approvals from workflow definition if specified
        parallel_approvals = workflow_def.definition.get("step_template", {}).get("parallel_approvals", [])
        for parallel in parallel_approvals:
            trigger_level = parallel.get("trigger_at_level", 999)
            if len(steps) >= trigger_level:
                # Add to the appropriate step
                steps[trigger_level - 1]["parallel_approvals"] = [
                    await self._create_approval_step(
                        step_number=trigger_level,
                        role_code=parallel["role"],
                        role_name=parallel["name"],
                        account_id=account_id,
                        department_id=None,
                        timeout_hours=parallel.get("timeout_hours", 48),
                        is_required=parallel.get("type") != "advisory",
                        threshold_amount=0,
                        is_parallel=True
                    )
                ]
        
        # Check if cross-utilization needed
        if is_budgeted and allocated_budget and amount > allocated_budget:
            budget_shortage = float(amount - allocated_budget)
            logger.warning(
                "Cross-utilization required - amount exceeds allocated budget",
                extra={
                    "amount": float(amount),
                    "allocated_budget": float(allocated_budget),
                    "shortage": budget_shortage,
                    "shortage_percentage": round((budget_shortage / float(allocated_budget)) * 100, 2)
                }
            )
            # Add a note that cross-utilization will be triggered
            if steps:
                steps[0]["notes"] = "Cross-utilization workflow will be triggered due to budget shortage"
                steps[0]["requires_cross_utilization"] = True
                steps[0]["budget_shortage"] = budget_shortage
        
        elapsed_ms = int((time.time() - start_time) * 1000)
        logger.info(
            f"Generated {len(steps)} approval steps",
            extra={
                "steps_count": len(steps),
                "elapsed_ms": elapsed_ms,
                "approval_levels": [s.get("name") for s in steps]
            }
        )
        
        return ServiceResult.success_result(
            message=f"Generated {len(steps)} approval steps",
            data=steps,
            metadata={
                "steps_count": len(steps),
                "elapsed_ms": elapsed_ms,
                "approval_levels": [s.get("name") for s in steps]
            }
        )
    
    async def _generate_hardcoded_steps(
        self,
        amount: Decimal,
        currency: str,
        account_id: UUID,
        department_id: Optional[UUID]
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """Fallback to hardcoded steps if no workflow definition."""
        # Amount is already stored in Lacs in the database
        amount_in_lacs = float(amount)
        
        steps = []
        step_number = 1
        
        # GM level - always required
        steps.append(await self._create_approval_step(
            step_number=step_number,
            role_code="GM",
            role_name="General Manager",
            account_id=account_id,
            department_id=department_id,
            timeout_hours=48,
            is_required=True,
            threshold_amount=0
        ))
        step_number += 1
        
        # Add levels based on amount
        if amount_in_lacs > 5:
            steps.append(await self._create_approval_step(
                step_number=step_number,
                role_code="VP",
                role_name="Vice President",
                account_id=account_id,
                department_id=department_id,
                timeout_hours=72,
                is_required=True,
                threshold_amount=5
            ))
            step_number += 1
        
        if amount_in_lacs > 10:
            steps.append(await self._create_approval_step(
                step_number=step_number,
                role_code="EVP",
                role_name="Executive VP",
                account_id=account_id,
                department_id=department_id,
                timeout_hours=96,
                is_required=True,
                threshold_amount=10
            ))
            step_number += 1
        
        if amount_in_lacs > 15:
            steps.append(await self._create_approval_step(
                step_number=step_number,
                role_code="DCEO",
                role_name="Deputy CEO",
                account_id=account_id,
                department_id=None,
                timeout_hours=120,
                is_required=True,
                threshold_amount=15
            ))
            step_number += 1
        
        if amount_in_lacs > 20:
            steps.append(await self._create_approval_step(
                step_number=step_number,
                role_code="CEO",
                role_name="Chief Executive Officer",
                account_id=account_id,
                department_id=None,
                timeout_hours=168,
                is_required=True,
                threshold_amount=20
            ))
        
        return ServiceResult.success_result(
            message=f"Generated {len(steps)} hardcoded approval steps",
            data=steps,
            metadata={
                "steps_count": len(steps),
                "fallback": "hardcoded",
                "approval_levels": [s.get("name") for s in steps]
            }
        )
    
    async def _create_approval_step(
        self,
        step_number: int,
        role_code: str,
        role_name: str,
        account_id: UUID,
        department_id: Optional[UUID],
        timeout_hours: int,
        is_required: bool,
        threshold_amount: float,
        is_parallel: bool = False
    ) -> Dict[str, Any]:
        """
        Create an approval step definition.
        
        Args:
            step_number: Sequential step number
            role_code: Role identifier (GM, VP, etc.)
            role_name: Human-readable role name
            account_id: Account for user lookup
            department_id: Optional department scope
            timeout_hours: SLA for this approval
            is_required: Whether approval is mandatory
            threshold_amount: Minimum amount for this level
            is_parallel: Whether this runs parallel to main flow
            
        Returns:
            Step definition dictionary
        """
        try:
            # Find users with this role
            approvers = await self._find_approvers(
                account_id=account_id,
                role_code=role_code,
                department_id=department_id
            )
        except Exception as e:
            logger.error(
                f"Error finding approvers for {role_code}: {e}",
                extra={
                    "role_code": role_code,
                    "account_id": str(account_id),
                    "error_type": type(e).__name__
                }
            )
            approvers = []
        
        return {
            "step_number": step_number,
            "step_id": f"step_{role_code.lower()}_{step_number}",
            "step_type": "approval",
            "name": f"{role_name} Approval",
            "role_code": role_code,
            "role_name": role_name,
            "approval_level": f"Level {step_number}",
            "required_approvers": 1,  # Can be configured
            "approvers": approvers,
            "assigned_to": [approver["id"] for approver in approvers],
            "timeout_hours": timeout_hours,
            "timeout_display": self._format_timeout(timeout_hours),
            "is_required": is_required,
            "is_parallel": is_parallel,
            "threshold_amount": threshold_amount,
            "threshold_display": f"Above ₹{threshold_amount}L" if threshold_amount > 0 else "All amounts",
            "escalation_config": {
                "enabled": True,
                "escalate_after_hours": timeout_hours * 0.8,  # Escalate at 80% of timeout
                "escalate_to": self._get_escalation_role(role_code)
            },
            "delegation_config": {
                "allow_delegation": True,
                "max_delegation_depth": 2
            },
            "conditions": self._get_step_conditions(role_code, threshold_amount)
        }
    
    async def _find_approvers(
        self,
        account_id: UUID,
        role_code: str,
        department_id: Optional[UUID]
    ) -> List[Dict[str, Any]]:
        """
        Find users who can approve at this level.
        
        Args:
            account_id: Account ID
            role_code: Role code to search
            department_id: Optional department filter
            
        Returns:
            List of approver dictionaries
        """
        logger.debug(
            f"Finding approvers for role {role_code}",
            extra={
                "role_code": role_code,
                "account_id": str(account_id),
                "department_id": str(department_id) if department_id else None
            }
        )
        
        try:
            # Query users with the specified role
            stmt = select(User).join(User.roles).join(Role).where(
                and_(
                    User.account_id == account_id,
                    Role.code == role_code,
                    User.is_active == True
                )
            )
            
            # Add department filter if specified
            if department_id and role_code in ["GM", "VP", "EVP"]:
                # Department-level roles
                stmt = stmt.where(User.department_id == department_id)
            
            result = await self.session.execute(stmt)
            users = result.scalars().all()
            
            logger.debug(
                f"Found {len(users)} users with role {role_code}",
                extra={
                    "users_count": len(users),
                    "role_code": role_code
                }
            )
        except SQLAlchemyError as e:
            logger.error(
                f"Database error finding approvers: {e}",
                extra={
                    "role_code": role_code,
                    "error_type": "SQLAlchemyError"
                },
                exc_info=True
            )
            users = []
        
        # If no users found, create placeholder
        if not users:
            logger.warning(
                f"No users found for role {role_code}, using placeholder",
                extra={
                    "role_code": role_code,
                    "account_id": str(account_id)
                }
            )
            return [{
                "id": f"placeholder_{role_code.lower()}",
                "name": f"{role_code} (Not Assigned)",
                "role": role_code,
                "email": f"{role_code.lower()}@company.com",
                "is_placeholder": True,
                "avatar": None
            }]
        
        # Convert users to approver format
        approvers = []
        for user in users:
            approvers.append({
                "id": str(user.id),
                "name": f"{user.first_name} {user.last_name}".strip() or user.email,
                "role": role_code,
                "email": user.email,
                "is_placeholder": False,
                "avatar": None,  # Can be added later
                "department": user.department_id,
                "is_available": True,  # Can check calendar/leave status
                "delegation_active": False  # Can check delegation rules
            })
        
        return approvers
    
    async def _get_approval_thresholds(
        self,
        account_id: UUID,
        proposal_type: str
    ) -> List[ApprovalThreshold]:
        """
        Get configured approval thresholds for the account.
        
        Args:
            account_id: Account ID
            proposal_type: Type[Any]of proposal
            
        Returns:
            List of approval thresholds
        """
        stmt = select(ApprovalThreshold).where(
            and_(
                ApprovalThreshold.account_id == account_id,
                ApprovalThreshold.approval_type == proposal_type,
                ApprovalThreshold.is_active == True
            )
        ).order_by(ApprovalThreshold.min_amount)
        
        result = await self.session.execute(stmt)
        thresholds = result.scalars().all()
        
        # Return default thresholds if none configured
        if not thresholds:
            return self._get_default_thresholds()
        
        return thresholds
    
    def _get_default_thresholds(self) -> List[Dict[str, Any]]:
        """
        Get default approval thresholds (GMR standard).
        
        Returns:
            List of default threshold configurations
        """
        return [
            {"min_amount": 0, "max_amount": 5, "role": "GM", "level": 1},
            {"min_amount": 5, "max_amount": 10, "role": "VP", "level": 2},
            {"min_amount": 10, "max_amount": 15, "role": "EVP", "level": 3},
            {"min_amount": 15, "max_amount": 20, "role": "DCEO", "level": 4},
            {"min_amount": 20, "max_amount": None, "role": "CEO", "level": 5}
        ]
    
    def _format_timeout(self, hours: int) -> str:
        """Format timeout hours for display."""
        if hours < 24:
            return f"{hours} hours"
        elif hours == 24:
            return "1 day"
        elif hours < 168:
            days = hours // 24
            return f"{days} days"
        else:
            weeks = hours // 168
            return f"{weeks} week{'s' if weeks > 1 else ''}"
    
    def _get_escalation_role(self, current_role: str) -> str:
        """Get the escalation role for a given role."""
        escalation_map = {
            "GM": "VP",
            "VP": "EVP",
            "EVP": "DCEO",
            "DCEO": "CEO",
            "CEO": "BOARD",  # Board escalation for CEO level
            "CFO": "CEO"
        }
        return escalation_map.get(current_role, "CEO")
    
    def _get_step_conditions(self, role_code: str, threshold_amount: float) -> List[Dict[str, Any]]:
        """
        Get conditions for step execution.
        
        Args:
            role_code: Role code
            threshold_amount: Threshold for this step
            
        Returns:
            List of conditions
        """
        conditions = []
        
        # Amount-based condition
        if threshold_amount > 0:
            conditions.append({
                "type": "amount_threshold",
                "field": "amount",
                "operator": "greater_than",
                "value": threshold_amount,  # Already in Lacs
                "unit": "INR",
                "description": f"Amount exceeds ₹{threshold_amount} Lacs"
            })
        
        # Role-specific conditions
        if role_code == "CFO":
            conditions.append({
                "type": "proposal_type",
                "field": "type",
                "operator": "equals",
                "value": "capex",
                "description": "Capital expenditure proposals"
            })
        
        if role_code in ["CEO", "DCEO"]:
            conditions.append({
                "type": "strategic_importance",
                "field": "priority",
                "operator": "in",
                "value": ["high", "critical"],
                "description": "High priority or critical proposals"
            })
        
        return conditions
    
    async def get_next_approvers(
        self,
        workflow_run_id: UUID,
        account_id: UUID
    ) -> ServiceResult[List[Dict[str, Any]]]:
        """
        Get the list of next approvers for a workflow.
        
        Args:
            workflow_run_id: Current workflow run
            account_id: Account ID
            
        Returns:
            List of next approvers with contact info
        """
        # This would integrate with WorkflowQueryService
        # For now, return empty list
        return ServiceResult.success_result(
            message="No next approvers found",
            data=[],
            metadata={
                "workflow_run_id": str(workflow_run_id),
                "account_id": str(account_id)
            }
        )
    
    async def check_auto_approval_eligibility(
        self,
        amount: Decimal,
        proposal_type: str,
        submitter_id: UUID,
        account_id: UUID
    ) -> ServiceResult[bool]:
        """
        Check if a proposal is eligible for auto-approval.
        
        Auto-approval rules:
        - Amount below threshold
        - Submitter has approval authority
        - Previous approvals exist for similar requests
        
        Args:
            amount: Proposal amount
            proposal_type: Type[Any]of proposal
            submitter_id: User submitting
            account_id: Account ID
            
        Returns:
            True if eligible for auto-approval
        """
        # Check if amount is below auto-approval threshold
        # Amount is already in Lacs
        if float(amount) < 1:  # Below 1 Lac
            # Check if submitter has GM role
            stmt = select(User).join(User.roles).join(Role).where(
                and_(
                    User.id == submitter_id,
                    User.account_id == account_id,
                    Role.code.in_(["GM", "VP", "EVP", "DCEO", "CEO"])
                )
            )
            result = await self.session.execute(stmt)
            user = result.scalar_one_or_none()
            
            if user:
                return ServiceResult.success_result(
                    message="Auto-approval eligible",
                    data=True,
                    metadata={
                        "amount": float(amount),
                        "submitter_has_authority": True,
                        "reason": "Below threshold and submitter has approval authority"
                    }
                )
        
        return ServiceResult.success_result(
            message="Auto-approval not eligible",
            data=False,
            metadata={
                "amount": float(amount),
                "submitter_has_authority": False,
                "reason": "Amount above threshold or submitter lacks authority"
            }
        )
    
    async def calculate_approval_sla(
        self,
        amount: Decimal,
        priority: str,
        proposal_type: str
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Calculate SLA for approval completion.
        
        Args:
            amount: Proposal amount
            priority: Priority level
            proposal_type: Type[Any]of proposal
            
        Returns:
            SLA information including deadlines
        """
        # Amount is already stored in Lacs
        amount_in_lacs = float(amount)
        
        # Base SLA calculation
        base_hours = 48  # 2 days base
        
        # Add time based on approval levels needed
        if amount_in_lacs > 20:
            total_hours = 48 + 72 + 96 + 120 + 168  # All levels
        elif amount_in_lacs > 15:
            total_hours = 48 + 72 + 96 + 120  # Up to Dy.CEO
        elif amount_in_lacs > 10:
            total_hours = 48 + 72 + 96  # Up to EVP
        elif amount_in_lacs > 5:
            total_hours = 48 + 72  # Up to VP
        else:
            total_hours = 48  # GM only
        
        # Adjust for priority
        if priority == "critical":
            total_hours = int(total_hours * 0.5)  # 50% faster
        elif priority == "high":
            total_hours = int(total_hours * 0.75)  # 25% faster
        elif priority == "low":
            total_hours = int(total_hours * 1.5)  # 50% slower
        
        sla_data = {
            "total_hours": total_hours,
            "total_days": total_hours // 24,
            "display": self._format_timeout(total_hours),
            "priority_adjustment": priority,
            "expected_completion": datetime.utcnow().isoformat(),  # Add timedelta in real implementation
            "escalation_points": [
                int(total_hours * 0.5),  # 50% mark
                int(total_hours * 0.8),  # 80% mark
                total_hours  # 100% mark
            ]
        }
        
        return ServiceResult.success_result(
            message=f"Calculated SLA for {priority} priority proposal",
            data=sla_data,
            metadata={
                "amount": float(amount),
                "priority": priority,
                "proposal_type": proposal_type,
                "total_hours": total_hours
            }
        )