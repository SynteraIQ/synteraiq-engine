# Error Handling Guide - CapEx Module

## Overview

This guide demonstrates best practices for error handling in the CapEx module, ensuring consistent, user-friendly error messages throughout the system.

**Last Updated:** October 23, 2025
**Status:** ✅ Production-Ready Error Handling

---

## Error Message System

### Components

1. **Error Message Constants** (`core_platform/configuration/error_messages.py`)
   - Centralized, user-friendly error messages
   - Professional tone with clear guidance
   - Consistent formatting across all modules

2. **Business Exceptions** (`core_platform/exceptions/business.py`)
   - Type-safe exception classes
   - Structured error information
   - Support for error codes and details

3. **Exception Handler** (`api_gateway/dependencies/exceptions.py`)
   - Automatic exception → HTTP response conversion
   - Consistent error response format
   - Detailed logging for debugging

---

## Using Polished Error Messages

### Basic Usage

```python
from core_platform.configuration.error_messages import CapExErrors
from core_platform.exceptions.business import ValidationException

# In service layer
def validate_proposal_amount(amount: float):
    if amount <= 0:
        raise ValidationException(
            message=CapExErrors.PROPOSAL_INVALID_AMOUNT
        )
```

### With Error Formatter

```python
from core_platform.configuration.error_messages import CapExErrors, ErrorFormatter
from core_platform.exceptions.business import BusinessException

# For dynamic error messages
def check_system_status(error_id: str):
    raise BusinessException(
        message=ErrorFormatter.format(
            CapExErrors.SYSTEM_ERROR,
            error_id=error_id
        ),
        code="SYSTEM_ERROR"
    )
```

### With Validation Details

```python
from core_platform.configuration.error_messages import CapExErrors, ErrorFormatter
from core_platform.exceptions.business import ValidationException

def validate_proposal_data(proposal_data: dict):
    errors = []

    if not proposal_data.get("title"):
        errors.append("Title is required")
    if not proposal_data.get("amount") or proposal_data["amount"] <= 0:
        errors.append("Amount must be greater than zero")

    if errors:
        raise ValidationException(
            message=ErrorFormatter.with_details(
                CapExErrors.VALIDATION_ERROR,
                errors
            )
        )
```

---

## Complete Examples

### Example 1: Proposal State Validation

```python
from core_platform.configuration.error_messages import CapExErrors
from core_platform.exceptions.business import BusinessException, ResourceNotFoundException
from core_platform.entities.finance.capex.proposal import CapExProposal, ProposalStatus

class ProposalService:
    async def update_proposal(self, proposal_id: UUID, updates: dict) -> CapExProposal:
        # Find proposal
        proposal = await self._repository.get_by_id(proposal_id)
        if not proposal:
            raise ResourceNotFoundException(
                message=CapExErrors.PROPOSAL_NOT_FOUND,
                resource_type="CapExProposal"
            )

        # Check if editable
        if proposal.status == ProposalStatus.APPROVED:
            raise BusinessException(
                message=CapExErrors.PROPOSAL_ALREADY_APPROVED,
                code="PROPOSAL_LOCKED"
            )

        if proposal.status == ProposalStatus.SUBMITTED:
            raise BusinessException(
                message=CapExErrors.PROPOSAL_LOCKED,
                code="PROPOSAL_LOCKED"
            )

        # Perform update...
        return await self._repository.update(proposal, updates)
```

**API Response (Approved):**
```json
{
  "message": "This proposal has already been approved and cannot be modified. To make changes, please create a new proposal or request reversal from an administrator.",
  "code": "PROPOSAL_LOCKED",
  "request_id": "req_abc123"
}
```

### Example 2: AOP Budget Validation

```python
from core_platform.configuration.error_messages import CapExErrors
from core_platform.exceptions.business import ValidationException, BusinessException

class ProposalService:
    async def link_aop_project(
        self,
        proposal: CapExProposal,
        aop_project_id: UUID
    ) -> CapExProposal:
        # Get AOP project
        aop_project = await self._aop_service.get_project(aop_project_id)
        if not aop_project:
            raise ValidationException(
                message=CapExErrors.PROPOSAL_INVALID_AOP_PROJECT
            )

        # Check department match
        if proposal.department_id != aop_project.department_id:
            raise BusinessException(
                message=CapExErrors.PROPOSAL_DEPARTMENT_MISMATCH,
                code="DEPARTMENT_MISMATCH"
            )

        # Check available budget
        if proposal.amount > aop_project.available_budget:
            raise BusinessException(
                message=CapExErrors.PROPOSAL_EXCEEDS_AOP_BUDGET,
                code="BUDGET_EXCEEDED"
            )

        # Link project...
        return proposal
```

