# API Contracts: Purpose and Usage

## What Are Contracts?

**Contracts** are Pydantic models that define the structure of requests and responses in the API layer. They serve as a **contract** between the client (frontend) and the server (backend).

```
Frontend → Request → API Gateway → Contract Validation → Service Layer → Database
                                      ↓
                            TypeScript ↔ Python (Type-safe!)
```

## Core Purpose: The 5 Use Cases

### 1. **Input Validation** (Most Important!)

**Problem:** You can't trust client input.

**Solution:** Contracts validate and sanitize input before it reaches your business logic.

```python
# Without Contracts (❌ Unsafe)
@router.post("/proposals")
async def create_proposal(data: dict):
    # data could be ANYTHING!
    # - Missing required fields?
    # - Invalid types?
    # - SQL injection attempts?
    # - XSS payloads?
    name = data["name"]  # KeyError if missing!
    amount = data["amount"]  # Could be string, negative, or huge!

# With Contracts (✅ Safe)
class CreateProposalRequest(BaseRequest):
    name: str = Field(..., min_length=3, max_length=255)
    amount: Decimal = Field(..., gt=0, description="Amount in rupees")
    priority: Literal["low", "medium", "high", "critical"]
    
@router.post("/proposals")
async def create_proposal(request: CreateProposalRequest):
    # ✅ Guaranteed valid by the time we reach here!
    # - name: 3-255 chars, not empty
    # - amount: positive decimal
    # - priority: exactly one of the 4 values
```

**Real Example from Codebase:**

```python
# api_gateway/contracts/v1/finance/capex/proposal.py
class CreateProposalRequest(BaseRequest):
    name: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=10, max_length=2000)
    amount: Decimal = Field(..., gt=0, description="Amount in rupees")
    category: Literal["budgeted", "unbudgeted"]
    priority: Literal["low", "medium", "high", "critical"]
    
    @model_validator(mode='after')
    def validate_budgeted_category(self):
        """If budgeted, aop_project_id is required"""
        if self.category == "budgeted" and not self.aop_project_id:
            raise ValueError("aop_project_id required for budgeted proposals")
        return self
```

**Benefits:**
- ✅ **Security:** Prevent injection attacks, invalid data
- ✅ **Type Safety:** Guaranteed correct types
- ✅ **Business Rules:** Enforce constraints (min/max, patterns)
- ✅ **Error Messages:** Automatic, user-friendly validation errors

---

### 2. **API Documentation** (Auto-Generated)

**Problem:** Maintaining API documentation manually is tedious and gets out of sync.

**Solution:** FastAPI auto-generates OpenAPI docs from contracts.

```python
class CreateProposalRequest(BaseRequest):
    name: str = Field(
        ...,
        min_length=3,
        max_length=255,
        description="Name of the project",
        example="Data Center Expansion Phase 2"
    )
    amount: Decimal = Field(
        ...,
        gt=0,
        description="Total capital expenditure amount in rupees"
    )
```

**Auto-Generated Swagger UI:**
```
POST /api/v1/proposals
Request Body:
{
  "name": "Data Center Expansion Phase 2",  ← Example from Field
  "amount": 5000000.00
}
```

**Benefits:**
- ✅ **Always Up-to-Date:** Docs generate from code
- ✅ **Interactive:** Swagger UI for testing
- ✅ **Type Info:** Frontend knows exact shape
- ✅ **Examples:** Built-in sample data

---

### 3. **Client Code Generation** (TypeScript)

**Problem:** Frontend needs to know API shape, but manual typing is error-prone.

**Solution:** Generate TypeScript types from OpenAPI spec (generated from contracts).

```bash
# Generate TypeScript from FastAPI's OpenAPI spec
openapi-typescript http://localhost:8000/openapi.json -o api-types.ts
```

