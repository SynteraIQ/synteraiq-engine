# API Contract, Logging & Error Handling Review

## 1. Contract Analysis

### ✅ Strengths
- **Base contracts are well-structured** (`BaseRequest`, `BaseResponse`, `PaginatedResponse`)
- **Consistent field validation** with Pydantic v2
- **Generic types support** for reusable response patterns
- **Timestamp handling** with UTC timezone awareness
- **Request ID/Trace ID** support for distributed tracing

### 🔧 Areas for Improvement

#### A. Standardize Error Response Format
Currently inconsistent between:
```python
# Current (inconsistent)
HTTPException(status_code=404, detail="Not found")  # Simple string
HTTPException(status_code=409, detail={"message": "...", "code": "..."})  # Dict
```

**Recommendation**: Always use structured error responses
```python
class ErrorDetail(BaseModel):
    message: str
    code: str
    field: Optional[str] = None
    suggestions: Optional[List[str]] = None
    trace_id: Optional[str] = None
    
# Use consistently:
raise HTTPException(
    status_code=409,
    detail=ErrorDetail(
        message="Email already registered",
        code="DUPLICATE_EMAIL",
        field="email"
    ).model_dump()
)
```

#### B. Missing Contract Validation
Some contracts lack proper validation:
```python
# Add to contracts
class ProposalCreateRequest(BaseRequest):
    name: str = Field(..., min_length=3, max_length=255)
    amount: Decimal = Field(..., gt=0, le=Decimal("999999999"))
    priority: Literal["low", "medium", "high", "critical"]
    category: str = Field(..., pattern="^[A-Z_]+$")  # Enum pattern
```

#### C. OpenAPI Documentation
Need to enhance OpenAPI responses:
```python
@router.post(
    "/proposals",
    responses={
        201: {"model": ProposalResponse, "description": "Proposal created"},
        409: {"model": ErrorResponse, "description": "Duplicate proposal"},
        422: {"model": ValidationErrorResponse, "description": "Invalid data"},
        500: {"model": ErrorResponse, "description": "Server error"}
    }
)
```

## 2. Logging Analysis

### ✅ Strengths
- **Structured logging** with context (request_id, user_id, account_id)
- **Log levels** properly used (debug, info, warning, error, critical)
- **Performance timing decorator** (`@log_timing`)
- **Context variables** for request-scoped data

### 🔧 Areas for Improvement

#### A. Consistent Logging Pattern
Create standard logging for all operations:
```python
# Service layer pattern
class CapExProposalService:
    async def create_proposal(self, ...):
        logger.info(f"Creating proposal", extra={
            "user_id": user_id,
            "account_id": account_id,
            "proposal_data": {k: v for k, v in data.items() if k != "password"}
        })
        
        try:
            # Operation
            proposal = await self._create(...)
            
            logger.info(f"Proposal created successfully", extra={
                "proposal_id": proposal.id,
                "duration_ms": timing
            })
            return proposal
            
        except Exception as e:
            logger.error(f"Failed to create proposal", extra={
                "error": str(e),
                "error_type": type(e).__name__
            }, exc_info=True)
            raise
```

#### B. Audit Logging
Add audit log for critical operations:
```python
async def audit_log(
    entity_type: str,
    entity_id: UUID,
    action: str,
    user_id: UUID,
    changes: Dict[str, Any]
):
    """Log to audit table for compliance"""
    pass
```

#### C. Performance Metrics
Add metrics collection:
```python
from prometheus_client import Counter, Histogram

request_count = Counter('api_requests_total', 'Total API requests', ['method', 'endpoint', 'status'])
request_duration = Histogram('api_request_duration_seconds', 'API request duration', ['method', 'endpoint'])
```

## 3. Error Handling Analysis

### ✅ Strengths
- **Business exceptions hierarchy** (ValidationException, ResourceNotFoundException, etc.)
- **Specific exception handling** in routers
- **Error details** with field information and suggestions

### 🔧 Areas for Improvement

#### A. Global Exception Handler
Create centralized exception handler:
```python
# api_gateway/exceptions/handlers.py
from core_platform.exceptions.business import BusinessException

@app.exception_handler(BusinessException)
async def business_exception_handler(request: Request, exc: BusinessException):
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            success=False,
            message=exc.message,
            error_code=exc.code,
            error_details=exc.details,
            trace_id=request.state.request_id
        ).model_dump()
    )
```

#### B. Service Layer Error Handling
Standardize service error handling:
```python
class BaseService:
    async def handle_operation(self, operation: Callable):
        """Wrapper for consistent error handling"""
        try:
            return await operation()
        except IntegrityError as e:
            if "duplicate key" in str(e):
                raise DuplicateResourceException(...)
            elif "foreign key" in str(e):
                raise ValidationException("Referenced resource not found")
            raise DatabaseException(str(e))
        except NoResultFound:
            raise ResourceNotFoundException(...)
```

#### C. Error Recovery
Add retry logic for transient failures:
```python
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=10)
)
async def call_external_service():
    """Retry on network failures"""
    pass
```

## 4. End-to-End Flow Review