**API Response (Department Mismatch):**
```json
{
  "message": "The selected AOP project belongs to a different department. Please select an AOP project from your department or change the proposal's department.",
  "code": "DEPARTMENT_MISMATCH",
  "request_id": "req_xyz789"
}
```

### Example 3: File Upload Validation

```python
from core_platform.configuration.error_messages import CapExErrors
from core_platform.exceptions.business import ValidationException

class AttachmentService:
    MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB

    ALLOWED_TYPES = {
        'application/pdf',
        'application/msword',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.ms-excel',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'image/jpeg',
        'image/png',
        'application/zip'
    }

    async def upload_file(self, file: UploadFile, proposal_id: UUID):
        # Check file size
        file_content = await file.read()
        if len(file_content) > self.MAX_FILE_SIZE:
            raise ValidationException(
                message=CapExErrors.ATTACHMENT_FILE_TOO_LARGE
            )

        # Check file type
        if file.content_type not in self.ALLOWED_TYPES:
            raise ValidationException(
                message=CapExErrors.ATTACHMENT_INVALID_TYPE
            )

        # Virus scan (if enabled)
        if await self._scan_for_threats(file_content):
            raise ValidationException(
                message=CapExErrors.ATTACHMENT_VIRUS_DETECTED
            )

        # Upload file...
        return await self._store_file(file_content, proposal_id)
```

**API Response (File Too Large):**
```json
{
  "message": "File size exceeds the maximum limit of 50MB. Please reduce the file size or split into multiple files.",
  "code": "VALIDATION_ERROR",
  "request_id": "req_file123"
}
```

### Example 4: Approval Permission Check

```python
from core_platform.configuration.error_messages import CapExErrors
from core_platform.exceptions.business import ForbiddenException, BusinessException

class ApprovalService:
    async def approve_proposal(
        self,
        workflow_run_id: UUID,
        user_id: UUID,
        notes: str
    ):
        # Get workflow step
        workflow = await self._get_workflow(workflow_run_id)

        # Check if user is assigned approver
        if workflow.assigned_to != user_id:
            raise ForbiddenException(
                message=CapExErrors.APPROVAL_NOT_ASSIGNED
            )

        # Check if already completed
        if workflow.completed_at:
            raise BusinessException(
                message=CapExErrors.APPROVAL_ALREADY_COMPLETED,
                code="APPROVAL_COMPLETED"
            )

        # Check for notes requirement
        if not notes or len(notes.strip()) < 10:
            raise ValidationException(
                message=CapExErrors.APPROVAL_MISSING_REASON
            )

        # Perform approval...
        return await self._complete_approval(workflow, "APPROVED", notes)
```

**API Response (Not Assigned):**
```json
{
  "message": "You are not assigned to this approval. Only assigned approvers can approve or reject this request.",
  "code": "FORBIDDEN",
  "request_id": "req_appr456"
}
```

---

## Error Response Format

### Standard Error Response

All errors follow this structure:

```json
{
  "message": "Human-readable error message with guidance",
  "code": "ERROR_CODE",
  "request_id": "req_abc123",
  "field": "optional_field_name",
  "details": {
    "additional": "context"
  }
}
```

### HTTP Status Code Mapping

| Exception Type | HTTP Status | Use Case |
|---------------|-------------|----------|
| `ValidationException` | 422 Unprocessable Entity | Invalid input data |
| `ResourceNotFoundException` | 404 Not Found | Resource doesn't exist |
| `DuplicateResourceException` | 409 Conflict | Duplicate entry |
| `UnauthorizedException` | 401 Unauthorized | Not authenticated |
| `ForbiddenException` | 403 Forbidden | No permission |
| `BusinessException` | 400 Bad Request | Business rule violation |
| `RateLimitException` | 429 Too Many Requests | Rate limit exceeded |
| `ExternalServiceException` | 503 Service Unavailable | External service down |

---

## Best Practices

### ✅ DO

1. **Use centralized error messages**
   ```python
   # Good
   raise ValidationException(message=CapExErrors.PROPOSAL_INVALID_AMOUNT)
   ```

