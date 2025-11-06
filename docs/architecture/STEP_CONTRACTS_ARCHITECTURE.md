# Step Contracts Architecture

## Executive Summary

As we introduce many step types (Trigger, Approval, Automation, Conditional, Notification, Data Transform, Integration, etc.), we need a robust contract system that:

1. **Maintains type safety** across backend (Python/Pydantic) and frontend (TypeScript)
2. **Enables workflow builder** to auto-generate forms from step schemas
3. **Supports extensibility** - easy to add new step types
4. **Ensures consistency** - single source of truth
5. **Facilitates validation** - both at creation and runtime

## Current State Analysis

### ✅ Backend (Strong Foundation)

**Location:** `core_platform/entities/workflow/steps/`

**Architecture:**
```
BaseStepConfig (Pydantic)
├── TriggerStepConfig
├── ApprovalStepConfig  
├── AutomationStepConfig
└── ConditionalStepConfig
```

**Key Features:**
- ✅ Pydantic validation
- ✅ Type registry (`STEP_TYPE_REGISTRY`)
- ✅ Polymorphic assignments (UserAssignment, RoleAssignment, etc.)
- ✅ Centralized deserialization (`parse_step_config`)
- ✅ n8n pattern (dict storage, Pydantic creation)

**Storage Format:**
```json
{
  "type": "approval",
  "data": {
    "step_id": "step_approval_cfo",
    "step_name": "CFO Approval",
    "description": "Approve capital expenditure",
    "assignment": {
      "type": "business_role",
      "role_code": "CFO",
      "role_name": "Chief Financial Officer"
    },
    "status": "pending"
  }
}
```

### ⚠️ Frontend (Schema-Driven, Needs Contracts)

**Location:** `synteraiq-ui/apps/admin/src/features/shared/workflow-builder/`

**Architecture:**
```
WorkflowSchema (TypeScript interfaces)
├── NodeSchema
│   ├── dataSchema (NodeDataSchema)
│   │   └── fields (Record<string, DataFieldSchema>)
│   ├── constraints
│   └── validation
└── categoryMetadata
```

**Key Features:**
- ✅ Schema-driven UI generation
- ✅ Dynamic form generation from `DataFieldSchema`
- ✅ Palette categories
- ⚠️ **No type-safe step models** (generic Record<string, unknown>)

**Current Gap:**
```typescript
// ❌ Frontend doesn't have typed step models
const nodeData: Record<string, unknown> = {
  stepId: "step_approval_cfo",
  stepName: "CFO Approval",
  // No type safety!
};

// ✅ What we need:
interface ApprovalStepData {
  stepId: string;
  stepName: string;
  assignment: {
    type: 'business_role' | 'user' | 'role' | 'dynamic' | 'none';
    role_code?: string;
    role_name?: string;
    user_ids?: string[];
  };
  status: 'pending' | 'completed' | 'failed';
}
```

## Problem Statement

### Issue #1: Type Safety Gap
- **Backend:** Strong Pydantic types for steps
- **Frontend:** Generic `Record<string, unknown>` for node data
- **Impact:** No compile-time safety, runtime errors, manual validation

### Issue #2: Schema Duplication
- **Backend:** Pydantic field definitions (Python)
- **Frontend:** `DataFieldSchema` definitions (TypeScript)  
- **Impact:** Must maintain in sync manually, prone to drift

### Issue #3: No Single Source of Truth
- **Backend:** Step configs in Pydantic
- **Frontend:** Node schemas in TypeScript
- **Impact:** Changes require updates in 2 places, inconsistency risk

### Issue #4: Workflow Builder Integration
- **Current:** Manually write `NodeSchema` for each step type
- **Ideal:** Auto-generate forms from step contracts
- **Impact:** Slow to add new step types, repetitive work

## Proposed Solution

### Option A: JSON Schema as Single Source of Truth ⭐ **RECOMMENDED**

**Architecture:**
```
JSON Schema (Single Source)
     ↓
     ├─→ Pydantic Models (Python codegen)
     └─→ TypeScript Types (TS codegen)
```