### Current Flow
```
Request → Router → Service → Repository → Database
   ↓         ↓         ↓          ↓          ↓
Validation  Auth    Business   Database   Query
 Error     Error     Error      Error     Error
```

### Recommended Improvements

#### A. Request Pipeline
```python
# Middleware for consistent request handling
@app.middleware("http")
async def request_pipeline(request: Request, call_next):
    # 1. Generate request ID
    request.state.request_id = str(uuid4())
    
    # 2. Set logging context
    request_id_context.set(request.state.request_id)
    
    # 3. Log request
    logger.info(f"Request started: {request.method} {request.url.path}")
    
    # 4. Process request
    start_time = time.time()
    try:
        response = await call_next(request)
        
        # 5. Log response
        duration = time.time() - start_time
        logger.info(f"Request completed", extra={
            "status": response.status_code,
            "duration_ms": duration * 1000
        })
        
        # 6. Add response headers
        response.headers["X-Request-ID"] = request.state.request_id
        return response
        
    except Exception as e:
        duration = time.time() - start_time
        logger.error(f"Request failed", extra={
            "error": str(e),
            "duration_ms": duration * 1000
        }, exc_info=True)
        raise
```

#### B. Validation Pipeline
```python
class ValidatedRequest(BaseRequest):
    @model_validator(mode='after')
    def validate_business_rules(self):
        """Custom business validation"""
        if self.start_date > self.end_date:
            raise ValueError("Start date must be before end date")
        return self
```

## 5. TypeScript Generation Readiness

### Requirements for Clean TypeScript Generation

#### A. Consistent Naming
```python
# Use consistent field names
class ProposalResponse(BaseResponse):
    id: UUID  # Not proposal_id
    name: str  # Not proposal_name
    amount: Decimal  # Not budget_amount
```

#### B. Explicit Types
```python
# Be explicit with types
class FilterOptions(BaseModel):
    status: List[Literal["draft", "pending", "approved", "rejected"]]
    priority: List[Literal["low", "medium", "high", "critical"]]
    category: List[str]  # Will generate string[]
```

#### C. Enum Consistency
```python
# Use string enums for TypeScript compatibility
class ProposalStatus(str, Enum):
    DRAFT = "draft"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
```

## 6. Recommended Actions

### High Priority
1. **Standardize error responses** - Create ErrorResponse model and use consistently
2. **Add request pipeline middleware** - For logging, tracing, and metrics
3. **Fix ProposalContractMapper** - Either implement or remove references
4. **Add validation to all contracts** - Min/max lengths, patterns, ranges

### Medium Priority
1. **Implement audit logging** - For compliance and debugging
2. **Add retry logic** - For external service calls
3. **Create integration tests** - Test full request/response flow
4. **Add metrics collection** - For monitoring and alerting

### Low Priority
1. **Generate TypeScript types** - After contracts are stable
2. **Add rate limiting** - Per-user and per-endpoint
3. **Implement caching** - For frequently accessed data
4. **Add API versioning** - Prepare for future changes

## 7. TypeScript Generation Strategy

```bash
# Use openapi-typescript to generate types
npx openapi-typescript http://localhost:8000/openapi.json -o src/types/api.ts

# Or use openapi-generator for full client
openapi-generator-cli generate \
  -i http://localhost:8000/openapi.json \
  -g typescript-axios \
  -o src/api-client
```

### Contract Guidelines for Clean Generation
1. **Use Pydantic models** for all requests/responses
2. **Avoid Optional[Any]** - Be specific with types
3. **Use Literal types** for known values
4. **Document with Field()** descriptions
5. **Keep inheritance simple** - Avoid deep hierarchies

## 8. Sample Improved Contract

```python
from decimal import Decimal
from typing import Literal, Optional, List
from uuid import UUID
from pydantic import BaseModel, Field, field_validator

class ProposalCreateRequest(BaseRequest):
    """Create a new CapEx proposal"""
    
    name: str = Field(
        ..., 
        min_length=3, 
        max_length=255,
        description="Proposal name/title"
    )
    
    description: str = Field(
        ..., 
        min_length=10,
        max_length=2000,
        description="Detailed description"
    )
    
    amount: Decimal = Field(
        ...,
        gt=0,
        le=Decimal("999999999.99"),
        decimal_places=2,
        description="Requested amount in base currency"
    )
    
    priority: Literal["low", "medium", "high", "critical"] = Field(
        "medium",
        description="Proposal priority level"
    )
    
    category: str = Field(
        ...,
        pattern="^[A-Z][A-Z_]*$",
        description="Category code (e.g., IT, FACILITIES)"
    )
    
    justification: str = Field(
        ...,
        min_length=20,
        max_length=5000,
        description="Business justification"
    )
    
    @field_validator('amount')
    @classmethod
    def validate_amount(cls, v: Decimal) -> Decimal:
        """Ensure amount has max 2 decimal places"""
        if v.as_tuple().exponent < -2:
            raise ValueError("Amount can have maximum 2 decimal places")
        return v
```

This comprehensive review provides a roadmap for improving the API's robustness, maintainability, and TypeScript generation readiness.