2. **Provide context in error details**
   ```python
   # Good
   raise BusinessException(
       message=CapExErrors.BUDGET_INSUFFICIENT,
       code="BUDGET_ERROR",
       details={
           "requested": 100000,
           "available": 50000,
           "currency": "INR"
       }
   )
   ```

3. **Use appropriate exception types**
   ```python
   # Good - Clear intent
   raise ResourceNotFoundException(message=CapExErrors.PROPOSAL_NOT_FOUND)
   ```

4. **Include actionable guidance**
   ```python
   # Good - User knows how to fix
   "Proposal amount must be greater than zero. Please enter a valid amount."
   ```

### ❌ DON'T

1. **Don't use generic error messages**
   ```python
   # Bad
   raise Exception("Error occurred")
   ```

2. **Don't expose internal details**
   ```python
   # Bad
   raise Exception(f"Database error: {db_exception.orig}")
   ```

3. **Don't use inconsistent error formats**
   ```python
   # Bad
   return {"error": "Something went wrong"}  # Should use exceptions
   ```

4. **Don't forget error codes**
   ```python
   # Bad
   raise BusinessException("Error occurred")  # Missing code parameter
   ```

---

## Testing Error Handling

### Unit Test Example

```python
import pytest
from core_platform.configuration.error_messages import CapExErrors
from core_platform.exceptions.business import ValidationException

def test_proposal_amount_validation():
    service = ProposalService()

    with pytest.raises(ValidationException) as exc_info:
        service.validate_proposal_amount(-100)

    assert exc_info.value.message == CapExErrors.PROPOSAL_INVALID_AMOUNT
    assert exc_info.value.code == "VALIDATION_ERROR"
```

### Integration Test Example

```python
async def test_update_approved_proposal_returns_error(client, auth_headers):
    # Create and approve proposal
    proposal = await create_approved_proposal()

    # Try to update
    response = await client.patch(
        f"/api/v1/finance/capex/proposals/{proposal.id}",
        json={"title": "Updated"},
        headers=auth_headers
    )

    assert response.status_code == 400
    assert response.json()["code"] == "PROPOSAL_LOCKED"
    assert "already been approved" in response.json()["message"]
```

---

## Demo Talking Points

### For Customer Presentations

1. **"User-Friendly Error Messages"**
   - Clear, professional language
   - Actionable guidance on how to fix issues
   - No technical jargon exposed to end users

2. **"Comprehensive Error Handling"**
   - All error scenarios covered
   - Consistent format across entire API
   - Proper HTTP status codes

3. **"Audit & Debugging Support"**
   - Every error has unique request ID
   - Detailed logging for troubleshooting
   - Error tracking for support teams

4. **"Production-Grade Reliability"**
   - Graceful error recovery
   - No sensitive information leakage
   - Rate limiting and security protection

---

## Error Message Catalog

### Quick Reference

| Error Code | Message | Use Case |
|-----------|---------|----------|
| `PROPOSAL_INVALID_AMOUNT` | Amount must be greater than zero | Invalid proposal amount |
| `PROPOSAL_LOCKED` | Proposal locked for approval | Edit attempt during approval |
| `PROPOSAL_ALREADY_APPROVED` | Already approved, cannot modify | Edit approved proposal |
| `PROPOSAL_NOT_FOUND` | Proposal not found | Invalid proposal ID |
| `APPROVAL_NOT_ASSIGNED` | Not assigned to this approval | Unauthorized approval attempt |
| `AOP_INVALID_BUDGET` | Invalid budget amount | Budget validation |
| `ATTACHMENT_FILE_TOO_LARGE` | File size exceeds limit | File upload validation |
| `BUDGET_INSUFFICIENT` | Insufficient budget available | Budget allocation |

**Full Catalog:** See `core_platform/configuration/error_messages.py`

---

## Migration Guide

### For Existing Code

Replace hardcoded error messages with constants:

**Before:**
```python
if amount <= 0:
    raise ValidationException("Amount must be positive")
```

**After:**
```python
from core_platform.configuration.error_messages import CapExErrors

if amount <= 0:
    raise ValidationException(message=CapExErrors.PROPOSAL_INVALID_AMOUNT)
```

---

## Conclusion

✅ **Professional, user-friendly error messages**
✅ **Consistent error handling across all endpoints**
✅ **Clear guidance for users on how to resolve issues**
✅ **Production-ready error management system**

The CapEx module demonstrates enterprise-grade error handling that enhances user experience and reduces support burden.
