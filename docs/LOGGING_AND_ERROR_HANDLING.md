# Comprehensive Logging and Error Handling Guide

## Overview

This guide covers the enhanced logging and error handling system implemented across the SynteraIQ platform. The system provides structured logging, comprehensive error context, security monitoring, performance tracking, and audit trails.

## Table of Contents

1. [Core Components](#core-components)
2. [Basic Usage](#basic-usage)
3. [Service-Level Logging](#service-level-logging)
4. [Error Handling Patterns](#error-handling-patterns)
5. [Middleware Integration](#middleware-integration)
6. [Security and Audit Logging](#security-and-audit-logging)
7. [Performance Monitoring](#performance-monitoring)
8. [Best Practices](#best-practices)
9. [Migration Guide](#migration-guide)

## Core Components

### 1. Enhanced Logging Framework (`core_platform/utils/logging.py`)

**Features:**
- Structured logging with request context
- Standardized log events and levels
- Performance monitoring and alerts
- Security event logging
- Business event tracking
- Audit trail support

**Key Classes:**
- `StructuredLogger` - Enhanced logger with context
- `LogEvent` - Standardized event types
- `LogLevel` - Standard log levels
- `LogContext` - Context manager for temporary context

### 2. Enhanced Exception System (`core_platform/exceptions/enhanced.py`)

**Features:**
- Comprehensive error context capture
- Retry patterns with exponential backoff
- Recovery strategies and fallback mechanisms
- Performance exception tracking
- Data integrity error handling

**Key Classes:**
- `ErrorContext` - Comprehensive error context
- `EnhancedException` - Exception with detailed context
- `RetryableException` - Exceptions that support retry
- `ErrorRecoveryManager` - Manages recovery strategies

### 3. Service Logging Patterns (`core_platform/utils/service_logging.py`)

**Features:**
- Consistent service operation logging
- Business event tracking
- Permission check logging
- External service call monitoring
- Data consistency logging

**Key Classes:**
- `ServiceLogger` - Service-specific logger
- `ServiceOperation` - Standard operation types

### 4. Middleware Integration (`api_gateway/middleware/logging_middleware.py`)

**Features:**
- Request/response logging
- Security event monitoring
- Performance tracking
- Audit trail logging
- Comprehensive error response formatting

## Basic Usage

### Setting Up Logging

```python
from core_platform.utils.logging import get_logger, LogEvent

# Get a structured logger
logger = get_logger(__name__)

# Basic logging
logger.info("User logged in successfully")
logger.warning("Rate limit approaching", event=LogEvent.RATE_LIMIT_EXCEEDED)
logger.error("Database connection failed", event=LogEvent.DATABASE_ERROR)

# Log with additional context
logger.info(
    "Proposal created successfully",
    event=LogEvent.PROPOSAL_CREATED,
    extra={
        'proposal_id': str(proposal.id),
        'amount': float(proposal.amount),
        'category': proposal.category
    }
)
```

### Request Context

```python
from core_platform.utils.logging import set_request_context, LogContext

# Set global context
set_request_context(
    request_id="req-123",
    user_id=user_id,
    account_id=account_id,
    workspace_id=workspace_id
)

# Use context manager for temporary context
with LogContext(user_id=user_id, operation="create_proposal"):
    logger.info("Creating proposal")
    # All logs within this block will include the context
```

### Performance Timing

```python
from core_platform.utils.logging import log_timing

@log_timing("database_query", performance_threshold_ms=1000)
async def get_proposals(account_id: UUID):
    # This will automatically log timing and alert if > 1000ms
    return await repository.list_proposals(account_id)
```

## Service-Level Logging

### Using Service Logger

```python
from core_platform.utils.service_logging import (
    create_service_logger,
    ServiceOperation,
    log_service_operation
)

class CapExProposalService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.logger = create_service_logger("capex_proposal")
    
    @log_service_operation(
        operation=ServiceOperation.CREATE,
        entity_type="CapExProposal",
        performance_threshold_ms=2000
    )
    async def create_proposal(self, data: dict, user_id: UUID) -> CapExProposal:
        try:
            # Validate input
            if not data.get('title'):
                self.logger.log_validation_error(
                    field='title',
                    value=data.get('title'),
                    rule='required',
                    entity_type='CapExProposal'
                )
                raise ValidationException("Title is required", field='title')
            
            # Create proposal
            proposal = await self.repository.create(data)
            
            # Log business event (automatically handled by decorator)
            return proposal
            
        except Exception as e:
            self.logger.error(f"Failed to create proposal: {str(e)}")
            raise
```

### Combined Decorator Pattern

```python
from core_platform.utils.service_logging import logged_service_method

class WorkflowService:
    
    @logged_service_method(
        operation=ServiceOperation.EXECUTE,
        entity_type="WorkflowRun",
        with_retry_on_failure=True,
        capture_input=True,
        performance_threshold_ms=5000
    )
    async def execute_workflow(self, workflow_id: UUID, context: dict):
        # This method gets:
        # - Operation logging with timing
        # - Error context capture with input data
        # - Automatic retry on transient failures
        # - Performance monitoring with 5s threshold
        # - Business event logging
        return await self._run_workflow_logic(workflow_id, context)
```

## Error Handling Patterns

### Enhanced Exception Usage

```python
from core_platform.exceptions.enhanced import (
    EnhancedException,
    ErrorContext,
    with_error_context,
    with_retry
)

@with_error_context(
    operation="process_payment",
    capture_input=True,
    capture_performance=True
)
async def process_payment(payment_data: dict):
    try:
        return await payment_gateway.charge(payment_data)
    except PaymentGatewayError as e:
        # Create enhanced exception with context
        context = ErrorContext(
            operation="process_payment",
            input_data=payment_data,
            system_state={'gateway_status': 'degraded'}
        )
        
        raise EnhancedException(
            message="Payment processing failed",
            code="PAYMENT_FAILED",
            context=context,
            original_exception=e,
            recovery_suggestions=[
                "Retry with exponential backoff",
                "Use backup payment gateway",
                "Queue for later processing"
            ]
        )
```

### Retry Patterns

```python
from core_platform.exceptions.enhanced import with_retry
from sqlalchemy.exc import OperationalError

@with_retry(
    max_retries=3,
    backoff_seconds=1.0,
    exponential_backoff=True,
    retry_on=(OperationalError, ConnectionError),
    operation_name="database_query"
)
async def get_user_data(user_id: UUID):
    # Will automatically retry on database connection issues
    # with exponential backoff (1s, 2s, 4s)
    return await repository.get_user(user_id)
```

### Error Recovery

```python
from core_platform.exceptions.enhanced import error_recovery_manager

# Register recovery strategies
async def database_recovery(exception, context):
    """Recovery strategy for database errors."""
    logger.info("Attempting database reconnection")
    await reconnect_database()
    return "recovered"

error_recovery_manager.register_recovery(
    "OperationalError", 
    database_recovery
)

# Register fallback strategies
async def cache_fallback(*args, **kwargs):
    """Fallback to cache when database is unavailable."""
    return await cache.get_user_data(*args, **kwargs)

error_recovery_manager.register_fallback(
    "get_user_data",
    cache_fallback
)
```

## Middleware Integration

### FastAPI Application Setup

```python
from fastapi import FastAPI
from api_gateway.middleware.logging_middleware import LoggingMiddleware, AuditMiddleware

app = FastAPI()

# Add comprehensive logging middleware
app.add_middleware(
    LoggingMiddleware,
    log_requests=True,
    log_responses=True,
    log_request_body=False,  # Set to True for debugging (careful with sensitive data)
    log_response_body=False,
    performance_threshold_ms=3000,
    exclude_paths=["/health", "/metrics", "/docs"]
)

# Add audit middleware for sensitive operations
app.add_middleware(
    AuditMiddleware,
    audit_paths=["/api/auth/", "/api/users/", "/api/proposals/"],
    exclude_methods=["GET", "HEAD", "OPTIONS"]
)
```

### Request Context in Routes

```python
from fastapi import Request, Depends
from core_platform.utils.logging import set_request_context

async def setup_request_context(request: Request):
    """Set up logging context for request."""
    # Extract user info from authentication
    user_id = getattr(request.state, 'user_id', None)
    account_id = getattr(request.state, 'account_id', None)
    
    set_request_context(
        request_id=request.state.request_id,
        user_id=user_id,
        account_id=account_id,
        operation=f"{request.method} {request.url.path}"
    )

@router.post("/proposals")
async def create_proposal(
    data: ProposalCreate,
    request: Request,
    context_setup = Depends(setup_request_context)  # Sets up context
):
    # All logging within this request will include context
    logger.info("Creating new proposal")
    # ... rest of endpoint logic
```

## Security and Audit Logging

### Security Event Logging

```python
from core_platform.utils.logging import log_security_event, LogEvent, LogLevel

# Log authentication failures
log_security_event(
    event=LogEvent.AUTH_FAILED,
    message=f"Failed login attempt for email: {email}",
    level=LogLevel.WARNING,
    user_id=None,  # No valid user yet
    ip_address=client_ip,
    extra={
        'email': email,
        'failure_reason': 'invalid_credentials',
        'user_agent': user_agent
    }
)

# Log permission violations
log_security_event(
    event=LogEvent.PERMISSION_DENIED,
    message=f"Unauthorized access attempt to proposal {proposal_id}",
    level=LogLevel.ERROR,
    user_id=user_id,
    ip_address=client_ip,
    extra={
        'resource_type': 'CapExProposal',
        'resource_id': str(proposal_id),
        'attempted_action': 'UPDATE'
    }
)
```

### Audit Trail Logging

```python
from core_platform.utils.logging import log_audit_trail

# Log entity changes
log_audit_trail(
    action="UPDATE",
    entity_type="CapExProposal",
    entity_id=proposal.id,
    changes={
        'amount': {'old': '10000', 'new': '15000'},
        'status': {'old': 'draft', 'new': 'submitted'}
    },
    user_id=current_user.id,
    extra={
        'reason': 'budget_revision',
        'approval_required': True
    }
)
```

### Business Event Logging

```python
from core_platform.utils.logging import log_proposal_event, log_workflow_event, LogEvent

# Log proposal events
log_proposal_event(
    event=LogEvent.PROPOSAL_APPROVED,
    message=f"Proposal {proposal.id} approved by {approver.name}",
    proposal_id=proposal.id,
    user_id=approver.id,
    extra={
        'amount': float(proposal.amount),
        'approval_level': approval.level,
        'workflow_step': approval.step_name
    }
)

# Log workflow events
log_workflow_event(
    event=LogEvent.WORKFLOW_COMPLETED,
    message=f"Workflow run {run.id} completed successfully",
    workflow_run_id=run.id,
    extra={
        'definition_id': str(run.definition_id),
        'duration_minutes': (run.completed_at - run.started_at).total_seconds() / 60,
        'steps_completed': len(run.step_runs)
    }
)
```

## Performance Monitoring

### Automatic Performance Tracking

```python
from core_platform.utils.logging import log_timing

@log_timing("complex_calculation", performance_threshold_ms=2000)
async def calculate_roi_metrics(proposal: CapExProposal):
    # Automatically logs:
    # - Start time
    # - Completion time and duration
    # - Performance alert if > 2000ms
    # - Error details if exception occurs
    return await complex_roi_calculation(proposal)
```

### Custom Performance Monitoring

```python
import time
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)

async def batch_process_proposals(proposals: List[CapExProposal]):
    start_time = time.time()
    processed_count = 0
    
    try:
        for proposal in proposals:
            await process_single_proposal(proposal)
            processed_count += 1
            
            # Log progress for long operations
            if processed_count % 100 == 0:
                elapsed_time = time.time() - start_time
                logger.info(
                    f"Batch processing progress: {processed_count}/{len(proposals)}",
                    extra={
                        'processed_count': processed_count,
                        'total_count': len(proposals),
                        'elapsed_seconds': int(elapsed_time),
                        'processing_rate': processed_count / elapsed_time
                    }
                )
        
        total_duration = time.time() - start_time
        logger.info(
            f"Batch processing completed: {processed_count} proposals in {total_duration:.2f}s",
            extra={
                'total_processed': processed_count,
                'total_duration_seconds': total_duration,
                'average_time_per_proposal': total_duration / processed_count
            }
        )
        
        # Alert if processing rate is too slow
        if total_duration / processed_count > 1.0:  # More than 1 second per proposal
            logger.performance_alert(
                operation="batch_process_proposals",
                duration_ms=int(total_duration * 1000),
                threshold_ms=len(proposals) * 500,  # Expected 500ms per proposal
                extra={
                    'proposals_count': len(proposals),
                    'average_time_per_proposal': total_duration / processed_count
                }
            )
        
    except Exception as e:
        logger.error(
            f"Batch processing failed after processing {processed_count}/{len(proposals)} proposals",
            extra={
                'processed_count': processed_count,
                'total_count': len(proposals),
                'failure_point': processed_count / len(proposals) * 100,
                'partial_success': processed_count > 0
            }
        )
        raise
```

## Best Practices

### 1. Use Appropriate Log Levels

```python
# DEBUG: Detailed diagnostic info (disabled in production)
logger.debug("SQL query executed", extra={'query': sql, 'params': params})

# INFO: General operational info
logger.info("User logged in", event=LogEvent.USER_LOGIN)

# WARNING: Something unexpected but recoverable
logger.warning("Cache miss, falling back to database")

# ERROR: Error condition that needs attention
logger.error("Payment processing failed", event=LogEvent.EXTERNAL_API_CALL)

# CRITICAL: Serious error that might cause system failure
logger.critical("Database connection pool exhausted", event=LogEvent.DATABASE_ERROR)
```

### 2. Include Relevant Context

```python
# Good: Includes relevant context
logger.info(
    "Proposal submitted for approval",
    event=LogEvent.PROPOSAL_SUBMITTED,
    extra={
        'proposal_id': str(proposal.id),
        'submitter_id': str(user.id),
        'amount': float(proposal.amount),
        'workflow_id': str(workflow.id),
        'expected_approval_time': '3-5 days'
    }
)

# Bad: Too little context
logger.info("Proposal submitted")

# Bad: Too much context (performance impact)
logger.info("Proposal submitted", extra={'full_proposal': proposal.__dict__})
```

### 3. Handle Sensitive Data

```python
# Good: Mask sensitive information
logger.info(
    "Payment processed",
    extra={
        'amount': payment.amount,
        'card_last_four': payment.card_number[-4:],  # Only last 4 digits
        'transaction_id': payment.transaction_id
    }
)

# Bad: Logging sensitive data
logger.info("Payment processed", extra={'card_number': payment.card_number})

# Good: Use structured approach for PII
def sanitize_user_data(user_data: dict) -> dict:
    """Remove or mask sensitive user information."""
    safe_data = user_data.copy()
    if 'password' in safe_data:
        safe_data['password'] = '[REDACTED]'
    if 'ssn' in safe_data:
        safe_data['ssn'] = f"***-**-{safe_data['ssn'][-4:]}"
    return safe_data

logger.info("User data updated", extra=sanitize_user_data(user_data))
```

### 4. Use Business Events Consistently

```python
# Define standard events for your domain
class ProposalEvents:
    CREATED = LogEvent.PROPOSAL_CREATED
    SUBMITTED = LogEvent.PROPOSAL_SUBMITTED
    APPROVED = LogEvent.PROPOSAL_APPROVED
    REJECTED = LogEvent.PROPOSAL_REJECTED

# Use consistently across services
def log_proposal_status_change(proposal: CapExProposal, event: LogEvent, user: User):
    log_proposal_event(
        event=event,
        message=f"Proposal {proposal.proposal_no} status changed to {proposal.status}",
        proposal_id=proposal.id,
        user_id=user.id,
        extra={
            'proposal_no': proposal.proposal_no,
            'old_status': proposal.previous_status,
            'new_status': proposal.status,
            'amount': float(proposal.amount),
            'category': proposal.category
        }
    )
```

### 5. Error Context Best Practices

```python
# Good: Capture relevant context without performance impact
@with_error_context(
    operation="process_approval",
    capture_input=True,  # Only for critical operations
    capture_performance=True
)
async def process_approval(approval_data: dict):
    try:
        return await approval_service.process(approval_data)
    except BusinessException:
        # Re-raise business exceptions as-is
        raise
    except Exception as e:
        # System exceptions get enhanced with context
        logger.error(f"Unexpected error in approval processing: {str(e)}")
        raise
```

## Migration Guide

### Updating Existing Services

1. **Replace basic logging:**
```python
# Old
import logging
logger = logging.getLogger(__name__)
logger.info("Operation completed")

# New
from core_platform.utils.logging import get_logger, LogEvent
logger = get_logger(__name__)
logger.info("Operation completed", event=LogEvent.BUSINESS_OPERATION)
```

2. **Add service decorators:**
```python
# Old
async def create_proposal(self, data: dict):
    logger.info("Creating proposal")
    return await self.repository.create(data)

# New
@log_service_operation(
    operation=ServiceOperation.CREATE,
    entity_type="CapExProposal"
)
async def create_proposal(self, data: dict):
    return await self.repository.create(data)
```

3. **Enhance error handling:**
```python
# Old
try:
    result = await operation()
    return result
except Exception as e:
    logger.error(f"Operation failed: {str(e)}")
    raise

# New
@with_error_context(operation="my_operation", capture_input=True)
async def my_operation():
    return await operation()
```

### Updating Middleware

```python
# Add to main FastAPI app
from api_gateway.middleware.logging_middleware import LoggingMiddleware, AuditMiddleware

app.add_middleware(LoggingMiddleware)
app.add_middleware(AuditMiddleware)
```

## Monitoring and Alerting

The enhanced logging system provides structured data that can be easily consumed by monitoring tools:

### Log Events for Monitoring

- **Performance Alerts**: When operations exceed thresholds
- **Security Events**: Authentication failures, permission violations
- **Business Events**: Critical business operations
- **System Events**: Service health, external API calls

### Example Monitoring Queries

```bash
# Find slow operations
grep "PERFORMANCE ALERT" logs/*.log | jq '.duration_ms'

# Monitor security events
grep "SECURITY:" logs/*.log | jq '{timestamp: .timestamp, event: .security_event, ip: .ip_address}'

# Track business metrics
grep "BUSINESS:" logs/*.log | jq 'select(.business_event == "PROPOSAL_APPROVED")'
```

## Conclusion

This comprehensive logging and error handling system provides:

- **Observability**: Complete visibility into system operations
- **Security**: Comprehensive security event monitoring
- **Performance**: Automatic performance tracking and alerting
- **Compliance**: Detailed audit trails for regulatory requirements
- **Debugging**: Rich error context for faster problem resolution
- **Monitoring**: Structured data for operational monitoring

The system is designed to be:
- **Low overhead**: Minimal performance impact
- **Secure**: No sensitive data leakage
- **Scalable**: Handles high-volume logging
- **Maintainable**: Consistent patterns across all services