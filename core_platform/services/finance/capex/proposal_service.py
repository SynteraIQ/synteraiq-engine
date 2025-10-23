"""
CapEx Proposal Service

Service for managing Capital Expenditure proposals.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import joinedload

from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.entities.finance.capex import AOPProject
from core_platform.entities.core.workspace import Workspace

from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
from core_platform.repositories.finance.capex.aop_project import AOPProjectRepository
from core_platform.repositories.workflow import WorkflowRunRepository
from core_platform.repositories.finance.budget_allocation_repository import BudgetAllocationRepository

from core_platform.services.base_service import BaseService
from core_platform.services.interfaces.service_protocols import ServiceResult
from core_platform.services.core.user_service import UserService
from core_platform.utils.transaction import transactional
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
            from sqlalchemy import select, update
            from core_platform.entities.finance.budget_allocation import BudgetAllocation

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

            # Find matching budget allocation
            query = select(BudgetAllocation).where(*filter_conditions)

            if department_id:
                query = query.where(BudgetAllocation.department_id == department_id)
            if aop_project_id:
                query = query.where(BudgetAllocation.project_id == aop_project_id)

            result = await session.execute(query)
            budget_allocation = result.scalar_one_or_none()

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
            from sqlalchemy import select
            from core_platform.entities.finance.budget_allocation import BudgetAllocation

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

            # Find matching budget allocation
            query = select(BudgetAllocation).where(*filter_conditions)

            if department_id:
                query = query.where(BudgetAllocation.department_id == department_id)
            if aop_project_id:
                query = query.where(BudgetAllocation.project_id == aop_project_id)

            result = await session.execute(query)
            budget_allocation = result.scalar_one_or_none()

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

    async def _validate_proposal_number_unique(
        self,
        proposal_no: str,
        workspace_id: Optional[UUID],
        exclude_id: Optional[UUID] = None
    ) -> None:
        """
        Validate that proposal number is unique within workspace or account.

        Args:
            proposal_no: Proposal number to check
            workspace_id: Workspace to check within (None = account-level)
            exclude_id: Proposal ID to exclude (for updates)

        Raises:
            DuplicateResourceException: If proposal number exists
        """
        # Build filter conditions
        filter_conditions = [
            CapExProposal.proposal_no == proposal_no,
            CapExProposal.deleted_at.is_(None)
        ]

        # Only filter by workspace if provided
        if workspace_id is not None:
            filter_conditions.append(CapExProposal.workspace_id == workspace_id)

        stmt = select(CapExProposal).where(and_(*filter_conditions))

        if exclude_id:
            stmt = stmt.where(CapExProposal.id != exclude_id)

        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            raise DuplicateResourceException(
                f"Proposal number {proposal_no} already exists in this workspace"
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

            # Apply currency conversion if needed
            original_amount = Decimal(str(data['amount']))
            original_currency = data.get('currency', 'Lacs')
            converted_amount, final_currency = self._convert_currency_if_needed(original_amount, original_currency)

            logger.info(f"Amount conversion: {original_amount} {original_currency} → {converted_amount} {final_currency}")

            # Call existing create_proposal method
            result = await self.create_proposal(
                session=self.session,
                name=data['name'],
                description=data.get('description', ''),
                requested_amount=converted_amount,
                currency=final_currency,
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
        from core_platform.services.core.department_service import DepartmentService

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
                from core_platform.entities.finance.capex import AOPProject
                aop_stmt = select(AOPProject.department_id).where(AOPProject.id == aop_project_id)
                aop_result = await session.execute(aop_stmt)
                aop_dept_id = aop_result.scalar_one_or_none()
                if aop_dept_id:
                    self.logger.info(f"Using department from AOP project {aop_project_id}: {aop_dept_id}")
                    return aop_dept_id
            except Exception as e:
                self.logger.warning(f"Failed to get department from AOP project {aop_project_id}: {e}")

        # Strategy 4: Check if user manages any departments
        try:
            from core_platform.entities.core.department import Department
            dept_stmt = select(Department.id).where(
                and_(
                    Department.account_id == account_id,
                    Department.manager_id == user_id,
                    Department.is_active == True,
                    Department.deleted_at.is_(None)
                )
            ).limit(1)
            dept_result = await session.execute(dept_stmt)
            managed_dept_id = dept_result.scalar_one_or_none()
            if managed_dept_id:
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
            # Simple generation: CPX-YYYY-MM-XXXX
            now = datetime.now()
            proposal_no = f"CPX-{now.year}-{now.month:02d}-{now.microsecond % 10000:04d}"

            self.logger.debug(
                f"Generated proposal number: {proposal_no}",
                extra={
                    'generated_proposal_no': proposal_no,
                    'workspace_id': str(workspace_id),
                    'created_by': str(created_by)
                }
            )

        # Apply currency conversion logic
        if currency is None:
            currency = 'Lacs'  # Default currency

        converted_amount, final_currency = self._convert_currency_if_needed(requested_amount, currency)

        logger.info(
            f"Currency conversion in create_proposal: {requested_amount} {currency} → {converted_amount} {final_currency}",
            extra={
                'original_amount': str(requested_amount),
                'original_currency': currency,
                'final_amount': str(converted_amount),
                'final_currency': final_currency,
                'workspace_id': str(workspace_id)
            }
        )

        # Use converted values
        requested_amount = converted_amount
        currency = final_currency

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
        Get a CapEx proposal by ID.

        This is the main method for getting proposals.
        The get_proposal_by_id method is kept for backward compatibility.

        Args:
            proposal_id: Proposal ID
            workspace_id: Optional workspace filter for security
            session: Optional session override
            account_id: Optional account filter for security

        Returns:
            CapExProposal entity or None
        """
        # Use provided session or fall back to instance session
        db_session = session if session else self.session

        # Use repository pattern when no custom session
        if not session:
            # Use find_by_id which supports account filtering
            proposal = await self._proposal_repo.find_by_id(proposal_id, account_id)
            if proposal and workspace_id and proposal.workspace_id != workspace_id:
                return None  # Security check
            return proposal

        # Fallback for custom session
        stmt = select(CapExProposal).where(
            CapExProposal.id == proposal_id,
            CapExProposal.deleted_at.is_(None)
        )

        if workspace_id:
            stmt = stmt.where(CapExProposal.workspace_id == workspace_id)

        if account_id:
            stmt = stmt.where(CapExProposal.account_id == account_id)

        result = await db_session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_proposals_by_account(
        self,
        account_id: UUID,
        status: Optional[str] = None,
        category: Optional[str] = None,
        created_by: Optional[UUID] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[CapExProposal]:
        """List CapEx proposals by account with filters (for approvals across all workspaces)"""
        from sqlalchemy.orm import joinedload

        stmt = select(CapExProposal).where(
            CapExProposal.account_id == account_id
        )

        if status:
            stmt = stmt.where(CapExProposal.status == status)

        if category:
            stmt = stmt.where(CapExProposal.category == category)

        if created_by:
            stmt = stmt.where(CapExProposal.created_by == created_by)

        # Eager load relationships for approval details
        from sqlalchemy.orm import selectinload
        stmt = stmt.options(
            joinedload(CapExProposal.department),
            joinedload(CapExProposal.aop_project),
            selectinload(CapExProposal.attachments)
        )

        stmt = stmt.order_by(CapExProposal.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        return result.scalars().unique().all()  # Use unique() due to joinedload

    async def _get_proposals_base(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None,
        created_by: Optional[UUID] = None,
        search_term: Optional[str] = None,
        search_fields: Optional[List[str]] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[CapExProposal]:
        """Internal method to get proposals with eager loading and search support"""
        from sqlalchemy.orm import joinedload
        from sqlalchemy import or_

        logger.info(f"_get_proposals_base: Querying with account_id={account_id}, workspace_id={workspace_id}")

        logger.info(f"_get_proposals_base called with workspace_id={workspace_id}, status={status}, category={category}, limit={limit}, offset={offset}")

        # Build base conditions
        filter_conditions = [
            CapExProposal.account_id == account_id,  # CRITICAL: Tenant isolation
            CapExProposal.deleted_at.is_(None)  # Exclude soft-deleted proposals
        ]

        # Add workspace filter only if provided
        if workspace_id is not None:
            filter_conditions.append(CapExProposal.workspace_id == workspace_id)

        stmt = select(CapExProposal).where(*filter_conditions)

        # Apply search if provided
        if search_term:
            # Default search fields if not specified
            if not search_fields:
                search_fields = ['name', 'description', 'proposal_no']

            # Build search conditions
            search_conditions = []
            for field in search_fields:
                if hasattr(CapExProposal, field):
                    search_conditions.append(
                        getattr(CapExProposal, field).ilike(f"%{search_term}%")
                    )

            if search_conditions:
                stmt = stmt.where(or_(*search_conditions))

        if status:
            stmt = stmt.where(CapExProposal.status == status)
        if category:
            stmt = stmt.where(CapExProposal.category == category)
        if priority:
            stmt = stmt.where(CapExProposal.priority == priority)
        if created_by:
            stmt = stmt.where(CapExProposal.created_by == created_by)

        # Eager load relationships
        from core_platform.entities.finance.capex import AOPProject
        from sqlalchemy.orm import selectinload
        stmt = stmt.options(
            joinedload(CapExProposal.department),
            joinedload(CapExProposal.aop_project).joinedload(AOPProject.department_entity),
            joinedload(CapExProposal.submitter),
            selectinload(CapExProposal.attachments)
        )

        stmt = stmt.limit(limit).offset(offset).order_by(CapExProposal.created_at.desc())

        result = await self.session.execute(stmt)
        proposals = result.scalars().unique().all()  # Use unique() due to joinedload

        logger.info(f"_get_proposals_base returned {len(proposals)} proposals")

        return proposals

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
            from sqlalchemy import select, func
            from core_platform.entities.core.workspace import Workspace
            from core_platform.entities.core.user import User

            # Build filter conditions once to reuse
            filter_conditions = [
                CapExProposal.account_id == account_id,  # CRITICAL: Tenant isolation
                CapExProposal.deleted_at.is_(None)  # Exclude soft-deleted proposals
            ]

            # Add workspace filtering (workspace_id should be pre-validated by API layer)
            if workspace_id:
                filter_conditions.append(CapExProposal.workspace_id == workspace_id)

            if status:
                filter_conditions.append(CapExProposal.status == status)
            if category:
                filter_conditions.append(CapExProposal.category == category)
            if priority:
                filter_conditions.append(CapExProposal.priority == priority)
            if created_by:
                filter_conditions.append(CapExProposal.created_by == created_by)

            # Add search conditions
            if search_term:
                from sqlalchemy import or_
                if not search_fields:
                    search_fields = ['name', 'description', 'proposal_no']

                search_conditions = []
                for field in search_fields:
                    if hasattr(CapExProposal, field):
                        search_conditions.append(
                            getattr(CapExProposal, field).ilike(f"%{search_term}%")
                        )

                if search_conditions:
                    filter_conditions.append(or_(*search_conditions))

            # Execute count query in parallel with main query for better performance
            count_stmt = select(func.count(CapExProposal.id)).where(*filter_conditions)

            # Get proposals with eager loading
            logger.info(f"Getting proposals base with account_id={account_id}, workspace_id={workspace_id}")
            proposals = await self._get_proposals_base(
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
            logger.info(f"_get_proposals_base returned {len(proposals)} proposals")

            # Execute count query
            count_result = await self.session.execute(count_stmt)
            total_count = count_result.scalar() or 0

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

            # Get workspace info (cached if possible)
            ws_stmt = select(Workspace).where(Workspace.id == workspace_id)
            ws_result = await self.session.execute(ws_stmt)
            workspace = ws_result.scalar_one_or_none()

            # Use batch enrichment for better performance (includes workflow data fetching)
            # Get workflow runs for all proposals at once for better performance
            proposal_ids = [p.id for p in proposals]
            workflow_runs_map = {}
            workflow_data_map = {}

            if proposal_ids:
                # Use WorkflowExecutionService for batch workflow operations
                from core_platform.services.workflow.execution.execution_service import WorkflowExecutionService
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

        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()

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

            # Final success logging
            self.service_logger.logger.info(
                f"Proposal submitted successfully: {proposal.proposal_no}",
                extra={
                    'proposal_id': str(proposal_id),
                    'proposal_no': proposal.proposal_no,
                    'status': proposal.status,
                    'submission_count': proposal.submission_count,
                    'is_locked': proposal.is_locked,
                    'operation_success': True
                }
            )

            return ServiceResult.success_result(
                message=f"Proposal {proposal.proposal_no} submitted for approval",
                data=result_data,
                metadata={
                    "proposal_no": proposal.proposal_no,
                    "status": proposal.status,
                    "submission_count": proposal.submission_count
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

    @transactional()
    @audit_event(
        event_type="proposal.approved",
        entity_type="proposal",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "name": result.data.name,
            "approved_amount": str(result.data.approved_amount) if result.data.approved_amount else None,
            "requested_amount": str(result.data.amount),
            "status": result.data.status,
            "comments": kwargs.get("comments")
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("approved_by")
    )
    async def approve_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        approved_amount: Optional[Decimal],
        comments: Optional[str],
        approved_by: UUID
    ) -> ServiceResult[CapExProposal]:
        """Approve a CapEx proposal"""

        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()

        if not proposal:
            return ServiceResult.error_result(
                message="Proposal not found",
                errors=["PROPOSAL_NOT_FOUND"]
            )

        if proposal.status not in ["submitted", "under_review"]:
            return ServiceResult.error_result(
                message=f"Cannot approve proposal in {proposal.status} status",
                errors=["INVALID_STATUS_FOR_APPROVAL"]
            )

        proposal.status = "approved"
        proposal.approved_amount = approved_amount or proposal.requested_amount
        proposal.approval_comments = comments
        proposal.approved_at = None  # Will be set by database trigger
        proposal.updated_by = approved_by

        # Update budget allocation - move from allocated to committed (Budget Approved)
        await self._update_budget_allocation_on_proposal_approval(
            session=session,
            account_id=proposal.account_id,
            workspace_id=proposal.workspace_id,
            department_id=proposal.department_id,
            amount=proposal.approved_amount,
            fiscal_year=str(proposal.fiscal_year),
            category=proposal.category,
            aop_project_id=proposal.aop_project_id
        )

        return ServiceResult.success_result(
            message="Proposal approved successfully",
            data=proposal
        )

    @audit_event(
        event_type="proposal.rejected",
        entity_type="proposal",
        extract_entity_id=lambda result: result.data.id if result.data else None,
        extract_payload=lambda args, kwargs, result: {
            "name": result.data.name,
            "status": result.data.status,
            "rejection_reason": kwargs.get("rejection_reason"),
            "requested_amount": str(result.data.amount)
        } if result.data else {},
        extract_actor_id=lambda args, kwargs: kwargs.get("rejected_by")
    )
    @transactional()
    async def reject_proposal(
        self,
        session: AsyncSession,
        proposal_id: UUID,
        rejection_reason: str,
        rejected_by: UUID
    ) -> ServiceResult[CapExProposal]:
        """Reject a CapEx proposal with comprehensive logging and validation."""

        # Log rejection attempt
        self.service_logger.logger.info(
            f"Attempting to reject proposal {proposal_id}",
            extra={
                'proposal_id': str(proposal_id),
                'rejected_by': str(rejected_by),
                'rejection_reason_length': len(rejection_reason)
            }
        )

        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await session.execute(stmt)
        proposal = result.scalar_one_or_none()

        if not proposal:
            self.service_logger.logger.warning(
                f"Rejection failed - proposal not found: {proposal_id}",
                extra={'proposal_id': str(proposal_id), 'rejected_by': str(rejected_by)}
            )
            return ServiceResult.error_result(
                message="Proposal not found",
                errors=["PROPOSAL_NOT_FOUND"]
            )

        # Validate proposal status
        if proposal.status not in ["submitted", "under_review"]:
            self.service_logger.log_business_rule_violation(
                rule="proposal_rejection_status_validation",
                entity_type="CapExProposal",
                entity_id=proposal_id,
                context={
                    'current_status': proposal.status,
                    'expected_statuses': ["submitted", "under_review"],
                    'rejected_by': str(rejected_by)
                }
            )
            return ServiceResult.error_result(
                message=f"Cannot reject proposal in {proposal.status} status",
                errors=["INVALID_STATUS_FOR_REJECTION"]
            )

        # Capture original status for audit
        original_status = proposal.status

        # Update proposal with rejection details
        proposal.status = "rejected"
        proposal.rejection_reason = rejection_reason
        proposal.rejected_at = datetime.now(timezone.utc)
        proposal.rejected_by = rejected_by
        proposal.updated_by = rejected_by

        # Unlock the proposal
        proposal.is_locked = False
        proposal.locked_by = None
        proposal.locked_at = None
        proposal.lock_reason = None

        # Log business event
        log_proposal_event(
            event=CapExProposalBusinessEvents.PROPOSAL_REJECTED,
            message=f"Proposal {proposal.proposal_no} rejected",
            proposal_id=proposal.id,
            user_id=rejected_by,
            extra={
                'proposal_no': proposal.proposal_no,
                'amount': float(proposal.amount),
                'rejection_reason_length': len(rejection_reason)
            }
        )

        # Log audit trail
        log_audit_trail(
            action="REJECT",
            entity_type="CapExProposal",
            entity_id=proposal.id,
            user_id=rejected_by,
            changes={
                'status': {'old': original_status, 'new': 'rejected'},
                'is_locked': {'old': True, 'new': False},
                'rejected_at': {'old': None, 'new': proposal.rejected_at.isoformat()}
            },
            extra={
                'rejection_reason_provided': bool(rejection_reason),
                'rejection_reason_length': len(rejection_reason)
            }
        )

        self.service_logger.logger.info(
            f"Proposal {proposal.proposal_no} rejected successfully",
            extra={
                'proposal_id': str(proposal_id),
                'proposal_no': proposal.proposal_no,
                'rejected_by': str(rejected_by)
            }
        )

        return ServiceResult.success_result(
            message="Proposal rejected successfully",
            data=proposal
        )

    async def validate_aop_project(
        self,
        aop_project_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Validate if an AOP project exists and is accessible.

        Args:
            aop_project_id: AOP project ID to validate
            workspace_id: Current user's workspace ID

        Returns:
            Dictionary with validation result and project details
        """
        # Use the repository instance
        aop_project = await self._aop_repo.get_by_id(aop_project_id)

        if not aop_project:
            return {
                "valid": False,
                "message": "AOP Project not found",
                "code": "NOT_FOUND"
            }

        # Check if it belongs to the user's workspace
        if aop_project.workspace_id != workspace_id:
            return {
                "valid": False,
                "message": "AOP Project belongs to a different workspace",
                "code": "WRONG_WORKSPACE"
            }

        return {
            "valid": True,
            "message": "AOP Project is valid",
            "project": {
                "id": str(aop_project.id),
                "name": aop_project.name,
                "budget_total": float(aop_project.total_allocated) if hasattr(aop_project, 'total_allocated') and aop_project.total_allocated else 0,
                "budget_utilized": float(aop_project.total_current_plan) if hasattr(aop_project, 'total_current_plan') and aop_project.total_current_plan else 0,
                "budget_available": 0  # Will calculate from year allocations if needed
            }
        }

    async def get_dashboard_metrics(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> Dict[str, Any]:
        """
        Get dashboard metrics for proposals.

        Args:
            account_id: Account ID
            workspace_id: Optional workspace ID filter

        Returns:
            Dictionary with dashboard metrics
        """
        # This is a placeholder - implement actual metrics logic
        # based on your business requirements

        from sqlalchemy import func

        # Build base query
        query = select(
            CapExProposal.status,
            func.count(CapExProposal.id).label('count'),
            func.sum(CapExProposal.amount).label('total_amount')
        ).where(
            CapExProposal.account_id == account_id
        )

        if workspace_id:
            query = query.where(CapExProposal.workspace_id == workspace_id)

        query = query.group_by(CapExProposal.status)

        result = await self.session.execute(query)
        status_metrics = result.all()

        # Build metrics response
        metrics = {
            "total_proposals": 0,
            "pending_approval": 0,
            "approved": 0,
            "rejected": 0,
            "draft": 0,
            "total_amount": 0.0,
            "approved_amount": 0.0,
            "pending_amount": 0.0,
            "by_status": {}
        }

        for row in status_metrics:
            status = row.status
            count = row.count
            amount = float(row.total_amount) if row.total_amount else 0.0

            metrics["total_proposals"] += count
            metrics["total_amount"] += amount
            metrics["by_status"][status] = {
                "count": count,
                "amount": amount
            }

            if status == 'pending_approval':
                metrics["pending_approval"] = count
                metrics["pending_amount"] = amount
            elif status == 'approved':
                metrics["approved"] = count
                metrics["approved_amount"] = amount
            elif status == 'rejected':
                metrics["rejected"] = count
            elif status == 'draft':
                metrics["draft"] = count

        return metrics

    async def check_proposal_editable(
        self,
        proposal_id: UUID,
        workspace_id: UUID
    ) -> Dict[str, Any]:
        """
        Check if a proposal can be edited.

        Args:
            proposal_id: Proposal ID
            workspace_id: Workspace ID

        Returns:
            Dictionary with editability status and reason
        """
        proposal = await self.get_proposal(proposal_id, workspace_id)

        if not proposal:
            return {
                "is_editable": False,
                "status": None,
                "is_locked": None,
                "reason": "Proposal not found"
            }

        # Check editability - unlocked and in draft or returned status
        is_editable = not proposal.is_locked and proposal.status in ['draft', 'returned']

        return {
            "is_editable": is_editable,
            "status": proposal.status,
            "is_locked": proposal.is_locked,
            "reason": None if is_editable else (
                "Proposal is locked due to workflow submission" if proposal.is_locked
                else f"Proposal is in {proposal.status} status and cannot be edited"
            )
        }

    async def get_proposal_by_id(self, proposal_id: UUID, account_id: Optional[UUID] = None) -> Optional[CapExProposal]:
        """
        Get a proposal by ID.

        DEPRECATED: Use get_proposal() instead.
        Kept for backward compatibility.

        Args:
            proposal_id: Proposal ID
            account_id: Optional account filter for security

        Returns:
            CapExProposal entity or None
        """
        return await self.get_proposal(proposal_id, account_id=account_id)

    async def get_proposal_by_workflow_run_id(self, workflow_run_id: UUID) -> Optional[CapExProposal]:
        """
        Get a proposal by its workflow run ID.

        Args:
            workflow_run_id: Workflow run ID

        Returns:
            CapExProposal entity or None
        """
        # Use repository method for data access
        return await self._proposal_repo.find_by_workflow_run_id(workflow_run_id)

    @transactional()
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

    @audit_event(
        event_type="proposal.deleted",
        entity_type="proposal",
        extract_entity_id=lambda result: UUID(result.data.get("proposal_id")) if result.data and result.data.get("proposal_id") else None,
        extract_payload=lambda args, kwargs, result: {
            "proposal_id": result.data.get("proposal_id"),
            "deleted_at": result.data.get("deleted_at")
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
                    "status": "cancelled",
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

            # Get workflow status using WorkflowService
            from flow.workflow_execution_engine import WorkflowService
            workflow_service = WorkflowService(self.session)

            workflow_status = await workflow_service.get_workflow_status(
                run_id=str(proposal.workflow_run_id)
            )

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

        # Fetch departments in batch
        departments_map = {}
        if department_ids:
            from core_platform.entities.core.department import Department
            from sqlalchemy import select

            dept_stmt = select(Department).where(Department.id.in_(list(department_ids)))
            dept_result = await self.session.execute(dept_stmt)
            departments = dept_result.scalars().all()
            departments_map = {d.id: d for d in departments}

        # Always try to fetch workflow runs for proposals
        workflow_runs_map = {}
        workflow_data_map = {}

        if proposals:
            # Use WorkflowExecutionService for batch workflow operations
            from core_platform.services.workflow.execution.execution_service import WorkflowExecutionService
            workflow_service = WorkflowExecutionService(self.session)

            # Get workflow runs in batch
            workflow_runs_map = await workflow_service.get_workflow_runs_batch(
                entity_ids=proposal_ids,
                entity_type='capex_proposal'
            )

            # Process workflow data in batch
            if workflow_runs_map:
                workflow_data_map = await workflow_service.process_workflow_data_batch(workflow_runs_map)

        # Fetch users using UserService batch method
        users_map = {}
        if user_ids:
            from core_platform.entities.core.user import User
            from sqlalchemy import select

            # Direct fetch users to avoid service filtering issues
            user_stmt = select(User).where(User.id.in_(list(user_ids)))
            user_result = await self.session.execute(user_stmt)
            users = user_result.scalars().all()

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

    async def _get_proposals_by_status_internal(
        self,
        workspace_id: Optional[UUID],
        statuses: List[str],
        limit: Optional[int] = None
    ) -> List[CapExProposal]:
        """
        Internal method: Get proposals by status(es) - lightweight for service calls.
        Returns basic proposal entities without heavy enrichment.

        Args:
            workspace_id: Workspace ID to filter by (None = all workspaces)
            statuses: List of statuses to filter by
            limit: Optional limit on results

        Returns:
            List of CapExProposal entities (lightweight, no enrichment)
        """
        try:
            # Build conditions based on parameters
            conditions = [
                CapExProposal.deleted_at.is_(None)
            ]

            # Only filter by workspace if provided
            if workspace_id is not None:
                conditions.append(CapExProposal.workspace_id == workspace_id)

            # Add status filter only if statuses is provided
            if statuses:
                conditions.append(CapExProposal.status.in_(statuses))

            stmt = select(CapExProposal).where(and_(*conditions)).order_by(
                CapExProposal.created_at.desc()
            )

            if limit:
                stmt = stmt.limit(limit)

            result = await self.session.execute(stmt)
            return result.scalars().all()

        except Exception as e:
            logger.error(f"Failed to get proposals by status: {e}", exc_info=True)
            return []

    async def _get_proposals_for_approval_internal(
        self,
        workspace_id: Optional[UUID],
        category: Optional[str] = None,
        limit: Optional[int] = None
    ) -> List[CapExProposal]:
        """
        Internal method: Get proposals that need approval - lightweight for approval service.
        Returns basic proposal entities for approval workflow.

        Args:
            workspace_id: Workspace ID to filter by (None = all workspaces)
            category: Optional category filter
            limit: Optional limit on results

        Returns:
            List of CapExProposal entities that need approval
        """
        try:
            # Statuses that indicate approval is needed
            approval_statuses = ['submitted', 'pending_approval', 'under_review']

            conditions = [
                CapExProposal.status.in_(approval_statuses),
                CapExProposal.deleted_at.is_(None)
            ]

            # Only filter by workspace if provided
            if workspace_id is not None:
                conditions.append(CapExProposal.workspace_id == workspace_id)

            if category:
                conditions.append(CapExProposal.category == category)

            stmt = select(CapExProposal).where(and_(*conditions)).order_by(
                CapExProposal.created_at.desc()
            )

            if limit:
                stmt = stmt.limit(limit)

            result = await self.session.execute(stmt)
            return result.scalars().all()

        except Exception as e:
            logger.error(f"Failed to get proposals for approval: {e}", exc_info=True)
            return []

