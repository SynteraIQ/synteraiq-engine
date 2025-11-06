# Step Architecture - Final Recommendation

## Executive Summary

**Keep it simple:** Use Pydantic as your single source of truth for step types.

```
Pydantic Step Configs (Python)
    ↓
    ├─→ API Contracts (nest Pydantic models)
    ├─→ FastAPI OpenAPI (automatic)
    ├─→ Swagger UI (automatic)
    └─→ TypeScript (export script, when needed)
```

**No separate JSON Schema files. No complex codegen. Just Pydantic.** ✅

---

## Current State (Strong Foundation!) ✅

### What You Already Have:

```
core_platform/entities/workflow/steps/
├── __init__.py (registry + utilities)
├── base_step.py (BaseStepConfig)
├── trigger_step.py (TriggerStepConfig)
├── approval_step.py (ApprovalStepConfig)
├── automation_step.py (AutomationStepConfig)
├── conditional_step.py (ConditionalStepConfig)
└── assignment_types.py (polymorphic assignments)
```

**This is perfect!** Don't change it. 🎯

### What Works Well:

1. ✅ **Type-safe step definitions** (Pydantic)
2. ✅ **Polymorphic assignments** (Union types)
3. ✅ **Step type registry** (extensible)
4. ✅ **Validation helpers** (parse_step_config)
5. ✅ **n8n pattern** (dict storage, Pydantic creation)

---

## Three Integration Layers

### Layer 1: Domain (Current - Keep As-Is) ✅

**Purpose:** Define and validate step structures for workflow engine.

```python
# core_platform/entities/workflow/steps/approval_step.py
class ApprovalStepConfig(BaseStepConfig):
    """Human approval step configuration"""
    type: Literal["approval"]
    step_id: str = Field(..., pattern=r"^step_[a-z0-9_]+$")
    step_name: str = Field(..., min_length=1, max_length=100)
    assignment: Assignment  # Polymorphic
    status: Literal["pending", "in_progress", "completed", "failed"]
    level: Optional[int] = Field(None, ge=1)
```

**Used by:**
- Workflow resolution service (dynamic generation)
- Workflow submission service (validation)
- Temporal activities (runtime execution)

**Storage:** As dict in `workflow_definitions.definition` JSON column

---

### Layer 2: API Contracts (Add This) 📝

**Purpose:** Validate HTTP requests containing workflows.

```python
# api_gateway/contracts/v1/workflow/definition.py
from typing import List, Union
from pydantic import BaseModel
from core_platform.entities.workflow.steps import (
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
)

# Union of all step types
StepConfig = Union[
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
]

class StepGroup(BaseModel):
    """Step group within a workflow"""
    group_id: str = Field(..., description="Group identifier")
    group_name: str = Field(..., description="Group display name")
    steps: List[StepConfig]  # ← Validates each step!

class WorkflowDefinitionData(BaseModel):
    """Workflow definition structure"""
    step_groups: List[StepGroup]
    
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

class CreateWorkflowRequest(BaseRequest):
    """Create a new workflow definition"""
    name: str = Field(..., min_length=3, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    playbook_id: UUID
    entity_type: str
    definition: WorkflowDefinitionData  # ← Type-safe!
    
class UpdateWorkflowRequest(BaseRequest):
    """Update an existing workflow definition"""
    name: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    definition: Optional[WorkflowDefinitionData]
    is_active: Optional[bool]
```

**Router usage:**
```python
# api_gateway/routers/workflow/definition.py
@router.post("/definitions")
async def create_workflow(
    request: CreateWorkflowRequest  # ← Fully validated!
):
    # By the time we reach here, Pydantic has validated:
    # ✅ All step types are correct
    # ✅ All required fields present
    # ✅ All patterns match
    # ✅ Assignment structures valid
    
    workflow_dict = request.model_dump()
    result = await service.create_workflow_definition(workflow_dict)
    
    return {"success": True, "data": result}
```

**Benefits:**
- ✅ Early validation (HTTP layer)
- ✅ Better error messages (FastAPI automatic)
- ✅ OpenAPI includes full step schema
- ✅ Type-safe end-to-end

---

### Layer 3: Frontend Types (Optional) 🔧

**Purpose:** Type-safe workflow builder in TypeScript.

