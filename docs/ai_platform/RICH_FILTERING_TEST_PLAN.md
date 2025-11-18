# Rich Filtering - Test Plan & Rollout Checklist

## Pre-Rollout Review ✅

### Code Quality
- ✅ No linter errors
- ✅ All imports present (Optional, Dict, Any)
- ✅ Type annotations complete
- ✅ No unused files (removed conversational_refinement.py)

### Architecture Verification
- ✅ Data flow complete: Tool → Agent → ChatService → Mapper → API → UI
- ✅ All 8 entity types covered: users, roles, departments, audit, proposals, approvals, budgets, projects
- ✅ Redis integration for context persistence
- ✅ System prompts enhanced for both playbook agents

---

## Test Plan

### Phase 1: Basic Filter Extraction (30 minutes)

#### Test 1.1: Users - Status Filter
**Query:** `"show active users"`

**Expected:**
```
Text: "Here are the active users..."
Filter Chips: [Status: Active ×]
Component: UsersTable with active users only
```

**Verify:**
- [ ] Filter chip appears above table
- [ ] Only active users displayed
- [ ] Chip has × removal icon
- [ ] Chip styling matches design (primary color)

#### Test 1.2: Users - Department Filter
**Query:** `"list users in Engineering"`

**Expected:**
```
Filter Chips: [Department: Engineering ×]
Component: UsersTable with Engineering users
```

**Verify:**
- [ ] Department filter extracted correctly
- [ ] Chip label is "Department: Engineering"
- [ ] Only Engineering users shown

#### Test 1.3: Users - Combined Filters
**Query:** `"show active users in Engineering"`

**Expected:**
```
Filter Chips: [Status: Active ×] [Department: Engineering ×]
Component: UsersTable with filtered results
```

**Verify:**
- [ ] Both chips displayed
- [ ] Filters applied in AND logic
- [ ] Chip order matches extraction

#### Test 1.4: Proposals - Status Filter
**Query:** `"show pending proposals"`

**Expected:**
```
Filter Chips: [Status: Pending approval ×]
Component: ProposalsTable with pending proposals
```

**Verify:**
- [ ] Status mapped correctly (pending → pending_approval)
- [ ] Chip displays friendly name
- [ ] Only pending proposals shown

#### Test 1.5: Proposals - "My" Filter
**Query:** `"show my proposals"`

**Expected:**
```
Filter Chips: [Created by me: Yes ×]
Component: ProposalsTable with user's proposals only
```

**Verify:**
- [ ] created_by_me filter extracted
- [ ] Boolean filter displays correctly
- [ ] Only current user's proposals shown

#### Test 1.6: Proposals - Priority + Department
**Query:** `"show high priority proposals in IT department"`

**Expected:**
```
Filter Chips: [Priority: High ×] [Department: IT ×]
Component: ProposalsTable with filtered results
```

**Verify:**
- [ ] Both filters extracted
- [ ] Multiple chips displayed
- [ ] Filters applied correctly

#### Test 1.7: Approvals - "My Approvals"
**Query:** `"show my pending approvals"`

**Expected:**
```
Filter Chips: [Status: Pending ×] [My approvals: Yes ×]
Component: ApprovalsTable with user's pending approvals
```

**Verify:**
- [ ] Both my_approvals and status extracted
- [ ] Only approvals assigned to current user

#### Test 1.8: Budgets - Fiscal Year + Department
**Query:** `"show FY 2025 budget for Engineering"`

**Expected:**
```
Filter Chips: [Fiscal year: 2025 ×] [Department: Engineering ×]
Component: DepartmentBudgetSummary
```

**Verify:**
- [ ] Year extracted correctly (2025)
- [ ] Department filter applied
- [ ] Summary shows correct data

---

### Phase 2: Filter Removal (20 minutes)

#### Test 2.1: Remove Single Filter (Click)
**Setup:** Query with multiple filters
```
Query: "show active users in Engineering"
Result: [Status: Active ×] [Department: Engineering ×]
```

