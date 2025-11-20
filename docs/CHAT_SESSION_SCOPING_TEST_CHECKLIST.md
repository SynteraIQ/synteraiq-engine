# Chat Session Scoping & Agent Architecture - Testing Checklist

**Date:** 2025-01-20  
**Status:** Ready for Testing  
**Related PRs:** PR 1-7 (Chat Session Scoping & Agent Standardization)

---

## Overview

This document provides a comprehensive testing checklist for the chat session scoping and agent architecture changes. The changes introduce:

1. **Page-scoped session isolation** - Sessions on different pages are kept separate
2. **Agent architecture standardization** - PlatformAgent + one agent per playbook
3. **History filtering** - Chat history filtered by current page context
4. **Backward compatibility** - Existing sessions continue to work

---

## Pre-Testing Setup

### Environment Requirements
- [ ] Backend running with latest changes (PR 1-4)
- [ ] Frontend running with latest changes (PR 5-7)
- [ ] Database has existing chat sessions (for backward compatibility testing)
- [ ] User has access to multiple pages: `/capex/aop-projects`, `/capex/proposals`, `/capex/approvals`
- [ ] User has access to platform pages: `/users`, `/departments`, `/roles`

### Test Accounts
- [ ] Test user with workspace access
- [ ] Test user with platform permissions
- [ ] Test user with CapEx playbook access

---

## Test Category 1: Page-Scoped Session Isolation

### Test 1.1: Different Sessions for Different Pages

**Objective:** Verify that sessions on different pages are isolated.

**Steps:**
1. Navigate to `/capex/aop-projects`
2. Click "Ask AI" button
3. Send message: "Show me all AOP projects"
4. Wait for response
5. Note the session ID (from browser dev tools or network tab)
6. Navigate to `/capex/proposals` (different page)
7. Click "Ask AI" button
8. Send message: "Show me all proposals"
9. Wait for response
10. Verify a different session ID is used

**Expected Results:**
- [ ] Different session IDs are created for different pages
- [ ] Messages from AOP projects page are not visible in proposals page chat
- [ ] Each page maintains its own conversation history
- [ ] Backend creates separate sessions with different `page_path` in metadata

**Backend Verification:**
```sql
-- Check sessions have different page_path
SELECT id, title, context_metadata->>'page_path' as page_path 
FROM chat_sessions 
WHERE user_id = '<test_user_id>' 
ORDER BY created_at DESC 
LIMIT 5;
```

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 1.2: Same Session for Same Page (Return Navigation)

**Objective:** Verify that returning to a page reuses the same session.

**Steps:**
1. Navigate to `/capex/aop-projects`
2. Open chat and send message: "What is the total budget?"
3. Note the session ID
4. Navigate to `/capex/proposals`
5. Navigate back to `/capex/aop-projects`
6. Open chat (should show previous conversation)
7. Verify same session ID is used

**Expected Results:**
- [ ] Same session ID is reused when returning to a page
- [ ] Previous conversation history is displayed
- [ ] New messages continue the existing conversation

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 1.3: Session Isolation Across Different Playbooks

**Objective:** Verify sessions are isolated across different playbooks.

**Steps:**
1. Navigate to `/capex/aop-projects` (CapEx playbook)
2. Open chat and send message: "Show CapEx projects"
3. Note the session ID
4. Navigate to `/users` (Platform playbook)
5. Open chat and send message: "Show me all users"
6. Verify different session ID and no cross-contamination

**Expected Results:**
- [ ] Different sessions for CapEx vs Platform pages
- [ ] Messages from one playbook don't appear in another
- [ ] Backend routes to correct agent (CapExPlaybookAgent vs PlatformAgent)

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

## Test Category 2: New Chat Button Behavior

### Test 2.1: New Chat Creates Fresh Page-Scoped Session

**Objective:** Verify "New Chat" creates a fresh session scoped to current page.

**Steps:**
1. Navigate to `/capex/aop-projects`
2. Open chat and send message: "Show me projects"
3. Note the session ID
4. Click "New Chat" button
5. Send message: "What is the budget?"
6. Verify a new session ID is created

**Expected Results:**
- [ ] "New Chat" clears the current session ID
- [ ] New message creates a new backend session
- [ ] New session is scoped to current page (`/capex/aop-projects`)
- [ ] Previous conversation is preserved in history (but not active)
- [ ] New conversation appears in history drawer

**Backend Verification:**
```sql
-- Check multiple sessions for same page_path
SELECT id, title, context_metadata->>'page_path' as page_path, created_at
FROM chat_sessions 
WHERE user_id = '<test_user_id>' 
  AND context_metadata->>'page_path' = '/capex/aop-projects'
ORDER BY created_at DESC 
LIMIT 3;
```

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 2.2: New Chat on Different Page Creates Different Session

