# Feature Branch Test Plan - Complete Review

**Branch:** `feature/row-chat-framework`
**Base:** `dev`
**Files Changed:** 53 files (8,683 insertions, 575 deletions)

## Overview of Changes

### 1. LLM-Based Tool Selection (Phase 2)
- **New:** `ai_platform/agents/tool_selector.py` - Provider-agnostic LLM-based tool selection
- **Modified:** `ai_platform/agents/playbook_agent.py`, `ai_platform/agents/unified_agent.py`

### 2. Excel/PowerPoint Support for Autofill
- **New:** Excel and PowerPoint extraction strategies
- **New:** XLSX, PPTX document types and extraction methods
- **Added:** `python-pptx` dependency

### 3. Autofill Architecture Fixes (Structure & Intent)
- **Removed:** Base64FallbackStrategy (no longer falls back to base64)
- **Added:** Structure validation before intent processing
- **Added:** Early file type validation at router level
- **Added:** Schema strictness enforcement (required fields, no additional properties)

### 4. Unified Agent & Agent Type Standardization
- **New:** `ai_platform/agents/unified_agent.py` - Account-level agent orchestrating all playbooks
- **Modified:** `core_platform/services/chat_service.py` - Agent type mapping and resolution
- **Modified:** Session scoping by agent type (unified, platform, playbook)

### 5. Core Platform Tools (Phase 0)
- **New:** 6 platform tools (users, roles, departments, audit, permissions, workspaces)
- **Modified:** Service methods to return real data for platform tools
- **New:** Dynamic components for platform tools

### 6. Rich Filtering System
- **New:** `ai_platform/agents/filters/filter_extractor.py` - LLM-based filter extraction
- **New:** `ai_platform/agents/filters/filter_schemas.py` - Filter schema definitions
- **Modified:** All tools to support `applied_filters` in output
- **New:** FilterChips UI component (frontend)

### 7. Context-Aware Tool Matching
- **Modified:** `ai_platform/agents/tools/base.py` - Module type helpers
- **Modified:** Tools use context for disambiguation (e.g., AOP projects vs proposals)

### 8. Row-Level Chat Framework
- **Modified:** Chat session management with context sessions
- **New:** `/api/v1/chat/context-session` endpoint
- **Modified:** ChatService to handle row-level context

### 9. Attachment Download
- **New:** S3 presigned URL support for attachments
- **Modified:** `core_platform/services/finance/capex/proposal/attachment_service.py`
- **New:** `/api/v1/finance/capex/proposals/{id}/attachments/{attachment_id}/download` endpoint

### 10. Chat Service Refactoring
- **Modified:** Agent resolution logic (UnifiedAgent vs PlaybookAgent)
- **Modified:** Session creation based on agent type
- **Modified:** Message processing with session_id support

---

## Test Plan by Feature Area

## 1. LLM-Based Tool Selection (Phase 2) - CRITICAL

### Test 1.1: Tool Selection Works Across Providers
**Objective:** Verify LLM-based tool selection works with different LLM providers

**Test Cases:**
- [ ] OpenAI provider selects correct tool
- [ ] Claude provider selects correct tool
- [ ] Bedrock provider selects correct tool (if configured)

**Queries to Test:**
```python
# Semantic variations should all select the same tool
"show me users" → list_users
"display employees" → list_users
"who are the people in the system" → list_users

"what proposals are pending" → list_proposals
"show me pending proposals" → list_proposals
"list proposals waiting for approval" → list_proposals
```

**Verification:**
- [ ] ToolSelector logs tool selection with confidence score
- [ ] Correct tool is selected (not first match)
- [ ] Payload extracted correctly from natural language
- [ ] Confidence score > 0.5 for valid selections

**Files to Check:**
- `ai_platform/agents/tool_selector.py`
- Logs should show: `🎯 LLM selected tool: {tool_name}`

---

### Test 1.2: Tool Selection Handles Synonyms
**Objective:** Verify semantic understanding works (not just keyword matching)

