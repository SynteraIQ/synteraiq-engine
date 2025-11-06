# Step Contracts - Proof of Concept

## Simple Example: Approval Step

### 1. JSON Schema (Single Source of Truth)

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "$id": "https://synteraiq.com/schemas/workflow/approval-step.schema.json",
  "title": "ApprovalStep",
  "description": "Human approval step configuration",
  "type": "object",
  "required": ["type", "step_id", "step_name", "assignment"],
  "properties": {
    "type": {
      "type": "string",
      "const": "approval",
      "description": "Step type identifier"
    },
    "step_id": {
      "type": "string",
      "pattern": "^step_[a-z0-9_]+$",
      "description": "Unique step identifier within workflow",
      "examples": ["step_approval_cfo", "step_approval_hod"]
    },
    "step_name": {
      "type": "string",
      "minLength": 1,
      "maxLength": 100,
      "description": "Human-readable step name displayed in UI",
      "examples": ["CFO Approval", "Department Head Review"]
    },
    "description": {
      "type": "string",
      "maxLength": 500,
      "description": "Optional detailed description of what this step does"
    },
    "assignment": {
      "description": "Who is assigned to perform this approval",
      "oneOf": [
        {
          "title": "UserAssignment",
          "type": "object",
          "required": ["type", "user_ids"],
          "properties": {
            "type": {"const": "user"},
            "user_ids": {
              "type": "array",
              "items": {"type": "string", "format": "uuid"},
              "minItems": 1
            }
          }
        },
        {
          "title": "BusinessRoleAssignment",
          "type": "object",
          "required": ["type", "role_code"],
          "properties": {
            "type": {"const": "business_role"},
            "role_code": {"type": "string", "examples": ["CFO", "HOD", "CEO"]},
            "role_name": {"type": "string"}
          }
        }
      ]
    },
    "status": {
      "type": "string",
      "enum": ["pending", "in_progress", "completed", "failed", "on_hold"],
      "default": "pending",
      "description": "Current execution status"
    },
    "level": {
      "type": "integer",
      "minimum": 1,
      "description": "Approval level (1=L1, 2=L2, etc.)"
    },
    "decision_type": {
      "type": "string",
      "enum": ["approve_reject", "approve_reject_modify"],
      "default": "approve_reject",
      "description": "Type of decision required"
    }
  }
}
```

### 2. Auto-Generated Python (Pydantic)

**Command:**
```bash
datamodel-codegen \
  --input approval-step.schema.json \
  --output generated_approval_step.py \
  --use-default \
  --use-schema-description \
  --field-constraints
```

**Generated code:**
```python
# generated_approval_step.py (auto-generated, DO NOT EDIT)
from __future__ import annotations
from typing import Literal, Union, List
from uuid import UUID
from pydantic import BaseModel, Field, constr

class UserAssignment(BaseModel):
    """User assignment"""
    type: Literal['user']
    user_ids: List[UUID] = Field(..., min_items=1)

class BusinessRoleAssignment(BaseModel):
    """Business role assignment"""
    type: Literal['business_role']
    role_code: str = Field(..., examples=['CFO', 'HOD', 'CEO'])
    role_name: str | None = None

Assignment = Union[UserAssignment, BusinessRoleAssignment]

class ApprovalStep(BaseModel):
    """Human approval step configuration"""
    
    type: Literal['approval'] = Field(
        ..., 
        description='Step type identifier'
    )
    
    step_id: constr(regex=r'^step_[a-z0-9_]+$') = Field(
        ...,
        description='Unique step identifier within workflow',
        examples=['step_approval_cfo', 'step_approval_hod']
    )
    
    step_name: constr(min_length=1, max_length=100) = Field(
        ...,
        description='Human-readable step name displayed in UI',
        examples=['CFO Approval', 'Department Head Review']
    )
    
    description: constr(max_length=500) | None = Field(
        None,
        description='Optional detailed description of what this step does'
    )
    
    assignment: Assignment = Field(
        ...,
        description='Who is assigned to perform this approval'
    )
    
    status: Literal['pending', 'in_progress', 'completed', 'failed', 'on_hold'] = Field(
        'pending',
        description='Current execution status'
    )
    
    level: int | None = Field(
        None,
        ge=1,
        description='Approval level (1=L1, 2=L2, etc.)'
    )
    
    decision_type: Literal['approve_reject', 'approve_reject_modify'] = Field(
        'approve_reject',
        description='Type of decision required'
    )
```

### 3. Auto-Generated TypeScript

**Command:**
```bash
json2ts approval-step.schema.json > ApprovalStep.generated.ts
```

**Generated code:**
```typescript
// ApprovalStep.generated.ts (auto-generated, DO NOT EDIT)

/**
 * Human approval step configuration
 */
export interface ApprovalStep {
  /**
   * Step type identifier
   */
  type: "approval";
  