**Action:** Click × on "Status: Active" chip

**Expected:**
- [ ] Status chip disappears
- [ ] Department chip remains
- [ ] New query sent: "Remove status filter"
- [ ] Table updates with all Engineering users
- [ ] Result shows: [Department: Engineering ×]

#### Test 2.2: Remove Single Filter (Natural Language)
**Setup:** Query with multiple filters

**Query:** `"remove status filter"`

**Expected:**
- [ ] Status chip removed
- [ ] Other filters remain
- [ ] Table refreshes with updated filters

#### Test 2.3: Clear All Filters (Click)
**Setup:** Query with 2+ filters

**Action:** Click "Clear all" button

**Expected:**
- [ ] All chips disappear
- [ ] New query sent: "Show all without filters"
- [ ] Table shows all records (no filters)

#### Test 2.4: Clear All Filters (Natural Language)
**Query:** `"clear all filters"`

**Expected:**
- [ ] All chips disappear
- [ ] Table shows all records
- [ ] No filters applied

#### Test 2.5: "Show All" Pattern
**Query:** `"show all users"` (after filtering)

**Expected:**
- [ ] All filters cleared
- [ ] Table shows all users
- [ ] No chips displayed

---

### Phase 3: Conversational Refinement (30 minutes)

#### Test 3.1: Additive Refinement - "Now show only"
**Setup:**
```
Query: "show users in Engineering"
Result: [Department: Engineering ×] (18 users)
```

**Follow-up:** `"now show only managers"`

**Expected:**
```
Filter Chips: [Department: Engineering ×] [Role: Manager ×]
Result: Filtered to Engineering managers only (3 users)
```

**Verify:**
- [ ] Role filter added (not replaced)
- [ ] Department filter preserved
- [ ] Both chips visible
- [ ] Results correctly filtered by both

#### Test 3.2: Additive Refinement - "Also show"
**Setup:**
```
Query: "show pending proposals"
Result: [Status: Pending approval ×]
```

**Follow-up:** `"also filter by high priority"`

**Expected:**
```
Filter Chips: [Status: Pending approval ×] [Priority: High ×]
Result: High priority pending proposals only
```

**Verify:**
- [ ] Priority filter added
- [ ] Status filter preserved
- [ ] Additive logic works correctly

#### Test 3.3: Replacement - "Instead"
**Setup:**
```
Query: "show pending proposals"
Result: [Status: Pending approval ×]
```

**Follow-up:** `"show approved ones instead"`

**Expected:**
```
Filter Chips: [Status: Approved ×]
Result: Status changed to approved
```

**Verify:**
- [ ] Status filter replaced (not added)
- [ ] Only one status chip visible
- [ ] Results show approved proposals

#### Test 3.4: Complex Conversation
**Step 1:** `"show active users in Engineering"`
```
Result: [Status: Active ×] [Department: Engineering ×] (12 users)
```

**Step 2:** Click × on Status chip
```
Result: [Department: Engineering ×] (18 users)
```

**Step 3:** `"now show only managers"`
```
Result: [Department: Engineering ×] [Role: Manager ×] (3 users)
```

**Step 4:** `"remove department filter"`
```
Result: [Role: Manager ×] (8 users - all managers)
```

**Verify:**
- [ ] Each step works correctly
- [ ] Filters accumulate/remove as expected
- [ ] Final result matches expectations

---

### Phase 4: Edge Cases & Error Handling (20 minutes)

#### Test 4.1: Invalid Filter Value
**Query:** `"show INVALID_STATUS users"`

**Expected:**
- [ ] No filter chips (invalid status not extracted)
- [ ] OR graceful degradation (shows all users)
- [ ] No error messages to user

#### Test 4.2: Empty Result Set
**Query:** `"show suspended users in Nonexistent Department"`

**Expected:**
- [ ] Filter chips display correctly
- [ ] Table shows empty state
- [ ] Clear message: "No users found"
- [ ] Chips remain functional (can be removed)