**Objective:** Verify "New Chat" respects page context.

**Steps:**
1. Navigate to `/capex/aop-projects`
2. Open chat and send message: "Show projects"
3. Navigate to `/capex/proposals`
4. Click "New Chat" button
5. Send message: "Show proposals"
6. Verify session is scoped to `/capex/proposals`, not `/capex/aop-projects`

**Expected Results:**
- [ ] New chat on proposals page creates session with `page_path: '/capex/proposals'`
- [ ] Session is not shared with AOP projects page
- [ ] History drawer shows conversations for current page only

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

## Test Category 3: Chat History Filtering

### Test 3.1: History Shows Only Current Page Conversations

**Objective:** Verify history drawer filters conversations by current page.

**Steps:**
1. Navigate to `/capex/aop-projects`
2. Create 2-3 conversations (using "New Chat")
3. Navigate to `/capex/proposals`
4. Create 2-3 conversations on proposals page
5. Navigate back to `/capex/aop-projects`
6. Open chat history drawer
7. Verify only AOP projects conversations are shown

**Expected Results:**
- [ ] History drawer shows only conversations from `/capex/aop-projects`
- [ ] Proposals conversations are not visible on AOP page
- [ ] Conversations are sorted by most recent first
- [ ] Clicking a conversation loads it correctly

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 3.2: Row-Level Conversations Always Visible

**Objective:** Verify row-level conversations appear regardless of current page.

**Steps:**
1. Navigate to `/capex/proposals`
2. Open row-level chat for a specific proposal (click chat icon on row)
3. Send message: "What is the status?"
4. Navigate to `/capex/aop-projects`
5. Open chat history drawer
6. Verify row-level conversation is still visible

**Expected Results:**
- [ ] Row-level conversations (with `contextType` and `contextId`) appear in history
- [ ] Row-level conversations are not filtered by `page_path`
- [ ] Clicking row-level conversation loads it correctly, even on different page
- [ ] Row-level chat context is preserved

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 3.3: Legacy Conversations Still Visible

**Objective:** Verify backward compatibility - old conversations without `page_path` still work.

**Steps:**
1. Identify an old conversation in localStorage (created before page scoping)
2. Navigate to any page
3. Open chat history drawer
4. Verify legacy conversation is visible
5. Click to load it
6. Verify it works correctly

**Expected Results:**
- [ ] Legacy conversations (without `page_path` in metadata) are shown
- [ ] Legacy conversations can be loaded and used
- [ ] New messages in legacy conversations get `page_path` added to metadata
- [ ] No errors occur when loading legacy conversations

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

## Test Category 4: Row-Level Chat Context

### Test 4.1: Row-Level Session Creation

**Objective:** Verify row-level chat creates context-scoped sessions.

**Steps:**
1. Navigate to `/capex/proposals`
2. Click chat icon on a specific proposal row
3. Verify row-level chat opens
4. Send message: "What is the status of this proposal?"
5. Check backend session metadata

**Expected Results:**
- [ ] Row-level session is created with `context_type` and `context_id` in metadata
- [ ] Session is NOT scoped by `page_path` (row-level takes precedence)
- [ ] Messages are contextualized to the specific proposal
- [ ] Suggestions are proposal-specific

**Backend Verification:**
```sql
-- Check row-level session
SELECT id, title, 
       context_metadata->>'context_type' as context_type,
       context_metadata->>'context_id' as context_id,
       context_metadata->>'page_path' as page_path
FROM chat_sessions 
WHERE user_id = '<test_user_id>' 
  AND context_metadata->>'context_type' = 'proposal'
ORDER BY created_at DESC 
LIMIT 1;
```

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 4.2: Row-Level Session Isolation

**Objective:** Verify different proposals have different sessions.

**Steps:**
1. Navigate to `/capex/proposals`
2. Open row-level chat for Proposal A
3. Send message: "Show details"
4. Note the session ID
5. Open row-level chat for Proposal B (different proposal)
6. Send message: "Show details"
7. Verify different session ID

**Expected Results:**
- [ ] Different proposals get different sessions
- [ ] Messages from Proposal A don't appear in Proposal B chat
- [ ] Each proposal maintains its own conversation history
- [ ] Sessions are identified by `context_id` (proposal ID)

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 4.3: Row-Level to Page-Level Transition

**Objective:** Verify transitioning from row-level to page-level chat works.

**Steps:**
1. Open row-level chat for a proposal
2. Send a message
3. Close row-level chat (or navigate away)
4. Open page-level chat on proposals page
5. Verify page-level chat is separate from row-level chat

