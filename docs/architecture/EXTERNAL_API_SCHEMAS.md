# External API Consumers & Schema Access

## TL;DR: FastAPI Already Publishes Your Schemas!

External consumers get schemas from your **OpenAPI endpoint**, not from separate files.

```
Your Pydantic Models
    ↓
FastAPI automatically generates
    ↓
OpenAPI Spec (includes all schemas)
    ↓
Published at /openapi.json
    ↓
External consumers download & generate clients
```

**No separate schema files needed!** ✅

---

## How It Works Today

### 1. You Write Pydantic Models

```python
# core_platform/entities/workflow/steps/approval_step.py
class ApprovalStepConfig(BaseModel):
    """Human approval step configuration"""
    type: Literal["approval"]
    step_id: str = Field(..., pattern=r"^step_[a-z0-9_]+$")
    step_name: str = Field(..., min_length=1, max_length=100)
    assignment: Assignment
    status: Literal["pending", "in_progress", "completed", "failed"]
```

### 2. FastAPI Auto-Generates OpenAPI

```python
# api_gateway/routers/workflow/definition.py
from core_platform.entities.workflow.steps import ApprovalStepConfig

class CreateWorkflowRequest(BaseRequest):
    name: str
    definition: WorkflowDefinitionData  # Uses ApprovalStepConfig internally

@router.post("/workflows/definitions")
async def create_workflow(request: CreateWorkflowRequest):
    # FastAPI automatically generates OpenAPI for this endpoint!
    pass
```

### 3. OpenAPI Available at `/openapi.json`

```bash
# Anyone can download it!
curl http://your-api.com/openapi.json > openapi.json
```

**What's included:**
- All endpoint definitions
- All request/response schemas
- All Pydantic model schemas (including ApprovalStepConfig!)
- Validation rules
- Descriptions
- Examples

### 4. External Consumers Generate Clients

```bash
# Java client
openapi-generator generate -i openapi.json -g java -o java-client/

# Go client
openapi-generator generate -i openapi.json -g go -o go-client/

# TypeScript client
openapi-generator generate -i openapi.json -g typescript-axios -o ts-client/

# Python client (for external systems)
openapi-generator generate -i openapi.json -g python -o python-client/
```

**Result:** Type-safe client library for any language!

---

## Real Example: Your API Today

### Your OpenAPI Spec (Auto-Generated)

Visit: `http://localhost:8000/docs` (Swagger UI)
Or: `http://localhost:8000/openapi.json` (Raw JSON)

**Contains:**

```json
{
  "openapi": "3.1.0",
  "info": {
    "title": "SynteraIQ API",
    "version": "1.0.0"
  },
  "paths": {
    "/api/v1/workflows/definitions": {
      "post": {
        "summary": "Create Workflow",
        "requestBody": {
          "content": {
            "application/json": {
              "schema": {
                "$ref": "#/components/schemas/CreateWorkflowRequest"
              }
            }
          }
        }
      }
    }
  },
  "components": {
    "schemas": {
      "CreateWorkflowRequest": {
        "type": "object",
        "properties": {
          "name": {"type": "string", "minLength": 3},
          "definition": {
            "$ref": "#/components/schemas/WorkflowDefinitionData"
          }
        }
      },
      "WorkflowDefinitionData": {
        "type": "object",
        "properties": {
          "step_groups": {
            "type": "array",
            "items": {
              "$ref": "#/components/schemas/StepGroup"
            }
          }
        }
      },
      "StepGroup": {
        "type": "object",
        "properties": {
          "steps": {
            "type": "array",
            "items": {
              "oneOf": [
                {"$ref": "#/components/schemas/TriggerStepConfig"},
                {"$ref": "#/components/schemas/ApprovalStepConfig"},
                {"$ref": "#/components/schemas/AutomationStepConfig"}
              ]
            }
          }
        }
      },
      "ApprovalStepConfig": {
        "type": "object",
        "required": ["type", "step_id", "step_name", "assignment"],
        "properties": {
          "type": {"type": "string", "enum": ["approval"]},
          "step_id": {
            "type": "string",
            "pattern": "^step_[a-z0-9_]+$",
            "description": "Unique step identifier"
          },
          "step_name": {
            "type": "string",
            "minLength": 1,
            "maxLength": 100
          },
          "assignment": {
            "$ref": "#/components/schemas/Assignment"
          },
          "status": {
            "type": "string",
            "enum": ["pending", "in_progress", "completed", "failed"]
          }
        }
      }
    }
  }
}
```