**Test Cases:**
- [ ] "show me users" → `list_users` (keyword match)
- [ ] "display employees" → `list_users` (synonym)
- [ ] "who are the people" → `list_users` (semantic)
- [ ] "get user list" → `list_users` (different phrasing)

**Verification:**
- [ ] All variations select `list_users` tool
- [ ] Confidence scores are reasonable (0.7+)
- [ ] Reasoning field explains selection

---

### Test 1.3: Tool Selection Rejects Invalid Queries
**Objective:** Verify LLM correctly identifies when no tool is needed

**Test Cases:**
- [ ] "hello" → returns None (no tool)
- [ ] "how are you" → returns None (greeting)
- [ ] "what is the weather" → returns None (not supported)

**Verification:**
- [ ] `tool_name: null` in LLM response
- [ ] Low confidence score (< 0.5)
- [ ] Reasoning explains why no tool selected
- [ ] System falls back gracefully (no tool executed)

---

### Test 1.4: Tool Selection Extracts Parameters
**Objective:** Verify parameter extraction from natural language

**Test Cases:**
```python
"show active users in Engineering"
  → tool: list_users, payload: {status: "active", department_name: "Engineering"}

"what proposals are pending approval"
  → tool: list_proposals, payload: {status: "pending_approval"}

"show FY 2025 budget summary"
  → tool: get_budget_summary, payload: {fiscal_year: 2025}
```

**Verification:**
- [ ] Parameters extracted correctly
- [ ] Payload validates against tool's input schema
- [ ] Type coercion works (string → number, etc.)

---

### Test 1.5: Fallback Behavior
**Objective:** Verify system handles LLM failures gracefully

**Test Cases:**
- [ ] LLM returns invalid JSON → logs error, returns None
- [ ] LLM selects unknown tool → logs warning, returns None
- [ ] LLM payload doesn't validate → logs warning, returns None
- [ ] LLM times out → system handles timeout gracefully

**Verification:**
- [ ] Errors are logged with context
- [ ] System doesn't crash
- [ ] User gets appropriate error message

**Files:**
- `ai_platform/agents/tool_selector.py` error handling
- Check logs for: `Error during LLM-based tool selection`

---

### Test 1.6: Performance & Caching
**Objective:** Verify tool selection is performant and cached

**Test Cases:**
- [ ] First tool selection: < 2s
- [ ] Cached selection: < 500ms
- [ ] Same query returns cached result

**Verification:**
- [ ] LLM Gateway caching enabled
- [ ] Cache key includes query + available tools
- [ ] Cache hit rate > 50% for repeated queries

---

## 2. Excel/PowerPoint Support for Autofill - CRITICAL

### Test 2.1: Excel (XLSX) Structure Extraction
**Objective:** Verify Excel files are properly extracted before autofill

**Test Cases:**
- [ ] Upload `.xlsx` file with multiple sheets
- [ ] Upload `.xlsx` file with formulas (should extract values)
- [ ] Upload `.xlsx` file with merged cells
- [ ] Upload `.xlsx` file with empty sheets (should skip)

**Verification:**
- [ ] Text extracted from all sheets
- [ ] Sheet names included as headers
- [ ] Cell values extracted (not formulas)
- [ ] Tab-separated formatting for table structure
- [ ] Log shows: `✅ Structure extraction succeeded` with `excel_parser`

**Files:**
- `ai_platform/core/document_ingestion/strategies/excel_strategy.py`
- `ai_platform/core/document_ingestion/service.py`

---

### Test 2.2: PowerPoint (PPTX) Structure Extraction
**Objective:** Verify PowerPoint files are properly extracted

**Test Cases:**
- [ ] Upload `.pptx` file with multiple slides
- [ ] Upload `.pptx` file with titles and body text
- [ ] Upload `.pptx` file with tables
- [ ] Upload `.pptx` file with notes
- [ ] Upload `.pptx` file with empty slides (should skip)