#### Option A: Manual Types (Simple, Recommended for Now)

```typescript
// synteraiq-ui/apps/admin/src/features/shared/workflow/model/step-types.ts
export interface ApprovalStepConfig {
  type: "approval";
  step_id: string;
  step_name: string;
  assignment: Assignment;
  status: "pending" | "in_progress" | "completed" | "failed";
  level?: number;
}

export type StepConfig = 
  | TriggerStepConfig
  | ApprovalStepConfig
  | AutomationStepConfig
  | ConditionalStepConfig;
```

**Pros:**
- ✅ Simple (5 minutes to write)
- ✅ No tooling required
- ✅ Easy to maintain (4-5 types)
- ✅ Full control

**Cons:**
- ⚠️ Manual sync with Pydantic
- ⚠️ Could drift over time

**When to use:** For small number of step types (< 10)

#### Option B: Generated Types (Automated, When Types Grow)

**Step 1: Export schemas from Pydantic**
```python
# scripts/export_step_schemas.py
from core_platform.entities.workflow.steps import (
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
)
import json
from pathlib import Path

output_dir = Path("schemas/workflow/steps")
output_dir.mkdir(parents=True, exist_ok=True)

step_types = [
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
]

for step_class in step_types:
    schema = step_class.model_json_schema()
    
    filename = output_dir / f"{step_class.__name__}.json"
    with open(filename, 'w') as f:
        json.dump(schema, f, indent=2)
    
    print(f"✅ Exported {filename}")

print(f"\n🎉 Exported {len(step_types)} step schemas")
```

**Step 2: Generate TypeScript**
```bash
# Install tool (one-time)
npm install -g json-schema-to-typescript

# Generate types
json-schema-to-typescript schemas/workflow/steps/*.json \
  --output apps/admin/src/features/shared/workflow/model/step-types.generated.ts
```

**Step 3: Add to package.json**
```json
{
  "scripts": {
    "types:export": "cd ../synteraiq-engine && python scripts/export_step_schemas.py",
    "types:generate": "json-schema-to-typescript ../synteraiq-engine/schemas/workflow/steps/*.json -o src/features/shared/workflow/model/step-types.generated.ts",
    "types:sync": "npm run types:export && npm run types:generate"
  }
}
```

**Usage:**
```bash
# When step types change
npm run types:sync
```

**Pros:**
- ✅ Always in sync
- ✅ Single source of truth (Pydantic)
- ✅ Automatic updates

**Cons:**
- ⚠️ Need to run script when types change
- ⚠️ One extra step in workflow

**When to use:** When you have 10+ step types or frequent changes

---

## Implementation Plan

### Phase 1: API Contract Integration (This Week - High Priority)

**Goal:** Validate workflow definitions at HTTP layer.

**Tasks:**
1. ✅ Create `WorkflowDefinitionData` contract
2. ✅ Create `CreateWorkflowRequest` contract
3. ✅ Update workflow definition router
4. ✅ Test validation (try invalid steps)
5. ✅ Verify OpenAPI docs

**Files to create/modify:**
```
api_gateway/contracts/v1/workflow/
├── definition.py (new - add contracts)

api_gateway/routers/workflow/
├── definition.py (modify - use contracts)
```

**Example PR:**
```python
# Before (generic dict)
@router.post("/definitions")
async def create_workflow(
    name: str = Body(...),
    definition: Dict[str, Any] = Body(...)  # ❌ No validation
):
    pass

# After (type-safe)
@router.post("/definitions")
async def create_workflow(
    request: CreateWorkflowRequest  # ✅ Fully validated
):
    pass
```

**Benefits:**
- ✅ Immediate improvement (better validation)
- ✅ Better error messages (FastAPI automatic)
- ✅ OpenAPI includes step schemas
- ✅ No breaking changes (internal improvement)

**Effort:** 2-4 hours

---

### Phase 2: TypeScript Types (Next Week - Medium Priority)

**Goal:** Type-safe workflow builder frontend.

**Option A: Manual (Quick)**
```typescript
// 5 minutes - just copy from Pydantic
export interface ApprovalStepConfig {
  type: "approval";
  step_id: string;
  // ...
}
```

**Option B: Generated (Automated)**
```bash
# 1-2 hours - setup once, use forever
python export_schemas.py
json2ts schemas/*.json > types.ts
```

