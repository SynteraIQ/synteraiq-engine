# JSON Parsing Usage Audit

## Summary

This document identifies all places in the codebase where we use JSON parsing for LLM outputs, categorizing them by:
1. **Direct JSON mode usage** (`OutputFormat.JSON` → `json_object` mode)
2. **JSON Parser usage** (error recovery)
3. **Function calling** (preferred, no JSON parsing needed)

---

## 1. Direct JSON Mode Usage (Needs Migration)

These use `OutputFormat.JSON` which triggers OpenAI's `json_object` mode. **These should migrate to function calling**.

### High Priority (Production Code)

#### A. Autofill Agent
**File:** `ai_platform/autofill/agent.py`
- **Line 513:** `_call_llm_narrative()` - Narrative extraction
- **Line 542:** `_call_llm()` - Main extraction method
- **Impact:** High - Used for proposal autofill
- **Schema:** Complex, dynamic based on field config
- **Issues:** Frequently encounters JSON parsing errors
- **Migration Priority:** 🔴 **CRITICAL**

#### B. AskIQ Service
**File:** `core_platform/services/iq_framework/core/ask_iq.py`
- **Line 686:** `_generate_answer()` - RAG answer generation
- **Schema:** 
  ```json
  {
    "answer": "string",
    "used_source_ids": [1, 2, 3],
    "follow_up_questions": ["q1", "q2"]
  }
  ```
- **Impact:** High - Core IQ framework feature
- **Migration Priority:** 🟡 **HIGH**

#### C. Prompt Chains (Legacy)
**File:** `ai_platform/llm_gateway/client.py`
- **Line 484:** `execute_chain()` - Chain step execution
- **Impact:** Medium - Legacy pattern
- **Migration Priority:** 🟢 **MEDIUM**

### Medium Priority (Scripts/Examples)

#### D. AI Playbook Generator (POC)
**File:** `scripts/poc_ai_playbook_generator.py`
- **Line 208:** Playbook generation
- **Impact:** Low - POC script
- **Migration Priority:** 🟢 **LOW**

#### E. Legacy FinOps Prompts
**Files:** `llm/prompts/finops/*.py`
- Multiple extractors (CapEx, Invoice, Document, ROI, Compliance)
- **Impact:** Low - Legacy code, being phased out
- **Migration Priority:** 🟢 **LOW** (migrate when refactoring)

---

## 2. JSON Parser Usage (Error Recovery)

These use `JSONParser` to fix malformed JSON from LLM outputs.

### Infrastructure Layer

#### A. Intelligent Router
**File:** `ai_platform/llm_gateway/router.py`
- **Line 673-678:** `_ensure_valid_json()` - Validates JSON after LLM response
- **Line 730:** `_ensure_valid_json()` - Self-heal attempt parsing
- **Purpose:** Primary error recovery for all JSON mode requests
- **Impact:** Critical - All JSON requests go through this

#### B. LLM Client
**File:** `ai_platform/llm_gateway/client.py`
- **Line 292-298:** Fallback parsing if router fails
- **Line 308-314:** Default parsing if router didn't parse
- **Purpose:** Secondary error recovery
- **Impact:** Critical - Final fallback

#### C. Output Parser
**File:** `ai_platform/llm_gateway/parser/base.py`
- **Line 43-49:** Instantiates `JSONParser` for `OutputFormat.JSON`
- **Purpose:** Parser registry
- **Impact:** Critical - Used by all JSON parsing

### Application Layer

#### D. Autofill Agent (Legacy Cleanup)
**File:** `ai_platform/autofill/agent.py`
- **Line 259:** `_clean_llm_json()` - Manual JSON cleaning (should be removed)
- **Purpose:** Legacy manual JSON fixing before robust parser existed
- **Status:** 🟡 **DEPRECATED** - Should use router/client parsing instead
- **Migration Priority:** 🟡 **MEDIUM** - Remove and rely on infrastructure

---

## 3. Function Calling Usage (No JSON Parsing)

These use function calling, which **guarantees valid JSON** - no parsing errors.

### Current Usage

#### A. Tool Selector
**File:** `ai_platform/agents/tool_selector.py`
- Uses function calling with `TOOL_SELECTION_SCHEMA`
- **Status:** ✅ **WORKING** - No JSON parsing errors
- **Pattern:** Should be replicated for autofill