**Verification:**
- [ ] Text extracted from all slides
- [ ] Slide numbers and titles included
- [ ] Body text extracted from shapes
- [ ] Table cells extracted
- [ ] Notes extracted if available
- [ ] Log shows: `✅ Structure extraction succeeded` with `powerpoint_parser`

**Files:**
- `ai_platform/core/document_ingestion/strategies/powerpoint_strategy.py`

---

### Test 2.3: Excel/PowerPoint Autofill Integration
**Objective:** Verify extracted text from Excel/PowerPoint is used for autofill

**Test Cases:**
- [ ] Upload Excel file with proposal data → autofill extracts fields
- [ ] Upload PowerPoint with proposal presentation → autofill extracts fields
- [ ] Upload combined (PDF + Excel + PowerPoint) → all processed

**Verification:**
- [ ] Autofill receives extracted text (not binary)
- [ ] LLM processes Excel/PowerPoint text correctly
- [ ] Fields extracted with reasonable confidence
- [ ] No base64 fallback used

**Files:**
- `api_gateway/routers/finance/capex/autofill.py`
- `ai_platform/autofill/agent.py`

---

### Test 2.4: Unsupported Excel/PowerPoint Formats
**Objective:** Verify legacy formats are rejected early

**Test Cases:**
- [ ] Upload `.xls` (legacy Excel) → rejected with clear error
- [ ] Upload `.ppt` (legacy PowerPoint) → rejected with clear error

**Verification:**
- [ ] Error message: "Unsupported file type: {filename}. Supported formats: PDF, DOCX, XLSX, PPTX, TXT"
- [ ] No base64 fallback
- [ ] Request fails fast (before LLM processing)

---

## 3. Autofill Architecture Fixes - CRITICAL

### Test 3.1: Structure Validation Rejects Invalid Files
**Objective:** Verify structure extraction must succeed before intent processing

**Test Cases:**
- [ ] Upload unsupported format → rejected with ValueError
- [ ] Upload corrupted PDF → rejected if extraction fails
- [ ] Upload password-protected PDF → rejected if extraction fails
- [ ] Upload empty file → rejected (text too short)

**Verification:**
- [ ] Error message: "Failed to extract meaningful text from {filename}"
- [ ] No base64 fallback attempted
- [ ] Request fails at structure phase (not intent phase)
- [ ] Clear error message guides user

**Files:**
- `ai_platform/core/document_ingestion/service.py:_validate_extracted_text()`

---

### Test 3.2: Base64 Detection Works
**Objective:** Verify base64-encoded binary is detected and rejected

**Test Cases:**
- [ ] If somehow base64 reaches structure phase → rejected
- [ ] Binary file encoded as base64 → detected and rejected
- [ ] Valid text with base64-like patterns → NOT rejected (false positive protection)

**Verification:**
- [ ] Base64 detection has high precision (few false positives)
- [ ] Error message mentions base64 detection
- [ ] Log shows: `Base64-encoded binary detected`

**Files:**
- `ai_platform/core/document_ingestion/service.py:_is_base64_encoded()`

---

### Test 3.3: Early File Type Validation
**Objective:** Verify unsupported files are rejected at router level

**Test Cases:**
- [ ] Upload `.jpg` file → rejected at router (400 Bad Request)
- [ ] Upload `.zip` file → rejected at router
- [ ] Upload `.doc` (legacy Word) → rejected at router

**Verification:**
- [ ] Error returned before structure extraction
- [ ] Clear error: "Supported formats: PDF (.pdf), DOCX (.docx), XLSX (.xlsx), PPTX (.pptx), TXT (.txt)"
- [ ] No wasted processing time

**Files:**
- `api_gateway/routers/finance/capex/autofill.py` (early validation)

---

### Test 3.4: Schema Strictness Enforcement
**Objective:** Verify LLM responses match expected schema exactly

**Test Cases:**
- [ ] LLM returns extra fields → rejected by schema
- [ ] LLM omits required high-priority fields → validation fails
- [ ] LLM returns correct fields → passes validation

**Verification:**
- [ ] Schema has `additionalProperties: False`
- [ ] High-priority fields marked as `required`
- [ ] Invalid responses are logged and handled