**Expected Results:**
- [ ] Page-level chat is separate from row-level chat
- [ ] Page-level chat uses page-scoped session (`page_path` in metadata)
- [ ] Row-level chat history remains separate
- [ ] No cross-contamination between row-level and page-level

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

## Test Category 5: Agent Routing & Architecture

### Test 5.1: PlatformAgent Routing

**Objective:** Verify platform pages route to PlatformAgent.

**Steps:**
1. Navigate to `/users`
2. Open chat and send message: "Show me all users"
3. Check backend logs for agent resolution
4. Verify correct agent is used

**Expected Results:**
- [ ] Platform pages route to `PlatformAgent`
- [ ] Backend resolves `playbook_id: "platform"`
- [ ] Platform tools are accessible (list_users, get_user_detail, etc.)
- [ ] System prompt mentions platform tools

**Backend Log Check:**
```
Look for log: "Resolved agent: PlatformAgent" or "playbook_id: platform"
```

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 5.2: CapExPlaybookAgent Routing

**Objective:** Verify CapEx pages route to CapExPlaybookAgent.

**Steps:**
1. Navigate to `/capex/aop-projects`
2. Open chat and send message: "Show me AOP projects"
3. Check backend logs for agent resolution
4. Verify correct agent is used

**Expected Results:**
- [ ] CapEx pages route to `CapExPlaybookAgent`
- [ ] Backend resolves `playbook_id: "capex"`
- [ ] CapEx tools are accessible (list_aop_projects, list_proposals, etc.)
- [ ] System prompt mentions CapEx tools

**Backend Log Check:**
```
Look for log: "Resolved agent: CapExPlaybookAgent" or "playbook_id: capex"
```

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 5.3: UnifiedAgent for Account-Level Queries

**Objective:** Verify account-level queries (no workspace) use UnifiedAgent.

**Steps:**
1. Ensure user is not in a workspace context
2. Open chat (from account-level page if exists)
3. Send message: "Show me all workspaces"
4. Check backend logs for agent resolution

**Expected Results:**
- [ ] Account-level queries route to `UnifiedAgent`
- [ ] UnifiedAgent has access to all tools (platform + all playbooks)
- [ ] Workspace ID is None in session metadata

**Backend Log Check:**
```
Look for log: "Resolved agent: UnifiedAgent" or "workspace_id: None"
```

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

## Test Category 6: Backend API & Database

### Test 6.1: Session Creation with page_path

**Objective:** Verify backend correctly creates sessions with page_path metadata.

**Steps:**
1. Navigate to `/capex/aop-projects`
2. Open chat and send a message
3. Check database for new session

**Expected Results:**
- [ ] Session created in `chat_sessions` table
- [ ] `context_metadata` contains `page_path: '/capex/aop-projects'`
- [ ] `context_metadata` contains `page_type: 'list'` (or appropriate type)
- [ ] `context_metadata` contains `playbook_id: 'capex'`
- [ ] `context_metadata` contains `agent_type` if provided

**SQL Verification:**
```sql
SELECT 
    id,
    title,
    context_metadata->>'page_path' as page_path,
    context_metadata->>'page_type' as page_type,
    context_metadata->>'playbook_id' as playbook_id,
    context_metadata->>'agent_type' as agent_type
FROM chat_sessions
WHERE id = '<session_id>';
```

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 6.2: Repository Query by page_path

**Objective:** Verify `get_by_page_context()` correctly queries sessions.

**Steps:**
1. Create multiple sessions on same page (using "New Chat")
2. Verify repository returns the most recent session for that page
3. Create session on different page
4. Verify repository returns different session

**Expected Results:**
- [ ] `get_by_page_context()` returns correct session for page_path
- [ ] Query correctly filters by `user_id + workspace_id + playbook_id + page_path`
- [ ] Most recent session is returned when multiple exist
- [ ] Returns None when no session exists for that page_path

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 6.3: API Response Format

**Objective:** Verify API responses include correct session information.

**Steps:**
1. Send chat message
2. Check API response
3. Verify session_id is returned

**Expected Results:**
- [ ] API response includes `session_id`
- [ ] Session ID matches database session
- [ ] Response structure unchanged (backward compatible)

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

## Test Category 7: Edge Cases & Error Handling

### Test 7.1: Missing page_path in Context

**Objective:** Verify system handles missing page_path gracefully.

**Steps:**
1. Manually send API request without `page_path` in context
2. Verify system falls back to general playbook session
3. Check backend logs for fallback behavior

**Expected Results:**
- [ ] System creates general playbook session (no page scoping)
- [ ] No errors occur
- [ ] Session works correctly
- [ ] Logs indicate fallback to `get_or_create_playbook_session()`

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 7.2: Invalid page_path