---

## 4. Other JSON Parsing (Not LLM-Related)

These are unrelated to LLM output parsing:

#### A. Function Call Arguments
**File:** `ai_platform/llm_gateway/providers/openai.py`
- **Line 146:** `json.loads(choice.message.function_call.arguments)`
- **Purpose:** Parse function call arguments (already validated by OpenAI)
- **Status:** ✅ **SAFE** - Arguments are guaranteed valid JSON

#### B. Database/Storage JSON
**Files:** Various persistence layers
- Memory persistence, conversation storage, etc.
- **Purpose:** Parse stored JSON from database
- **Status:** ✅ **SAFE** - Not LLM-generated

---

## Migration Priority Matrix

| Component | Priority | Impact | Effort | Status |
|-----------|----------|--------|--------|--------|
| **Autofill Agent** | 🔴 CRITICAL | High | Medium | ❌ Needs migration |
| **AskIQ Service** | 🟡 HIGH | High | Low | ❌ Needs migration |
| **Tool Selector** | ✅ DONE | High | - | ✅ Already using function calling |
| **Prompt Chains** | 🟢 MEDIUM | Medium | Medium | ❌ Needs migration |
| **Router JSON Fix** | 🟡 KEEP | Critical | - | ✅ Keep as fallback |
| **Legacy Prompts** | 🟢 LOW | Low | High | ❌ Defer |

---

## Recommended Migration Path

### Phase 1: Critical (Immediate)
1. **Migrate Autofill Agent to function calling**
   - Biggest source of JSON parsing errors
   - Complex schema but well-defined
   - Already has extraction function concept

### Phase 2: High Priority (Next Sprint)
2. **Migrate AskIQ Service to function calling**
   - Simpler schema (answer, source_ids, questions)
   - Core feature, should be reliable

### Phase 3: Cleanup (Later)
3. **Remove legacy JSON cleaning code**
   - `AutofillAgent._clean_llm_json()` is redundant
   - Router/client handle all JSON fixing

4. **Migrate Prompt Chains** (if still in use)
   - Evaluate usage first
   - May not be worth migrating if deprecated

### Phase 4: Keep Infrastructure
5. **Keep JSONParser for fallback**
   - Still useful for edge cases
   - Other providers may not support function calling
   - Legacy code may still use JSON mode

---

## Function Calling Migration Template

**Before (JSON Mode):**
```python
llm_request = LLMExecutorRequest(
    prompt=prompt,
    output_format=OutputFormat.JSON,  # ❌ Unreliable
    schema=schema,
)
result = await llm_client.execute(llm_request)
parsed = result.get("parsed")  # May fail parsing
```

**After (Function Calling):**
```python
# Define extraction function
extraction_function = {
    "name": "extract_data",
    "description": "Extract structured data",
    "parameters": schema  # Same schema, as function parameters
}

llm_request = LLMExecutorRequest(
    prompt=prompt,
    functions=[extraction_function],
    metadata={"force_function_call": True},  # Force execution
)
result = await llm_client.execute(llm_request)
response = result["response"]  # LLMResponse
if response.function_call:
    parsed = json.loads(response.function_call.arguments)  # ✅ Guaranteed valid
```

---

## Benefits of Migration

1. **Reliability**: ~99% reduction in JSON parsing errors
2. **Performance**: No need for multiple parse attempts
3. **Simplicity**: Remove complex JSON fixing logic
4. **Consistency**: Same pattern as tool selection
5. **Cost**: Fewer retry/self-heal attempts

---

## Files to Update

### Critical Path
- `ai_platform/autofill/agent.py` - Migrate `_call_llm()` and `_call_llm_narrative()`
- `core_platform/services/iq_framework/core/ask_iq.py` - Migrate `_generate_answer()`
- `ai_platform/llm_gateway/client.py` - Add `functions` support to `LLMExecutorRequest`

### Cleanup
- `ai_platform/autofill/agent.py` - Remove `_clean_llm_json()` method
- `ai_platform/llm_gateway/router.py` - Keep `_ensure_valid_json()` as fallback only

### Documentation
- Update architecture docs to prefer function calling
- Add migration guide for other developers