**Files:**
- `ai_platform/autofill/agent.py:_build_schema_for_fields()`

---

### Test 3.5: Text Quality Validation Before LLM
**Objective:** Verify only meaningful text reaches LLM

**Test Cases:**
- [ ] Text < 50 chars → rejected before LLM
- [ ] Text < 10 words → rejected before LLM
- [ ] Valid text (50+ chars, 10+ words) → proceeds to LLM

**Verification:**
- [ ] Log shows: `Text quality too low for LLM processing`
- [ ] LLM is not called for low-quality text
- [ ] User gets appropriate error message

**Files:**
- `ai_platform/autofill/agent.py:_validate_text_for_llm()`

---

## 4. Unified Agent & Agent Type Standardization - HIGH PRIORITY

### Test 4.1: Unified Agent Handles Account-Level Queries
**Objective:** Verify UnifiedAgent works for account-level chat

**Test Cases:**
- [ ] Query from account-level context (no workspace) → UnifiedAgent used
- [ ] Query with `agent_type: "general"` → UnifiedAgent used
- [ ] Query from General Chat area → UnifiedAgent used

**Verification:**
- [ ] Log shows: `🎯 LLM selected tool` from UnifiedAgent
- [ ] UnifiedAgent has access to all tools (platform + playbooks)
- [ ] Session scoped as account-level (workspace_id=None)

**Files:**
- `ai_platform/agents/unified_agent.py`
- `core_platform/services/chat_service.py:_resolve_agent()`

---

### Test 4.2: Agent Type Mapping Works Correctly
**Objective:** Verify frontend agent_type maps to correct backend agent

**Test Cases:**
```python
agent_type="aop" + workspace_id → CapExPlaybookAgent
agent_type="proposal" + workspace_id → CapExPlaybookAgent
agent_type="capex" + workspace_id → CapExPlaybookAgent
agent_type="platform" + workspace_id → PlatformPlaybookAgent
agent_type="general" + workspace_id=None → UnifiedAgent
```

**Verification:**
- [ ] Correct agent selected based on mapping
- [ ] Log shows selected agent type
- [ ] Tools accessible match agent type

**Files:**
- `core_platform/services/chat_service.py:_map_agent_type_to_playbook()`

---

### Test 4.3: Session Scoping by Agent Type
**Objective:** Verify sessions are scoped correctly based on agent type

**Test Cases:**
- [ ] Account-level query → session with workspace_id=None, playbook_id="unified"
- [ ] Platform query → session with workspace_id, playbook_id="platform"
- [ ] CapEx query → session with workspace_id, playbook_id="capex"

**Verification:**
- [ ] `ChatSessionService.get_or_create_playbook_session()` creates correct session
- [ ] Session metadata includes correct `playbook_id`
- [ ] Messages saved to correct session

**Files:**
- `core_platform/services/chat/chat_session_service.py`
- `core_platform/repositories/chat/chat_session_repository.py`

---

### Test 4.4: Agent Type Persists Across Messages
**Objective:** Verify agent type is maintained in conversation

**Test Cases:**
- [ ] Start with UnifiedAgent → all follow-ups use UnifiedAgent
- [ ] Start with CapEx agent → all follow-ups use CapEx agent
- [ ] Switch context (e.g., from AOP page to proposal page) → agent may change

**Verification:**
- [ ] Session metadata tracks agent type
- [ ] Follow-up messages use same agent
- [ ] Context changes update agent appropriately

---

## 5. Core Platform Tools (Phase 0) - HIGH PRIORITY

### Test 5.1: All Platform Tools Return Real Data
**Objective:** Verify service methods return actual data (not mocks)

**Test Cases:**
- [ ] `list_users` → returns real users from database
- [ ] `list_roles` → returns real roles
- [ ] `list_departments` → returns real departments
- [ ] `list_audit_events` → returns real audit logs
- [ ] `get_permissions` → returns real permissions
- [ ] `list_workspaces` → returns real workspaces