**All your Pydantic models are here!** 🎉

---

## External Consumer Workflow

### Example: Partner Company Wants to Integrate

**Step 1: Partner Downloads OpenAPI Spec**
```bash
curl https://api.synteraiq.com/openapi.json > synteraiq-openapi.json
```

**Step 2: Partner Generates Client (Any Language)**

**Option A: Java**
```bash
openapi-generator generate \
  -i synteraiq-openapi.json \
  -g java \
  -o synteraiq-java-client \
  --library okhttp-gson
```

**Generated Java code:**
```java
// Auto-generated from your Pydantic models!
public class ApprovalStepConfig {
    private String type;
    private String stepId;
    private String stepName;
    private Assignment assignment;
    private StatusEnum status;
    
    // Getters, setters, validation...
}

// Type-safe API client
WorkflowApi api = new WorkflowApi();
CreateWorkflowRequest request = new CreateWorkflowRequest()
    .name("CapEx Flow")
    .definition(new WorkflowDefinitionData()
        .addStepGroupsItem(new StepGroup()
            .addStepsItem(new ApprovalStepConfig()
                .type("approval")
                .stepId("step_approval_cfo")
                .stepName("CFO Approval")
            )
        )
    );

WorkflowResponse response = api.createWorkflow(request);
```

**Option B: Go**
```bash
openapi-generator generate \
  -i synteraiq-openapi.json \
  -g go \
  -o synteraiq-go-client
```

**Generated Go code:**
```go
// Auto-generated from your Pydantic models!
type ApprovalStepConfig struct {
    Type       string     `json:"type"`
    StepId     string     `json:"step_id"`
    StepName   string     `json:"step_name"`
    Assignment Assignment `json:"assignment"`
    Status     string     `json:"status"`
}

// Type-safe API client
client := NewAPIClient(config)
request := CreateWorkflowRequest{
    Name: "CapEx Flow",
    Definition: WorkflowDefinitionData{
        StepGroups: []StepGroup{
            {
                Steps: []interface{}{
                    ApprovalStepConfig{
                        Type:     "approval",
                        StepId:   "step_approval_cfo",
                        StepName: "CFO Approval",
                    },
                },
            },
        },
    },
}

response, err := client.WorkflowAPI.CreateWorkflow(ctx, request)
```

**Option C: TypeScript/JavaScript**
```bash
openapi-generator generate \
  -i synteraiq-openapi.json \
  -g typescript-axios \
  -o synteraiq-ts-client
```

**Generated TypeScript code:**
```typescript
// Auto-generated from your Pydantic models!
export interface ApprovalStepConfig {
  type: "approval";
  step_id: string;
  step_name: string;
  assignment: Assignment;
  status: "pending" | "in_progress" | "completed" | "failed";
}

// Type-safe API client
const api = new WorkflowApi();
const request: CreateWorkflowRequest = {
  name: "CapEx Flow",
  definition: {
    step_groups: [
      {
        steps: [
          {
            type: "approval",
            step_id: "step_approval_cfo",
            step_name: "CFO Approval",
            assignment: {
              type: "business_role",
              role_code: "CFO"
            }
          }
        ]
      }
    ]
  }
};

const response = await api.createWorkflow(request);
```

---

## Why This is Better Than Separate Schema Files

### Option 1: Separate JSON Schema Files (Manual)

```
❌ You maintain:
├── schemas/
│   ├── approval_step.json  ← Manual file
│   ├── trigger_step.json   ← Manual file
│   └── ...

❌ Partners need to:
├── Download multiple files
├── Figure out which version
├── Keep track of changes
└── No API endpoint info (just schemas)
```

