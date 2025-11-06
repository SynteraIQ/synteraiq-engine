# Step Architecture + API Contracts Integration

## The Big Picture

You have **TWO** different but related contract systems:

```
1. API Contracts (HTTP Layer)
   ↓
   Validate workflow API requests/responses
   
2. Step Configs (Domain Layer)
   ↓
   Validate step data structures
```

Both need to work together! 🤝

## Current Architecture (Two Layers)

```
┌─────────────────────────────────────────────────────────────┐
│ API Gateway Layer                                            │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  API Contracts (Pydantic)                                   │
│  ├── CreateWorkflowRequest                                  │
│  ├── UpdateWorkflowRequest                                  │
│  └── WorkflowResponse                                       │
│                                                              │
│  Purpose: Validate HTTP requests/responses                  │
│                                                              │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ Domain Layer                                                 │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Step Configs (Pydantic)                                    │
│  ├── TriggerStepConfig                                      │
│  ├── ApprovalStepConfig                                     │
│  ├── AutomationStepConfig                                   │
│  └── ConditionalStepConfig                                  │
│                                                              │
│  Purpose: Validate workflow step structures                 │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

## Problem: How Do They Connect?

### Scenario 1: Creating a Workflow via API

**Frontend sends:**
```json
POST /api/v1/workflows/definitions
{
  "name": "CapEx Approval Flow",
  "definition": {
    "step_groups": [
      {
        "steps": [
          {
            "type": "trigger",
            "step_id": "step_submit",
            "step_name": "Submit Proposal",
            "assignment": {
              "type": "user",
              "user_ids": ["uuid-123"]
            }
          },
          {
            "type": "approval",
            "step_id": "step_approval_cfo",
            "step_name": "CFO Approval",
            "assignment": {
              "type": "business_role",
              "role_code": "CFO"
            }
          }
        ]
      }
    ]
  }
}
```

**Two Validation Layers:**

1. **API Contract** validates HTTP request:
   ```python
   class CreateWorkflowRequest(BaseRequest):
       name: str = Field(..., min_length=3)
       definition: Dict[str, Any]  # ← Generic dict for now!
   ```

2. **Step Config** validates each step:
   ```python
   # Inside service layer
   for step in workflow_def['definition']['step_groups'][0]['steps']:
       typed_step = parse_step_config(step)  # Validates step structure
   ```

### Current Problem: Loose Coupling

❌ **API Contract** doesn't validate step structure:
```python
definition: Dict[str, Any]  # Could be anything!
```

✅ **Step Config** validates, but only in service layer (too late for good error messages)

---

## Solution: Three Integration Approaches

### Option A: Nested Contracts (Validate Steps in API Contract) ⭐ **RECOMMENDED**

**Idea:** API contract validates the entire workflow structure, including steps.

```python
# api_gateway/contracts/v1/workflow/definition.py
from typing import List, Union
from core_platform.entities.workflow.steps import (
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
)

# Step union type
StepConfig = Union[
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
]

class StepGroup(BaseModel):
    """Step group within a workflow"""
    group_id: str
    group_name: str
    steps: List[StepConfig]  # ← Validates each step!

class WorkflowDefinitionData(BaseModel):
    """Workflow definition structure"""
    step_groups: List[StepGroup]

class CreateWorkflowRequest(BaseRequest):
    """Create workflow with validated steps"""
    name: str = Field(..., min_length=3, max_length=255)
    description: Optional[str]
    definition: WorkflowDefinitionData  # ← Type-safe!
```

**Router:**
```python
@router.post("/definitions")
async def create_workflow(
    request: CreateWorkflowRequest  # ← Validates entire structure!
):
    # By the time we reach here, ALL steps are validated!
    # - Correct step types
    # - Valid assignment structures
    # - Required fields present
    
    # Convert to dict for service layer
    workflow_dict = request.model_dump()
    
    result = await service.create_workflow_definition(workflow_dict)
    return result