**Verification:**
- [ ] Data matches database records
- [ ] Filters applied correctly (status, department, etc.)
- [ ] Pagination works if implemented
- [ ] Authorization enforced (only accessible data shown)

**Files:**
- `ai_platform/agents/tools/platform/*.py`
- `core_platform/services/core/*_service.py`

---

### Test 5.2: Platform Tools Return Dynamic Components
**Objective:** Verify UI components are included in tool output

**Test Cases:**
- [ ] `list_users` → includes `users-table` dynamic component
- [ ] `list_roles` → includes `roles-table` dynamic component
- [ ] `list_departments` → includes `departments-table` dynamic component
- [ ] `list_audit_events` → includes `audit-events-timeline` dynamic component

**Verification:**
- [ ] `dynamic_components` array in tool output
- [ ] Component type matches expected (e.g., "users-table")
- [ ] Data included in component schema
- [ ] UI renders component correctly

**Files:**
- `ai_platform/agents/tools/platform/*.py` (render_result methods)

---

### Test 5.3: Platform Tools Authorization
**Objective:** Verify permissions are enforced for platform tools

**Test Cases:**
- [ ] User without user.read → `list_users` fails
- [ ] User without role.read → `list_roles` fails
- [ ] User with permissions → tools work correctly

**Verification:**
- [ ] Authorization checked before tool execution
- [ ] Error messages are clear (not exposing internal errors)
- [ ] ToolRegistry handles authorization failures gracefully

**Files:**
- `ai_platform/agents/tools/registry.py:_authorize()`

---

## 6. Rich Filtering System - HIGH PRIORITY

### Test 6.1: Filter Extraction Works
**Objective:** Verify LLM extracts filters from natural language

**Test Cases:**
- [ ] "show active users" → `{status: "active"}`
- [ ] "list users in Engineering" → `{department_name: "Engineering"}`
- [ ] "show pending proposals" → `{status: "pending_approval"}`
- [ ] "FY 2025 budget" → `{fiscal_year: 2025}`

**Verification:**
- [ ] `applied_filters` in tool output
- [ ] Filters match filter schema for entity type
- [ ] Filter values validated against schema

**Files:**
- `ai_platform/agents/filters/filter_extractor.py`
- `ai_platform/agents/filters/filter_schemas.py`

---

### Test 6.2: Filter Chips Display in UI
**Objective:** Verify filters are displayed as interactive chips

**Test Cases:**
- [ ] Single filter → one chip displayed
- [ ] Multiple filters → multiple chips displayed
- [ ] Chips show friendly names (e.g., "Status: Active")
- [ ] Chips have × removal icon

**Verification:**
- [ ] FilterChips component renders correctly
- [ ] Chips positioned above dynamic components
- [ ] Chip styling matches design system
- [ ] Accessibility (aria-labels, keyboard navigation)

**Files:**
- Frontend: `FilterChips` component (in synteraiq-ui)

---

### Test 6.3: Filter Removal Works
**Objective:** Verify filters can be removed interactively

**Test Cases:**
- [ ] Click × on filter chip → filter removed, query updated
- [ ] Remove all filters → shows all records
- [ ] Remove one filter from multiple → other filters preserved

**Verification:**
- [ ] Removal sends new query to backend
- [ ] Filters updated in Redis context
- [ ] Table refreshes with new filters
- [ ] Chips update correctly

---

### Test 6.4: Conversational Filter Refinement
**Objective:** Verify filters can be refined via conversation

**Test Cases:**
- [ ] "show active users" → then "now show only managers" → both filters applied
- [ ] "show pending proposals" → then "show approved ones instead" → status replaced
- [ ] Complex conversation with multiple refinements

**Verification:**
- [ ] Additive refinement works ("now show only X")
- [ ] Replacement refinement works ("show Y instead")
- [ ] Context maintained across conversation
- [ ] Final result matches expectations

**Files:**
- `ai_platform/agents/filters/filter_extractor.py` (context handling)

---

## 7. Context-Aware Tool Matching - MEDIUM PRIORITY

