"""
Enhanced Logging and Error Handling Integration Example

This example demonstrates how to integrate the comprehensive logging
and error handling system into an existing CapEx Proposal Service.
"""

import time
from typing import Dict, Any, Optional, List
from uuid import UUID
from decimal import Decimal
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, OperationalError

from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.repositories.finance.capex.capex_proposal import CapExProposalRepository
from core_platform.services.base_service import BaseService

# Enhanced logging imports
from core_platform.utils.logging import (
    get_logger,
    LogEvent,
    LogLevel,
    log_timing,
    log_proposal_event,
    log_security_event,
    log_audit_trail
)

# Service logging imports
from core_platform.utils.service_logging import (
    create_service_logger,
    ServiceOperation,
    log_service_operation,
    logged_service_method
)

# Enhanced exception imports
from core_platform.exceptions.enhanced import (
    EnhancedException,
    ErrorContext,
    RetryableException,
    DataIntegrityException,
    PerformanceException,
    with_error_context,
    with_retry,
    error_recovery_manager
)

from core_platform.exceptions.business import (
    ValidationException,
    ResourceNotFoundException,
    DuplicateResourceException,
    UnauthorizedException,
    ForbiddenException
)


class EnhancedCapExProposalService(BaseService):
    """
    Enhanced CapEx Proposal Service with comprehensive logging and error handling.
    
    This example shows how to integrate all the new logging and error handling
    capabilities into an existing service class.
    """
    
    def __init__(self, session: AsyncSession):
        super().__init__(session)
        self._repository = CapExProposalRepository(session)
        
        # Create service-specific logger
        self.logger = create_service_logger("capex_proposal")
        
        # Register error recovery strategies
        self._setup_error_recovery()
    
    def _setup_error_recovery(self):
        """Set up error recovery strategies for this service."""
        
        async def database_connection_recovery(exception, context):
            """Recovery strategy for database connection issues."""
            self.logger.logger.info("Attempting database reconnection for proposal service")
            
            try:
                # In a real implementation, you might:
                # 1. Wait for connection pool to recover
                # 2. Try alternative database connection
                # 3. Use read replica for read operations
                await asyncio.sleep(2)  # Simple wait
                
                # Test connection
                await self.session.execute("SELECT 1")
                
                context.recovery_attempts.append("Database reconnection successful")
                return "recovered"
                
            except Exception as e:
                context.recovery_attempts.append(f"Database recovery failed: {str(e)}")
                return None
        
        # Register recovery strategy
        error_recovery_manager.register_recovery(
            "OperationalError",
            database_connection_recovery
        )
        
        async def cache_fallback_for_read(proposal_id: UUID, *args, **kwargs):
            """Fallback to cache for read operations when database is down."""
            self.logger.logger.info(f"Using cache fallback for proposal {proposal_id}")
            
            # In a real implementation, you would:
            # 1. Check Redis/Memcached for cached proposal data
            # 2. Return cached data if available
            # 3. Return None if not in cache
            
            # For this example, we'll return None to indicate cache miss
            return None
        
        # Register fallback strategy
        error_recovery_manager.register_fallback(
            "get_proposal_by_id",
            cache_fallback_for_read
        )
    
    @logged_service_method(
        operation=ServiceOperation.CREATE,
        entity_type="CapExProposal",
        with_retry_on_failure=False,  # Don't retry create operations (could cause duplicates)
        capture_input=True,  # Capture input for debugging
        performance_threshold_ms=2000  # Alert if creation takes more than 2 seconds
    )
    async def create_proposal(
        self,
        data: Dict[str, Any],
        user_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ) -> CapExProposal:
        """
        Create a new CapEx proposal with comprehensive logging and error handling.
        
        This method demonstrates:
        - Service operation logging
        - Input validation with structured logging
        - Business rule enforcement
        - Security logging for access control
        - Audit trail logging
        - Performance monitoring
        - Enhanced error handling
        """
        
        try:
            # 1. Input validation with structured logging
            await self._validate_proposal_data(data, user_id, account_id)
            
            # 2. Business rule validation
            await self._validate_business_rules(data, user_id, account_id, workspace_id)
            
            # 3. Security check logging
            self.logger.log_permission_check(
                permission="proposal.create",
                user_id=user_id,
                resource_type="CapExProposal",
                granted=True  # Assuming permission check passed
            )
            
            # 4. Create the proposal
            proposal_data = {
                **data,
                'submitted_by': user_id,
                'account_id': account_id,
                'workspace_id': workspace_id,
                'status': 'draft',
                'created_at': datetime.now(timezone.utc)
            }
            
            proposal = await self._repository.create(proposal_data)
            
            # 5. Log business event (also handled by decorator, but showing explicit example)
            log_proposal_event(
                event=LogEvent.PROPOSAL_CREATED,
                message=f"New CapEx proposal created: {proposal.title}",
                proposal_id=proposal.id,
                user_id=user_id,
                extra={
                    'proposal_no': proposal.proposal_no,
                    'amount': float(proposal.amount),
                    'category': proposal.category,
                    'workspace_id': str(workspace_id)
                }
            )
            
            # 6. Log audit trail
            log_audit_trail(
                action="CREATE",
                entity_type="CapExProposal",
                entity_id=proposal.id,
                user_id=user_id,
                extra={
                    'initial_data': {
                        'title': proposal.title,
                        'amount': float(proposal.amount),
                        'category': proposal.category
                    }
                }
            )
            
            return proposal
            
        except ValidationException as e:
            # Validation errors are expected, log as warning
            self.logger.log_validation_error(
                field=getattr(e, 'field', 'unknown'),
                value=data.get(getattr(e, 'field', ''), 'unknown'),
                rule=str(e),
                entity_type="CapExProposal"
            )
            raise
            
        except IntegrityError as e:
            # Database constraint violation
            self.logger.logger.error(
                "Database constraint violation during proposal creation",
                event=LogEvent.DATABASE_ERROR,
                extra={
                    'user_id': str(user_id),
                    'account_id': str(account_id),
                    'constraint_error': str(e)
                }
            )
            
            # Convert to business exception with better user message
            raise DataIntegrityException(
                message="A proposal with these details already exists",
                entity_type="CapExProposal",
                constraint_violated="unique_proposal_no",
                field_values={
                    'proposal_no': data.get('proposal_no'),
                    'account_id': str(account_id)
                }
            )
            
        except Exception as e:
            # Unexpected errors
            self.logger.logger.error(
                f"Unexpected error creating proposal: {str(e)}",
                extra={
                    'user_id': str(user_id),
                    'account_id': str(account_id),
                    'input_data_keys': list(data.keys()),
                    'exception_type': type(e).__name__
                }
            )
            raise
    
    @logged_service_method(
        operation=ServiceOperation.READ,
        entity_type="CapExProposal",
        with_retry_on_failure=True,  # Safe to retry read operations
        performance_threshold_ms=1000
    )
    async def get_proposal_by_id(
        self,
        proposal_id: UUID,
        user_id: UUID,
        account_id: UUID,
        include_workflow_data: bool = True
    ) -> Optional[CapExProposal]:
        """
        Get proposal by ID with enhanced error handling and fallback mechanisms.
        
        This method demonstrates:
        - Retry logic for transient failures
        - Fallback mechanisms when primary data source fails
        - Security logging for access attempts
        - Performance monitoring
        - Structured error context
        """
        
        try:
            # 1. Security logging for data access
            self.logger.logger.info(
                f"Proposal access attempt by user {user_id}",
                extra={
                    'proposal_id': str(proposal_id),
                    'user_id': str(user_id),
                    'account_id': str(account_id),
                    'include_workflow': include_workflow_data
                }
            )
            
            # 2. Get proposal from repository (with automatic retry via decorator)
            proposal = await self._repository.get_by_id_with_access(
                proposal_id, account_id, workspace_id=None  # Will be validated in repository
            )
            
            if not proposal:
                self.logger.logger.warning(
                    f"Proposal {proposal_id} not found or access denied",
                    extra={
                        'proposal_id': str(proposal_id),
                        'user_id': str(user_id),
                        'account_id': str(account_id)
                    }
                )
                return None
            
            # 3. Additional workflow data if requested
            if include_workflow_data:
                await self._enrich_with_workflow_data(proposal)
            
            return proposal
            
        except OperationalError as e:
            # Database connection issues - try fallback
            self.logger.logger.warning(
                f"Database error accessing proposal {proposal_id}, attempting fallback",
                extra={
                    'proposal_id': str(proposal_id),
                    'error': str(e)
                }
            )
            
            # Try error recovery first
            recovery_result = await error_recovery_manager.attempt_recovery(e, ErrorContext())
            if recovery_result:
                # Retry after recovery
                return await self.get_proposal_by_id(proposal_id, user_id, account_id, include_workflow_data)
            
            # Try fallback mechanism
            fallback_result = await error_recovery_manager.use_fallback(
                "get_proposal_by_id", proposal_id, user_id=user_id
            )
            
            if fallback_result:
                self.logger.logger.info(f"Fallback data retrieved for proposal {proposal_id}")
                return fallback_result
            
            # No recovery possible
            raise RetryableException(
                message="Proposal data temporarily unavailable",
                max_retries=3,
                backoff_seconds=2.0
            )
        
        except Exception as e:
            # Log unexpected errors with full context
            self.logger.logger.error(
                f"Unexpected error retrieving proposal {proposal_id}: {str(e)}",
                extra={
                    'proposal_id': str(proposal_id),
                    'user_id': str(user_id),
                    'account_id': str(account_id),
                    'exception_type': type(e).__name__
                }
            )
            raise
    
    @log_timing("proposal_submission", performance_threshold_ms=5000)
    async def submit_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        account_id: UUID,
        submission_data: Optional[Dict[str, Any]] = None
    ) -> CapExProposal:
        """
        Submit proposal for approval with comprehensive tracking.
        
        This method demonstrates:
        - Performance monitoring for complex operations
        - Business event logging
        - State change auditing
        - External service integration logging
        - Error context capture
        """
        
        start_time = time.time()
        
        try:
            # 1. Get existing proposal
            proposal = await self.get_proposal_by_id(proposal_id, user_id, account_id)
            if not proposal:
                raise ResourceNotFoundException(
                    f"Proposal {proposal_id} not found",
                    resource_type="CapExProposal"
                )
            
            # 2. Validate submission permissions
            if proposal.submitted_by != user_id:
                log_security_event(
                    event=LogEvent.PERMISSION_DENIED,
                    message=f"User {user_id} attempted to submit proposal owned by {proposal.submitted_by}",
                    level=LogLevel.ERROR,
                    user_id=user_id,
                    extra={
                        'proposal_id': str(proposal_id),
                        'actual_owner': str(proposal.submitted_by),
                        'attempted_by': str(user_id)
                    }
                )
                raise UnauthorizedException("You can only submit proposals you created")
            
            # 3. Business rule validation
            if proposal.status != 'draft':
                raise ValidationException(
                    f"Proposal must be in draft status to submit (current: {proposal.status})",
                    field='status'
                )
            
            # 4. Update proposal status
            old_status = proposal.status
            proposal.status = 'submitted'
            proposal.submitted_at = datetime.now(timezone.utc)
            
            if submission_data:
                proposal.submission_notes = submission_data.get('notes')
            
            updated_proposal = await self._repository.update_proposal(proposal_id, {
                'status': proposal.status,
                'submitted_at': proposal.submitted_at,
                'submission_notes': proposal.submission_notes
            })
            
            # 5. Log business event
            log_proposal_event(
                event=LogEvent.PROPOSAL_SUBMITTED,
                message=f"Proposal {proposal.proposal_no} submitted for approval",
                proposal_id=proposal.id,
                user_id=user_id,
                extra={
                    'proposal_no': proposal.proposal_no,
                    'amount': float(proposal.amount),
                    'category': proposal.category,
                    'submission_time': proposal.submitted_at.isoformat(),
                    'has_notes': bool(proposal.submission_notes)
                }
            )
            
            # 6. Log audit trail for status change
            log_audit_trail(
                action="UPDATE",
                entity_type="CapExProposal",
                entity_id=proposal.id,
                changes={
                    'status': {'old': old_status, 'new': proposal.status},
                    'submitted_at': {'old': None, 'new': proposal.submitted_at.isoformat()}
                },
                user_id=user_id,
                extra={
                    'submission_reason': 'user_submission',
                    'workflow_trigger': True
                }
            )
            
            # 7. Trigger workflow (external service call)
            await self._trigger_approval_workflow(proposal, user_id)
            
            # 8. Performance tracking
            total_duration_ms = int((time.time() - start_time) * 1000)
            if total_duration_ms > 3000:  # More than 3 seconds
                self.logger.logger.warning(
                    f"Proposal submission took longer than expected: {total_duration_ms}ms",
                    extra={
                        'proposal_id': str(proposal_id),
                        'duration_ms': total_duration_ms,
                        'performance_threshold': 3000
                    }
                )
            
            return updated_proposal
            
        except Exception as e:
            # Enhanced error context for complex operations
            error_context = ErrorContext(
                operation="submit_proposal",
                user_id=user_id,
                account_id=account_id,
                input_data={
                    'proposal_id': str(proposal_id),
                    'submission_data': submission_data or {}
                },
                performance_metrics={
                    'duration_ms': int((time.time() - start_time) * 1000),
                    'success': False
                }
            )
            
            # Log with enhanced context
            self.logger.logger.error(
                f"Proposal submission failed: {str(e)}",
                extra=error_context.to_dict()
            )
            
            # Re-raise with enhanced context if not already enhanced
            if not isinstance(e, EnhancedException):
                raise EnhancedException(
                    message=f"Proposal submission failed: {str(e)}",
                    context=error_context,
                    original_exception=e,
                    recovery_suggestions=[
                        "Verify proposal is in draft status",
                        "Check user permissions",
                        "Ensure all required fields are completed",
                        "Try again in a few moments"
                    ]
                )
            
            raise
    
    async def _validate_proposal_data(
        self,
        data: Dict[str, Any],
        user_id: UUID,
        account_id: UUID
    ):
        """Validate proposal input data with structured logging."""
        
        required_fields = ['title', 'description', 'amount', 'category']
        
        for field in required_fields:
            if not data.get(field):
                self.logger.log_validation_error(
                    field=field,
                    value=data.get(field),
                    rule="required",
                    entity_type="CapExProposal"
                )
                raise ValidationException(f"{field} is required", field=field)
        
        # Amount validation
        try:
            amount = Decimal(str(data['amount']))
            if amount <= 0:
                raise ValueError("Amount must be positive")
        except (ValueError, TypeError) as e:
            self.logger.log_validation_error(
                field='amount',
                value=data.get('amount'),
                rule="positive_decimal",
                entity_type="CapExProposal"
            )
            raise ValidationException("Amount must be a positive number", field='amount')
    
    async def _validate_business_rules(
        self,
        data: Dict[str, Any],
        user_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ):
        """Validate business rules with structured logging."""
        
        amount = Decimal(str(data['amount']))
        
        # Check maximum proposal amount (example business rule)
        MAX_AMOUNT = Decimal('1000000')  # $1M limit
        if amount > MAX_AMOUNT:
            self.logger.log_business_rule_violation(
                rule="maximum_proposal_amount",
                entity_type="CapExProposal",
                context={
                    'requested_amount': float(amount),
                    'maximum_allowed': float(MAX_AMOUNT),
                    'user_id': str(user_id),
                    'account_id': str(account_id)
                }
            )
            raise ValidationException(
                f"Proposal amount cannot exceed ${MAX_AMOUNT:,}",
                field='amount'
            )
        
        # Check user's proposal limit (example business rule)
        user_proposal_count = await self._get_user_active_proposal_count(user_id, account_id)
        MAX_USER_PROPOSALS = 10
        
        if user_proposal_count >= MAX_USER_PROPOSALS:
            self.logger.log_business_rule_violation(
                rule="user_active_proposal_limit",
                entity_type="CapExProposal",
                context={
                    'user_id': str(user_id),
                    'current_count': user_proposal_count,
                    'maximum_allowed': MAX_USER_PROPOSALS
                }
            )
            raise ValidationException(
                f"You have reached the maximum of {MAX_USER_PROPOSALS} active proposals",
                field='user_limit'
            )
    
    @with_error_context(
        operation="trigger_approval_workflow",
        capture_input=True,
        capture_performance=True
    )
    async def _trigger_approval_workflow(self, proposal: CapExProposal, user_id: UUID):
        """Trigger approval workflow with external service logging."""
        
        try:
            # Log external service call
            self.logger.log_external_service_call(
                service_name="workflow_engine",
                operation="start_approval_workflow",
                success=True  # Will be updated if it fails
            )
            
            # In a real implementation, this would call the workflow engine
            await asyncio.sleep(0.1)  # Simulate API call
            
            self.logger.logger.info(
                f"Approval workflow triggered for proposal {proposal.id}",
                event=LogEvent.WORKFLOW_STARTED,
                extra={
                    'proposal_id': str(proposal.id),
                    'workflow_type': 'capex_approval',
                    'triggered_by': str(user_id)
                }
            )
            
        except Exception as e:
            # Log external service failure
            self.logger.log_external_service_call(
                service_name="workflow_engine",
                operation="start_approval_workflow",
                success=False,
                error=str(e)
            )
            
            self.logger.logger.error(
                f"Failed to trigger approval workflow for proposal {proposal.id}: {str(e)}",
                event=LogEvent.WORKFLOW_FAILED,
                extra={
                    'proposal_id': str(proposal.id),
                    'error_type': type(e).__name__
                }
            )
            
            raise EnhancedException(
                message="Failed to start approval workflow",
                code="WORKFLOW_TRIGGER_FAILED",
                original_exception=e
            )
    
    async def _enrich_with_workflow_data(self, proposal: CapExProposal):
        """Enrich proposal with workflow data (example of performance monitoring)."""
        
        start_time = time.time()
        
        try:
            # Simulate workflow data enrichment
            await asyncio.sleep(0.05)  # Simulate database/API calls
            
            # In a real implementation, you would:
            # 1. Get workflow run data
            # 2. Get current approval step
            # 3. Get approval history
            # 4. Calculate SLA status
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            if duration_ms > 100:  # Alert if enrichment takes more than 100ms
                self.logger.logger.warning(
                    f"Workflow data enrichment slow for proposal {proposal.id}: {duration_ms}ms",
                    extra={
                        'proposal_id': str(proposal.id),
                        'duration_ms': duration_ms,
                        'operation': 'workflow_enrichment'
                    }
                )
        
        except Exception as e:
            self.logger.logger.error(
                f"Failed to enrich proposal {proposal.id} with workflow data: {str(e)}",
                extra={
                    'proposal_id': str(proposal.id),
                    'error_type': type(e).__name__
                }
            )
            # Don't fail the main operation for enrichment failures
    
    async def _get_user_active_proposal_count(self, user_id: UUID, account_id: UUID) -> int:
        """Get count of user's active proposals (example helper method)."""
        
        try:
            # In a real implementation, this would query the repository
            # For this example, we'll return a mock count
            return 2
        
        except Exception as e:
            self.logger.logger.error(
                f"Failed to get active proposal count for user {user_id}: {str(e)}",
                extra={
                    'user_id': str(user_id),
                    'account_id': str(account_id),
                    'error_type': type(e).__name__
                }
            )
            # Return 0 to be safe (allow operation to continue)
            return 0


