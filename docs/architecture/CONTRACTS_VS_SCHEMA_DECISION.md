# Do We Need Both Contracts AND JSON Schema?

## TL;DR: **No, you don't!**

Use **Pydantic as your single source of truth**. Skip separate JSON Schema files.

```
Pydantic Models (Python - Source of Truth)
    ↓
    ├─→ JSON Schema (Pydantic exports it)
    │    └─→ TypeScript (generate from exported schema)
    │
    ├─→ OpenAPI (FastAPI generates it)
    │    └─→ Swagger UI (automatic)
    │
    └─→ Validation (runtime)
```

## The Confusion

I presented three approaches in previous docs:

1. **Pydantic Contracts** (manual Python models)
2. **JSON Schema** (separate schema files)
3. **Generated from JSON Schema** (codegen)

**But you're right to question:** Why have separate JSON Schema files when Pydantic can export them?

## The Simple Answer: Pydantic is Enough!

### What You Actually Need:

```python
# ✅ Write Pydantic models (your source of truth)
class ApprovalStepConfig(BaseModel):
    type: Literal["approval"]
    step_id: str = Field(..., pattern=r"^step_")
    step_name: str = Field(..., min_length=1)
    assignment: Assignment
```

### What You Get Automatically:

1. **Runtime Validation** (Pydantic)
2. **OpenAPI Docs** (FastAPI)
3. **JSON Schema Export** (Pydantic's `.schema()` method)
4. **TypeScript Generation** (from exported JSON Schema)

### What You DON'T Need:

❌ Separate JSON Schema files
❌ Codegen tools (datamodel-code-generator)
❌ Build pipeline for schema → code
❌ Keeping two sources in sync

---

## Practical Workflow

### Current (What You Have):

```
Pydantic Models → FastAPI → OpenAPI → Swagger UI ✅
```

### Add TypeScript (Simple):

```bash
# 1. Export JSON Schema from Pydantic (one-time script)
python export_schemas.py

# 2. Generate TypeScript from exported schema
npx json-schema-to-typescript schemas/*.json --output types/
```

**Script to export schemas:**
```python
# scripts/export_schemas.py
from core_platform.entities.workflow.steps import (
    TriggerStepConfig,
    ApprovalStepConfig,
    AutomationStepConfig,
    ConditionalStepConfig
)
import json

# Export each step type
for step_class in [TriggerStepConfig, ApprovalStepConfig, AutomationStepConfig, ConditionalStepConfig]:
    schema = step_class.model_json_schema()

    filename = f"schemas/{step_class.__name__}.json"
    with open(filename, 'w') as f:
        json.dump(schema, f, indent=2)

    print(f"Exported {filename}")
```

**Add to package.json:**
```json
{
  "scripts": {
    "types:generate": "npm run types:export && npm run types:convert",
    "types:export": "cd ../synteraiq-engine && python scripts/export_schemas.py",
    "types:convert": "json-schema-to-typescript ../synteraiq-engine/schemas/*.json -o src/types/workflow/"
  }
}
```

**That's it!** No separate schema files to maintain.

---

## When You WOULD Need Separate JSON Schema Files

### Use Separate JSON Schema IF:

1. **Non-Python clients need schemas**
   - Java, Go, Rust backends
   - Schema needs to be language-agnostic

2. **Schema versioning independent of code**
   - Want to version schemas separately from implementation
   - Need schema registry (e.g., Confluent Schema Registry)

3. **External API consumers**
   - Third-party integrations need schemas
   - Contract-first API design

4. **Schema-driven code generation in MULTIPLE languages**
   - Generating Python, TypeScript, Java, Go all from one schema
   - Large polyglot ecosystem

5. **Non-Pydantic constraints needed**
   - JSON Schema has features Pydantic doesn't support well
   - Need very specific JSON Schema features

### Your Project: ❌ None of these apply!

You have:
- ✅ Python backend (Pydantic is perfect)
- ✅ TypeScript frontend (can generate from Pydantic)
- ✅ Internal APIs (no external consumers)
- ✅ Simple use case (step validation)

**Verdict: Pydantic is sufficient!**

---

## Comparison: Three Approaches

### Approach 1: Pydantic Only (Current) ⭐ **RECOMMENDED**

**Architecture:**
```
Pydantic Models (Python - Source of Truth)
    ↓
    ├─→ FastAPI validation
    ├─→ OpenAPI docs
    └─→ Export JSON Schema → TypeScript (optional)
```

**Pros:**
- ✅ Simple (one source of truth)
- ✅ No tooling required
- ✅ Python-native (fast development)
- ✅ Runtime validation built-in
- ✅ Great IDE support
- ✅ Can export JSON Schema when needed

**Cons:**
- ⚠️ Python-centric (but that's fine!)
- ⚠️ TypeScript needs generation step (but simple)

**Effort:** Low (already doing this!)

---

### Approach 2: Separate JSON Schema Files

**Architecture:**
```
JSON Schema Files (Separate - Source of Truth)
    ↓
    ├─→ Generate Pydantic models (Python)
    ├─→ Generate TypeScript types
    └─→ Generate docs
```

**Pros:**
- ✅ Language-agnostic
- ✅ Single source for ALL languages
- ✅ Standard format

**Cons:**
- ❌ Extra files to maintain
- ❌ Codegen tooling required
- ❌ More complex build pipeline
- ❌ Slower development (edit schema → generate → test)
- ❌ Generated code might need manual fixes
- ❌ Overkill for your use case

**Effort:** High (2-3 weeks setup)

---

### Approach 3: Pydantic + Export + TypeScript Gen 🎯 **BEST BALANCE**

**Architecture:**
```
Pydantic Models (Python - Source of Truth)
    ↓
    └─→ Export JSON Schema (one script)
         └─→ Generate TypeScript (npm script)
```

**Pros:**
- ✅ Simple source of truth (Pydantic)
- ✅ Type-safe TypeScript
- ✅ Minimal tooling (just json2ts)
- ✅ Fast development
- ✅ Can regenerate types anytime

**Cons:**
- ⚠️ Need to run export script when models change
- ⚠️ Could automate with pre-commit hook

**Effort:** Low (1-2 days)

---

## Recommendation for Your Project

### Phase 1: Keep It Simple (Now)

**Just use Pydantic models!**

```python
# core_platform/entities/workflow/steps/
class ApprovalStepConfig(BaseModel):
    # Your source of truth - that's it!
```

**For TypeScript (if needed):**
```typescript
// Manual types for now (5 minutes to write)
export interface ApprovalStepConfig {
  type: "approval";
  step_id: string;
  step_name: string;
  assignment: Assignment;
}
```

**Why:**
- ✅ No new tooling
- ✅ No build complexity
- ✅ Can add codegen later if needed
- ✅ Focus on features, not infrastructure

---

### Phase 2: Add TypeScript Generation (Later, if needed)

**If manual TypeScript types become painful:**

1. **Create export script** (30 minutes)
   ```python
   # scripts/export_schemas.py
   # Exports Pydantic → JSON Schema
   ```

2. **Add npm script** (5 minutes)
   ```json
   "types:generate": "python export && json2ts"
   ```

3. **Run when models change** (manual or git hook)

**Why:**
- ✅ Still simple
- ✅ No separate schema files
- ✅ Pydantic remains source of truth
- ✅ Type safety on frontend

---

## The Core Question: Why JSON Schema?

### JSON Schema is a **Format**, not a **Source**

Think of it like this:

```
Source of Truth: Pydantic Models (Python code)
    ↓
Export Format: JSON Schema (for interop)
    ↓
Target: TypeScript Types (generated)
```

**JSON Schema is the TRANSPORT FORMAT, not the SOURCE!**

Just like:
- You write code in Python (source)
- Export to JSON (format)
- Frontend reads JSON (transport)

You **don't** write JSON by hand!

Similarly:
- You write Pydantic models (source)
- Export to JSON Schema (format)
- TypeScript reads JSON Schema (transport)

You **don't** write JSON Schema by hand!

---

## Real-World Example

**Your Step Configs Today:**

```python
# core_platform/entities/workflow/steps/approval_step.py
class ApprovalStepConfig(BaseModel):
    type: Literal["approval"]
    step_id: constr(regex=r"^step_")
    step_name: constr(min_length=1)
    assignment: Assignment
    status: Literal["pending", "completed", "failed"]
```

**Export to JSON Schema (When Needed):**
```python
# Once, or on demand
schema = ApprovalStepConfig.model_json_schema()
# Produces JSON Schema automatically!
```

**Generate TypeScript (When Needed):**
```bash
json2ts approval_step.schema.json > approval_step.d.ts
```

**Result:**
```typescript
// approval_step.d.ts (auto-generated)
export interface ApprovalStepConfig {
  type: "approval";
  step_id: string;
  step_name: string;
  assignment: Assignment;
  status: "pending" | "completed" | "failed";
}
```

**No separate JSON Schema files needed!**

---

## Decision Matrix

| Scenario | Use Pydantic Only | Use JSON Schema Files |
|----------|-------------------|----------------------|
| Python + TypeScript | ✅ Yes | ❌ No (overkill) |
| Python + Java + Go | ❌ No | ✅ Yes |
| Internal APIs | ✅ Yes | ❌ No |
| External APIs | ✅ Yes (Pydantic is fine) | Maybe (if consumers need schemas) |
| < 10 models | ✅ Yes | ❌ No (too much overhead) |
| > 100 models | ✅ Still yes! | Maybe (if very complex) |
| Fast iteration | ✅ Yes | ❌ No (codegen slows down) |
| Schema versioning | ✅ Yes (Git tags) | Maybe (if need schema registry) |

**Your Project:** All checkmarks point to **Pydantic Only**! ✅

---

## Final Recommendation

### Do This:

1. **Keep your Pydantic step configs** (already have them!)
2. **Use them in API contracts** (nested validation)
3. **Export to JSON Schema** (when you need TypeScript)
4. **Generate TypeScript** (from exported schemas)

### Don't Do This:

❌ Create separate JSON Schema files
❌ Set up complex codegen pipeline
❌ Maintain two sources of truth
❌ Over-engineer for future that may not come

### Summary:

**Pydantic IS your schema system!**

- Pydantic models = Your schemas
- JSON Schema = Export format (when needed)
- TypeScript = Generated (when needed)

**You already have everything you need.** Just connect the pieces:
- API contracts → use Pydantic step configs ✅
- TypeScript → export from Pydantic (optional) ✅
- OpenAPI → FastAPI generates (automatic) ✅

No separate JSON Schema files required! 🎯

---

## Updated Architecture (Simplified)

```
┌─────────────────────────────────────────┐
│ Pydantic Models (Single Source)         │
│                                          │
│ core_platform/entities/workflow/steps/  │
│ ├── base_step.py                        │
│ ├── trigger_step.py                     │
│ ├── approval_step.py                    │
│ └── ...                                  │
│                                          │
│ → Source of Truth for Everything        │
└─────────────────────────────────────────┘
              ↓
    ┌─────────┴─────────┬─────────────────┐
    ↓                   ↓                 ↓
┌────────┐      ┌────────────┐    ┌────────────┐
│FastAPI │      │ Export     │    │ Nest in    │
│        │      │ JSON Schema│    │ Contracts  │
│→OpenAPI│      │            │    │            │
│→Swagger│      │→TypeScript │    │→Validation │
└────────┘      └────────────┘    └────────────┘
```

**One source, multiple outputs. Simple!** ✅