### Test 7.1: Page Context Disambiguation
**Objective:** Verify tools use page context to disambiguate queries

**Test Cases:**
```python
# On AOP projects page
"project status summary" → GetAOPProjectStatusSummaryTool (not ListProposalsTool)

# On Proposals page
"project status summary" → ListProposalsTool (if about proposals)

# On AOP page
"show projects" → GetAOPProjectStatusSummaryTool (not proposals)
```

**Verification:**
- [ ] Correct tool selected based on `current_module` in context
- [ ] Logs show context used for disambiguation
- [ ] Tools use `_is_module_type()` helper correctly

**Files:**
- `ai_platform/agents/tools/base.py` (module type helpers)
- `ai_platform/agents/tools/aop_projects.py`
- `ai_platform/agents/tools/proposals.py`

---

### Test 7.2: Agent Type Disambiguation
**Objective:** Verify agent_type helps disambiguate tools

**Test Cases:**
- [ ] `agent_type="aop"` → AOP tools prioritized
- [ ] `agent_type="proposal"` → Proposal tools prioritized
- [ ] `agent_type="platform"` → Platform tools prioritized

**Verification:**
- [ ] Context includes agent_type from frontend
- [ ] Tools check agent_type for disambiguation
- [ ] Correct tool selected based on agent_type

**Files:**
- `core_platform/services/chat_service.py` (context extraction)
- Tool implementations using context

---

## 8. Row-Level Chat Framework - MEDIUM PRIORITY

### Test 8.1: Context Session Creation
**Objective:** Verify row-level chat sessions are created correctly

**Test Cases:**
- [ ] Open row chat for proposal → context session created
- [ ] Context session has correct `context_type` and `context_id`
- [ ] Session title generated from context
- [ ] Metadata includes row context

**Verification:**
- [ ] `/api/v1/chat/context-session` returns session
- [ ] Session saved with correct metadata
- [ ] Log shows: `Creating context session for {context_type}:{context_id}`

**Files:**
- `api_gateway/routers/chat.py` (context-session endpoint)
- `core_platform/services/chat/chat_session_service.py`

---

### Test 8.2: Row Context Persists Across Messages
**Objective:** Verify row context is maintained in conversation

**Test Cases:**
- [ ] Start row chat for proposal → ask follow-up → context preserved
- [ ] Ask "what's the status" → understands it's about that specific proposal
- [ ] Context session retrieved correctly for follow-ups

**Verification:**
- [ ] Follow-up messages include row context
- [ ] Tools receive `row_context` in ToolContext
- [ ] Answers scoped to specific row entity

**Files:**
- `core_platform/services/chat_service.py` (row context handling)

---

### Test 8.3: Row Chat Scoping
**Objective:** Verify row chat answers are scoped to specific entity

**Test Cases:**
- [ ] Chat for Proposal #123 → answers only about #123
- [ ] Ask "show attachments" → shows only attachments for #123
- [ ] Ask "what's the budget" → shows budget related to #123

**Verification:**
- [ ] Tools filter by `context_id` from row context
- [ ] Answers don't include data from other entities
- [ ] Context clearly communicated in responses

---

## 9. Attachment Download - LOW PRIORITY

### Test 9.1: Presigned URL Generation
**Objective:** Verify S3 presigned URLs are generated correctly

**Test Cases:**
- [ ] Request download for attachment → presigned URL returned
- [ ] URL is valid and accessible
- [ ] URL expires after configured time (default 3600s)
- [ ] Download works for authenticated user

**Verification:**
- [ ] `/api/v1/finance/capex/proposals/{id}/attachments/{attachment_id}/download` works
- [ ] Response includes presigned URL
- [ ] URL can be used to download file directly

**Files:**
- `api_gateway/routers/finance/capex/attachment.py`
- `core_platform/services/finance/capex/proposal/attachment_service.py`

---

### Test 9.2: Download Authorization
**Objective:** Verify only authorized users can download attachments

**Test Cases:**
- [ ] User without attachment.read → 403 Forbidden
- [ ] User with permissions → download succeeds
- [ ] Attachment from different workspace → rejected (if not accessible)

