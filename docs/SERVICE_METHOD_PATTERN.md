# Service Method Pattern Guide

## Overview
This document defines the pattern for service methods based on whether they are called by routers (external) or by other services (internal).

## Key Principle
**ServiceResult is for API boundaries, not internal service communication.**

## Method Types

### 1. Router-Facing Methods (External)
Methods called by routers should return `ServiceResult` for consistent API responses.

**Characteristics:**
- Called by API routers
- Return `ServiceResult` with success/error handling
- Include user-friendly messages
- Handle all exceptions and wrap in ServiceResult

**Example:**
```python
class CapExProposalService(BaseService):
    @transactional()
    async def create_proposal(
        self, 
        data: Dict[str, Any],
        user_id: UUID
    ) -> ServiceResult:
        """
        Router-facing method - returns ServiceResult
        Called by: /api/v1/proposals POST endpoint
        """
        try:
            # Business logic
            proposal = await self._proposal_repo.create(data)
            
            # Call internal service (no ServiceResult)
            autofill_data = await self._autofill_service.extract_fields(proposal)
            
            return ServiceResult.success_result(
                message="Proposal created successfully",
                data=proposal,
                metadata={"autofill": autofill_data}
            )
        except ValidationException as e:
            return ServiceResult.error_result(
                message=str(e),
                errors=[str(e)]
            )
```

### 2. Internal Service Methods
Methods called by other services should return entities or raw data directly.

**Characteristics:**
- Called by other services
- Return entities, Dict[str, Any], or primitive types
- Don't wrap in ServiceResult
- Let exceptions propagate (calling service handles them)

**Example:**
```python
class CapExAutofillService(BaseService):
    async def autofill_with_confidence(
        self,
        documents: List[Dict[str, Any]],
        existing_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Internal service method - returns raw data
        Called by: ProposalService, AttachmentService
        """
        # Process and return data directly
        extracted_data = await self._extract_from_documents(documents)
        return {
            "fields": extracted_data,
            "confidence": 0.85
        }
```

### 3. Repository Methods
Always return entities or primitives, never ServiceResult.

**Example:**
```python
class CapExProposalRepository(BaseRepository):
    async def get_by_id(self, proposal_id: UUID) -> Optional[CapExProposal]:
        """Always returns entity or None"""
        stmt = select(CapExProposal).where(CapExProposal.id == proposal_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
```

## Service Communication Patterns

### Router → Service → Repository
```python
# Router
@router.post("/proposals")
async def create_proposal(handler: RouteHandler = Depends()):
    # Calls service method that returns ServiceResult
    result = await handler.execute(
        service_method=ProposalService.create_proposal,
        data=request_data
    )
    return result  # RouteHandler transforms ServiceResult to HTTP response

# Service (Router-facing)
async def create_proposal(self, data: Dict) -> ServiceResult:
    proposal = await self._proposal_repo.create(data)
    return ServiceResult.success_result(data=proposal)

# Repository
async def create(self, data: Dict) -> CapExProposal:
    entity = CapExProposal(**data)
    self.session.add(entity)
    await self.session.flush()
    return entity
```

### Service → Service
```python
# ProposalService calling AutofillService
class CapExProposalService:
    async def create_with_autofill(self, data: Dict) -> ServiceResult:
        # Create proposal
        proposal = await self._proposal_repo.create(data)
        
        # Call internal service - returns Dict, not ServiceResult
        autofill_data = await self._autofill_service.extract_fields(
            proposal.attachments
        )
        
        # Update proposal with autofilled data
        await self._update_with_autofill(proposal, autofill_data)
        
        # Return ServiceResult to router
        return ServiceResult.success_result(
            message="Proposal created with autofill",
            data=proposal
        )

class CapExAutofillService:
    async def extract_fields(self, attachments: List) -> Dict[str, Any]:
        # Returns raw data for internal use
        return {"extracted": "data"}
```

## Decision Tree

```
Is this method called by a router?
├─ YES → Return ServiceResult
│   ├─ Success: ServiceResult.success_result()
│   └─ Error: ServiceResult.error_result()
└─ NO (called by service/internal)
    └─ Return entity/data directly
        ├─ Entity: CapExProposal
        ├─ Collection: List[CapExProposal]
        ├─ Data: Dict[str, Any]
        └─ Primitive: str, int, bool, None
```

## Benefits

1. **Cleaner Internal APIs**: No double-wrapping when services call each other
2. **Clear Boundaries**: ServiceResult clearly marks the API boundary
3. **Better Error Handling**: Internal services can use exceptions naturally
4. **Simpler Testing**: Internal methods are easier to test without ServiceResult wrapper
5. **Performance**: Less object creation and wrapping for internal calls

## Migration Guide

When reviewing existing services:

1. **Identify router-facing methods**: Look for methods called in routers
2. **Keep ServiceResult for external**: These should return ServiceResult
3. **Remove ServiceResult for internal**: Methods only called by services should return raw data
4. **Update calling code**: Ensure callers handle the appropriate return type

## Examples in Codebase

### Services Following This Pattern:
- **CapExProposalService**: Router methods return ServiceResult, internal helpers return entities
- **ApprovalService**: Public methods return ServiceResult, internal validation returns bool
- **AttachmentService**: Upload methods return ServiceResult, internal processing returns Dict
- **AutofillService**: All methods return Dict (internal service only)

### Anti-Pattern to Avoid:
```python
# ❌ BAD: Internal service returning ServiceResult
class InternalHelperService:
    async def process_data(self, data: Dict) -> ServiceResult:
        # This is only called by other services, shouldn't use ServiceResult
        return ServiceResult.success_result(data=processed)

# ❌ BAD: Router directly accessing repository
@router.get("/items/{id}")
async def get_item(session: AsyncSession = Depends()):
    repo = ItemRepository(session)
    return repo.get_by_id(id)  # Should go through service
```

## Summary

- **Routers** → call → **Service methods returning ServiceResult**
- **Services** → call → **Other service methods returning data/entities**
- **Services** → call → **Repository methods returning entities**
- **Never**: Router → Repository (must go through service)
- **Never**: Internal service methods returning ServiceResult (unnecessary wrapping)