**Choose based on:**
- 4-5 step types → Manual (simpler)
- 10+ step types → Generated (scalable)
- Frequent changes → Generated (less manual work)

**Effort:** 
- Manual: 30 minutes
- Generated: 2-4 hours (one-time setup)

---

### Phase 3: Add New Step Types (Ongoing - As Needed)

**Goal:** Easy to add notification, integration, data transform steps.

**Process:**

1. **Create Pydantic model (5-10 minutes)**
```python
# core_platform/entities/workflow/steps/notification_step.py
class NotificationStepConfig(BaseStepConfig):
    """Send notification step"""
    type: Literal["notification"]
    recipients: List[EmailStr]
    template: str
    channel: Literal["email", "sms", "slack"]
```

2. **Register in registry (1 line)**
```python
# core_platform/entities/workflow/steps/__init__.py
STEP_TYPE_REGISTRY["notification"] = NotificationStepConfig
```

3. **Update TypeScript (if using generated)**
```bash
npm run types:sync  # Automatic!
```

4. **Update WorkflowBuilder UI (separate task)**
```typescript
// Add notification node to palette
// Will auto-generate form from schema
```

**Total time per step type:** 15-30 minutes ✅

---

## Validation Flow

### Design Time (Workflow Builder)

```
User creates workflow
    ↓
Frontend TypeScript validation (optional)
    ↓
POST to API with workflow JSON
    ↓
API Contract validates entire structure
    ↓
If invalid: Return 422 with details
If valid: Pass to service
```

### Submission Time (Proposal Submission)

```
Resolution service generates workflow
    ↓
Uses Pydantic to create steps
    ↓
Converts to dict for storage
    ↓
Stores in workflow_definitions.definition
```

### Execution Time (Temporal Workflow)

```
Temporal starts workflow
    ↓
Loads workflow definition (dict)
    ↓
For each step:
    ↓
    Parse to Pydantic (validation)
    ↓
    Execute step logic
```

**Three validation points:**
1. HTTP layer (API contract)
2. Creation (Pydantic in service)
3. Execution (Pydantic in Temporal)

All use the **same Pydantic models** as source of truth! ✅

---

## External Consumers (Automatic!) 🌐

**Your Pydantic models automatically become:**

1. **OpenAPI Schema**
   - Available at `/openapi.json`
   - Includes all step types
   - No extra work!

2. **Swagger UI**
   - Interactive documentation
   - Test workflows in browser
   - Shows step structure

3. **Client Libraries (Any Language)**
   ```bash
   # Partner downloads OpenAPI
   curl https://api.synteraiq.com/openapi.json > openapi.json
   
   # Generates Java client
   openapi-generator generate -i openapi.json -g java -o client/
   
   # Now they have ApprovalStepConfig in Java!
   ```

**FastAPI handles all of this automatically!** 🎉

---

## File Structure (Final)

```
synteraiq-engine/
├── core_platform/entities/workflow/steps/
│   ├── __init__.py (registry)
│   ├── base_step.py (BaseStepConfig)
│   ├── trigger_step.py (TriggerStepConfig)
│   ├── approval_step.py (ApprovalStepConfig)
│   ├── automation_step.py (AutomationStepConfig)
│   ├── conditional_step.py (ConditionalStepConfig)
│   ├── notification_step.py (NotificationStepConfig - future)
│   └── assignment_types.py (polymorphic assignments)
│
├── api_gateway/contracts/v1/workflow/
│   ├── definition.py (CreateWorkflowRequest, uses step configs)
│   └── execution.py (minimal, mostly deleted)
│
└── scripts/
    └── export_step_schemas.py (optional, for TypeScript gen)

synteraiq-ui/apps/admin/
└── src/features/shared/workflow/model/
    ├── step-types.ts (manual, OR)
    └── step-types.generated.ts (generated from Pydantic)
```

**No separate schema files!** ✅

---

## Benefits Summary

### What You Get:

