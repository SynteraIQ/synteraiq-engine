# Chat Sessions - KISS Testing Checklist

**Last Updated:** 2025-01-20
**Author:** SynteraIQ Engineering
**Status:** Minimal validation for per-user sessions

---

## Context

We simplified chat session management to follow KISS + YAGNI:

- ✅ One session per user + workspace + playbook
- ✅ Row-level chats still create scoped sessions (context_type/context_id)
- ✅ Agent routing (Platform vs CapEx) remains intact
- ❌ Page-scoped sessions are disabled (code exists but unused)
- ❌ History filtering by page is removed (global history, like ChatGPT)

This checklist verifies the simplified behaviour.

---

## Quick Smoke Tests (15 minutes)

1. **Continuous chat across pages**
   - Open chat on `/capex/aop-projects`, send "Show AOP projects"
   - Navigate to `/capex/proposals`, send "Show proposals"
   - ✅ Same conversation continues (no errors)

2. **New chat button**
   - Click `New chat`
   - ✅ Conversation list shows new entry, previous history retained
   - ✅ Next message starts fresh assistant response

3. **Row-level chat**
   - From proposals table, open row-level chat for a proposal
   - ✅ Messages scoped to that proposal and show contextual suggestions
   - ✅ Closing row-level chat returns to global chat without errors

4. **Agent routing**
   - `/users` → ask "Show all users" → ✅ PlatformAgent handles request
   - `/capex/aop-projects` → ask "Show AOP projects" → ✅ CapExPlaybookAgent handles request

5. **History drawer**
   - Multiple conversations appear in history
   - ✅ Selecting any conversation restores messages

Document pass/fail results here:

| Test | Pass | Notes |
| --- | --- | --- |
| Cross-page continuity | ☐ | |
| New chat button | ☐ | |
| Row-level chat | ☐ | |
| Agent routing | ☐ | |
| History drawer | ☐ | |

---

## Optional Deep Checks

Only run if issues appear during smoke tests:

1. **Redis/DB sessions**
   ```sql
   SELECT id, title, context_metadata
   FROM chat_sessions
   WHERE user_id = '<user>'
   ORDER BY updated_at DESC
   LIMIT 5;
   ```
   - Expect a single session per playbook (unless row-level chats exist)

2. **Row-level metadata**
   ```sql
   SELECT id, context_metadata
   FROM chat_sessions
   WHERE context_metadata->>'context_type' IS NOT NULL
   ORDER BY updated_at DESC LIMIT 5;
   ```
   - Expect `context_type` and `context_id` fields

3. **Browser storage**
   - `localStorage['synteraiq-chat-conversations']` contains all conversations
   - No `page_path` filtering logic remains

---

## Rollback / Feature Flag

- Page-scoped session helpers (`get_or_create_page_session`) still exist but are unused
- Re-enable them only if users explicitly request per-page history
- Suggested hook: feature flag `ENABLE_PAGE_SCOPED_SESSIONS`

---

## Future Enhancements (on demand)

- Optional: show page context chips in history (e.g., "AOP Projects")
- Optional: allow pinning conversations per playbook
- Optional: add analytics on chat usage per page

---

## Sign-off

| Engineer | Date | Environment |
| --- | --- | --- |
| | | |

