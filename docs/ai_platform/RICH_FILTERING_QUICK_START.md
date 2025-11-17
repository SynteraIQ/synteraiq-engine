# Rich Filtering - Quick Start Guide

## 🚀 Deploy in 3 Steps (25 minutes)

### Step 1: Backend (10 min)
```bash
cd synteraiq-engine
git checkout feature/row-chat-framework
git pull
# Deploy (your process)
```

**Verify:** `curl POST /api/v1/chat` → response includes `applied_filters`

### Step 2: Frontend (10 min)
```bash
cd synteraiq-ui
git checkout feature/row-chat-framework
git pull
npm run build
# Deploy (your process)
```

**Verify:** Open chat → type "show active users" → see chips

### Step 3: Quick Test (5 min)
1. ✅ "show active users" → [Status: Active ×]
2. ✅ Click × → chip disappears
3. ✅ "now show only managers" → 2 chips

---

## 🎯 What You Get

**Before:**
```
User: "show active users in Engineering"
Bot: [UsersTable with all users - user must filter manually via UI]
```

**After:**
```
User: "show active users in Engineering"
Bot: 
  Filtered by: [Status: Active ×] [Department: Engineering ×]
  [UsersTable with 12 active Engineering users]

User clicks × on Status chip
Bot: 
  Filtered by: [Department: Engineering ×]
  [UsersTable with 18 all Engineering users]
```

---

## 📊 Coverage

### 8 Entity Types
- ✅ **Users**: status, department, role, search
- ✅ **Roles**: scope, search
- ✅ **Departments**: status, search
- ✅ **Audit**: event type, date range, user
- ✅ **Proposals**: status, priority, department, created_by_me
- ✅ **Approvals**: status, my_approvals
- ✅ **Budgets**: fiscal_year, department
- ✅ **Projects**: fiscal_year, department, status

### 50+ Filters
Each entity has 5-10 filter options with aliases and validation

---

## 🧪 Test Examples

### Basic Extraction
```
✅ "show active users"
✅ "list pending proposals"
✅ "my approvals"
✅ "FY 2025 budget for IT"
✅ "show high priority proposals in Engineering"
```

### Conversational Refinement
```
User: "show users in Engineering"
→ [Department: Engineering ×]

User: "now show only managers"
→ [Department: Engineering ×] [Role: Manager ×]

User: "remove department filter"
→ [Role: Manager ×]

User: "clear all"
→ [no chips]
```

### Filter Removal
```
✅ Click × on chip → removes that filter
✅ Click "Clear all" → removes all filters
✅ "remove status filter" → removes status
✅ "show all" → clears filters
```

---

## 🛡️ Safety

### Risk Level: 🟢 LOW

**Why Safe:**
1. ✅ Backward compatible (applied_filters optional)
2. ✅ Both repos deploy independently
3. ✅ No database changes
4. ✅ Rollback is simple (git checkout previous)
5. ✅ No breaking changes

**If Backend Not Deployed:**
- Frontend won't show chips (but chat works)

**If Frontend Not Deployed:**
- Backend returns applied_filters (but UI ignores it)

**Both scenarios are safe.**

---

## 📝 Full Documentation

- **Test Plan**: `RICH_FILTERING_TEST_PLAN.md` (2.5 hours, 40+ tests)
- **User Guide**: `RICH_FILTERING_GUIDE.md` (architecture, examples)
- **Rollout Summary**: `RICH_FILTERING_ROLLOUT_SUMMARY.md` (deployment checklist)

---

## 🐛 Issues?

### Check Logs
```bash
tail -f logs/app.log | grep -i "filter"
```

### Check Redis
```bash
redis-cli KEYS "conversation:context:*"
redis-cli GET "conversation:context:chat_{user_id}_{workspace_id}"
```

### Rollback
```bash
# Backend
cd synteraiq-engine && git checkout <prev-commit>

# Frontend
cd synteraiq-ui && git checkout <prev-commit>
```

---

## ✅ Ready Checklist

Before deploy:
- [ ] All commits present (backend: 3, frontend: 1)
- [ ] No linter errors
- [ ] Documentation reviewed

After deploy:
- [ ] Backend smoke test passes
- [ ] Frontend smoke test passes
- [ ] Quick test (3 queries) passes
- [ ] Monitor logs for 30 minutes

---

## 🎉 That's It!

Deploy, test, and enjoy natural language filtering with visual chips! 🚀

**Questions?** See full documentation or check logs.