# Example usage in a FastAPI router
from fastapi import APIRouter, Depends, HTTPException
from api_gateway.dependencies.session_handler import get_session_handler
from api_gateway.dependencies.auth import get_current_user

router = APIRouter()

@router.post("/proposals")
async def create_proposal_endpoint(
    proposal_data: dict,
    session_handler = Depends(get_session_handler),
    current_user = Depends(get_current_user)
):
    """
    Create proposal endpoint with enhanced logging integration.
    
    The middleware will automatically:
    - Set request context (request ID, user ID, etc.)
    - Log request/response details
    - Handle errors with structured responses
    - Monitor performance
    """
    
    async with session_handler.get_session() as session:
        service = EnhancedCapExProposalService(session)
        
        try:
            proposal = await service.create_proposal(
                data=proposal_data,
                user_id=current_user.id,
                account_id=current_user.account_id,
                workspace_id=current_user.workspace_id
            )
            
            return {
                "success": True,
                "message": "Proposal created successfully",
                "proposal_id": str(proposal.id),
                "proposal_no": proposal.proposal_no
            }
            
        except ValidationException as e:
            # Business exceptions will be handled by middleware
            # but we can add additional context here if needed
            raise HTTPException(
                status_code=422,
                detail={
                    "message": str(e),
                    "code": "VALIDATION_ERROR",
                    "field": getattr(e, 'field', None)
                }
            )
        
        except EnhancedException as e:
            # Enhanced exceptions provide rich error context
            raise HTTPException(
                status_code=400,
                detail={
                    "message": str(e),
                    "code": e.code,
                    "error_id": e.context.error_id,
                    "recovery_suggestions": e.recovery_suggestions
                }
            )