**Generated TypeScript:**
```typescript
// api-types.ts (auto-generated from Python contracts)
export interface CreateProposalRequest {
  name: string;  // min: 3, max: 255
  amount: number;  // must be positive
  category: "budgeted" | "unbudgeted";
  priority: "low" | "medium" | "high" | "critical";
}

// Type-safe API calls
const createProposal = async (data: CreateProposalRequest) => {
  // TypeScript compiler ensures data matches contract!
  return await api.post("/proposals", data);
};
```

**Benefits:**
- ✅ **Type Safety:** Compile-time checks in frontend
- ✅ **Autocomplete:** IDE knows API shape
- ✅ **Refactor Safety:** Breaking changes caught early
- ✅ **Single Source of Truth:** Python contracts → TypeScript types

---

### 4. **Response Formatting** (Consistency)

**Problem:** Different endpoints return data in different formats.

**Solution:** Contracts enforce consistent response structure.

```python
# Base Response Contract
class BaseResponse(BaseModel):
    success: bool = True
    message: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)

# All responses extend base
class ProposalResponse(BaseResponse):
    data: Dict[str, Any]
    
# Every endpoint returns consistent structure
{
  "success": true,
  "message": "Proposal created successfully",
  "timestamp": "2024-12-01T10:30:00Z",
  "data": { /* proposal data */ }
}
```

**Enhanced Response Contracts (Display Formatting):**

```python
# api_gateway/contracts/v1/base.py
class AuditableResponse(BaseModel):
    created_at: datetime  # ISO format
    created_at_display: str  # "Dec 1, 2024 at 10:30 AM"
    created_at_relative: str  # "2 hours ago"
    created_by_name: str  # "John Doe" (not just ID)
```

**Benefits:**
- ✅ **Consistency:** All endpoints return same structure
- ✅ **UI-Friendly:** Backend formats for display
- ✅ **Less Frontend Logic:** No need to format timestamps, etc.
- ✅ **Predictable:** Frontend knows what to expect

---

### 5. **Version Control** (API Evolution)

**Problem:** API changes break existing clients.

**Solution:** Version contracts in separate folders.

```
api_gateway/contracts/
├── v1/
│   ├── proposal.py  (Old version, stable)
│   └── workflow.py
└── v2/
    ├── proposal.py  (New version with breaking changes)
    └── workflow.py

# URL versioning
/api/v1/proposals  → uses v1 contracts
/api/v2/proposals  → uses v2 contracts (new fields, renamed, etc.)
```

**Benefits:**
- ✅ **Backward Compatibility:** Old clients keep working
- ✅ **Gradual Migration:** Clients update at their own pace
- ✅ **Clear Deprecation:** Mark old versions as deprecated
- ✅ **Clean Breaks:** New version can be completely different

---

## Current Usage in Codebase

### ✅ **Strong Contract Usage**

1. **Base Contracts** (`api_gateway/contracts/v1/base.py`)
   - `BaseRequest`: Input validation, idempotency
   - `BaseResponse`: Consistent response structure
   - `PaginatedResponse`: Pagination metadata
   - `AuditableResponse`: Timestamp + user formatting
   - `CurrencyResponse`: Currency formatting

2. **Entity Contracts** (e.g., `proposal.py`, `workflow.py`)
   - Request validation (create, update)
   - Response formatting
   - Business rule validation

3. **Common Contracts** (`api_gateway/contracts/v1/common/`)
   - `PaginationParams`: Reusable pagination
   - `SearchParams`: Reusable search filters

### ⚠️ **Inconsistent Usage**

**Problem:** Some routers use contracts, some don't.

**Example - Proposal Router (Current):**
```python
# ❌ Not using contracts
@router.post("/proposals")
async def create_proposal(
    name: str = Form(...),
    amount: float = Form(...),
    description: str = Form(...),
    # ... 20 more Form parameters!
):
    # Manual validation needed
    if not name or len(name) < 3:
        raise HTTPException(400, "Name too short")
    if amount <= 0:
        raise HTTPException(400, "Amount must be positive")
```