**Verification:**
- [ ] Authorization checked before generating URL
- [ ] Error messages are clear
- [ ] No exposure of S3 bucket names or internal paths

---

## 10. Chat Service Integration Tests - CRITICAL

### Test 10.1: End-to-End Chat Flow
**Objective:** Verify complete chat flow works with all changes

**Test Sequence:**
1. Send message from Unified Chat area
2. LLM selects tool (via ToolSelector)
3. Tool executes and returns result
4. Result includes dynamic components + applied_filters
5. UI renders components and filter chips
6. User clicks filter chip to remove
7. New query sent with updated filters
8. Result updated

**Verification:**
- [ ] All phases work correctly
- [ ] No errors in logs
- [ ] Response time acceptable (< 3s total)
- [ ] UI updates correctly

**Files:**
- `api_gateway/routers/chat.py`
- `core_platform/services/chat_service.py`
- Frontend chat components

---

### Test 10.2: Session Management
**Objective:** Verify session creation and retrieval works

**Test Cases:**
- [ ] Message without session_id → session auto-created
- [ ] Message with session_id → existing session used
- [ ] Context session created correctly
- [ ] Playbook session created correctly
- [ ] Unified session created correctly

**Verification:**
- [ ] Session saved to database
- [ ] Session metadata correct
- [ ] Messages associated with correct session
- [ ] Session retrieval works correctly

**Files:**
- `core_platform/services/chat/chat_session_service.py`
- `core_platform/repositories/chat/chat_session_repository.py`

---

### Test 10.3: Error Handling
**Objective:** Verify errors are handled gracefully at all levels

**Test Cases:**
- [ ] LLM Gateway error → graceful error message
- [ ] Tool execution error → error in chat response
- [ ] Structure extraction error → clear error (no base64 fallback)
- [ ] Invalid file type → early rejection

**Verification:**
- [ ] Errors are logged with context
- [ ] User-facing error messages are clear
- [ ] No stack traces exposed to users
- [ ] System doesn't crash

---

## Test Execution Priority

### P0 - Critical (Must Pass Before Merge)
1. ✅ LLM-Based Tool Selection (Test 1.1, 1.2, 1.3)
2. ✅ Autofill Structure Validation (Test 3.1, 3.2, 3.3)
3. ✅ Excel/PowerPoint Extraction (Test 2.1, 2.2, 2.3)
4. ✅ End-to-End Chat Flow (Test 10.1)
5. ✅ Session Management (Test 10.2)

### P1 - High Priority (Should Pass)
6. ✅ Unified Agent (Test 4.1, 4.2, 4.3)
7. ✅ Platform Tools (Test 5.1, 5.2)
8. ✅ Rich Filtering (Test 6.1, 6.2, 6.3)
9. ✅ Error Handling (Test 10.3)

### P2 - Medium Priority (Nice to Have)
10. ✅ Context-Aware Matching (Test 7.1, 7.2)
11. ✅ Row-Level Chat (Test 8.1, 8.2, 8.3)
12. ✅ Performance & Caching (Test 1.6, 6.4)

### P3 - Low Priority (Can Test Later)
13. ✅ Attachment Download (Test 9.1, 9.2)

---

## Regression Tests

### Existing Features That Must Still Work
- [ ] PDF autofill still works
- [ ] DOCX autofill still works
- [ ] Proposal creation via chat still works
- [ ] Budget summary tool still works
- [ ] Approval tools still work
- [ ] Existing chat sessions still load correctly
- [ ] Row chat for proposals still works
- [ ] Dynamic components render correctly

---

## Automated Test Scenarios (If Unit Tests Added)