**Implementation:**

1. **Define step schemas in JSON Schema:**
```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "definitions": {
    "ApprovalStepConfig": {
      "type": "object",
      "required": ["step_id", "step_name", "assignment"],
      "properties": {
        "type": {
          "type": "string",
          "const": "approval"
        },
        "step_id": {
          "type": "string",
          "pattern": "^step_[a-z0-9_]+$",
          "description": "Unique step identifier"
        },
        "step_name": {
          "type": "string",
          "minLength": 1,
          "maxLength": 100,
          "description": "Human-readable step name"
        },
        "description": {
          "type": "string",
          "description": "Step description"
        },
        "assignment": {
          "$ref": "#/definitions/Assignment"
        },
        "status": {
          "type": "string",
          "enum": ["pending", "in_progress", "completed", "failed", "on_hold"],
          "default": "pending"
        }
      }
    },
    "Assignment": {
      "oneOf": [
        {"$ref": "#/definitions/UserAssignment"},
        {"$ref": "#/definitions/RoleAssignment"},
        {"$ref": "#/definitions/BusinessRoleAssignment"},
        {"$ref": "#/definitions/DynamicAssignment"},
        {"$ref": "#/definitions/NoAssignment"}
      ]
    }
  }
}
```

2. **Generate Pydantic models (Python):**
```bash
# Using datamodel-code-generator
datamodel-codegen --input step-schemas.json --output core_platform/entities/workflow/steps/generated.py
```

3. **Generate TypeScript types:**
```bash
# Using json-schema-to-typescript
json2ts step-schemas.json --output workflow-builder/model/step-types.generated.ts
```

4. **Generate WorkflowBuilder schemas:**
```typescript
// Auto-generate NodeSchema from JSON Schema
const approvalNodeSchema: NodeSchema = generateNodeSchemaFromJsonSchema(
  approvalStepJsonSchema
);
```

**Benefits:**
- ✅ Single source of truth (JSON Schema)
- ✅ Type-safe on both backend and frontend
- ✅ Auto-generate WorkflowBuilder forms
- ✅ Version control friendly
- ✅ Standard format (JSON Schema is universal)

**Trade-offs:**
- ⚠️ Requires codegen tooling in build pipeline
- ⚠️ Generated code may need manual adjustments
- ⚠️ Learning curve for JSON Schema

---

### Option B: Backend as Source (Pydantic → TypeScript)

**Architecture:**
```
Pydantic Models (Backend)
     ↓
TypeScript Types (Frontend codegen)
```

**Implementation:**

1. **Keep current Pydantic models** (no change)

2. **Export Pydantic schemas to JSON Schema:**
```python
# core_platform/entities/workflow/steps/export_schemas.py
from core_platform.entities.workflow.steps import ApprovalStepConfig
import json

schema = ApprovalStepConfig.schema_json(indent=2)
with open("step-schemas.json", "w") as f:
    f.write(schema)
```

3. **Generate TypeScript from exported JSON Schema:**
```bash
json2ts step-schemas.json --output step-types.generated.ts
```

**Benefits:**
- ✅ Leverage existing Pydantic models
- ✅ Backend remains source of truth
- ✅ Type-safe frontend

**Trade-offs:**
- ⚠️ Backend-centric (frontend depends on backend)
- ⚠️ Pydantic schema export may need customization
- ⚠️ Less intuitive for frontend developers

---

### Option C: Manual Contracts (Current Approach)

**Architecture:**
```
Backend: Pydantic Models (Python)
Frontend: TypeScript Interfaces (manual)
```

**Implementation:**
- Manually write and maintain both

**Benefits:**
- ✅ No tooling required
- ✅ Full control

**Trade-offs:**
- ❌ Manual sync required
- ❌ Prone to drift
- ❌ Not scalable for many step types

---

## Recommendation: Option A (JSON Schema)

### Why JSON Schema?

1. **Universal Standard**
   - Works for Python, TypeScript, Java, Go, etc.
   - Well-documented and mature