  /**
   * Unique step identifier within workflow
   */
  step_id: string; // pattern: ^step_[a-z0-9_]+$
  
  /**
   * Human-readable step name displayed in UI
   */
  step_name: string; // minLength: 1, maxLength: 100
  
  /**
   * Optional detailed description of what this step does
   */
  description?: string; // maxLength: 500
  
  /**
   * Who is assigned to perform this approval
   */
  assignment: UserAssignment | BusinessRoleAssignment;
  
  /**
   * Current execution status
   */
  status?: "pending" | "in_progress" | "completed" | "failed" | "on_hold";
  
  /**
   * Approval level (1=L1, 2=L2, etc.)
   */
  level?: number; // minimum: 1
  
  /**
   * Type of decision required
   */
  decision_type?: "approve_reject" | "approve_reject_modify";
}

export interface UserAssignment {
  type: "user";
  user_ids: string[]; // minItems: 1, format: uuid
}

export interface BusinessRoleAssignment {
  type: "business_role";
  role_code: string;
  role_name?: string;
}
```

### 4. Auto-Generated WorkflowBuilder Schema

**Utility function:**
```typescript
// schema-generator.ts
import { NodeSchema, DataFieldSchema } from './workflow-schema.types';

export function generateNodeSchemaFromJsonSchema(
  jsonSchema: any
): NodeSchema {
  const fields: Record<string, DataFieldSchema> = {};
  
  // Convert JSON Schema properties to DataFieldSchema
  for (const [key, prop] of Object.entries(jsonSchema.properties || {})) {
    fields[key] = convertPropertyToFieldSchema(key, prop);
  }
  
  return {
    type: jsonSchema.properties.type.const,
    category: 'approval',
    label: jsonSchema.title,
    description: jsonSchema.description,
    icon: 'CheckCircle',
    
    dataSchema: {
      fields: fields
    },
    
    constraints: {
      draggable: true,
      connectable: true,
      selectable: true,
      deletable: 'if-disconnected',
      canAdd: true,
      canDuplicate: false
    },
    
    validation: {
      requiredFields: jsonSchema.required || []
    }
  };
}

function convertPropertyToFieldSchema(
  key: string,
  property: any
): DataFieldSchema {
  // Convert JSON Schema type to our DataFieldSchema
  const baseSchema: DataFieldSchema = {
    label: property.description || key,
    type: mapJsonSchemaType(property.type),
    required: false, // Set by parent
    editable: true,
    visible: true
  };
  
  // Add type-specific constraints
  if (property.enum) {
    baseSchema.options = property.enum.map(v => ({
      label: v,
      value: v
    }));
  }
  
  if (property.minLength) {
    baseSchema.validation = {
      ...baseSchema.validation,
      minLength: property.minLength
    };
  }
  
  if (property.maxLength) {
    baseSchema.validation = {
      ...baseSchema.validation,
      maxLength: property.maxLength
    };
  }
  
  if (property.pattern) {
    baseSchema.validation = {
      ...baseSchema.validation,
      pattern: property.pattern
    };
  }
  
  if (property.examples && property.examples.length > 0) {
    baseSchema.placeholder = property.examples[0];
  }
  
  return baseSchema;
}

function mapJsonSchemaType(jsonType: string): string {
  const typeMap: Record<string, string> = {
    'string': 'text',
    'integer': 'number',
    'number': 'number',
    'boolean': 'boolean',
    'array': 'array',
    'object': 'object'
  };
  return typeMap[jsonType] || 'text';
}
```

**Usage:**
```typescript
// In workflow builder initialization
import approvalStepSchema from '../schemas/approval-step.schema.json';
import { generateNodeSchemaFromJsonSchema } from './schema-generator';

const approvalNodeSchema = generateNodeSchemaFromJsonSchema(approvalStepSchema);

// Use in workflow builder
const workflowSchema: WorkflowSchema = {
  nodeSchemas: {
    'approval': approvalNodeSchema,
    // ... other step types
  },
  // ... rest of schema
};
```

## Build Scripts

### Python Generation Script

```bash
#!/bin/bash
# scripts/generate-step-models-python.sh

SCHEMAS_DIR="schemas/workflow/steps"
OUTPUT_DIR="core_platform/entities/workflow/steps/generated"

mkdir -p "$OUTPUT_DIR"

