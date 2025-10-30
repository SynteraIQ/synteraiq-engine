"""
CapEx Proposal Service

Service for managing Capital Expenditure proposals.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func, update
from sqlalchemy.orm import joinedload, selectinload

from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.entities.finance.capex import AOPProject
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.user import User
from core_platform.entities.core.department import Department
from core_platform.entities.finance.budget_allocation import BudgetAllocation

from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
from core_platform.repositories.workflow import WorkflowRunRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository
from core_platform.repositories import WorkspaceRepository, DepartmentRepository, UserRepository

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.services.core.user_service import UserService
from core_platform.services.core.department_service import DepartmentService
from core_platform.services.workflow.execution.execution_service import WorkflowExecutionService
from core_platform.utils.transaction import transactional
from core_platform.utils.audit_decorator import audit_financial
from core_platform.utils.logging import (
    get_logger,
    log_timing,
    LogEvent,
    log_proposal_event,
    log_audit_trail,
    log_security_event,
    LogLevel
)
from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException
)
from core_platform.exceptions.enhanced import (
    EnhancedException,
    ErrorContext,
    with_error_context,
    with_retry
)
from core_platform.services.audit.decorators import audit_event

logger = get_logger(__name__)


class CapExProposalBusinessEvents:
    """Standardized business events for CapEx proposals."""
    PROPOSAL_CREATED = LogEvent.PROPOSAL_CREATED
    PROPOSAL_SUBMITTED = LogEvent.PROPOSAL_SUBMITTED
    PROPOSAL_APPROVED = LogEvent.PROPOSAL_APPROVED
    PROPOSAL_REJECTED = LogEvent.PROPOSAL_REJECTED


# Configuration constants (should move to settings)
DEFAULT_SLA_HOURS = 72  # Default 3 days SLA
MAX_PROPOSAL_AMOUNT = Decimal('10000000')  # 10 million max
MIN_PROPOSAL_AMOUNT = Decimal('0.01')  # Minimum amount

class CapExProposalService(BaseService):
    """
    Service for managing CapEx proposals.

    Handles creation, updates, approvals, and workflow integration
    for Capital Expenditure proposals.
    """

    # Proposal Status State Machine
    VALID_STATUS_TRANSITIONS = {
        'draft': ['pending_approval', 'cancelled'],
        'pending_approval': ['approved', 'rejected', 'returned', 'cancelled'],
        'returned': ['pending_approval', 'draft', 'cancelled'],
        'approved': [],  # Terminal state
        'rejected': [],  # Terminal state
        'cancelled': []  # Terminal state
    }

    def __init__(self, session: AsyncSession):
        super().__init__(session)
        # Initialize repositories for clean architecture
        self._proposal_repo = CapExProposalRepository(session)
        self._aop_repo = AOPProjectRepository(session)
        self._workflow_repo = WorkflowRunRepository(session)
        self._budget_repo = BudgetAllocationRepository(session)

    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "CapExProposalService"

    def _validate_status_transition(
        self,
        from_status: str,
        to_status: str,
        proposal_id: Optional[UUID] = None
    ):
        """
        Validate proposal status transition using state machine.

        Args:
            from_status: Current status
            to_status: Target status
            proposal_id: Proposal ID for logging

        Raises:
            BusinessException: If transition is invalid
        """
        valid_transitions = self.VALID_STATUS_TRANSITIONS.get(from_status, [])

        if to_status not in valid_transitions:
            error_msg = (
                f"Invalid status transition: {from_status} → {to_status}. "
                f"Valid transitions from '{from_status}': {valid_transitions}"
            )
            logger.error(
                f"❌ INVALID STATUS TRANSITION\n"
                f"   Proposal: {proposal_id}\n"
                f"   From: {from_status}\n"
                f"   To: {to_status}\n"
                f"   Valid: {valid_transitions}"
            )
            raise BusinessException(error_msg)

        logger.info(f"✅ Status transition validated: {from_status} → {to_status}")

    # ========================================
    # Budget Allocation Methods
    # ========================================

    async def _update_budget_allocation_on_proposal_creation(
        self,
        session: AsyncSession,
        account_id: UUID,
        workspace_id: Optional[UUID],
        department_id: Optional[UUID],
        amount: Decimal,
        fiscal_year: str,
        category: str,
        aop_project_id: Optional[UUID] = None
    ) -> None:
        """Update budget allocation when a proposal is created - increases allocated_amount."""
        try:
            # Convert fiscal_year string to integer if needed
            fiscal_year_int = None
            if fiscal_year:
                try:
                    # Handle both "2025" and "2025-2026" formats
                    fiscal_year_int = int(fiscal_year.split('-')[0])
                except (ValueError, IndexError):
                    try:
                        fiscal_year_int = int(fiscal_year) if fiscal_year.isdigit() else None
                    except:
                        fiscal_year_int = None

            if not fiscal_year_int:
                logger.debug(f"Invalid or missing fiscal year format: {fiscal_year}")
                return

            # Build filter conditions
            filter_conditions = [
                BudgetAllocation.account_id == account_id,
                BudgetAllocation.fiscal_year == fiscal_year_int,
                BudgetAllocation.is_active == True
            ]

            # Only filter by workspace if provided
            if workspace_id is not None:
                filter_conditions.append(BudgetAllocation.workspace_id == workspace_id)

            # Find matching budget allocation using repository (clean architecture)
            filter_kwargs = {
                'account_id': account_id,
                'fiscal_year': fiscal_year_int,
                'is_active': True
            }
            if workspace_id is not None:
                filter_kwargs['workspace_id'] = workspace_id
            if department_id:
                filter_kwargs['department_id'] = department_id
            if aop_project_id:
                filter_kwargs['project_id'] = aop_project_id

            budget_allocation = await self._budget_repo.find_one(**filter_kwargs)

            if budget_allocation:
                # Update allocated_amount (Budget Requested)
                budget_allocation.allocated_amount += amount
                # Flush the change but don't commit - let the main transaction handle it
                await session.flush()
                logger.info(
                    f"Updated budget allocation {budget_allocation.id}: "
                    f"allocated_amount increased by {amount} (new total: {budget_allocation.allocated_amount})"
                )
            else:
                logger.debug(
                    f"No matching budget allocation found for proposal creation - "
                    f"account_id={account_id}, workspace_id={workspace_id}, "
                    f"department_id={department_id}, fiscal_year={fiscal_year_int}"
                )
                # This is not an error - budget allocation might not exist yet

        except Exception as e:
            # Log the error but don't raise it
            logger.debug(
                f"Budget allocation update skipped for proposal: {str(e)}"
            )
            # Don't re-raise the exception - let proposal creation continue
            # This is intentional - we want the proposal to succeed even if budget update fails

    async def _update_budget_allocation_on_proposal_approval(
        self,
        session: AsyncSession,
        account_id: UUID,
        workspace_id: Optional[UUID],
        department_id: Optional[UUID],
        amount: Decimal,
        fiscal_year: str,
        category: str,
        aop_project_id: Optional[UUID] = None
    ) -> None:
        """Update budget allocation when a proposal is approved - moves from allocated to committed."""
        try:
            # Convert fiscal_year string to integer if needed
            fiscal_year_int = None
            if fiscal_year:
                try:
                    # Handle both "2025" and "2025-2026" formats
                    fiscal_year_int = int(fiscal_year.split('-')[0])
                except (ValueError, IndexError):
                    try:
                        fiscal_year_int = int(fiscal_year) if fiscal_year.isdigit() else None
                    except:
                        fiscal_year_int = None

            if not fiscal_year_int:
                logger.debug(f"Invalid or missing fiscal year format: {fiscal_year}")
                return

            # Build filter conditions
            filter_conditions = [
                BudgetAllocation.account_id == account_id,
                BudgetAllocation.fiscal_year == fiscal_year_int,
                BudgetAllocation.is_active == True
            ]

            # Only filter by workspace if provided
            if workspace_id is not None:
                filter_conditions.append(BudgetAllocation.workspace_id == workspace_id)

            # Find matching budget allocation using repository (clean architecture)
            filter_kwargs = {
                'account_id': account_id,
                'fiscal_year': fiscal_year_int,
                'is_active': True
            }
            if workspace_id is not None:
                filter_kwargs['workspace_id'] = workspace_id
            if department_id:
                filter_kwargs['department_id'] = department_id
            if aop_project_id:
                filter_kwargs['project_id'] = aop_project_id

            budget_allocation = await self._budget_repo.find_one(**filter_kwargs)

            if budget_allocation:
                # Move from allocated to committed (Proposal approved)
                budget_allocation.allocated_amount -= amount  # Reduce allocated (no longer pending)
                budget_allocation.committed_amount += amount  # Increase committed (approved)
                # Flush the change but don't commit - let the main transaction handle it
                await session.flush()
                logger.info(
                    f"Updated budget allocation {budget_allocation.id}: "
                    f"moved {amount} from allocated to committed "
                    f"(allocated: {budget_allocation.allocated_amount}, "
                    f"committed: {budget_allocation.committed_amount})"
                )
            else:
                logger.debug(
                    f"No matching budget allocation found for proposal approval - "
                    f"account_id={account_id}, workspace_id={workspace_id}, "
                    f"department_id={department_id}, fiscal_year={fiscal_year_int}"
                )
                # This is not an error - budget allocation might not exist yet

        except Exception as e:
            # Log the error but don't raise it
            logger.debug(
                f"Budget allocation update skipped for approval: {str(e)}"
            )
            # Don't re-raise the exception - let proposal approval continue
            # This is intentional - we want the approval to succeed even if budget update fails

    # ========================================
    # Validation Methods
    # ========================================

    @with_error_context(
        operation="validate_proposal_amount",
        capture_input=True,
        capture_performance=True
    )
    async def _validate_proposal_amount(
        self,
        amount: Decimal,
        category: str,
        aop_project_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None
    ) -> None:
        """
        Validate proposal amount against business rules with comprehensive logging.

        Args:
            amount: Proposal amount
            category: Proposal category (budgeted/unbudgeted)
            aop_project_id: Optional AOP project for budgeted proposals
            user_id: User performing the validation (for logging)

        Raises:
            ValidationException: If amount validation fails
        """
        # Log validation attempt
        self.logger.debug(
            f"Validating proposal amount: {amount} for category {category}",
            extra={
                'amount': float(amount),
                'category': category,
                'aop_project_id': str(aop_project_id) if aop_project_id else None,
                'user_id': str(user_id) if user_id else None
            }
        )

        # Basic amount validation
        if amount < MIN_PROPOSAL_AMOUNT:
            self.logger.warning(
                f"Amount validation failed: {amount} < {MIN_PROPOSAL_AMOUNT}",
                extra={
                    'field': 'amount',
                    'value': float(amount),
                    'rule': f'minimum_amount_{MIN_PROPOSAL_AMOUNT}',
                    'entity_type': 'CapExProposal'
                }
            )
            raise ValidationException(f"Amount must be at least {MIN_PROPOSAL_AMOUNT}", field='amount')

        if amount > MAX_PROPOSAL_AMOUNT:
            self.logger.warning(
                f"Amount validation failed: {amount} > {MAX_PROPOSAL_AMOUNT}",
                extra={
                    'field': 'amount',
                    'value': float(amount),
                    'rule': f'maximum_amount_{MAX_PROPOSAL_AMOUNT}',
                    'entity_type': 'CapExProposal'
                }
            )
            raise ValidationException(f"Amount exceeds maximum of {MAX_PROPOSAL_AMOUNT}", field='amount')

        # For budgeted proposals, check against AOP budget if available
        if category == "budgeted" and aop_project_id:
            try:
                aop_project = await self._aop_repo.get_by_id(aop_project_id)
                if aop_project and hasattr(aop_project, 'total_allocated'):
                    available_budget = aop_project.total_allocated - (aop_project.total_current_plan or 0)

                    if amount > available_budget:
                        self.logger.warning(
                            f"Business rule violation: Amount {amount} exceeds available budget {available_budget}",
                            extra={
                                'rule': "aop_budget_limit",
                                'entity_type': "CapExProposal",
                                'requested_amount': float(amount),
                                'available_budget': float(available_budget),
                                'aop_project_id': str(aop_project_id),
                                'total_allocated': float(aop_project.total_allocated),
                                'current_plan': float(aop_project.total_current_plan or 0)
                            }
                        )
                        raise ValidationException(
                            f"Amount exceeds available AOP budget of {available_budget}",
                            field='amount'
                        )

                    # Log successful budget validation
                    self.logger.info(
                        f"AOP budget validation passed: {amount} <= {available_budget}",
                        extra={
                            'aop_project_id': str(aop_project_id),
                            'requested_amount': float(amount),
                            'available_budget': float(available_budget)
                        }
                    )

            except Exception as e:
                # Log AOP validation error but don't fail the entire validation
                self.logger.error(
                    f"Failed to validate against AOP budget: {str(e)}",
                    extra={
                        'aop_project_id': str(aop_project_id),
                        'error_type': type(e).__name__
                    }
                )
                # Continue without AOP validation for now

        # Log successful validation
        self.logger.debug(
            f"Proposal amount validation successful: {amount}",
            extra={
                'amount': float(amount),
                'category': category,
                'validation_passed': True
            }
        )

    async def _validate_required_fields(
        self,
        data: Dict[str, Any],
        for_submission: bool = False
    ) -> None:
        """
        Validate required fields for proposal.

        Args:
            data: Proposal data
            for_submission: If True, validates for submission requirements

        Raises:
            ValidationException: If required fields are missing
        """
        # Basic required fields
        required = ['name', 'amount']

        if for_submission:
            # Additional fields required for submission
            required.extend(['description', 'justification', 'category', 'priority'])

        missing_fields = [field for field in required if not data.get(field)]

        if missing_fields:
            raise ValidationException(
                f"Missing required fields: {', '.join(missing_fields)}"
            )

    def _convert_currency_if_needed(self, amount: Decimal, currency: Optional[str] = None) -> tuple[Decimal, str]:
        """
        Convert currency based on business rules:
        - If amount > 100 in Lacs, convert to Crores (amount/100, currency='CR')

        Args:
            amount: Original amount
            currency: Original currency (defaults to 'Lacs')

        Returns:
            Tuple of (converted_amount, final_currency)
        """
        # Default to 'Lacs' if no currency specified
        if currency is None or currency == '':
            currency = 'Lacs'

        logger.info(f"Currency conversion check: {amount} {currency}")

        # Apply conversion rule: if amount > 100 Lacs, convert to Crores
        if currency == 'Lacs' and amount > 100:
            converted_amount = amount / 100
            final_currency = 'CR'

            logger.info(f"Currency converted: {amount} Lacs → {converted_amount} CR")

            return converted_amount, final_currency
        else:
            logger.info(f"No currency conversion applied: {amount} {currency}")
            return amount, currency

    @log_timing("create_proposal_clean")
    async def create_proposal_data(self, data: Dict[str, Any]) -> ServiceResult[Dict[str, Any]]:
        """
        Create a new CapEx proposal using clean architecture patterns.

        Args:
            data: Validated proposal data from router/contract

        Returns:
            ServiceResult with created proposal data
        """
        logger.info(
            "Creating new CapEx proposal",
            extra={
                'proposal_name': data.get('name'),
                'workspace_id': str(data.get('workspace_id')),
                'category': data.get('category'),
                'amount': data.get('amount')
            }
        )

        try:
            # Validate required fields
            await self._validate_required_fields(data)

            # Workspace ID is optional - account-level if None
            # No validation needed

            # Validate amount
            await self._validate_proposal_amount(
                amount=Decimal(str(data['amount'])),
                category=data.get('category', 'unbudgeted'),
                aop_project_id=data.get('aop_project_id')
            )

            # Store amount as-is (in Lacs)
            amount = Decimal(str(data['amount']))
            currency = data.get('currency', 'Lacs')

            # Call existing create_proposal method
            result = await self.create_proposal(
                session=self.session,
                name=data['name'],
                description=data.get('description', ''),
                requested_amount=amount,
                currency=currency,
                category=data.get('category', 'unbudgeted'),
                priority=data.get('priority', 'medium'),
                justification=data.get('justification', ''),
                workspace_id=data['workspace_id'],
                created_by=data['created_by'],
                account_id=data['account_id'],  # Required - always need account context
                aop_project_id=data.get('aop_project_id'),
                department_id=data.get('department_id'),
                department_name=data.get('department_name'),
                **{k: v for k, v in data.items() if k not in [
                    'name', 'description', 'amount', 'currency', 'category', 'priority',
                    'justification', 'workspace_id', 'created_by', 'account_id',
                    'aop_project_id', 'department_id', 'department_name'
                ]}
            )

            # Check if creation was successful
            if not result.success:
                return result

            # Get the created proposal from result
            proposal = result.data

            # Create audit trail for proposal creation
            await self._create_proposal_creation_audit_trail(
                proposal=proposal,
                created_by=data['created_by']
            )

            logger.info(
                f"═══════════════════════════════════════════════════════════\n"
                f"📝 PROPOSAL CREATED\n"
                f"═══════════════════════════════════════════════════════════\n"
                f"Proposal ID: {proposal.id}\n"
                f"Proposal No: {proposal.proposal_no}\n"
                f"Name: {proposal.name}\n"
                f"Amount: ₹{proposal.amount:,.2f}\n"
                f"Category: {proposal.category}\n"
                f"Department: {proposal.department_id}\n"
                f"Cross-Util Type: {proposal.cross_util_type or 'None'}\n"
                f"Created By: {data['created_by']}\n"
                f"═══════════════════════════════════════════════════════════"
            )

            # Prepare response data
            result_data = {
                "proposal": {
                    "id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "name": proposal.name,
                    "description": proposal.description,
                    "amount": float(proposal.amount),
                    "currency": proposal.currency,
                    "category": proposal.category,
                    "priority": proposal.priority,
                    "status": proposal.status,
                    "department_id": str(proposal.department_id) if proposal.department_id else None,
                    "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                    "workspace_id": str(proposal.workspace_id),
                    "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
                    "created_by": str(proposal.created_by)
                }
            }

            return ServiceResult.success_result(
                message="Proposal created successfully",
                data=result_data,
                metadata={
                    "proposal_no": proposal.proposal_no,
                    "status": proposal.status
                }
            )

        except ValidationException as e:
            logger.warning(f"Validation error creating proposal: {e}")
            return ServiceResult.error_result(
                message=str(e),
                errors=[str(e)],
                metadata={"validation_error": True}
            )

        except Exception as e:
            logger.error(f"Error creating proposal: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to create proposal",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    async def resolve_department_id(
        self,
        session: AsyncSession,
        account_id: UUID,
        user_id: UUID,
        department_id: Optional[UUID] = None,
        department_name: Optional[str] = None,
        category: str = "unbudgeted",
        aop_project_id: Optional[UUID] = None
    ) -> Optional[UUID]:
        """
        Smart department resolution with fallback strategies:

        1. If department_id provided -> use it
        2. If department_name provided -> find or create department
        3. If budgeted with AOP -> use AOP's department
        4. If user manages department(s) -> use first one
        5. Create "General" department as fallback
        6. Allow None for maximum flexibility
        """
        self.logger.info(f"Resolving department for user {user_id}: dept_id={department_id}, dept_name='{department_name}', category={category}")

        # Strategy 1: Direct department_id provided
        if department_id:
            self.logger.info(f"Using provided department_id: {department_id}")
            return department_id

        # Strategy 2: Department name provided - find or create
        if department_name and department_name.strip():
            dept_service = DepartmentService(session)
            try:
                department = await dept_service.get_or_create_by_name(
                    account_id=account_id,
                    department_name=department_name.strip(),
                    user_id=user_id
                )
                self.logger.info(f"Resolved department by name '{department_name}': {department.id}")
                return department.id
            except Exception as e:
                self.logger.warning(f"Failed to resolve department by name '{department_name}': {e}")

        # Strategy 3: Budgeted proposal - inherit from AOP project
        if category == "budgeted" and aop_project_id:
            try:
                # Use AOP repository to get department (clean architecture)
                aop_project = await self._aop_repo.get_by_id(aop_project_id)
                if aop_project and aop_project.department_id:
                    self.logger.info(f"Using department from AOP project {aop_project_id}: {aop_project.department_id}")
                    return aop_project.department_id
            except Exception as e:
                self.logger.warning(f"Failed to get department from AOP project {aop_project_id}: {e}")

        # Strategy 4: Check if user manages any departments
        try:
            dept_repo = DepartmentRepository(session)
            # Find departments managed by user
            managed_depts = await dept_repo.find_many(
                filters={
                    'account_id': account_id,
                    'manager_id': user_id,
                    'is_active': True
                }
            )
            if managed_depts:
                managed_dept_id = managed_depts[0].id
                self.logger.info(f"Using user's managed department: {managed_dept_id}")
                return managed_dept_id
        except Exception as e:
            self.logger.warning(f"Failed to find user's managed departments: {e}")

        # Strategy 5: Create/use "General" department as fallback
        try:
            dept_service = DepartmentService(session)
            general_dept = await dept_service.get_or_create_by_name(
                account_id=account_id,
                department_name="General",
                user_id=user_id
            )
            self.logger.info(f"Using General department as fallback: {general_dept.id}")
            return general_dept.id
        except Exception as e:
            self.logger.error(f"Failed to create General department fallback: {e}")

        # Strategy 6: Allow None (most flexible - let business logic decide)
        self.logger.info("No department resolved, allowing None for maximum flexibility")
        return None

    @audit_event(
        event_type="proposal.created",
        entity_type="proposal",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_account_id=lambda args, kwargs, result: (
            result.data.account_id
            if hasattr(result, 'data') and result.data and hasattr(result.data, 'account_id')
            else None
        ),
        extract_payload=lambda args, kwargs, result: {
            "name": result.data.name,
            "amount": str(result.data.amount),
            "currency": result.data.currency,
            "category": result.data.category,
            "priority": result.data.priority,
            "status": result.data.status,
            "proposal_no": result.data.proposal_no,
            "workspace_id": str(result.data.workspace_id) if result.data.workspace_id else None,
            "department_id": str(result.data.department_id) if result.data.department_id else None,
            "aop_project_id": str(result.data.aop_project_id) if result.data.aop_project_id else None
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("created_by")
    )
    @transactional()
    async def create_proposal(
        self,
        session: AsyncSession,
        name: str,  # Entity field is 'name' not 'title'
        description: str,
        requested_amount: Decimal,
        category: str,
        priority: str,
        justification: str,
        workspace_id: Optional[UUID],  # Optional - account-level if None
        created_by: UUID,
        account_id: UUID,  # Required - always need account context
        aop_project_id: Optional[UUID] = None,
        department_id: Optional[UUID] = None,
        department_name: Optional[str] = None,
        currency: Optional[str] = None,
        **additional_data
    ) -> ServiceResult[CapExProposal]:
        """Create a new CapEx proposal with comprehensive logging and error handling."""

        # Generate proposal number if not provided
        proposal_no = additional_data.get('proposal_no')
        if not proposal_no:
            # Generate department-based proposal number: DEPT-YYYY-XXX
            proposal_no = await self._generate_proposal_number(
                department_id=department_id,
                fiscal_year=additional_data.get('fiscal_year')
            )

            self.logger.debug(
                f"Generated proposal number: {proposal_no}",
                extra={
                    'generated_proposal_no': proposal_no,
                    'department_id': str(department_id),
                    'workspace_id': str(workspace_id),
                    'created_by': str(created_by)
                }
            )

        # Store amount as-is (in Lacs)
        if currency is None:
            currency = 'Lacs'  # Default currency

        # Filter out fields that don't exist in the entity or are passed explicitly
        invalid_fields = {
            'alternatives_considered', 'risk_assessment', 'expected_completion_date'
        }
        explicit_fields = {
            'name', 'description', 'amount', 'category', 'priority', 'justification',
            'account_id', 'workspace_id', 'aop_project_id', 'department_id',
            'status', 'proposal_no', 'fiscal_year', 'created_by'
        }
        filtered_additional = {k: v for k, v in additional_data.items()
                             if k not in invalid_fields and k not in explicit_fields}

        # account_id is now passed as a parameter (required)
        # workspace_id is optional (None for account-level operations)

        # Smart department resolution with logging
        self.logger.debug(
            "Resolving department for proposal",
            extra={
                'provided_department_id': str(department_id) if department_id else None,
                'provided_department_name': department_name,
                'category': category,
                'aop_project_id': str(aop_project_id) if aop_project_id else None
            }
        )

        resolved_department_id = await self.resolve_department_id(
            session=session,
            account_id=account_id,
            user_id=created_by,
            department_id=department_id,
            department_name=department_name,
            category=category,
            aop_project_id=aop_project_id
        )

        if resolved_department_id != department_id:
            self.logger.info(
                f"Department resolution: {department_id} -> {resolved_department_id}",
                extra={
                    'original_department_id': str(department_id) if department_id else None,
                    'resolved_department_id': str(resolved_department_id) if resolved_department_id else None,
                    'resolution_method': 'smart_resolution'
                }
            )

        proposal = CapExProposal(
            name=name,  # Correct field name
            description=description,
            amount=requested_amount,  # Entity field is 'amount'
            currency=currency,  # Add currency field
            category=category,
            priority=priority,
            justification=justification,
            account_id=account_id,  # Add account_id
            workspace_id=workspace_id,
            aop_project_id=aop_project_id,
            department_id=resolved_department_id,  # Use smart-resolved department_id
            status="draft",
            proposal_no=proposal_no,
            fiscal_year=datetime.now().year,  # Current year for MVP
            created_by=created_by,
            **filtered_additional
        )

        session.add(proposal)
        await session.flush()  # Flush to get id and created_at

        # Update budget allocation - increase allocated_amount (Budget Requested)
        await self._update_budget_allocation_on_proposal_creation(
            session=session,
            account_id=account_id,
            workspace_id=workspace_id,
            department_id=resolved_department_id,
            amount=requested_amount,
            fiscal_year=str(datetime.now().year),
            category=category,
            aop_project_id=aop_project_id
        )

        return ServiceResult.success_result(
            message="Proposal created successfully",
            data=proposal
        )

    async def get_proposal(
        self,
        proposal_id: UUID,
        workspace_id: Optional[UUID] = None,
        session: Optional[AsyncSession] = None,
        account_id: Optional[UUID] = None
    ) -> Optional[CapExProposal]:
        """
        Get a CapEx proposal by ID using repository pattern.

        This is the internal method for getting proposals (returns entity directly).
        For router/ServiceHandler use, see get_proposal_with_result().

        Args:
            proposal_id: Proposal ID
            workspace_id: Optional workspace filter for security
            session: Optional session override (ignored, for backward compatibility)
            account_id: Optional account filter for security

        Returns:
            CapExProposal entity or None
        """
        # Use repository pattern (clean architecture)
        proposal = await self._proposal_repo.find_by_id(proposal_id, account_id)

        # Apply workspace security filter if provided
        if proposal and workspace_id and proposal.workspace_id != workspace_id:
            return None  # Security check

        return proposal

    async def get_proposal_with_result(
        self,
        proposal_id: UUID,
        workspace_id: Optional[UUID] = None,
        account_id: Optional[UUID] = None
    ) -> ServiceResult[CapExProposal]:
        """
        Get a CapEx proposal by ID - ServiceResult wrapper for router use.

        Args:
            proposal_id: Proposal ID
            workspace_id: Optional workspace filter for security
            account_id: Optional account filter for security

        Returns:
            ServiceResult with CapExProposal entity or error
        """
        proposal = await self.get_proposal(proposal_id, workspace_id, None, account_id)

        if not proposal:
            return ServiceResult.error_result(
                message=f"Proposal {proposal_id} not found",
                errors=["PROPOSAL_NOT_FOUND"]
            )

        return ServiceResult.success_result(
            message="Proposal retrieved successfully",
            data=proposal
        )

    @transactional()
    async def update_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        updated_by: UUID,
        **update_data
    ) -> ServiceResult[CapExProposal]:
        """
        Update a CapEx proposal.

        Args:
            session: Database session (required by @transactional)
            proposal_id: Proposal ID to update
            updated_by: User ID performing the update
            **update_data: Fields to update

        Returns:
            ServiceResult with updated proposal
        """
        # Get existing proposal
        proposal = await self._proposal_repo.find_by_id(proposal_id)

        if not proposal:
            return ServiceResult.error_result(
                message=f"Proposal {proposal_id} not found",
                errors=["PROPOSAL_NOT_FOUND"]
            )

        # Update fields
        for key, value in update_data.items():
            if hasattr(proposal, key):
                setattr(proposal, key, value)

        # Set updated_by
        proposal.updated_by = updated_by

        # Save changes
        await session.flush()
        await session.refresh(proposal)

        logger.info(f"Proposal {proposal_id} updated successfully")

        return ServiceResult.success_result(
            message="Proposal updated successfully",
            data=proposal
        )

    async def get_proposal_by_workflow_run_id(
        self,
        workflow_run_id: UUID
    ) -> Optional[CapExProposal]:
        """
        Get a proposal by its workflow run ID.

        Args:
            workflow_run_id: Workflow run ID

        Returns:
            CapExProposal entity or None
        """
        # Use repository method for data access
        return await self._proposal_repo.find_by_workflow_run_id(workflow_run_id)

    @log_timing("list_proposals")
    async def list_proposals(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,  # Made optional for KISS approach
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        created_by: Optional[UUID] = None,
        search_term: Optional[str] = None,
        search_fields: Optional[List[str]] = None,
        limit: int = 50,
        offset: int = 0
    ) -> ServiceResult[Dict[str, Any]]:
        """List CapEx proposals with complete data including workflow progress"""
        # Handle string "None" being passed as workspace_id
        if isinstance(workspace_id, str):
            if workspace_id.lower() == "none":
                workspace_id = None
            else:
                try:
                    workspace_id = UUID(workspace_id)
                except (ValueError, AttributeError):
                    return ServiceResult.error_result(
                        message="Invalid workspace_id format",
                        errors=["workspace_id must be a valid UUID or None"]
                    )

        logger.info(f"list_proposals called with account_id={account_id}, workspace_id={workspace_id}, status={status}, category={category}, priority={priority}, limit={limit}, offset={offset}")
        try:
            # Get proposals using repository (clean architecture)
            logger.info(f"Getting proposals with account_id={account_id}, workspace_id={workspace_id}")
            proposals = await self._proposal_repo.list_by_account(
                account_id=account_id,
                workspace_id=workspace_id,
                status=status,
                category=category,
                priority=priority,
                created_by=created_by,
                search_term=search_term,
                search_fields=search_fields,
                limit=limit,
                offset=offset
            )
            logger.info(f"Repository returned {len(proposals)} proposals")

            # Use repository for count query (clean architecture)
            total_count = await self._proposal_repo.count_by_account(
                account_id=account_id,
                status=status,
                category=category
            )

            # Early return if no proposals
            if not proposals:
                return ServiceResult.success_result(
                    message="No proposals found",
                    data={
                        'items': [],
                        'total': total_count,
                        'workspace': None
                    },
                    metadata={
                        "total_count": total_count,
                        "workspace_id": str(workspace_id)
                    }
                )

            # Get workspace info using repository (clean architecture)
            workspace_repo = WorkspaceRepository(self.session)
            workspace = await workspace_repo.get_by_id(workspace_id) if workspace_id else None

            # Use batch enrichment for better performance (includes workflow data fetching)
            # Get workflow runs for all proposals at once for better performance
            proposal_ids = [p.id for p in proposals]
            workflow_runs_map = {}
            workflow_data_map = {}

            if proposal_ids:
                # Use WorkflowExecutionService for batch workflow operations
                workflow_service = WorkflowExecutionService(self.session)

                # Get workflow runs in batch
                workflow_runs_map = await workflow_service.get_workflow_runs_batch(
                    entity_ids=proposal_ids,
                    entity_type='capex_proposal'
                )

                # Process workflow data in batch
                if workflow_runs_map:
                    workflow_data_map = await workflow_service.process_workflow_data_batch(workflow_runs_map)

            # Use batch enrichment for better performance
            logger.info(f"Starting batch enrichment for {len(proposals)} proposals")
            enriched_proposals = await self._enrich_proposals_batch(proposals, workspace)
            logger.info(f"Batch enrichment complete: {len(enriched_proposals)} proposals enriched")

            result_data = {
                'items': enriched_proposals,
                'total': total_count,
                'workspace': workspace
            }

            logger.info(f"Preparing ServiceResult with {len(enriched_proposals)} proposals, total_count={total_count}")

            return ServiceResult.success_result(
                message="Proposals retrieved successfully",
                data=result_data,
                metadata={
                    "total_count": total_count,
                    "workspace_id": str(workspace_id),
                    "page": (offset // limit) + 1 if limit > 0 else 1,
                    "page_size": limit
                }
            )
        except Exception as e:
            logger.error(f"Error listing proposals: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list proposals",
                errors=["SYSTEM_ERROR"],
                metadata={"error_type": type(e).__name__}
            )

    @transactional()
    @audit_event(
        event_type="proposal.updated",
        entity_type="proposal",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_account_id=lambda args, kwargs, result: (
            result.data.account_id
            if hasattr(result, 'data') and result.data and hasattr(result.data, 'account_id')
            else None
        ),
        extract_payload=lambda args, kwargs, result: {
            "updated_fields": list(kwargs.get("updates", {}).keys()),
            "status": result.data.status,
            "name": result.data.name
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("updated_by")
    )
    async def update_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        updated_by: UUID,
        **updates
    ) -> ServiceResult[CapExProposal]:
        """Update a CapEx proposal"""
        logger.info("="*80)
        logger.info(f"[UPDATE_PROPOSAL] Starting update for proposal {proposal_id}")
        logger.info(f"Updated by: {updated_by}")
        logger.info(f"Updates requested: {list(updates.keys())}")
        logger.info("-"*40)

        # Log each update field
        for key, value in updates.items():
            if key == 'workflow_state':
                logger.info(f"  {key}: {value if value else '{}'}")
            else:
                logger.info(f"  {key}: {value}")
        logger.info("-"*40)

        # Use repository to fetch proposal (clean architecture)
        proposal = await self._proposal_repo.find_by_id(proposal_id)

        if not proposal:
            logger.error(f"[ERROR] Proposal {proposal_id} not found in database")
            return ServiceResult.error_result(
                message="Proposal not found",
                errors=["PROPOSAL_NOT_FOUND"]
            )

        logger.info(f"[CURRENT STATE] Found proposal:")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - locked_at: {proposal.locked_at if hasattr(proposal, 'locked_at') else 'N/A'}")
        logger.info(f"  - locked_by: {proposal.locked_by if hasattr(proposal, 'locked_by') else 'N/A'}")
        logger.info(f"  - lock_reason: {proposal.lock_reason if hasattr(proposal, 'lock_reason') else 'N/A'}")

        # Check if this is a system update (includes is_locked, status, workflow fields)
        system_fields = {'is_locked', 'locked_at', 'locked_by', 'lock_reason',  # Lock fields
                        'status', 'workflow_definition_id', 'workflow_run_id',
                        'workflow_state', 'submitted_by', 'submitted_at', 'approved_by',
                        'approved_at', 'rejection_reason', 'notes_for_approval'}
        is_system_update = any(field in updates for field in system_fields)
        logger.info(f"[VALIDATION] Is system update: {is_system_update}")

        if is_system_update:
            logger.info(f"  System fields being updated: {[f for f in updates.keys() if f in system_fields]}")

        # If proposal is locked and this isn't a system update, reject the change
        if proposal.is_locked and not is_system_update:
            logger.warning(f"[LOCKED] Attempt to update locked proposal {proposal_id}")
            logger.warning(f"  Requested non-system updates: {[k for k in updates.keys() if k not in system_fields]}")
            raise ValueError(f"Proposal is locked and cannot be modified")

        # Only allow non-system updates if proposal is in draft or returned status
        if not is_system_update and proposal.status not in ["draft", "returned"]:
            logger.warning(f"[STATUS CHECK] Cannot update proposal in {proposal.status} status")
            raise ValueError(f"Cannot update proposal in {proposal.status} status")

        # Update fields
        logger.info("[UPDATING FIELDS]")
        for key, value in updates.items():
            if hasattr(proposal, key) and value is not None:
                old_value = getattr(proposal, key)
                setattr(proposal, key, value)
                new_value = getattr(proposal, key)

                # Log the change
                if key == 'workflow_state':
                    logger.info(f"  {key}: Updated")
                elif old_value != new_value:
                    logger.info(f"  {key}: {old_value} -> {new_value}")
                else:
                    logger.info(f"  {key}: No change ({new_value})")

        proposal.updated_by = updated_by
        logger.info(f"  updated_by: {updated_by}")

        # Log the final state before flush
        logger.info("[FINAL STATE BEFORE FLUSH]")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - workflow_run_id: {proposal.workflow_run_id}")

        # Force flush to ensure changes are persisted
        logger.info("[DATABASE] Flushing changes to database...")
        await session.flush()

        # Verify the changes after flush
        logger.info("[VERIFICATION AFTER FLUSH]")
        logger.info(f"  - Status: {proposal.status}")
        logger.info(f"  - is_locked: {proposal.is_locked}")
        logger.info(f"  - workflow_run_id: {proposal.workflow_run_id}")

        logger.info(f"[SUCCESS] Proposal {proposal_id} updated successfully")
        logger.info("="*80)

        return ServiceResult.success_result(
            message="Proposal updated successfully",
            data=proposal
        )

    @audit_event(
        event_type="proposal.submitted",
        entity_type="proposal",
        extract_entity_id=lambda result: UUID(result.data.get("proposal_id")) if result.data and result.data.get("proposal_id") else None,
        extract_account_id=lambda args, kwargs, result: (
            UUID(result.data.get("account_id"))
            if result.data and result.data.get("account_id")
            else None
        ),
        extract_payload=lambda args, kwargs, result: {
            "proposal_id": result.data.get("proposal_id"),
            "status": result.data.get("status"),
            "workflow_started": result.data.get("workflow_started", False),
            "notes_provided": bool(kwargs.get("notes"))
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("user_id")
    )
    async def submit_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        notes: Optional[str] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Submit a proposal for approval workflow with comprehensive logging.

        Args:
            proposal_id: UUID of the proposal to submit
            user_id: UUID of the user submitting the proposal
            notes: Optional submission notes

        Returns:
            ServiceResult with submission status and data
        """
        # Enhanced logging for proposal submission
        self.logger.info(
            f"Submitting proposal {proposal_id} for approval",
            extra={
                'proposal_id': str(proposal_id),
                'user_id': str(user_id),
                'has_notes': bool(notes),
                'notes_length': len(notes) if notes else 0,
                'event': 'PROPOSAL_SUBMITTED'
            }
        )

        try:
            # Get the proposal
            proposal = await self.get_proposal(proposal_id)
            if not proposal:
                return ServiceResult.error_result(
                    message="Proposal not found",
                    errors=["PROPOSAL_NOT_FOUND"],
                    metadata={"proposal_id": str(proposal_id)}
                )

            # Validate proposal can be submitted with detailed logging
            if proposal.status != "draft":
                self.logger.warning(
                    f"Business rule violation: Proposal {proposal_id} cannot be submitted from status {proposal.status}",
                    extra={
                        'rule': "proposal_must_be_draft_for_submission",
                        'entity_type': "CapExProposal",
                        'entity_id': str(proposal_id),
                        'current_status': proposal.status,
                        'expected_status': 'draft',
                        'user_id': str(user_id),
                        'submission_attempt_count': proposal.submission_count or 0
                    }
                )

                return ServiceResult.error_result(
                    message=f"Can only submit draft proposals. Current status: {proposal.status}",
                    errors=["INVALID_STATUS"],
                    metadata={
                        "current_status": proposal.status,
                        "proposal_id": str(proposal_id)
                    }
                )

            # Validate required fields for submission
            proposal_data = {
                'name': proposal.name,
                'description': proposal.description,
                'amount': proposal.amount,
                'justification': proposal.justification,
                'category': proposal.category,
                'priority': proposal.priority
            }

            try:
                await self._validate_required_fields(proposal_data, for_submission=True)
            except ValidationException as e:
                self.logger.warning(
                    f"Validation error for proposal submission: {str(e)}",
                    extra={
                        'field': 'required_fields_for_submission',
                        'value': proposal_data,
                        'rule': 'complete_submission_data',
                        'entity_type': 'CapExProposal',
                        'proposal_id': str(proposal_id)
                    }
                )

                return ServiceResult.error_result(
                    message=str(e),
                    errors=["MISSING_REQUIRED_FIELDS"],
                    metadata={"proposal_id": str(proposal_id)}
                )

            # Capture original state for audit
            original_state = {
                'status': proposal.status,
                'is_locked': proposal.is_locked,
                'submission_count': proposal.submission_count or 0
            }

            # Update proposal status and submission details
            proposal.status = "pending_approval"
            proposal.submitted_by = user_id
            proposal.submitted_at = datetime.now()
            proposal.submission_count = (proposal.submission_count or 0) + 1
            proposal.updated_by = user_id

            # Add submission notes if provided
            if notes:
                proposal.notes_for_approval = notes

            # Lock the proposal to prevent edits during approval
            proposal.is_locked = True
            proposal.locked_by = user_id
            proposal.locked_at = datetime.now()
            proposal.lock_reason = "Submitted for approval"

            # Log state changes before flush
            self.service_logger.logger.info(
                f"Updating proposal status: {original_state['status']} -> pending_approval",
                extra={
                    'proposal_id': str(proposal_id),
                    'original_status': original_state['status'],
                    'new_status': 'pending_approval',
                    'submission_count': proposal.submission_count,
                    'locked': True
                }
            )

            await self.session.flush()

            # Log business event and audit trail
            log_proposal_event(
                event=CapExProposalBusinessEvents.PROPOSAL_SUBMITTED,
                message=f"Proposal {proposal.proposal_no} submitted for approval",
                proposal_id=proposal.id,
                user_id=user_id,
                extra={
                    'proposal_no': proposal.proposal_no,
                    'amount': float(proposal.amount),
                    'category': proposal.category,
                    'submission_count': proposal.submission_count,
                    'has_notes': bool(notes)
                }
            )

            log_audit_trail(
                action="SUBMIT",
                entity_type="CapExProposal",
                entity_id=proposal.id,
                user_id=user_id,
                changes={
                    'status': {'old': original_state['status'], 'new': 'pending_approval'},
                    'is_locked': {'old': original_state['is_locked'], 'new': True},
                    'submission_count': {'old': original_state['submission_count'], 'new': proposal.submission_count},
                    'submitted_at': {'old': None, 'new': proposal.submitted_at.isoformat()}
                },
                extra={
                    'submission_notes': bool(notes),
                    'lock_reason': proposal.lock_reason
                }
            )

            # Prepare response data
            result_data = {
                "proposal_id": str(proposal.id),
                "account_id": str(proposal.account_id),
                "status": proposal.status,
                "workflow_started": False,
                "proposal": {
                    "id": str(proposal.id),
                    "proposal_no": proposal.proposal_no,
                    "name": proposal.name,
                    "status": proposal.status,
                    "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                    "submission_count": proposal.submission_count,
                    "is_locked": proposal.is_locked
                }
            }

            # ========== AUTO-START WORKFLOW (NEW) ==========
            workflow_run_id = await self._auto_start_workflow_for_proposal(proposal, user_id)

            if workflow_run_id:
                proposal.workflow_run_id = workflow_run_id
                await self.session.flush()

                result_data["workflow_run_id"] = str(workflow_run_id)
                result_data["workflow_started"] = True

                self.logger.info(
                    f"🚀 Workflow auto-started | "
                    f"proposal={proposal.proposal_no} | "
                    f"workflow_run={workflow_run_id}"
                )

            # Final success logging
            self.service_logger.logger.info(
                f"Proposal submitted successfully: {proposal.proposal_no}",
                extra={
                    'proposal_id': str(proposal_id),
                    'proposal_no': proposal.proposal_no,
                    'status': proposal.status,
                    'submission_count': proposal.submission_count,
                    'is_locked': proposal.is_locked,
                    'workflow_run_id': str(workflow_run_id) if workflow_run_id else None,
                    'operation_success': True
                }
            )

            return ServiceResult.success_result(
                message=f"Proposal {proposal.proposal_no} submitted for approval",
                data=result_data,
                metadata={
                    "proposal_no": proposal.proposal_no,
                    "status": proposal.status,
                    "submission_count": proposal.submission_count,
                    "workflow_run_id": str(workflow_run_id) if workflow_run_id else None
                }
            )

        except Exception as e:
            # Enhanced error logging with context
            self.service_logger.logger.error(
                f"Error submitting proposal {proposal_id}: {str(e)}",
                extra={
                    'proposal_id': str(proposal_id),
                    'user_id': str(user_id),
                    'error_type': type(e).__name__,
                    'operation': 'submit_proposal',
                    'has_notes': bool(notes)
                }
            )
            logger.error(f"Error submitting proposal: {e}", exc_info=True)

            return ServiceResult.error_result(
                message="Failed to submit proposal",
                errors=["SYSTEM_ERROR"],
                metadata={
                    "error_type": type(e).__name__,
                    "proposal_id": str(proposal_id)
                }
            )

    # @transactional()
    # @audit_event(
    #     event_type="proposal.approved",
    #     entity_type="proposal",
    #     extract_entity_id=lambda result: result.data.get('id') if result.data else None,
    #     extract_payload=lambda args, kwargs, result: {
    #         "name": result.data.get('name'),
    #         "approved_amount": str(result.data.get('approved_amount')) if result.data.get('approved_amount') else None,
    #         "requested_amount": str(result.data.get('amount')),
    #         "status": result.data.get('status'),
    #         "comments": kwargs.get("comments")
    #     } if result.data else {},
    #     extract_actor_id=lambda args, kwargs: kwargs.get("approved_by")
    # )
    async def update_proposal_status(
        self,
        proposal_id: UUID,
        status: str,
        approved_by: Optional[UUID] = None,
        approved_at: Optional[Any] = None,
        approval_notes: Optional[str] = None,
        rejection_reason: Optional[str] = None,
        workflow_state: Optional[Dict[str, Any]] = None
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Update proposal status and related fields.

        Args:
            proposal_id: Proposal ID
            status: New status
            approved_by: User who approved (for approved status)
            approved_at: Approval timestamp
            approval_notes: Approval notes
            rejection_reason: Rejection reason (for rejected status)
            workflow_state: Workflow state updates

        Returns:
            ServiceResult with update status
        """
        try:
            proposal = await self.get_proposal(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Update status
            proposal.status = status

            # Update approval fields if approved
            if status == "approved" and approved_by:
                proposal.approved_by = approved_by
                proposal.approved_at = approved_at
                proposal.approval_notes = approval_notes

            # Update rejection fields if rejected
            if status == "rejected" and rejection_reason:
                proposal.rejection_reason = rejection_reason
                if workflow_state:
                    proposal.workflow_state = proposal.workflow_state or {}
                    proposal.workflow_state.update(workflow_state)

            await self.session.flush()  # Use flush instead of commit - let transaction decorator handle commit

            return ServiceResult.success_result(
                message="Proposal status updated successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "status": status,
                    "updated_at": datetime.utcnow().isoformat()
                }
            )

        except Exception as e:
            logger.error(f"Error updating proposal status {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to update proposal status",
                errors=[f"Error updating status: {str(e)}"]
            )

    async def submit_proposal(
        self,
        proposal_id: UUID,
        submission_data: Dict[str, Any],
        submitted_by: UUID
    ) -> Dict[str, Any]:
        """
        Submit proposal for approval workflow.

        This method handles:
        1. Status update to pending_approval
        2. Cross-utilization request creation (if needed)
        3. Budget reservation (if needed)
        4. Workflow resolution
        5. Workflow execution
        6. Audit trail creation

        Args:
            proposal_id: Proposal ID to submit
            submission_data: Additional data (cross_util_initiator_selections, etc.)
            submitted_by: User ID submitting the proposal

        Returns:
            Dict with proposal_id, workflow_run_id, cross_util_request_id, status

        Raises:
            ResourceNotFoundException: Proposal not found
            BusinessException: Validation or business rule failures
        """
        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
        from core_platform.services.finance.capex.helpers.budget_check_helper import BudgetCheckHelper
        from core_platform.services.finance.capex.workflow_resolution_service import WorkflowResolutionService
        from core_platform.services.workflow.execution.workflow_executor import WorkflowExecutor
        from core_platform.entities.workflow.workflow_definition import WorkflowDefinition
        from core_platform.exceptions import BusinessException
        from uuid import uuid4

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"📤 SUBMITTING PROPOSAL\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Get proposal
        proposal = await self._proposal_repo.get_by_id(proposal_id)
        if not proposal:
            raise ResourceNotFoundException(f"Proposal {proposal_id} not found")

        logger.info(
            f"Proposal ID: {proposal_id}\n"
            f"Proposal No: {proposal.proposal_no}\n"
            f"Amount: ₹{proposal.amount:,.2f}\n"
            f"Current Status: {proposal.status}\n"
            f"Cross-Util: {proposal.cross_util_type or 'None'}\n"
            f"Department: {proposal.department_id}\n"
            f"Submitted By: {submitted_by}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        # Idempotency check: If already submitted, return existing workflow
        if proposal.status == 'pending_approval' and proposal.workflow_run_id:
            logger.info(
                f"ℹ️  IDEMPOTENCY: Proposal already submitted\n"
                f"   Returning existing workflow: {proposal.workflow_run_id}\n"
                f"   Submission count: {proposal.submission_count}"
            )
            return {
                "proposal_id": str(proposal_id),
                "workflow_run_id": proposal.workflow_run_id,
                "cross_util_request_id": None,
                "status": proposal.status,
                "workflow_triggered": True,
                "idempotent": True,
                "message": "Proposal already submitted"
            }

        # Validate status transition
        self._validate_status_transition(
            from_status=proposal.status,
            to_status='pending_approval',
            proposal_id=proposal_id
        )

        # Update status
        proposal.status = 'pending_approval'
        proposal.submitted_by = submitted_by
        proposal.submitted_at = datetime.utcnow()
        proposal.submission_count = (proposal.submission_count or 0) + 1

        # Handle cross-utilization
        cross_util_request_id = None
        if proposal.cross_util_type in ['internal', 'external']:
            cross_util_request_id = await self._handle_cross_util_submission(
                proposal=proposal,
                submission_data=submission_data,
                submitted_by=submitted_by
            )
        else:
            # For non-cross-util proposals, reserve budget from department
            if proposal.category == 'budgeted' and proposal.department_id:
                await self._reserve_proposal_budget(
                    proposal=proposal,
                    reserved_by=submitted_by
                )

        # Resolve and create workflow
        workflow_id = await self._resolve_and_create_workflow(
            proposal=proposal,
            cross_util_request_id=cross_util_request_id,
            submitted_by=submitted_by
        )

        # Execute workflow
        workflow_run_id = await self._execute_workflow(
            proposal=proposal,
            workflow_id=workflow_id,
            submission_data=submission_data,
            submitted_by=submitted_by
        )

        # Create audit trail
        await self._create_submission_audit_trail(
            proposal=proposal,
            submitted_by=submitted_by,
            workflow_run_id=workflow_run_id,
            cross_util_request_id=cross_util_request_id
        )

        await self.session.flush()

        logger.info(
            f"═══════════════════════════════════════════════════════════\n"
            f"✅ PROPOSAL SUBMITTED SUCCESSFULLY\n"
            f"═══════════════════════════════════════════════════════════\n"
            f"Proposal ID: {proposal_id}\n"
            f"Workflow Run ID: {workflow_run_id}\n"
            f"Cross-Util Request: {cross_util_request_id or 'None'}\n"
            f"Status: {proposal.status}\n"
            f"═══════════════════════════════════════════════════════════"
        )

        return {
            "proposal_id": str(proposal_id),
            "workflow_run_id": workflow_run_id,
            "cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None,
            "status": proposal.status,
            "workflow_triggered": workflow_run_id is not None
        }

    async def _handle_cross_util_submission(
        self,
        proposal: CapExProposal,
        submission_data: Dict[str, Any],
        submitted_by: UUID
    ) -> Optional[UUID]:
        """
        Handle cross-utilization request creation and budget allocation.

        For internal: Creates request + allocations from initiator selections
        For external: Creates request with shortfall amount
        """
        from core_platform.services.finance.cross_utilization_service import CrossUtilizationService
        from core_platform.services.finance.capex.helpers.budget_check_helper import BudgetCheckHelper
        from decimal import Decimal

        logger.info(
            f"┌─────────────────────────────────────────────────────────┐\n"
            f"│ 🔄 HANDLING CROSS-UTILIZATION                           │\n"
            f"└─────────────────────────────────────────────────────────┘\n"
            f"Type: {proposal.cross_util_type}"
        )

        # Calculate shortfall
        budget_checker = BudgetCheckHelper(self.session)
        budget_status = await budget_checker.check_proposal_budget(proposal.id)

        logger.info(
            f"  💰 Budget Status:\n"
            f"    - Required: ₹{budget_status.required:,.2f}\n"
            f"    - Available: ₹{budget_status.available:,.2f}\n"
            f"    - Shortfall: ₹{budget_status.shortfall:,.2f}"
        )

        # Create cross-util service
        cross_util_service = CrossUtilizationService(self.session)

        # Create cross-util request
        request = await cross_util_service.create_request(
            account_id=proposal.account_id,
            workspace_id=proposal.workspace_id if proposal.cross_util_type == 'internal' else None,
            playbook_id=proposal.playbook_id,
            triggering_entity_type='CapExProposal',
            triggering_entity_id=proposal.id,
            requesting_entity_type='Department',
            requesting_entity_id=proposal.department_id,
            request_type=proposal.cross_util_type,
            requested_amount=budget_status.shortfall,
            justification=f"Cross-utilization for {proposal.proposal_no}: {proposal.name}",
            initiated_by=submitted_by
        )

        logger.info(
            f"  ✓ CrossUtilizationRequest Created:\n"
            f"    - Request ID: {request.id}\n"
            f"    - Type: {proposal.cross_util_type}\n"
            f"    - Amount: ₹{budget_status.shortfall:,.2f}"
        )

        # For internal cross-util, create allocations from initiator selections
        if proposal.cross_util_type == 'internal':
            selections = submission_data.get('cross_util_initiator_selections', [])
            if selections and len(selections) > 0:
                logger.info(f"  📋 Processing {len(selections)} initiator selection(s)...")

                project_allocations = [
                    {
                        'aop_project_id': sel['project_id'],
                        'allocated_amount': sel['amount']
                    }
                    for sel in selections
                ]

                alloc_result = await cross_util_service.allocate_from_projects(
                    request_id=request.id,
                    account_id=proposal.account_id,
                    project_allocations=project_allocations,
                    allocated_by=submitted_by
                )

                # Update request status
                request.status = 'allocated'

                logger.info(
                    f"  ✓ Allocations Created:\n"
                    f"    - Total Allocated: ₹{alloc_result.data.get('total_allocated', 0):,.2f}\n"
                    f"    - Count: {alloc_result.data.get('allocations_count', 0)}\n"
                    f"    - Status: allocated"
                )
            else:
                logger.warning(f"  ⚠️  No initiator selections provided for internal cross-util")

        return request.id

    async def _resolve_and_create_workflow(
        self,
        proposal: CapExProposal,
        cross_util_request_id: Optional[UUID],
        submitted_by: UUID
    ) -> UUID:
        """
        Resolve workflow definition for proposal and create WorkflowDefinition entity.
        """
        from core_platform.services.finance.capex.workflow_resolution_service import WorkflowResolutionService
        from core_platform.entities.workflow.workflow_definition import WorkflowDefinition
        from core_platform.exceptions import BusinessException
        from uuid import uuid4

        logger.info(f"┌─────────────────────────────────────────────────────────┐")
        logger.info(f"│ 🔍 RESOLVING WORKFLOW                                   │")
        logger.info(f"└─────────────────────────────────────────────────────────┘")

        # Check if workflow already exists
        if proposal.workflow_definition_id:
            logger.info(f"  ✓ Using existing workflow: {proposal.workflow_definition_id}")
            return proposal.workflow_definition_id

        # Resolve workflow dynamically
        resolution_service = WorkflowResolutionService(self.session)

        try:
            workflow_def = await resolution_service.resolve_workflow_for_proposal(
                proposal,
                cross_util_request_id=cross_util_request_id
            )

            logger.info(
                f"  ✓ Workflow Resolved:\n"
                f"    - Matrix: {workflow_def.get('matched_matrix_name', 'N/A')}\n"
                f"    - Steps: {len(workflow_def.get('steps', []))}\n"
                f"    - Approval Levels: {len([s for s in workflow_def.get('steps', []) if s.get('type') == 'approval'])}"
            )

            # Create WorkflowDefinition entity
            workflow_workspace_id = proposal.workspace_id or proposal.account_id

            workflow_definition = WorkflowDefinition(
                id=uuid4(),
                name=f"Approval: {proposal.proposal_no} - {proposal.name}",
                workflow_type='capex_approval',
                workflow_flavor='programmatic',  # Programmatic workflow, not visual
                domain='finance',
                entity_type='capex_proposal',
                definition=workflow_def,
                ui_definition=None,  # No React Flow JSON (programmatic only)
                is_active=True,
                account_id=str(proposal.account_id),
                workspace_id=str(workflow_workspace_id) if workflow_workspace_id else None,
                created_by=submitted_by,
                settings={
                    'created_from': 'capex_workflow_resolution',
                    'is_programmatic': True,
                    'cannot_edit_ui': True,
                    'generated_by': 'WorkflowResolutionService',
                    'proposal_id': str(proposal.id),
                    'matched_matrix_id': str(workflow_def.get('matched_matrix_id')) if workflow_def.get('matched_matrix_id') else None,
                    'total_approval_levels': workflow_def.get('total_approval_levels', 0),
                    'needs_cross_util': workflow_def.get('needs_cross_util', False)
                }
            )

            self.session.add(workflow_definition)
            await self.session.flush()

            # Store in proposal
            proposal.workflow_definition_id = workflow_definition.id
            proposal.workflow_metadata = {
                'resolved_workflow': workflow_def,
                'resolved_at': datetime.utcnow().isoformat(),
                'resolved_by': str(submitted_by),
                'cross_util_request_id': str(cross_util_request_id) if cross_util_request_id else None
            }

            logger.info(f"  ✓ WorkflowDefinition created: {workflow_definition.id}")

            return workflow_definition.id

        except BusinessException as e:
            logger.error(f"  ❌ Workflow resolution failed: {e}")
            raise

    async def _execute_workflow(
        self,
        proposal: CapExProposal,
        workflow_id: UUID,
        submission_data: Dict[str, Any],
        submitted_by: UUID
    ) -> Optional[str]:
        """
        Execute workflow via Temporal.
        """
        from core_platform.services.workflow.execution.workflow_executor import WorkflowExecutor

        logger.info(f"┌─────────────────────────────────────────────────────────┐")
        logger.info(f"│ 🚀 EXECUTING WORKFLOW                                   │")
        logger.info(f"└─────────────────────────────────────────────────────────┘")
        logger.info(f"Workflow ID: {workflow_id}")

        executor = WorkflowExecutor(self.session)

        workflow_result = await executor.execute_workflow(
            workflow_id=workflow_id,
            entity_type="capex_proposal",
            entity_id=proposal.id,
            inputs={
                "submitter_id": str(submitted_by),
                "amount": float(proposal.amount) if proposal.amount else 0,
                **submission_data
            },
            account_id=proposal.account_id,
            workspace_id=proposal.workspace_id or proposal.account_id,
            started_by=submitted_by
        )

        if workflow_result.success:
            workflow_run_id = workflow_result.data.get("workflow_run_id")
            proposal.workflow_run_id = workflow_run_id

            logger.info(
                f"  ✓ Workflow Execution SUCCESS:\n"
                f"    - Run ID: {workflow_run_id}"
            )

            return workflow_run_id
        else:
            logger.warning(
                f"  ⚠️  Workflow Execution FAILED:\n"
                f"    - Message: {workflow_result.message}"
            )
            return None

    async def _get_department_budget_allocation(
        self,
        department_id: UUID,
        fiscal_year: int
    ) -> Optional[BudgetAllocation]:
        """
        Get budget allocation for a department and fiscal year.

        Args:
            department_id: Department ID
            fiscal_year: Fiscal year

        Returns:
            BudgetAllocation or None if not found
        """
        from sqlalchemy import select, and_

        stmt = select(BudgetAllocation).where(
            and_(
                BudgetAllocation.department_id == department_id,
                BudgetAllocation.fiscal_year == fiscal_year,
                BudgetAllocation.budget_type == 'capex',
                BudgetAllocation.is_active == True
            )
        ).limit(1)

        result = await self.session.execute(stmt)
        budget_alloc = result.scalar_one_or_none()

        if budget_alloc:
            logger.info(
                f"  Found budget allocation for dept {department_id}: "
                f"₹{budget_alloc.available_budget:,.2f} available"
            )
        else:
            logger.warning(f"  No budget allocation found for dept {department_id}, FY{fiscal_year}")

        return budget_alloc

    async def _reserve_proposal_budget(
        self,
        proposal: CapExProposal,
        reserved_by: UUID
    ):
        """
        Reserve budget when proposal is submitted (for non-cross-util proposals).

        Args:
            proposal: Proposal entity
            reserved_by: User ID reserving the budget
        """
        from core_platform.services.finance.budget_tracking_service import BudgetTrackingService

        logger.info(f"  💰 Reserving budget for non-cross-util proposal...")

        # Get department budget allocation
        fiscal_year = proposal.fiscal_year if hasattr(proposal, 'fiscal_year') and proposal.fiscal_year else datetime.now().year

        budget_alloc = await self._get_department_budget_allocation(
            department_id=proposal.department_id,
            fiscal_year=fiscal_year
        )

        if not budget_alloc:
            logger.warning(
                f"  ⚠️  No budget allocation found for department {proposal.department_id}\n"
                f"    Proposal will proceed without budget reservation\n"
                f"    Consider creating department budget allocation"
            )
            return

        # Check if enough budget available
        if budget_alloc.available_budget < proposal.amount:
            logger.warning(
                f"  ⚠️  Insufficient budget:\n"
                f"    Available: ₹{budget_alloc.available_budget:,.2f}\n"
                f"    Required: ₹{proposal.amount:,.2f}\n"
                f"    Shortfall: ₹{proposal.amount - budget_alloc.available_budget:,.2f}"
            )
            # Don't block - let it proceed (might trigger cross-util later)
            return

        # Reserve budget
        budget_tracking = BudgetTrackingService(self.session)

        result = await budget_tracking.reserve_budget(
            budget_allocation_id=budget_alloc.id,
            amount=proposal.amount,
            entity_type='CapExProposal',
            entity_id=proposal.id,
            reserved_by=reserved_by,
            notes=f"Budget reserved for proposal {proposal.proposal_no}",
            expires_in_days=30  # Auto-release after 30 days if stalled
        )

        if result.success:
            reservation = result.data
            logger.info(
                f"  ✓ Budget Reserved:\n"
                f"    Amount: ₹{proposal.amount:,.2f}\n"
                f"    From: Department {proposal.department_id}\n"
                f"    Reservation ID: {reservation.id}\n"
                f"    Available after: ₹{budget_alloc.available_budget:,.2f}"
            )
        else:
            logger.error(f"  ❌ Failed to reserve budget: {result.message}")
            raise BusinessException(f"Failed to reserve budget: {result.message}")

    async def _create_proposal_creation_audit_trail(
        self,
        proposal: CapExProposal,
        created_by: UUID
    ):
        """
        Create audit trail for proposal creation.
        """
        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        from uuid import uuid4
        from decimal import Decimal

        logger.info(f"  📝 Creating creation audit trail...")

        movement = CapExBudgetMovement(
            id=uuid4(),
            proposal_id=proposal.id,
            movement_type='create',
            from_entity_type=None,
            from_entity_id=None,
            to_entity_type='CapExProposal',
            to_entity_id=proposal.id,
            amount=proposal.amount,
            before_allocated=Decimal(0),
            after_allocated=Decimal(0),  # Just created, not allocated yet
            cross_util_request_id=None,
            performed_by=created_by,
            reason="Proposal created as draft",
            context={
                "proposal_no": proposal.proposal_no,
                "proposal_name": proposal.name,
                "category": proposal.category,
                "priority": proposal.priority,
                "department_id": str(proposal.department_id) if proposal.department_id else None,
                "aop_project_id": str(proposal.aop_project_id) if proposal.aop_project_id else None,
                "cross_util_type": proposal.cross_util_type,
                "status": proposal.status,
                "currency": proposal.currency
            }
        )

        self.session.add(movement)
        logger.info(f"  ✓ Creation audit trail created: {movement.id}")

    async def _create_submission_audit_trail(
        self,
        proposal: CapExProposal,
        submitted_by: UUID,
        workflow_run_id: Optional[str],
        cross_util_request_id: Optional[UUID]
    ):
        """
        Create audit trail for proposal submission.
        """
        from core_platform.entities.finance.capex.budget_movement import CapExBudgetMovement
        from uuid import uuid4
        from decimal import Decimal

        logger.info(f"  📝 Creating submission audit trail...")

        movement = CapExBudgetMovement(
            id=uuid4(),
            proposal_id=proposal.id,
            movement_type='submit',
            from_entity_type='CapExProposal',
            from_entity_id=proposal.id,
            to_entity_type='Workflow',
            to_entity_id=UUID(workflow_run_id) if workflow_run_id else None,
            amount=proposal.amount,
            before_allocated=Decimal(0),
            after_allocated=Decimal(0),  # Not yet allocated
            cross_util_request_id=cross_util_request_id,
            performed_by=submitted_by,
            reason="Proposal submitted for approval",
            context={
                "proposal_no": proposal.proposal_no,
                "proposal_name": proposal.name,
                "category": proposal.category,
                "department_id": str(proposal.department_id) if proposal.department_id else None,
                "workflow_run_id": workflow_run_id,
                "cross_util_request_id": str(cross_util_request_id) if cross_util_request_id else None,
                "cross_util_type": proposal.cross_util_type,
                "status": proposal.status,
                "submission_count": proposal.submission_count
            }
        )

        self.session.add(movement)
        logger.info(f"  ✓ Submission audit trail created: {movement.id}")

    @audit_event(
        event_type="proposal.deleted",
        entity_type="proposal",
        extract_entity_id=lambda result: UUID(result.data.get("proposal_id")) if result.data and result.data.get("proposal_id") else None,
        extract_account_id=lambda args, kwargs, result: (
            UUID(result.data.get("account_id"))
            if result.data and result.data.get("account_id")
            else None
        ),
        extract_payload=lambda args, kwargs, result: {
            "proposal_id": result.data.get("proposal_id"),
            "deleted_at": result.data.get("deleted_at"),
            "status": result.data.get("status")
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("deleted_by")
    )
    @transactional()
    async def delete_proposal(
        self,
        proposal_id: UUID,
        deleted_by: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Soft delete a CapEx proposal.

        Args:
            proposal_id: Proposal ID to delete
            deleted_by: User ID who deleted the proposal

        Returns:
            ServiceResult with deletion status
        """
        try:
            # Get the proposal
            proposal = await self.get_proposal(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Check if proposal can be deleted (only draft or returned proposals)
            if proposal.status not in ["draft", "returned"]:
                return ServiceResult.error_result(
                    message=f"Cannot delete proposal in {proposal.status} status",
                    errors=["INVALID_STATUS_FOR_DELETION"]
                )

            # Check if proposal is locked
            if proposal.is_locked:
                return ServiceResult.error_result(
                    message="Cannot delete locked proposal",
                    errors=["PROPOSAL_LOCKED"]
                )

            # Soft delete by setting status to cancelled
            proposal.status = "cancelled"
            proposal.updated_by = deleted_by
            proposal.updated_at = datetime.utcnow()

            # Add deletion metadata
            if not proposal.workflow_state:
                proposal.workflow_state = {}
            proposal.workflow_state.update({
                "deleted_by": str(deleted_by),
                "deleted_at": datetime.utcnow().isoformat(),
                "deletion_reason": "User initiated deletion"
            })

            await self.session.flush()

            return ServiceResult.success_result(
                message="Proposal deleted successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "account_id": str(proposal.account_id),
                    "status": "cancelled",
                    "deleted_at": datetime.utcnow().isoformat(),
                    "deleted_by": str(deleted_by)
                }
            )

        except Exception as e:
            logger.error(f"Error deleting proposal {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to delete proposal",
                errors=[f"Error deleting proposal: {str(e)}"]
            )

    async def get_workflow_status(
        self,
        proposal_id: UUID,
        account_id: UUID
    ) -> ServiceResult[Dict[str, Any]]:
        """
        Get workflow status for a proposal.

        Args:
            proposal_id: Proposal ID
            account_id: Account ID for validation

        Returns:
            ServiceResult with workflow status information
        """
        try:
            # Get the proposal
            proposal = await self.get_proposal(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            # Check if proposal has a workflow run
            if not proposal.workflow_run_id:
                return ServiceResult.success_result(
                    message="No workflow associated with this proposal",
                    data={
                        "proposal_id": str(proposal_id),
                        "workflow_status": "no_workflow",
                        "status": proposal.status,
                        "workflow_run_id": None
                    }
                )

            # Get workflow status from WorkflowRun entity
            from core_platform.repositories.workflow import WorkflowRunRepository
            workflow_run_repo = WorkflowRunRepository(self.session)

            workflow_run = await workflow_run_repo.get_by_id(proposal.workflow_run_id)

            if not workflow_run:
                return ServiceResult.error_result(
                    message="Workflow run not found",
                    errors=["WORKFLOW_RUN_NOT_FOUND"]
                )

            workflow_status = {
                "status": workflow_run.status,
                "started_at": workflow_run.started_at.isoformat() if workflow_run.started_at else None,
                "completed_at": workflow_run.completed_at.isoformat() if workflow_run.completed_at else None,
                "current_step": workflow_run.current_step,
                "error": workflow_run.error_message
            }

            return ServiceResult.success_result(
                message="Workflow status retrieved successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "workflow_run_id": str(proposal.workflow_run_id),
                    "proposal_status": proposal.status,
                    "workflow": workflow_status
                }
            )

        except Exception as e:
            logger.error(f"Error getting workflow status for proposal {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get workflow status",
                errors=[f"Error getting workflow status: {str(e)}"]
            )

    async def get_proposal_timeline(
        self,
        proposal_id: UUID,
        account_id: UUID
    ) -> ServiceResult:
        """
        Get visual timeline of proposal lifecycle events.

        Returns a chronological list of all significant events in the proposal's history.

        Args:
            proposal_id: ID of the proposal
            account_id: Account context for access control

        Returns:
            ServiceResult with timeline events
        """
        try:
            # Get the proposal
            proposal = await self.get_proposal(proposal_id)

            if not proposal:
                return ServiceResult.error_result(
                    message=f"Proposal {proposal_id} not found",
                    errors=["PROPOSAL_NOT_FOUND"]
                )

            timeline_events = []

            # Event 1: Proposal Created
            timeline_events.append({
                "type": "created",
                "timestamp": proposal.created_at.isoformat() if proposal.created_at else None,
                "user_id": str(proposal.created_by) if proposal.created_by else None,
                "user_name": await self._get_user_display_name(proposal.created_by) if proposal.created_by else "System",
                "description": "Proposal created",
                "icon": "plus-circle",
                "color": "blue",
                "metadata": {
                    "proposal_no": proposal.proposal_no,
                    "title": proposal.title,
                    "amount": float(proposal.amount) if proposal.amount else 0,
                    "currency": proposal.currency or "INR"
                }
            })

            # Event 2: Proposal Submitted
            if proposal.submitted_at:
                timeline_events.append({
                    "type": "submitted",
                    "timestamp": proposal.submitted_at.isoformat(),
                    "user_id": str(proposal.submitted_by) if proposal.submitted_by else None,
                    "user_name": await self._get_user_display_name(proposal.submitted_by) if proposal.submitted_by else "Unknown",
                    "description": "Submitted for approval",
                    "icon": "send",
                    "color": "purple",
                    "metadata": {}
                })

            # Event 3: Approval History
            if proposal.workflow_run_id:
                try:
                    from core_platform.services.finance.capex.approval_service import ApprovalService
                    approval_service = ApprovalService(self.session)

                    # Get approval history
                    approval_history = await approval_service.get_proposal_approval_history(proposal_id)
                    if approval_history.success and approval_history.data:
                        for approval in approval_history.data.get("approvals", []):
                            event_type = "approved" if approval.get("decision") == "APPROVED" else "rejected"
                            timeline_events.append({
                                "type": event_type,
                                "timestamp": approval.get("completed_at") or approval.get("created_at"),
                                "user_id": approval.get("approver_id"),
                                "user_name": approval.get("approver_name", "Unknown"),
                                "description": f"{approval.get('level', 'Level')} approval - {approval.get('decision', 'Unknown')}",
                                "icon": "check-circle" if event_type == "approved" else "x-circle",
                                "color": "green" if event_type == "approved" else "red",
                                "metadata": {
                                    "decision": approval.get("decision"),
                                    "notes": approval.get("notes"),
                                    "level": approval.get("level")
                                }
                            })
                except Exception as e:
                    logger.warning(f"Could not fetch approval history: {e}")

            # Event 4: Status Changes
            if proposal.status == "APPROVED" and proposal.approved_at:
                timeline_events.append({
                    "type": "status_change",
                    "timestamp": proposal.approved_at.isoformat(),
                    "user_id": str(proposal.approved_by) if proposal.approved_by else None,
                    "user_name": await self._get_user_display_name(proposal.approved_by) if proposal.approved_by else "System",
                    "description": "Proposal fully approved",
                    "icon": "check-square",
                    "color": "green",
                    "metadata": {
                        "status": "APPROVED"
                    }
                })
            elif proposal.status == "REJECTED":
                timeline_events.append({
                    "type": "status_change",
                    "timestamp": proposal.updated_at.isoformat() if proposal.updated_at else None,
                    "user_id": str(proposal.updated_by) if proposal.updated_by else None,
                    "user_name": await self._get_user_display_name(proposal.updated_by) if proposal.updated_by else "System",
                    "description": "Proposal rejected",
                    "icon": "x-square",
                    "color": "red",
                    "metadata": {
                        "status": "REJECTED"
                    }
                })

            # Event 5: Document Uploads (if we have attachment data)
            try:
                from core_platform.services.finance.capex.attachment_service import AttachmentService
                attachment_service = AttachmentService(self.session)

                attachments_result = await attachment_service.list_attachments(
                    entity_type="proposal",
                    entity_id=proposal_id,
                    account_id=account_id
                )

                if attachments_result.success and attachments_result.data:
                    for attachment in attachments_result.data.get("attachments", []):
                        timeline_events.append({
                            "type": "document_uploaded",
                            "timestamp": attachment.get("created_at"),
                            "user_id": attachment.get("uploaded_by_id"),
                            "user_name": attachment.get("uploaded_by_name", "Unknown"),
                            "description": f"Uploaded document: {attachment.get('filename', 'Unknown')}",
                            "icon": "file-text",
                            "color": "gray",
                            "metadata": {
                                "filename": attachment.get("filename"),
                                "file_size": attachment.get("file_size"),
                                "content_type": attachment.get("content_type")
                            }
                        })
            except Exception as e:
                logger.warning(f"Could not fetch attachments: {e}")

            # Sort timeline events by timestamp (most recent first)
            timeline_events.sort(key=lambda x: x["timestamp"] or "", reverse=False)

            return ServiceResult.success_result(
                message="Proposal timeline retrieved successfully",
                data={
                    "proposal_id": str(proposal_id),
                    "proposal_no": proposal.proposal_no,
                    "current_status": proposal.status,
                    "events": timeline_events,
                    "summary": {
                        "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
                        "submitted_at": proposal.submitted_at.isoformat() if proposal.submitted_at else None,
                        "approved_at": proposal.approved_at.isoformat() if proposal.approved_at else None,
                        "days_in_process": (
                            (proposal.approved_at - proposal.created_at).days
                            if proposal.approved_at and proposal.created_at
                            else (datetime.now(timezone.utc) - proposal.created_at).days
                            if proposal.created_at
                            else 0
                        ),
                        "total_events": len(timeline_events)
                    }
                }
            )

        except Exception as e:
            logger.error(f"Error getting proposal timeline for {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to get proposal timeline",
                errors=[f"Error getting timeline: {str(e)}"]
            )

    async def _get_user_display_name(self, user_id: UUID) -> str:
        """Helper to get user display name."""
        if not user_id:
            return "Unknown"

        try:
            from core_platform.services.core.user_service import UserService
            user_service = UserService(self.session)
            user_result = await user_service.get_user_by_id(user_id)

            if user_result.success and user_result.data:
                user = user_result.data
                return user.get("full_name") or user.get("email") or "Unknown"

            return "Unknown"
        except Exception:
            return "Unknown"

    # ========================================
    # Batch Operations for Performance
    # ========================================

    async def _enrich_proposals_batch(
        self,
        proposals: List[CapExProposal],
        workspace: Optional[Workspace] = None
    ) -> List[Dict[str, Any]]:
        """
        Batch enrich proposals to avoid N+1 queries.
        Optimized to minimize database queries.

        Args:
            proposals: List of proposal entities
            workspace: Optional workspace entity

        Returns:
            List of enriched proposal dictionaries
        """
        if not proposals:
            return []

        # Collect all IDs for batch operations
        proposal_ids = [p.id for p in proposals]
        user_ids = set()
        for p in proposals:
            # Audit fields from BaseEntity
            if p.created_by:
                user_ids.add(p.created_by)
            if p.updated_by:
                user_ids.add(p.updated_by)

            # Proposal-specific user fields
            if p.submitted_by:
                user_ids.add(p.submitted_by)
            if p.approved_by:
                user_ids.add(p.approved_by)

        # ========================================
        # Collect Basic Enrichment Data
        # ========================================

        # Collect department IDs for batch lookup
        department_ids = set()
        aop_project_ids = set()
        for p in proposals:
            if p.department_id:
                department_ids.add(p.department_id)
            if p.aop_project_id:
                aop_project_ids.add(p.aop_project_id)

        # Attachment counts (simple aggregation) - already loaded via eager loading
        attachment_counts = {}
        for p in proposals:
            # Check if attachments are loaded
            if hasattr(p, 'attachments'):
                count = len(p.attachments) if p.attachments else 0
                attachment_counts[p.id] = count
                if count > 0:
                    logger.debug(f"Proposal {p.id} has {count} attachments")
            else:
                attachment_counts[p.id] = 0
                logger.warning(f"Proposal {p.id} has no attachments attribute")

        # ========================================
        # Batch fetch all required data in parallel
        # ========================================

        # Fetch departments in batch using repository (clean architecture)
        departments_map = {}
        if department_ids:
            dept_repo = DepartmentRepository(self.session)
            departments = await dept_repo.get_many_by_ids(list(department_ids))
            departments_map = {d.id: d for d in departments}

        # Always try to fetch workflow runs for proposals
        workflow_runs_map = {}
        workflow_data_map = {}

        if proposals:
            # Use WorkflowExecutionService for batch workflow operations
            workflow_service = WorkflowExecutionService(self.session)

            # Get workflow runs in batch
            workflow_runs_map = await workflow_service.get_workflow_runs_batch(
                entity_ids=proposal_ids,
                entity_type='capex_proposal'
            )

            # Process workflow data in batch
            if workflow_runs_map:
                workflow_data_map = await workflow_service.process_workflow_data_batch(workflow_runs_map)

        # Fetch users using repository (clean architecture)
        users_map = {}
        if user_ids:
            user_repo = UserRepository(self.session)
            users = await user_repo.get_many_by_ids(list(user_ids))

            for user in users:
                users_map[user.id] = {
                    'id': user.id,
                    'email': user.email,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'display_name': f"{user.first_name} {user.last_name}".strip() if user.first_name or user.last_name else user.email,
                    'full_name': f"{user.first_name} {user.last_name}".strip() if user.first_name and user.last_name else None
                }

        # Extract workflow metrics from processed data
        workflow_progress_map = {}
        current_step_map = {}
        workflow_status_map = {}

        for prop_id, workflow_data in workflow_data_map.items():
            workflow_progress_map[prop_id] = workflow_data.get('progress')
            current_step_map[prop_id] = workflow_data.get('current_step')
            workflow_status_map[prop_id] = workflow_data.get('workflow_status')

        # Build enriched results without additional queries
        enriched_proposals = []
        for proposal in proposals:
            # Get all relevant users
            creator = users_map.get(proposal.created_by) if proposal.created_by else None
            updater = users_map.get(proposal.updated_by) if proposal.updated_by else None
            submitter = users_map.get(proposal.submitted_by) if proposal.submitted_by else None
            approver = users_map.get(proposal.approved_by) if proposal.approved_by else None

            # Get department name from batch-fetched departments
            department_name = None
            if proposal.department_id and proposal.department_id in departments_map:
                department_name = departments_map[proposal.department_id].name
            elif proposal.department:
                department_name = proposal.department.name
            elif proposal.aop_project and hasattr(proposal.aop_project, 'department_entity'):
                department_name = proposal.aop_project.department_entity.name if proposal.aop_project.department_entity else None


            # Calculate TAT (Turn Around Time)
            tat_display = None
            if proposal.submitted_at:
                from datetime import datetime, timezone

                # Make sure we have timezone-aware datetime for now
                now = datetime.now(timezone.utc)

                # Ensure submitted_at is timezone-aware
                submitted_at = proposal.submitted_at
                if submitted_at.tzinfo is None:
                    # If naive, assume UTC
                    submitted_at = submitted_at.replace(tzinfo=timezone.utc)

                if proposal.approved_at:
                    # Calculate from submission to approval
                    approved_at = proposal.approved_at
                    if approved_at.tzinfo is None:
                        approved_at = approved_at.replace(tzinfo=timezone.utc)
                    time_diff = approved_at - submitted_at
                elif proposal.status == 'rejected' and proposal.updated_at:
                    # Calculate from submission to rejection
                    updated_at = proposal.updated_at
                    if updated_at.tzinfo is None:
                        updated_at = updated_at.replace(tzinfo=timezone.utc)
                    time_diff = updated_at - submitted_at
                else:
                    # Calculate from submission to now (for pending proposals)
                    time_diff = now - submitted_at

                # Format TAT display
                days = time_diff.days
                hours = time_diff.seconds // 3600

                if days > 0:
                    tat_display = f"{days}d {hours}h"
                elif hours > 0:
                    tat_display = f"{hours}h"
                else:
                    minutes = time_diff.seconds // 60
                    tat_display = f"{minutes}m"

            # Build enriched data using pre-calculated values
            enriched = {
                # Core entity
                'proposal': proposal,

                # Organization context
                'workspace_name': workspace.name if workspace else None,
                'department_name': department_name,
                'aop_project_name': proposal.aop_project.name if proposal.aop_project else None,
                'aop_project_currency': proposal.aop_project.currency if proposal.aop_project else None,
                'currency': proposal.currency if hasattr(proposal, 'currency') else 'Lacs',

                # User names (properly mapped to actual entity fields)
                'creator_name': self._get_user_display_name(creator),           # created_by
                'updater_name': self._get_user_display_name(updater),           # updated_by
                'submitter_name': self._get_user_display_name(submitter),       # submitted_by
                'requester_name': self._get_user_display_name(creator),         # Use creator as requester
                'approver_name': self._get_user_display_name(approver),         # approved_by (final approver)

                # Workflow data (from WorkflowExecutionService)
                'workflow_progress': workflow_progress_map.get(proposal.id),
                'current_step': current_step_map.get(proposal.id),
                'workflow_status': workflow_status_map.get(proposal.id),

                # Attachment data
                'attachment_count': attachment_counts[proposal.id],

                # TAT display
                'tat_display': tat_display,
            }

            enriched_proposals.append(enriched)

        return enriched_proposals

    # Helper methods for list_proposals enrichment
    # Note: Workflow-specific methods have been moved to WorkflowExecutionService for better separation of concerns

    def _get_user_display_name(self, user: Optional[Dict[str, Any]]) -> Optional[str]:
        """Get user display name (full name or email fallback) from User entity or dict."""
        if not user:
            return None

        try:
            # Handle dict data (from UserService batch method)
            if isinstance(user, dict):
                # Try display_name first (computed in UserService)
                if user.get('display_name'):
                    return user['display_name']

                # Try full_name
                if user.get('full_name'):
                    return user['full_name']

                # Try first + last name
                first_name = user.get('first_name')
                last_name = user.get('last_name')
                if first_name and last_name:
                    return f"{first_name} {last_name}"
                elif first_name:
                    return first_name

                # Fallback to email
                return user.get('email', 'Unknown User')

            # Handle User entity (legacy support)
            # Try full name first
            if hasattr(user, 'full_name') and user.full_name:
                return user.full_name

            # Try first + last name
            if hasattr(user, 'first_name') and hasattr(user, 'last_name'):
                if user.first_name and user.last_name:
                    return f"{user.first_name} {user.last_name}"
                elif user.first_name:
                    return user.first_name

            # Fallback to email
            if hasattr(user, 'email') and user.email:
                return user.email

            return None

        except Exception as e:
            logger.warning(f"Error getting user display name: {e}")
            return None

    # ========================================
    # Lightweight Internal Methods for Service-to-Service Calls
    # ========================================

    # ========================================
    # Workflow Auto-Start (NEW)
    # ========================================

    async def _auto_start_workflow_for_proposal(
        self,
        proposal: CapExProposal,
        submitter_id: UUID
    ) -> Optional[UUID]:
        """
        Automatically start the appropriate workflow when proposal is submitted.

        Smart routing based on conditions:
        1. Unbudgeted → External Cross-Util workflow
        2. Budgeted + Sufficient → Standard Approval workflow
        3. Budgeted + Insufficient + Internal → Internal Cross-Util workflow
        4. Budgeted + Insufficient + External → External Cross-Util workflow

        Args:
            proposal: The submitted proposal
            submitter_id: User who submitted

        Returns:
            Workflow run ID if started, None if error
        """
        try:
            logger.info(
                f"Determining workflow for proposal | "
                f"id={proposal.id} | "
                f"category={proposal.category} | "
                f"amount=₹{proposal.amount}"
            )

            # Determine which workflow to start
            workflow_name = await self._determine_workflow_for_proposal(proposal)

            if not workflow_name:
                logger.warning("Could not determine workflow, skipping auto-start")
                return None

            logger.info(f"Selected workflow: {workflow_name}")

            # Find workflow definition by name
            from core_platform.repositories.workflow import WorkflowDefinitionRepository

            workflow_def_repo = WorkflowDefinitionRepository(self.session)
            workflow_def = await workflow_def_repo.find_by_name_and_account(
                name=workflow_name,
                account_id=proposal.account_id
            )

            if not workflow_def:
                logger.error(f"Workflow definition not found: {workflow_name}")
                return None

            # Start workflow using WorkflowExecutor
            from core_platform.services.workflow.execution.execution_service import WorkflowExecutionService

            executor = WorkflowExecutionService(self.session)

            # Prepare entity data for workflow
            entity_data = {
                "id": str(proposal.id),
                "name": proposal.name,
                "amount": float(proposal.amount),
                "category": proposal.category,
                "department_id": str(proposal.department_id) if proposal.department_id else None,
                "fiscal_year": proposal.fiscal_year,
                "cross_util_type": proposal.cross_util_type,
                "cross_util_initiator_selections": proposal.cross_util_initiator_selections
            }

            # Execute workflow
            workflow_run_id = await executor.execute(
                workflow_definition_id=workflow_def.id,
                entity_type="CapExProposal",
                entity_id=proposal.id,
                entity_data=entity_data,
                workspace_id=proposal.workspace_id,
                account_id=proposal.account_id,
                triggered_by=submitter_id
            )

            logger.info(
                f"✅ Workflow started successfully | "
                f"workflow={workflow_name} | "
                f"run_id={workflow_run_id}"
            )

            return workflow_run_id

        except Exception as e:
            logger.error(
                f"Failed to auto-start workflow: {str(e)}",
                exc_info=True
            )
            # Don't fail proposal submission if workflow fails
            # Just log and continue
            return None

    async def _determine_workflow_for_proposal(
        self,
        proposal: CapExProposal
    ) -> Optional[str]:
        """
        Determine which workflow to start based on proposal conditions.

        Routing Logic:
        1. Unbudgeted → "CapEx External Cross-Util"
        2. Budgeted + Sufficient → "CapEx Standard Approval"
        3. Budgeted + Insufficient + Internal → "CapEx Internal Cross-Util"
        4. Budgeted + Insufficient + External → "CapEx External Cross-Util"

        Args:
            proposal: The proposal to route

        Returns:
            Workflow definition name, or None if cannot determine
        """
        try:
            # CONDITION 1: Unbudgeted always needs external cross-util
            if proposal.category == "unbudgeted":
                logger.info("Unbudgeted proposal → External Cross-Util workflow")
                return "CapEx External Cross-Util"

            # CONDITION 2: Budgeted - Check budget availability
            if proposal.category == "budgeted":
                if not proposal.department_id:
                    logger.warning("Budgeted proposal has no department, defaulting to standard")
                    return "CapEx Standard Approval"

                # Check available budget
                available_budget = await self._budget_repo.get_department_available_budget(
                    department_id=proposal.department_id,
                    fiscal_year=proposal.fiscal_year
                )

                has_sufficient = (proposal.amount <= available_budget)

                logger.info(
                    f"Budget check | "
                    f"required=₹{proposal.amount} | "
                    f"available=₹{available_budget} | "
                    f"sufficient={has_sufficient}"
                )

                if has_sufficient:
                    # Sufficient budget → Standard approval
                    logger.info("Sufficient budget → Standard Approval workflow")
                    return "CapEx Standard Approval"
                else:
                    # Insufficient budget → Check user's choice
                    cross_util_type = proposal.cross_util_type

                    if cross_util_type == "internal":
                        logger.info("Insufficient budget + Internal → Internal Cross-Util workflow")
                        return "CapEx Internal Cross-Util"
                    elif cross_util_type == "external":
                        logger.info("Insufficient budget + External → External Cross-Util workflow")
                        return "CapEx External Cross-Util"
                    else:
                        logger.warning(
                            f"Insufficient budget but no cross_util_type set, defaulting to external"
                        )
                        return "CapEx External Cross-Util"

            # DEFAULT (should not reach here)
            logger.warning(f"Unknown category: {proposal.category}, defaulting to standard")
            return "CapEx Standard Approval"

        except Exception as e:
            logger.error(f"Error determining workflow: {str(e)}", exc_info=True)
            return None

    async def _generate_proposal_number(
        self,
        department_id: UUID,
        fiscal_year: Optional[int] = None
    ) -> str:
        """
        Auto-generate proposal number with department code.
        
        Format: {DEPT_CODE}-{YYYY}-{XXX}
        Example: AR-2025-001, IT-2025-042
        
        Args:
            department_id: Department ID
            fiscal_year: Fiscal year (defaults to current year)
            
        Returns:
            Generated proposal number
        """
        from core_platform.repositories.core.department import DepartmentRepository
        from sqlalchemy import select, func, and_
        
        # Get department to extract code
        dept_repo = DepartmentRepository(self.session)
        department = await dept_repo.get_by_id(department_id)
        
        if not department or not department.code:
            # Fallback if no department or code
            logger.warning(f"Department {department_id} has no code, using generic")
            dept_code = "CPX"
        else:
            dept_code = department.code.upper()
        
        # Get fiscal year
        year = fiscal_year or datetime.now().year
        
        # Get next sequence number for this department + year
        # Find max sequence for proposals with pattern: {DEPT_CODE}-{YEAR}-{XXX}
        pattern = f"{dept_code}-{year}-%"
        
        stmt = select(func.count(CapExProposal.id)).where(
            and_(
                CapExProposal.proposal_no.like(pattern),
                CapExProposal.department_id == department_id
            )
        )
        
        result = await self.session.execute(stmt)
        count = result.scalar() or 0
        
        # Next sequence number
        sequence = count + 1
        
        # Generate proposal number
        proposal_no = f"{dept_code}-{year}-{sequence:03d}"
        
        logger.info(
            f"Generated proposal number: {proposal_no}\n"
            f"  Department: {department.name if department else 'Unknown'} ({dept_code})\n"
            f"  Year: {year}\n"
            f"  Sequence: {sequence}"
        )
        
        return proposal_no