### Option 2: OpenAPI (Automatic) ✅

```
✅ FastAPI generates:
└── /openapi.json  ← Everything in one place!

✅ Partners get:
├── All schemas
├── All endpoints
├── All validation rules
├── Request/response examples
├── API documentation
└── Single source of truth
```

---

## Best Practices for External Consumers

### 1. Version Your API

```python
# api_gateway/routers/__init__.py
from fastapi import FastAPI

app = FastAPI(
    title="SynteraIQ API",
    version="1.0.0",  # ← Semantic versioning
    openapi_url="/api/v1/openapi.json"  # ← Versioned endpoint
)

# Different versions side-by-side
app.include_router(v1_router, prefix="/api/v1")
app.include_router(v2_router, prefix="/api/v2")  # Breaking changes
```

**Partners can choose version:**
- `/api/v1/openapi.json` (stable)
- `/api/v2/openapi.json` (new features)

### 2. Publish OpenAPI Spec

**Make it easy to discover:**

```bash
# Public endpoint (no auth required for schema)
GET https://api.synteraiq.com/openapi.json

# Or host it statically
GET https://api.synteraiq.com/schemas/v1/openapi.json
GET https://api.synteraiq.com/schemas/v2/openapi.json
```

### 3. Document How to Generate Clients

**In your API docs:**

```markdown
# API Client Libraries

## Generate Your Own Client

Download our OpenAPI spec and generate a client in your language:

```bash
# Download spec
curl https://api.synteraiq.com/openapi.json > openapi.json

# Generate client (replace 'java' with your language)
openapi-generator generate -i openapi.json -g java -o client/
```

Supported languages: Java, Go, Python, TypeScript, C#, Ruby, PHP, and 50+ more.

See: https://openapi-generator.tech/docs/generators
```

### 4. Provide Pre-Generated Clients (Optional)

**If you want to be extra helpful:**

```bash
# Your CI/CD generates clients on each release
npm run generate-clients

# Publish to package registries
npm publish @synteraiq/api-client  # TypeScript
pip install synteraiq-api-client  # Python
mvn install com.synteraiq:api-client  # Java
```

---

## Schema Evolution & Breaking Changes

### Non-Breaking Changes (Safe)

```python
# v1.0.0 → v1.1.0
class ApprovalStepConfig(BaseModel):
    type: Literal["approval"]
    step_id: str
    step_name: str
    assignment: Assignment
    status: Literal["pending", "completed"]
    # ✅ Add optional field (non-breaking)
    priority: Optional[str] = "medium"
```

**Partners' old clients still work!**

### Breaking Changes (New Version)

```python
# v1.x.x (old, stable)
class ApprovalStepConfigV1(BaseModel):
    type: Literal["approval"]
    assignment: Assignment  # Old format

# v2.0.0 (new)
class ApprovalStepConfigV2(BaseModel):
    type: Literal["approval"]
    assignment: Assignment  # Changed structure (breaking!)
    # New required field (breaking!)
    approval_level: int
```

**Partners can migrate at their pace:**
- `/api/v1/` uses V1 models
- `/api/v2/` uses V2 models
- Both work simultaneously

---

## Real-World Example: External Integration

### Scenario: Mobile App Team Needs API Client

**Your Backend (Python/FastAPI):**
```python
# You just write Pydantic models
class ApprovalStepConfig(BaseModel):
    type: Literal["approval"]
    step_id: str
    step_name: str
```

**Mobile Team (Swift):**

1. **Download OpenAPI:**
   ```bash
   curl https://api.synteraiq.com/openapi.json > openapi.json
   ```

2. **Generate Swift Client:**
   ```bash
   openapi-generator generate -i openapi.json -g swift5 -o SynteraIQClient
   ```

3. **Use in iOS App:**
   ```swift
   // Auto-generated Swift structs!
   struct ApprovalStepConfig: Codable {
       let type: String
       let stepId: String
       let stepName: String
       let assignment: Assignment
   }
   
   // Type-safe API calls
   let client = WorkflowAPI()
   let request = CreateWorkflowRequest(
       name: "CapEx Flow",
       definition: WorkflowDefinitionData(...)
   )
   
   client.createWorkflow(request) { response, error in
       // Handle response
   }
   ```