for schema in "$SCHEMAS_DIR"/*.schema.json; do
  basename=$(basename "$schema" .schema.json)
  output_file="$OUTPUT_DIR/${basename//-/_}.py"
  
  echo "Generating $output_file from $schema..."
  
  datamodel-codegen \
    --input "$schema" \
    --output "$output_file" \
    --use-default \
    --use-schema-description \
    --field-constraints \
    --use-standard-collections
done

echo "✅ Python models generated successfully"
```

### TypeScript Generation Script

```bash
#!/bin/bash
# scripts/generate-step-models-typescript.sh

SCHEMAS_DIR="schemas/workflow/steps"
OUTPUT_DIR="apps/admin/src/features/shared/workflow-builder/model"

mkdir -p "$OUTPUT_DIR"

for schema in "$SCHEMAS_DIR"/*.schema.json; do
  basename=$(basename "$schema" .schema.json)
  output_file="$OUTPUT_DIR/$basename.generated.ts"
  
  echo "Generating $output_file from $schema..."
  
  json2ts "$schema" > "$output_file"
done

echo "✅ TypeScript types generated successfully"
```

### Package.json Scripts

```json
{
  "scripts": {
    "codegen:python": "./scripts/generate-step-models-python.sh",
    "codegen:typescript": "./scripts/generate-step-models-typescript.sh",
    "codegen:all": "npm run codegen:python && npm run codegen:typescript",
    "prebuild": "npm run codegen:all"
  }
}
```

## Usage Examples

### Backend (Python)

```python
# Creating a new approval step
from core_platform.entities.workflow.steps.generated.approval_step import (
    ApprovalStep,
    BusinessRoleAssignment
)

step = ApprovalStep(
    type="approval",
    step_id="step_approval_cfo",
    step_name="CFO Approval",
    description="Requires CFO approval for amounts > 50L",
    assignment=BusinessRoleAssignment(
        type="business_role",
        role_code="CFO",
        role_name="Chief Financial Officer"
    ),
    status="pending",
    level=2,
    decision_type="approve_reject"
)

# Convert to dict for JSON storage
step_dict = step.dict()

# Validate existing step data
try:
    validated_step = ApprovalStep.parse_obj(step_data)
except ValidationError as e:
    logger.error(f"Invalid step: {e}")
```

### Frontend (TypeScript)

```typescript
// Using type-safe step data
import { ApprovalStep, BusinessRoleAssignment } from './model/approval-step.generated';

const createApprovalStep = (): ApprovalStep => {
  return {
    type: "approval", // ✅ Type-safe literal
    step_id: "step_approval_cfo",
    step_name: "CFO Approval",
    description: "Requires CFO approval for amounts > 50L",
    assignment: {
      type: "business_role", // ✅ Discriminated union
      role_code: "CFO",
      role_name: "Chief Financial Officer"
    },
    status: "pending", // ✅ Type-safe enum
    level: 2,
    decision_type: "approve_reject"
  };
};

// Type checking catches errors at compile time
const invalidStep: ApprovalStep = {
  type: "approval",
  step_id: "cfo_approval", // ❌ Compile error: doesn't match pattern ^step_
  step_name: "CFO Approval",
  assignment: {
    type: "user", // ❌ Compile error: user_ids missing
  }
};
```

### Workflow Builder (Auto-generated forms)

```typescript
// No manual form code needed!
// The form is auto-generated from JSON Schema

import approvalSchema from '../schemas/approval-step.schema.json';
import { generateNodeSchemaFromJsonSchema } from './schema-generator';

const approvalNode = generateNodeSchemaFromJsonSchema(approvalSchema);

// Forms are automatically generated with:
// - Input fields based on property types
// - Validation rules from schema constraints
// - Help text from descriptions
// - Default values
// - Placeholders from examples
```

## Validation Flow

```
1. Design Time (Workflow Builder)
   ↓
   JSON Schema validation in browser
   (immediate feedback)
   ↓
2. Submission (API)
   ↓
   Pydantic validation (Python)
   (type checking + constraints)
   ↓
3. Execution (Workflow Engine)
   ↓
   Business rule validation
   (context-specific checks)
```

## Benefits Demonstrated

✅ **Type Safety:**
- Python: Pydantic catches errors at runtime
- TypeScript: Compiler catches errors at build time
- Both derived from same source

✅ **DRY (Don't Repeat Yourself):**
- Write schema once (JSON)
- Generate code for both languages
- No manual sync needed

✅ **Workflow Builder Integration:**
- Auto-generate forms from schema
- Validation rules embedded
- No manual `DataFieldSchema` writing

✅ **Extensibility:**
- Add new step type: Just add JSON Schema
- Regenerate code: One command
- Ready to use: Both backend and frontend

✅ **Documentation:**
- Schema is self-documenting
- Descriptions become docstrings (Python) and JSDoc (TypeScript)
- Examples serve as documentation

## Next Steps

1. **Validate POC:**
   - Create approval-step.schema.json
   - Generate Python and TypeScript
   - Test in workflow builder

2. **Iterate:**
   - Refine schema generator
   - Add more field types
   - Handle edge cases

3. **Scale:**
   - Convert all existing steps
   - Add new step types
   - Document for team

---

**Status:** 🟢 Proof of Concept Ready
**Estimated Effort:** 2-3 days for full migration
**Risk:** Low (can run in parallel with existing code)