2. **Rich Ecosystem**
   - Code generators for all languages
   - Validation libraries
   - IDE support (autocomplete, validation)

3. **Workflow Builder Integration**
   - Can auto-generate forms from schema
   - Validation rules embedded in schema
   - Eliminates manual `DataFieldSchema` writing

4. **Extensibility**
   - Easy to add new step types (just add JSON Schema)
   - Playbooks can extend with custom steps
   - Version control friendly

5. **Future-Proof**
   - If we add mobile, desktop, or CLI clients, they all use same schema
   - OpenAPI/Swagger integration possible

### Implementation Plan

#### Phase 1: Setup (1-2 days)
- [ ] Create `schemas/workflow/steps/` directory
- [ ] Install codegen tools:
  - `datamodel-code-generator` (Python)
  - `json-schema-to-typescript` (TypeScript)
- [ ] Add build scripts for codegen
- [ ] Create base JSON Schema definitions

#### Phase 2: Migrate Existing Steps (2-3 days)
- [ ] Convert `BaseStepConfig` to JSON Schema
- [ ] Convert `TriggerStepConfig` to JSON Schema
- [ ] Convert `ApprovalStepConfig` to JSON Schema
- [ ] Convert `AutomationStepConfig` to JSON Schema
- [ ] Convert `ConditionalStepConfig` to JSON Schema
- [ ] Convert `Assignment` types to JSON Schema
- [ ] Generate Python and TypeScript code
- [ ] Verify backward compatibility

#### Phase 3: WorkflowBuilder Integration (3-4 days)
- [ ] Create `schema-to-node-schema.ts` converter
- [ ] Auto-generate `NodeSchema` from JSON Schema
- [ ] Update palette to use generated schemas
- [ ] Test form generation
- [ ] Update documentation

#### Phase 4: New Step Types (ongoing)
- [ ] Notification step
- [ ] Data transform step
- [ ] Integration step (API calls)
- [ ] Parallel group step
- [ ] Loop/iteration step

## File Structure

```
synteraiq-engine/
└── schemas/
    └── workflow/
        └── steps/
            ├── base-step.schema.json
            ├── trigger-step.schema.json
            ├── approval-step.schema.json
            ├── automation-step.schema.json
            ├── conditional-step.schema.json
            ├── assignment-types.schema.json
            └── README.md

core_platform/entities/workflow/steps/
├── __init__.py (registry + utilities)
├── generated/  (auto-generated from JSON Schema)
│   ├── base_step.py
│   ├── trigger_step.py
│   ├── approval_step.py
│   └── ...
└── manual/  (custom logic, not auto-generated)
    └── assignment_resolution.py

synteraiq-ui/apps/admin/src/features/shared/
├── workflow-builder/
│   └── model/
│       ├── step-types.generated.ts (auto-generated)
│       ├── node-schemas.generated.ts (auto-generated)
│       └── schema-generator.ts (codegen utilities)
└── workflow/
    └── model/
        └── types.ts (manually maintained runtime types)
```

## Build Pipeline

```yaml
# .github/workflows/codegen.yml
name: Step Contract Codegen

on:
  push:
    paths:
      - 'schemas/workflow/steps/**'

jobs:
  generate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      
      - name: Setup Node
        uses: actions/setup-node@v3
        with:
          node-version: '18'
      
      - name: Install Python tools
        run: pip install datamodel-code-generator
      
      - name: Install TypeScript tools
        run: npm install -g json-schema-to-typescript
      
      - name: Generate Python models
        run: ./scripts/generate-step-models-python.sh
      
      - name: Generate TypeScript types
        run: ./scripts/generate-step-models-typescript.sh
      
      - name: Commit generated code
        run: |
          git config --local user.email "action@github.com"
          git config --local user.name "GitHub Action"
          git add core_platform/entities/workflow/steps/generated/
          git add synteraiq-ui/apps/admin/src/features/shared/workflow-builder/model/*.generated.ts
          git commit -m "chore: regenerate step contracts from JSON Schema" || exit 0
          git push
```

## API Contracts

### For Workflow Builder (Frontend needs)