#### Test 4.3: Rapid Filter Changes
**Action:** Quickly click × on multiple chips

**Expected:**
- [ ] Each removal processes correctly
- [ ] No race conditions
- [ ] Final state is consistent

#### Test 4.4: Long Filter Values
**Query:** `"show users in Department with a Very Long Name That Might Break Layout"`

**Expected:**
- [ ] Chip text truncates gracefully
- [ ] Tooltip shows full value (if implemented)
- [ ] Layout doesn't break

#### Test 4.5: Special Characters in Search
**Query:** `"search for john.doe@company.com"`

**Expected:**
- [ ] Search filter extracted correctly
- [ ] Special characters handled
- [ ] Results match search term

---

### Phase 5: Cross-Entity Testing (20 minutes)

#### Test 5.1: Switch Between Entities
**Step 1:** `"show active users in Engineering"`
```
Result: [Status: Active ×] [Department: Engineering ×]
```

**Step 2:** `"show pending proposals"`
```
Result: [Status: Pending approval ×]
```

**Verify:**
- [ ] Filters don't leak between entities
- [ ] Each entity has its own filter context
- [ ] Previous filters cleared when switching

#### Test 5.2: Test Each Entity Type
Test basic filtering for each of the 8 entity types:

**Users:**
- [ ] `"show active users"` → works

**Roles:**
- [ ] `"list account roles"` → works

**Departments:**
- [ ] `"show active departments"` → works

**Audit:**
- [ ] `"show recent audit logs"` → works

**Proposals:**
- [ ] `"show approved proposals"` → works

**Approvals:**
- [ ] `"show my approvals"` → works

**Budgets:**
- [ ] `"show FY 2025 budget"` → works

**Projects:**
- [ ] `"show active projects"` → works

---

### Phase 6: UI/UX Verification (15 minutes)

#### Test 6.1: Visual Design
**Verify:**
- [ ] Chips match ChatChip design (Google Gemini style)
- [ ] Primary color for filter chips
- [ ] Muted color for "Clear all"
- [ ] Smooth hover states
- [ ] × icon visible and clickable
- [ ] Proper spacing between chips

#### Test 6.2: Layout & Responsiveness
**Test on different viewports:**
- [ ] Desktop (1920px): Chips display horizontally
- [ ] Tablet (768px): Chips wrap if needed
- [ ] Mobile (375px): Chips scroll horizontally
- [ ] No layout breaks at any size

#### Test 6.3: Accessibility
**Verify:**
- [ ] Chips have aria-labels
- [ ] × button has descriptive label
- [ ] Keyboard navigation works (Tab to chip, Enter to remove)
- [ ] Screen reader announces filter changes

#### Test 6.4: Filter Chip Positioning
**Verify:**
- [ ] Chips appear **above** dynamic components
- [ ] Chips appear **below** text response
- [ ] "Filtered by:" label present
- [ ] Proper spacing from surrounding content

---

### Phase 7: Performance & Caching (15 minutes)

#### Test 7.1: Response Time
**Measure:**
- [ ] First query with filters: < 2s
- [ ] Filter removal/refinement: < 1.5s
- [ ] Cached tool results: < 500ms (if same query repeated)

#### Test 7.2: Redis Context Persistence
**Setup:** Query with filters, then close chat

**Action:** Reopen chat, ask refinement question

**Expected:**
- [ ] Previous filters remembered (if using context session)
- [ ] OR fresh start (if global chat) - both are acceptable

#### Test 7.3: Multiple Concurrent Users
**Scenario:** 2+ users filtering simultaneously

**Verify:**
- [ ] No cross-user filter leakage
- [ ] Each user sees only their filters
- [ ] No cache collisions

---

## Known Limitations (Document for Users)

1. **LLM Dependency**: Filter extraction relies on pattern matching. Some unusual phrasings may not be recognized. Users can always use explicit queries.

2. **Filter Combinations**: AND logic only (all filters must match). OR logic not yet supported.