**Better - Using Contracts:**
```python
# ✅ Using contracts
@router.post("/proposals")
async def create_proposal(
    request: CreateProposalRequest
):
    # All validation done by Pydantic!
    # Just use request.name, request.amount, etc.
```

---

## When to Use Contracts vs. Direct Parameters

### Use Contracts When:

1. **Complex Validation**
   - Multiple fields
   - Cross-field validation
   - Business rules

2. **Reusable Across Endpoints**
   - Same request for create/update
   - Shared filtering logic

3. **API Documentation**
   - Need clear OpenAPI specs
   - Frontend needs TypeScript types

4. **API Versioning**
   - Might change in future
   - Need to support multiple versions

### Use Direct Parameters When:

1. **Simple Queries**
   - Single or few parameters
   - No validation needed
   ```python
   @router.get("/proposals/{id}")
   async def get_proposal(id: UUID):
       # Simple, no need for contract
   ```

2. **File Uploads**
   - Mixed Form + File data
   - FastAPI's `Form()` and `File()` work better
   ```python
   @router.post("/upload")
   async def upload(
       file: UploadFile = File(...),
       name: str = Form(...)
   ):
       # Mixing contracts with files is tricky
   ```

3. **Query Parameters (Simple)**
   - 1-3 optional filters
   ```python
   @router.get("/proposals")
   async def list_proposals(
       status: Optional[str] = Query(None),
       page: int = Query(1, ge=1)
   ):
       # Simple enough without contract
   ```

---

## Contracts vs. Mappers

### Different Purposes!

| Aspect | Contracts | Mappers |
|--------|-----------|---------|
| **Layer** | API Gateway (HTTP) | API Gateway (Transformation) |
| **Purpose** | Validate input/format output | Transform entities to API format |
| **Input** | Client (JSON/Form) | Service Layer (Entities) |
| **Output** | Service Layer (Dict) | Client (JSON) |
| **Validation** | ✅ Yes (Pydantic) | ❌ No (assumes valid) |

**Flow:**
```
Client Request
    ↓
Contract (Validate)
    ↓
Service Layer (Business Logic)
    ↓
Entity (Database)
    ↓
Mapper (Transform)
    ↓
Response (JSON)
```

**Example:**

```python
# Contract: Validates client input
class CreateProposalRequest(BaseRequest):
    name: str = Field(..., min_length=3, max_length=255)
    amount: Decimal = Field(..., gt=0)

# Router: Uses contract to validate
@router.post("/proposals")
async def create_proposal(request: CreateProposalRequest):
    # request is guaranteed valid!
    
    # Call service
    proposal_entity = await service.create_proposal(
        name=request.name,
        amount=request.amount,
        # ...
    )
    
    # Mapper transforms entity to API format
    response_dict = CapExProposalMapper.to_dict(proposal_entity)
    
    return response_dict

# Mapper: Transforms entity to client format
class CapExProposalMapper:
    @staticmethod
    def to_dict(proposal: CapExProposal) -> Dict[str, Any]:
        return {
            "id": str(proposal.id),
            "name": proposal.name,
            "amount": float(proposal.amount),
            "amount_display": f"₹{proposal.amount:,.2f}",  # UI formatting
            "created_at": proposal.created_at.isoformat(),
            "created_at_display": "Dec 1, 2024",  # UI formatting
        }
```

---

## Best Practices

### ✅ DO:

1. **Use BaseRequest for all input contracts**
   ```python
   class MyRequest(BaseRequest):
       # Inherits validation, idempotency, etc.
   ```

2. **Add field descriptions and examples**
   ```python
   name: str = Field(
       ...,
       description="Project name",
       example="Data Center Expansion",
       min_length=3,
       max_length=255
   )
   ```

3. **Use validators for complex rules**
   ```python
   @model_validator(mode='after')
   def validate_dates(self):
       if self.end_date < self.start_date:
           raise ValueError("end_date must be after start_date")
       return self
   ```