### Unit Tests Needed
```python
# ai_platform/agents/tool_selector.py
- test_tool_selection_selects_correct_tool()
- test_tool_selection_extracts_parameters()
- test_tool_selection_rejects_no_match()
- test_tool_selection_handles_llm_errors()

# ai_platform/core/document_ingestion/service.py
- test_structure_validation_rejects_base64()
- test_structure_validation_rejects_empty_text()
- test_structure_validation_accepts_valid_text()

# ai_platform/core/document_ingestion/strategies/
- test_excel_strategy_extracts_all_sheets()
- test_powerpoint_strategy_extracts_all_slides()

# ai_platform/autofill/agent.py
- test_text_validation_before_llm()
- test_schema_strictness_enforcement()

# core_platform/services/chat_service.py
- test_unified_agent_selection()
- test_agent_type_mapping()
- test_session_scoping_by_agent_type()
```

---

## Manual Test Checklist

### Before Testing
- [ ] Branch is up to date with dev
- [ ] All dependencies installed (especially `python-pptx`)
- [ ] Redis is running (for filter context)
- [ ] LLM Gateway configured (OpenAI/Claude/Bedrock)
- [ ] Test database has sample data (users, proposals, etc.)

### During Testing
- [ ] Monitor logs for errors
- [ ] Check Redis keys for filter context
- [ ] Verify database queries are correct
- [ ] Test with different user roles/permissions
- [ ] Test with different workspaces

### After Testing
- [ ] Document any issues found
- [ ] Verify all critical tests pass
- [ ] Update test plan with results
- [ ] Create tickets for any blockers

---

## Known Issues to Watch For

1. **LLM Provider Compatibility**: Tool selection must work with all configured providers
2. **Performance**: Tool selection adds one LLM call per query - monitor latency
3. **Caching**: Ensure tool selection results are cached appropriately
4. **Error Propagation**: Structure validation errors should reach users clearly
5. **Session Migration**: Existing sessions may need migration if schema changed

---

## Test Data Requirements

### Sample Files Needed
- [ ] Valid PDF file (proposal)
- [ ] Valid DOCX file (proposal)
- [ ] Valid XLSX file (budget data, multiple sheets)
- [ ] Valid PPTX file (proposal presentation)
- [ ] Corrupted PDF (for error testing)
- [ ] Unsupported format (e.g., .jpg, .zip)

### Sample Data Needed
- [ ] Users in database (different statuses, departments)
- [ ] Proposals (different statuses, priorities)
- [ ] Budgets (different fiscal years)
- [ ] Departments (for filtering)
- [ ] Roles (for testing)

---

## Quick Test Commands

```bash
# Run existing tests
cd /Users/sudha/GMR/CapEX/synteraiq-engine
pytest tests/unit/services/finance/capex/test_autofill_agent.py -v
pytest tests/unit/ai_platform/agents/tools/ -v

# Check for import errors
python -m py_compile ai_platform/agents/tool_selector.py
python -m py_compile ai_platform/core/document_ingestion/strategies/excel_strategy.py
python -m py_compile ai_platform/core/document_ingestion/strategies/powerpoint_strategy.py

# Check Redis keys (if using Redis)
redis-cli KEYS "conversation:context:*"
redis-cli GET "conversation:context:chat_{user_id}_{workspace_id}"

# Monitor logs during testing
tail -f logs/app.log | grep -E "(tool_selector|autofill|structure extraction|LLM selected)"
```

---

## Summary

**Total Changes:** 53 files, 8,683 insertions, 575 deletions

**Key Areas Requiring Testing:**
1. **LLM-Based Tool Selection** (NEW - replaces keyword matching)
2. **Excel/PowerPoint Support** (NEW - autofill formats)
3. **Structure Validation** (CHANGED - removes base64 fallback)
4. **Unified Agent** (NEW - account-level orchestration)
5. **Platform Tools** (NEW - 6 new tools)
6. **Rich Filtering** (NEW - natural language filters)
7. **Context-Aware Matching** (CHANGED - uses page context)
8. **Session Management** (CHANGED - agent-based scoping)

**Testing Approach:**
- Start with critical P0 tests
- Focus on integration testing (end-to-end flows)
- Test with real data and files
- Monitor logs and performance
- Document any issues found

**Estimated Testing Time:** 4-6 hours for comprehensive testing