3. **Numeric Ranges**: "between X and Y" not yet parsed. Users should ask separately for each boundary.

4. **Date Parsing**: Relative dates ("last week", "yesterday") work. Absolute dates ("January 15, 2025") may require format normalization.

5. **Nested Entities**: Filtering by nested properties (e.g., "users whose department has budget > X") not yet supported.

---

## Rollout Checklist

### Pre-Deployment
- [ ] All Phase 1 tests pass (basic extraction)
- [ ] All Phase 2 tests pass (removal)
- [ ] All Phase 3 tests pass (refinement)
- [ ] Critical edge cases handled (Phase 4)
- [ ] UI/UX approved (Phase 6)
- [ ] No linter errors
- [ ] Documentation updated

### Deployment Steps
1. [ ] Deploy backend first (synteraiq-engine)
   - Includes filter schemas, extractor, Redis changes
   - Backward compatible (returns applied_filters but doesn't break if UI doesn't use it)

2. [ ] Deploy frontend (synteraiq-ui)
   - Includes FilterChips component
   - Consumes applied_filters from API

3. [ ] Monitor logs for first 24 hours
   - Check for filter extraction errors
   - Verify cache hit rates
   - Monitor Redis memory usage

### Post-Deployment Verification
- [ ] Smoke test in production: "show active users"
- [ ] Verify filter chips appear
- [ ] Test removal works
- [ ] Check Redis keys created (conversation context with active_filters)

### Rollback Plan
If issues arise:
1. Frontend rollback: Remove FilterChips component (users see no chips, but system still works)
2. Backend rollback: Previous version (applied_filters field simply ignored)

Both are non-breaking changes.

---

## Success Metrics

### User Experience
- Users successfully filter data without using manual UI controls
- Positive feedback on conversational refinement
- Reduction in "I don't know how to filter" support tickets

### Technical
- Filter extraction accuracy > 90% for common patterns
- < 2s average response time for filtered queries
- Cache hit rate > 50% for repeated queries
- Zero Redis connection errors

### Adoption
- % of queries using natural language filters
- % of filter refinements (vs. starting new queries)
- Most commonly used filter types (to prioritize improvements)

---

## Quick Reference: Test Commands

```bash
# Backend tests (if unit tests added)
cd /Users/sudha/GMR/CapEX/synteraiq-engine
pytest ai_platform/agents/filters/ -v

# Check Redis keys after testing
redis-cli KEYS "conversation:context:*"
redis-cli GET "conversation:context:chat_{user_id}_{workspace_id}"

# Monitor logs during testing
tail -f logs/app.log | grep -i "filter"

# Clear Redis cache if needed
redis-cli FLUSHDB
```

---

## Notes for Tester

### Good Test Queries
- "show active users" (simple)
- "list pending proposals in Engineering" (combined)
- "my high priority approvals" (multiple filters + ownership)
- "FY 2025 budget for IT department" (year + department)

### Refinement Test Sequences
1. Start simple → add complexity
2. Start complex → remove filters
3. Replace filters mid-conversation
4. Clear and start fresh

### What to Watch For
- Chips appearing/disappearing smoothly
- No flash of unfiltered data
- Filters correctly applied to backend query
- Removal sends proper refinement message
- UI doesn't break with many filters (5+)

---

## Issue Reporting Template

If you find issues during testing, report with:

```
**Query:** "exact query text"
**Expected:** [Chips] + [Results]
**Actual:** [What happened]
**Entity Type:** users/proposals/etc.
**User Context:** workspace_id, role
**Screenshots:** [Attach if UI issue]
**Console Errors:** [If any]
```

---

## Approval Sign-Off

- [ ] **Product:** UX approved, meets requirements
- [ ] **Engineering:** All tests pass, no critical issues
- [ ] **QA:** Test plan executed, results documented
- [ ] **DevOps:** Deployment plan approved, rollback ready

**Ready for rollout:** _____ (Date & Signature)