**Endpoint:** `GET /api/v1/workflows/steps/schemas`

**Response:**
```json
{
  "success": true,
  "data": {
    "schemas": {
      "trigger": {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "type": "object",
        "properties": { /* ... */ }
      },
      "approval": { /* ... */ },
      "automation": { /* ... */ },
      "conditional": { /* ... */ }
    },
    "categories": {
      "trigger": {
        "label": "Triggers",
        "description": "Workflow entry points",
        "icon": "Zap",
        "order": 1
      },
      "approval": {
        "label": "Approvals",
        "description": "Human approval steps",
        "icon": "CheckCircle",
        "order": 2
      }
    }
  }
}
```

**Implementation:**
```python
# api_gateway/routers/workflow/steps.py
from pathlib import Path
import json

@router.get("/steps/schemas")
async def get_step_schemas():
    """Get all step type schemas for workflow builder"""
    schemas_dir = Path("schemas/workflow/steps")
    
    schemas = {}
    for schema_file in schemas_dir.glob("*.schema.json"):
        step_type = schema_file.stem.replace("-step", "")
        with open(schema_file) as f:
            schemas[step_type] = json.load(f)
    
    return {
        "success": True,
        "data": {
            "schemas": schemas,
            "categories": get_step_categories()
        }
    }
```

## Validation Flow

```
1. Frontend (Creation)
   ↓
   JSON Schema validation (in browser)
   ↓
2. API Gateway (Submission)
   ↓
   Pydantic validation (auto-generated from JSON Schema)
   ↓
3. Service Layer (Execution)
   ↓
   Runtime validation (business rules)
```

## Benefits Summary

| Aspect | Before | After |
|--------|--------|-------|
| **Type Safety** | Backend only | Backend + Frontend |
| **Maintenance** | 2 places (Python + TS) | 1 place (JSON Schema) |
| **Scalability** | Manual for each step | Auto-generated |
| **Workflow Builder** | Manual schemas | Auto-generated forms |
| **Validation** | Backend only | Frontend + Backend |
| **Documentation** | Separate | Embedded in schema |
| **Extensibility** | Hard (code changes) | Easy (add schema) |

## Migration Path

### Phase 1: Parallel (Safe)
- Keep existing Pydantic models
- Add JSON Schema alongside
- Generate new code into `generated/` folder
- Test both approaches

### Phase 2: Validation (Confident)
- Validate generated code matches manual code
- Run full test suite
- Compare schemas for equivalence

### Phase 3: Switch (Complete)
- Remove manual Pydantic models
- Update imports to use generated code
- Delete old code

## Open Questions

1. **Schema versioning:** How to handle breaking changes?
   - Proposal: Version schemas (v1, v2) and support migration

2. **Custom validation:** How to add Python-specific validation?
   - Proposal: Use Pydantic validators in wrapper classes

3. **IDE support:** How to get autocomplete for generated types?
   - Proposal: Pre-generate types in repo, commit to version control

4. **Playbook-specific steps:** How do playbooks add custom steps?
   - Proposal: Playbooks can add JSON Schemas to their folder, codegen includes them

## Success Criteria

✅ **Developer Experience:**
- Adding new step type takes < 30 minutes
- Type-safe across backend and frontend
- Auto-generated forms work correctly

✅ **Maintainability:**
- Single source of truth
- Changes propagate automatically
- No manual sync required

✅ **Performance:**
- No runtime overhead
- Fast validation
- Small bundle size

✅ **Extensibility:**
- Playbooks can add custom steps
- No core code changes needed
- Backward compatible

## Next Steps

1. **Proof of Concept:** Convert `ApprovalStepConfig` to JSON Schema, generate both Python and TypeScript
2. **Team Review:** Get feedback on approach
3. **Tooling Setup:** Integrate codegen into build pipeline
4. **Full Migration:** Convert all existing steps
5. **Documentation:** Update developer guide

---

**Status:** 🟡 Proposal (awaiting approval)
**Owner:** Architecture Team
**Last Updated:** {{ current_date }}