**Objective:** Verify system handles invalid page_path values.

**Steps:**
1. Send API request with invalid `page_path` (e.g., empty string, null)
2. Verify system handles gracefully
3. Check for errors

**Expected Results:**
- [ ] Invalid `page_path` is ignored or sanitized
- [ ] System falls back to general session
- [ ] No crashes or errors

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 7.3: Concurrent Sessions on Same Page

**Objective:** Verify multiple users can have separate sessions on same page.

**Steps:**
1. User A: Navigate to `/capex/aop-projects`, open chat, send message
2. User B: Navigate to `/capex/aop-projects`, open chat, send message
3. Verify both users have separate sessions

**Expected Results:**
- [ ] Each user has their own session for the same page
- [ ] Sessions are isolated by `user_id`
- [ ] No cross-user contamination

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 7.4: Page Navigation During Chat

**Objective:** Verify behavior when navigating pages during active chat.

**Steps:**
1. Open chat on `/capex/aop-projects`
2. Start typing a message (don't send)
3. Navigate to `/capex/proposals`
4. Send the message
5. Verify message goes to correct session (proposals page)

**Expected Results:**
- [ ] Message is sent to session for current page (not previous page)
- [ ] `page_path` in context reflects current page, not previous
- [ ] New session created if needed for current page

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

## Test Category 8: Performance & Scalability

### Test 8.1: Session Query Performance

**Objective:** Verify session queries are performant.

**Steps:**
1. Create 50+ sessions across different pages
2. Open chat on a specific page
3. Measure time to retrieve/create session
4. Check database query execution time

**Expected Results:**
- [ ] Session retrieval is fast (< 100ms)
- [ ] Database query uses indexes correctly
- [ ] No N+1 query problems
- [ ] Query performance acceptable even with many sessions

**SQL Performance Check:**
```sql
EXPLAIN ANALYZE
SELECT * FROM chat_sessions
WHERE user_id = '<user_id>'
  AND workspace_id = '<workspace_id>'
  AND context_metadata->>'playbook_id' = 'capex'
  AND context_metadata->>'page_path' = '/capex/aop-projects'
ORDER BY updated_at DESC
LIMIT 1;
```

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

### Test 8.2: History Loading Performance

**Objective:** Verify chat history loads quickly.

**Steps:**
1. Create 20+ conversations on a page
2. Open chat history drawer
3. Measure load time
4. Check frontend rendering performance

**Expected Results:**
- [ ] History loads quickly (< 500ms)
- [ ] Filtering by page_path is efficient
- [ ] UI remains responsive
- [ ] No lag when scrolling history

**Pass/Fail:** [ ] Pass [ ] Fail  
**Notes:**

---

## Test Results Summary

### Overall Status
- [ ] All critical tests passed
- [ ] All edge cases handled
- [ ] Performance acceptable
- [ ] Backward compatibility verified
- [ ] Ready for production

### Issues Found
1. **Issue:**  
   **Severity:** [ ] Critical [ ] High [ ] Medium [ ] Low  
   **Status:** [ ] Fixed [ ] In Progress [ ] Pending

2. **Issue:**  
   **Severity:** [ ] Critical [ ] High [ ] Medium [ ] Low  
   **Status:** [ ] Fixed [ ] In Progress [ ] Pending

### Tested By
- **Name:**  
- **Date:**  
- **Environment:** (e.g., dev, staging, production)

---

## Appendix: Quick Reference

### Session Scoping Rules

| Session Type | Scope Key | Example |
|--------------|-----------|---------|
| Page-level | `playbook_id + workspace_id + page_path` | `/capex/aop-projects` |
| Row-level | `user_id + workspace_id + context_type + context_id` | `proposal: PROP-123` |
| General | `playbook_id + workspace_id` (no `page_path`) | General CapEx chat |

### Agent Resolution Rules

| Context | Agent | Playbook ID |
|---------|-------|-------------|
| `agent_type="platform"` | PlatformAgent | `"platform"` |
| `agent_type="capex"` or CapEx pages | CapExPlaybookAgent | `"capex"` |
| Account-level (no workspace) | UnifiedAgent | `None` |

### Backend Methods

- `ChatSessionRepository.get_by_page_context()` - Query by page context
- `ChatSessionService.get_or_create_page_session()` - Create page-scoped session
- `ChatService._resolve_agent()` - Resolve agent based on context

### Frontend Methods

- `ChatProvider.startConversation()` - Create new conversation (clears sessionId)
- `ChatProvider.conversationSummaries` - Filtered by current page_path
- Context payload includes `page_path` and `page_type`

---

## Notes

Add any additional notes, observations, or issues discovered during testing here.