4. **Keep contracts in `api_gateway/contracts/`**
   - Never import contracts into service layer
   - Contracts are API-specific, not business logic

5. **Use Literals for enums**
   ```python
   status: Literal["draft", "pending", "approved", "rejected"]
   ```

### ❌ DON'T:

1. **Don't put business logic in contracts**
   ```python
   # ❌ Bad
   class CreateProposalRequest(BaseRequest):
       def calculate_roi(self):  # Business logic!
           return self.revenue / self.cost
   
   # ✅ Good - Keep in service layer
   ```

2. **Don't import entities into contracts**
   ```python
   # ❌ Bad
   from core_platform.entities.proposal import CapExProposal
   
   class ProposalRequest(BaseRequest):
       proposal: CapExProposal  # Wrong layer!
   ```

3. **Don't return entities directly from routers**
   ```python
   # ❌ Bad
   @router.get("/proposals/{id}")
   async def get_proposal(id: UUID) -> CapExProposal:
       return await service.get(id)  # Exposes internal structure!
   
   # ✅ Good
   @router.get("/proposals/{id}")
   async def get_proposal(id: UUID) -> Dict[str, Any]:
       entity = await service.get(id)
       return mapper.to_dict(entity)  # Transform to API format
   ```

4. **Don't create contracts for every endpoint**
   - Simple GET with 1-2 params: No contract needed
   - Complex POST/PUT: Use contract

---

## Migration Guide: Adding Contracts

### Current State (No Contract)
```python
@router.post("/proposals")
async def create_proposal(
    name: str = Form(...),
    description: str = Form(...),
    amount: float = Form(...),
    priority: str = Form(...),
    category: str = Form(...),
    # ... 15 more Form parameters
):
    # Manual validation
    if not name:
        raise HTTPException(400, "Name required")
    if amount <= 0:
        raise HTTPException(400, "Amount must be positive")
    if priority not in ["low", "medium", "high"]:
        raise HTTPException(400, "Invalid priority")
    
    # Call service
    result = await service.create_proposal(
        name=name,
        description=description,
        amount=amount,
        # ...
    )
    
    return {"success": True, "data": result}
```

### Future State (With Contract)
```python
# 1. Define contract
class CreateProposalRequest(BaseRequest):
    name: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=10)
    amount: Decimal = Field(..., gt=0)
    priority: Literal["low", "medium", "high", "critical"]
    category: Literal["budgeted", "unbudgeted"]
    # ... all other fields

# 2. Use in router
@router.post("/proposals")
async def create_proposal(
    request: CreateProposalRequest  # Single parameter!
):
    # No manual validation needed!
    # All guaranteed valid by Pydantic
    
    # Call service (cleaner!)
    result = await service.create_proposal(
        **request.to_service_dict()  # Converts to dict for service
    )
    
    return {"success": True, "data": result}
```

**Benefits:**
- 20 lines → 5 lines
- No manual validation
- Auto-generated docs
- Type-safe
- Reusable

---

## Conclusion

### Contracts Solve:
1. ✅ **Input Validation:** Type-safe, secure
2. ✅ **API Documentation:** Auto-generated, always up-to-date
3. ✅ **Client Types:** TypeScript generation
4. ✅ **Response Consistency:** Uniform format
5. ✅ **Version Control:** Backward compatibility

### When to Use:
- **Always:** For complex POST/PUT requests
- **Often:** For responses that need consistent formatting
- **Sometimes:** For complex query parameters
- **Never:** For simple GET endpoints with 1-2 params

### Current State:
- ✅ Good: Base contracts defined
- ⚠️ Inconsistent: Not used in all routers
- 🎯 Goal: Standardize contract usage across all endpoints

---

**Next Steps:**
1. Review existing routers
2. Add contracts where missing
3. Document contract patterns
4. Generate TypeScript types
5. Update frontend to use types