**You didn't write a single line of Swift code!** 🎉

---

## Comparison Summary

| Approach | Separate Schema Files | OpenAPI (FastAPI) |
|----------|----------------------|-------------------|
| **Maintenance** | ❌ Manual updates | ✅ Automatic |
| **Sync Issues** | ❌ Can drift from code | ✅ Always in sync |
| **Discovery** | ❌ Multiple files | ✅ Single endpoint |
| **Versioning** | ⚠️ Manual tracking | ✅ Built-in |
| **Client Gen** | ⚠️ Schema-only | ✅ API + schemas |
| **Examples** | ❌ Separate docs | ✅ Included |
| **API Info** | ❌ Missing | ✅ Complete |
| **Effort** | ❌ High | ✅ Zero (automatic) |

---

## When You MIGHT Want Separate Schema Files

### Rare Use Cases:

1. **Schema Registry (Kafka, Avro)**
   - Need schemas in specific registry format
   - Event-driven architecture
   - Not REST APIs

2. **Contract-First Design**
   - Design schemas before implementation
   - Multiple teams collaborate on schema
   - Schema as "contract document"

3. **Non-HTTP Protocols**
   - gRPC (uses protobuf, not JSON Schema)
   - GraphQL (has its own schema system)
   - WebSockets with schema validation

**For REST APIs with external consumers?** OpenAPI is the standard! ✅

---

## Conclusion

### External API Consumers DON'T Need Separate Schema Files!

**They need:**
1. ✅ Your OpenAPI spec (`/openapi.json`)
2. ✅ Code generator tool (openapi-generator)
3. ✅ 5 minutes to generate client

**FastAPI gives them:**
- All your Pydantic schemas (automatic)
- All endpoints (automatic)
- All validation rules (automatic)
- Request/response examples (automatic)
- In one standard format (OpenAPI)

**You maintain:**
- Just Pydantic models (single source of truth)
- Nothing else! FastAPI handles the rest

**Partners get:**
- Type-safe clients (any language)
- Auto-updating (when you release)
- Complete API documentation
- Zero effort on your part

---

## Action Items

### For Your API:

1. **Ensure OpenAPI is accessible:**
   ```python
   app = FastAPI(openapi_url="/api/v1/openapi.json")
   ```

2. **Document for partners:**
   ```markdown
   # Integration Guide
   Download OpenAPI spec: https://api.synteraiq.com/openapi.json
   Generate client: openapi-generator generate -i openapi.json -g [language]
   ```

3. **Version your API:**
   ```python
   /api/v1/  # Current
   /api/v2/  # Future (breaking changes)
   ```

**That's it!** No separate schema files needed. FastAPI + Pydantic handles everything! 🚀

---

## Summary Diagram

```
┌──────────────────────────────────────────┐
│ Your Pydantic Models (Single Source)    │
│ - ApprovalStepConfig                     │
│ - TriggerStepConfig                      │
│ - AutomationStepConfig                   │
└──────────────┬───────────────────────────┘
               ↓
┌──────────────────────────────────────────┐
│ FastAPI Auto-Generates                   │
│ → /openapi.json                          │
│   (includes ALL your models as schemas)  │
└──────────────┬───────────────────────────┘
               ↓
┌──────────────────────────────────────────┐
│ External Consumers Download              │
│ curl /openapi.json > spec.json           │
└──────────────┬───────────────────────────┘
               ↓
┌──────────────────────────────────────────┐
│ Generate Client (Any Language)           │
│ openapi-generator generate               │
│ → Java, Go, TypeScript, Swift, etc.     │
└──────────────┬───────────────────────────┘
               ↓
┌──────────────────────────────────────────┐
│ Type-Safe API Client                     │
│ Ready to use!                            │
└──────────────────────────────────────────┘
```

**No separate schema files. Zero maintenance. Perfect for external consumers!** ✅