| Feature | Before | After |
|---------|--------|-------|
| **HTTP Validation** | Service layer (late) | API layer (early) |
| **Error Messages** | Generic "Invalid workflow" | Specific "step_groups[0].steps[1].assignment.role_code: field required" |
| **API Docs** | Generic Dict[str, Any] | Full step schema in OpenAPI |
| **Type Safety** | Backend only | Backend + Frontend (optional) |
| **External Consumers** | Manual docs | OpenAPI + client generation |
| **Add New Step** | 2-4 hours | 15-30 minutes |
| **Maintenance** | Manual sync | Automatic (single source) |

### Development Speed:

**Adding Notification Step:**

- **Before (no contracts):** 
  - Write Pydantic model
  - Manually validate in service
  - Write OpenAPI docs manually
  - Write TypeScript manually
  - Keep all 4 in sync
  - **Total: 3-4 hours**

- **After (with contracts):**
  - Write Pydantic model
  - Register in registry
  - Run `npm run types:sync` (optional)
  - **Total: 15-30 minutes**

**10x faster!** 🚀

---

## Migration Checklist

### Immediate (This Week):

- [ ] Create `api_gateway/contracts/v1/workflow/definition.py`
  - [ ] Add `StepConfig` union type
  - [ ] Add `StepGroup` model
  - [ ] Add `WorkflowDefinitionData` model
  - [ ] Add `CreateWorkflowRequest` model
  - [ ] Add `UpdateWorkflowRequest` model

- [ ] Update `api_gateway/routers/workflow/definition.py`
  - [ ] Replace dict parameters with contracts
  - [ ] Test validation with invalid steps
  - [ ] Verify error messages

- [ ] Test end-to-end
  - [ ] Valid workflow creation (should work)
  - [ ] Invalid step type (should fail with clear error)
  - [ ] Missing required field (should fail with field location)
  - [ ] Invalid assignment (should fail with validation error)

### Next Week (Optional):

- [ ] Add TypeScript generation (if needed)
  - [ ] Create `scripts/export_step_schemas.py`
  - [ ] Add npm scripts for generation
  - [ ] Generate initial types
  - [ ] Update WorkflowBuilder to use types

### Future (As Needed):

- [ ] Add new step types
  - [ ] NotificationStepConfig
  - [ ] IntegrationStepConfig
  - [ ] DataTransformStepConfig
  - [ ] LoopStepConfig
  - [ ] ParallelGroupStepConfig

---

## Success Criteria

### You know it's working when:

1. ✅ **Invalid workflows rejected at HTTP layer**
   ```bash
   POST /workflows/definitions
   → 422 Unprocessable Entity (not 500 Internal Server Error)
   ```

2. ✅ **Clear error messages**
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

3. ✅ **OpenAPI includes step schemas**
   - Visit `/docs`
   - Expand `POST /workflows/definitions`
   - See full step structure (not just Dict[str, Any])

4. ✅ **Fast to add new step types**
   - Create Pydantic model
   - Register in registry
   - Done in < 30 minutes

5. ✅ **TypeScript types work (if using)**
   - No compilation errors
   - Autocomplete shows step fields
   - Invalid steps caught at build time

---

## Conclusion

### Keep It Simple! 🎯

**Single Source of Truth:** Pydantic step configs

**Three Layers:**
1. **Domain:** Pydantic models (already have!)
2. **API:** Contracts that nest Pydantic models (add this)
3. **Frontend:** Manual or generated TypeScript (optional)

**No Separate Schema Files:**
- ❌ JSON Schema files
- ❌ Complex codegen
- ❌ Build pipeline
- ✅ Just Pydantic!

**External Consumers:**
- ✅ Get schemas from `/openapi.json` (automatic!)
- ✅ Generate clients (their job, not yours!)
- ✅ Zero extra work

**Next Step:**
Create the API contracts (Phase 1) - should take 2-4 hours and give immediate benefits!

---

## Questions?

**Q: Do I need JSON Schema files?**  
A: No! Pydantic can export JSON Schema when needed.

**Q: How do external consumers get schemas?**  
A: They download your `/openapi.json` endpoint (FastAPI generates it).

**Q: Should I generate TypeScript or write manually?**  
A: Start manual (5 step types), switch to generated if it grows (10+).

**Q: What if I want to add a new step type?**  
A: Create Pydantic model → Register → Done! (15-30 min)

**Q: Will this work with WorkflowBuilder?**  
A: Yes! Builder can auto-generate forms from Pydantic schema.

**Ready to implement!** 🚀