# Example of setting up the logging middleware in main application
from fastapi import FastAPI
from api_gateway.middleware.logging_middleware import LoggingMiddleware, AuditMiddleware

def create_app():
    app = FastAPI(title="Enhanced CapEx API")
    
    # Add comprehensive logging middleware
    app.add_middleware(
        LoggingMiddleware,
        log_requests=True,
        log_responses=True,
        log_request_body=False,  # Be careful with sensitive data
        performance_threshold_ms=3000,
        exclude_paths=["/health", "/metrics"]
    )
    
    # Add audit middleware for compliance
    app.add_middleware(
        AuditMiddleware,
        audit_paths=["/api/proposals/", "/api/approvals/"],
        exclude_methods=["GET", "HEAD", "OPTIONS"]
    )
    
    return app


if __name__ == "__main__":
    import asyncio
    from uuid import uuid4
    
    # Example of using the enhanced service
    async def example_usage():
        # This would normally come from your dependency injection system
        session = None  # Mock session
        
        service = EnhancedCapExProposalService(session)
        
        # Example data
        user_id = uuid4()
        account_id = uuid4()
        workspace_id = uuid4()
        
        proposal_data = {
            "title": "New Server Infrastructure",
            "description": "Upgrade database servers for improved performance",
            "amount": "50000.00",
            "category": "technology",
            "justification": "Current servers are at capacity"
        }
        
        try:
            # This will demonstrate all the logging and error handling features
            proposal = await service.create_proposal(
                data=proposal_data,
                user_id=user_id,
                account_id=account_id,
                workspace_id=workspace_id
            )
            
            print(f"Proposal created: {proposal.id}")
            
            # Submit the proposal
            submitted_proposal = await service.submit_proposal(
                proposal_id=proposal.id,
                user_id=user_id,
                account_id=account_id,
                submission_data={"notes": "Ready for review"}
            )
            
            print(f"Proposal submitted: {submitted_proposal.status}")
            
        except Exception as e:
            print(f"Error: {str(e)}")
    
    # Run the example (commented out since we don't have real database)
    # asyncio.run(example_usage())
    print("Enhanced logging and error handling example ready!")