```

**Benefits:**
- ✅ **Early Validation:** Errors caught at HTTP layer
- ✅ **Better Error Messages:** FastAPI returns detailed validation errors
- ✅ **Type Safety:** Pydantic validates nested structures
- ✅ **OpenAPI Docs:** Auto-generates full workflow schema
- ✅ **TypeScript Generation:** Frontend gets typed step models

**Example Error:**
```json
{
  "detail": [
    {
      "loc": ["body", "definition", "step_groups", 0, "steps", 1, "assignment", "role_code"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

**Trade-offs:**
- ⚠️ **Couples API to Domain:** API contracts import domain models
- ⚠️ **Pydantic in Two Layers:** Same models used in API and domain
- ✅ **BUT:** This is actually good! Single source of truth!

---

### Option B: Separate Validation (API → Domain)

**Idea:** API contract validates shape, domain validates content.

```python
# API Contract (Generic)
class CreateWorkflowRequest(BaseRequest):
    name: str
    definition: Dict[str, Any]  # Generic, no step validation

# Service Layer (Specific)
async def create_workflow_definition(self, workflow_data: Dict[str, Any]):
    # Validate steps using domain models
    definition = workflow_data['definition']
    validated_steps = validate_workflow_definition(definition)  # Pydantic
    
    # Now create workflow
    workflow_def = WorkflowDefinition(...)
```

**Benefits:**
- ✅ **Separation:** API layer doesn't know about steps
- ✅ **Flexibility:** Can change step models without API changes

**Trade-offs:**
- ❌ **Late Validation:** Errors caught in service, not at HTTP layer
- ❌ **Worse Error Messages:** Not FastAPI's automatic validation
- ❌ **No OpenAPI:** Step structure not in API docs
- ❌ **No TypeScript:** Can't generate types from API

---

### Option C: JSON Schema (Single Source of Truth) 🎯 **BEST LONG-TERM**

**Idea:** Define steps in JSON Schema, generate both API contracts and domain models.

```
JSON Schema (Single Source)
     ↓
     ├─→ API Contracts (Pydantic)
     │    └─→ OpenAPI
     │         └─→ TypeScript
     │
     └─→ Domain Step Configs (Pydantic)
```

**Implementation:**

1. **Define in JSON Schema:**
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "definitions": {
    "ApprovalStepConfig": {
      "type": "object",
      "required": ["type", "step_id", "step_name", "assignment"],
      "properties": {
        "type": {"const": "approval"},
        "step_id": {"type": "string", "pattern": "^step_"},
        "step_name": {"type": "string", "minLength": 1},
        "assignment": {"$ref": "#/definitions/Assignment"}
      }
    }
  }
}
```

2. **Generate API Contracts:**
```python
# api_gateway/contracts/v1/workflow/steps.generated.py (auto-generated)
class ApprovalStepConfig(BaseModel):
    type: Literal["approval"]
    step_id: constr(regex=r"^step_")
    step_name: constr(min_length=1)
    assignment: Assignment
```

3. **Generate Domain Models:**
```python
# core_platform/entities/workflow/steps/generated/approval_step.py (auto-generated)
class ApprovalStepConfig(BaseModel):
    type: Literal["approval"]
    step_id: constr(regex=r"^step_")
    step_name: constr(min_length=1)
    assignment: Assignment
```

4. **Generate TypeScript:**
```typescript
// workflow-builder/model/step-types.generated.ts (auto-generated)
export interface ApprovalStepConfig {
  type: "approval";
  step_id: string;  // pattern: ^step_
  step_name: string;  // minLength: 1
  assignment: Assignment;
}
```

**Benefits:**
- ✅ **Single Source of Truth:** JSON Schema
- ✅ **Type-Safe Everywhere:** Python + TypeScript
- ✅ **API Validation:** At HTTP layer
- ✅ **Domain Validation:** At service layer
- ✅ **OpenAPI Docs:** Auto-generated
- ✅ **Consistent:** All three layers use same definition

**Trade-offs:**
- ⚠️ **Tooling Required:** Build pipeline for codegen
- ⚠️ **Initial Setup:** Takes time to configure

---

## Recommended Implementation Plan

### Phase 1: Nested Contracts (Quick Win - 1 week)

**Goal:** Immediate type safety and validation.

```python
# 1. Reuse existing step configs in API contracts
from core_platform.entities.workflow.steps import (
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
)

# 2. Create API contract that references them
class CreateWorkflowRequest(BaseRequest):
    name: str
    definition: WorkflowDefinitionData  # Uses step configs

# 3. Update router
@router.post("/definitions")
async def create_workflow(request: CreateWorkflowRequest):
    # Fully validated!
```

**Why Start Here:**
- ✅ Immediate benefits (validation, docs)
- ✅ No new tooling required
- ✅ Works with existing Pydantic models
- ✅ Can refactor to JSON Schema later

---

### Phase 2: JSON Schema (Long-term - 2-3 weeks)

**Goal:** Single source of truth across all layers.

1. **Week 1:** Setup
   - Install codegen tools
   - Create JSON Schemas for existing steps
   - Test generation pipeline

2. **Week 2:** Migration
   - Generate API contracts from schemas
   - Generate domain models from schemas
   - Generate TypeScript from schemas
   - Verify equivalence

3. **Week 3:** Integration
   - Update routers to use generated contracts
   - Update services to use generated models
   - Update frontend to use generated types
   - Remove old manual code

---

## Current State Analysis

### What You Have Now ✅

**Domain Layer:**
```python
# core_platform/entities/workflow/steps/
├── base_step.py (BaseStepConfig)
├── trigger_step.py (TriggerStepConfig)
├── approval_step.py (ApprovalStepConfig)
├── automation_step.py (AutomationStepConfig)
└── conditional_step.py (ConditionalStepConfig)
```

**API Layer:**
```python
# api_gateway/contracts/v1/workflow/
├── definition.py (WorkflowDefinitionRequest/Response)
└── execution.py (mostly empty after cleanup)
```

### What's Missing ⚠️

1. **API contracts don't validate steps**
   ```python
   # Current (too generic)
   definition: Dict[str, Any]
   
   # Should be (type-safe)
   definition: WorkflowDefinitionData
   ```

2. **No TypeScript types for steps**
   - Frontend uses `Record<string, unknown>`
   - No compile-time safety

3. **Step validation happens too late**
   - Errors caught in service layer
   - Not at HTTP layer where FastAPI can format them nicely

---

## Example: End-to-End Flow

### With Nested Contracts (Recommended)

**1. Frontend (TypeScript):**
```typescript
// Type-safe step creation
import { ApprovalStepConfig } from '@/api/types/workflow/steps';

const cfoApproval: ApprovalStepConfig = {
  type: "approval",
  step_id: "step_approval_cfo",
  step_name: "CFO Approval",
  assignment: {
    type: "business_role",
    role_code: "CFO",
    role_name: "Chief Financial Officer"
  },
  status: "pending"
};

// Send to API
const response = await api.post('/workflows/definitions', {
  name: "CapEx Flow",
  definition: {
    step_groups: [{
      steps: [cfoApproval]
    }]
  }
});
```

**2. API Gateway (Python Contract):**
```python
# api_gateway/contracts/v1/workflow/definition.py
class CreateWorkflowRequest(BaseRequest):
    name: str
    definition: WorkflowDefinitionData  # ← Validates steps!

# Pydantic validates ENTIRE structure before router runs
```

**3. Router (FastAPI):**
```python
@router.post("/definitions")
async def create_workflow(
    request: CreateWorkflowRequest  # ← Already validated!
):
    # No validation needed here, Pydantic did it!
    
    workflow_dict = request.model_dump()
    result = await service.create_workflow_definition(workflow_dict)
    
    return {"success": True, "data": result}
```

**4. Service Layer:**
```python
async def create_workflow_definition(self, workflow_data: Dict[str, Any]):
    # Data is already validated by API contract
    # Just business logic here
    
    workflow_def = WorkflowDefinition(
        name=workflow_data['name'],
        definition=workflow_data['definition'],
        # ...
    )
    
    await self._repo.create(workflow_def)
    return workflow_def
```

**5. If Error (Automatic from Pydantic):**
```json
{
  "detail": [
    {
      "type": "literal_error",
      "loc": ["body", "definition", "step_groups", 0, "steps", 0, "assignment", "type"],
      "msg": "Input should be 'user', 'role', 'business_role', 'dynamic' or 'none'",
      "input": "invalid_type",
      "ctx": {"expected": "'user', 'role', 'business_role', 'dynamic' or 'none'"}
    }
  ]
}
```

---

## Benefits Summary

### With Nested Contracts:

| Benefit | Before | After |
|---------|--------|-------|
| **Validation** | Service layer (late) | HTTP layer (early) |
| **Error Messages** | Custom, inconsistent | FastAPI automatic |
| **API Docs** | Generic `Dict[str, Any]` | Full step schema |
| **TypeScript** | Manual interfaces | Auto-generated |
| **Type Safety** | Backend only | Backend + Frontend |
| **Development Speed** | Slow (manual validation) | Fast (automatic) |

### Example Error Messages:

**Before (Generic):**
```
400 Bad Request
{
  "error": "Invalid workflow definition"
}
```

**After (Specific):**
```
422 Unprocessable Entity
{
  "detail": [
    {
      "loc": ["body", "definition", "step_groups", 0, "steps", 1, "assignment", "role_code"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

---

## Next Steps

### Immediate (This Week):

1. **Create nested API contracts:**
   ```python
   # api_gateway/contracts/v1/workflow/definition.py
   from core_platform.entities.workflow.steps import *
   
   class WorkflowDefinitionData(BaseModel):
       step_groups: List[StepGroup]
   
   class CreateWorkflowRequest(BaseRequest):
       name: str
       definition: WorkflowDefinitionData
   ```

2. **Update workflow builder to send typed data:**
   ```typescript
   // Use existing manual interfaces for now
   // Will replace with auto-generated later
   ```

3. **Test with real workflow creation:**
   - Create workflow via API
   - Verify validation works
   - Check error messages

### Long-term (Next Month):

1. **JSON Schema migration:**
   - Convert step Pydantic models to JSON Schema
   - Setup codegen pipeline
   - Generate API contracts, domain models, TypeScript

2. **WorkflowBuilder integration:**
   - Use generated TypeScript types
   - Auto-generate forms from schemas
   - Remove manual type definitions

---

## Conclusion

**API Contracts + Step Configs = Complete Type Safety** 🎯

```
JSON Schema (Future)
    ↓
    ├─→ API Contracts (HTTP validation)
    │    ├─→ FastAPI validation
    │    ├─→ OpenAPI docs
    │    └─→ TypeScript generation
    │
    └─→ Step Configs (Domain validation)
         ├─→ Workflow engine
         └─→ Runtime validation
```

**Start with:** Nested contracts (Option A) - Quick win!
**Evolve to:** JSON Schema (Option C) - Long-term scalability!

Both layers validate, but at different stages:
- **API Contract:** "Is this a valid HTTP request?"
- **Step Config:** "Is this a valid workflow step?"

By using the same Pydantic models (or generated from same JSON Schema), you ensure consistency across all layers! 🚀

