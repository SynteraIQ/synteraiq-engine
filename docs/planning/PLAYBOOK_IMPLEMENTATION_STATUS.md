# Playbook Implementation Status

## 🎯 Current Situation

**Playbooks are currently HARDCODED, not database-driven.** ⚠️

---

## ❌ What DOESN'T Exist

### 1. No Playbook Table
```sql
-- ❌ THIS TABLE DOESN'T EXIST
playbooks
├── id: uuid
├── slug: varchar (capex, budget, field)
├── name: varchar
├── description: text
├── icon: varchar
└── features: jsonb (workflows, knowledge, ai, integrations)
```

**Status**: Does not exist in database

---

### 2. No Workspace-Playbook Association Table
```sql
-- ❌ THIS TABLE DOESN'T EXIST
workspace_playbooks
├── workspace_id: uuid (FK)
├── playbook_id: varchar (FK)
├── enabled_at: timestamp
├── enabled_by: uuid
├── settings: jsonb
└── PRIMARY KEY (workspace_id, playbook_id)
```

**Status**: Does not exist in database

---

### 3. No Playbook Service/Repository
- ❌ No `PlaybookRepository`
- ❌ No `PlaybookService`
- ❌ No `WorkspacePlaybookService`

---

## ✅ What DOES Exist

### 1. Playbook Concept in Documentation
- ✅ Architecture documented in `docs/architecture/PLAYBOOK_ARCHITECTURE.md`
- ✅ Implementation plan in `docs/PLAYBOOK_BACKEND_PLAN.md`

### 2. Playbook Routes in Frontend
```typescript
// synteraiq-ui/apps/admin/src/hooks/usePlaybooks.ts
// HARDCODED playbooks
const PLAYBOOKS = [
  {
    id: 'capex',
    slug: 'capex',
    name: 'CapEx',
    route_base: 'finance/capex',
    icon: 'DollarSign'
  },
  {
    id: 'budget',
    slug: 'budget',
    name: 'Budget',
    route_base: 'finance/budget',
    icon: 'PieChart'
  },
  {
    id: 'field',
    slug: 'field-ops',
    name: 'Field Operations',
    route_base: 'engineering/field',
    icon: 'Wrench'
  }
];
```

**Status**: Hardcoded in frontend, not dynamic

---

### 3. Playbook Data Structure (Entities)

Each playbook has its own entities with `playbook_id` field:

```python
# CapEx Playbook entities
playbooks/capex/models/
├── proposal.py
├── approval.py
├── project.py
└── aop_project.py

# Budget Playbook entities (planned)
playbooks/budget/models/
└── ... (to be created)

# Field Ops Playbook entities (planned)
playbooks/field/models/
└── ... (to be created)
```

**Status**: Entities exist, but playbook_id is hardcoded (e.g., 'capex', 'budget', 'field')

---

## 🤔 How Playbooks Currently Work

### Backend (Hardcoded)
```python
# In entity models
class Proposal(BaseEntity, WorkspaceEntityMixin):
    # playbook_id is hardcoded in business logic
    # Not a database field!

    def get_playbook_id(self):
        return "capex"  # Hardcoded!
```

### Frontend (Hardcoded)
```typescript
// synteraiq-ui/apps/admin/src/hooks/usePlaybooks.ts
const PLAYBOOKS = [
  { id: 'capex', ... },
  { id: 'budget', ... },
  { id: 'field-ops', ... }
];

// No API call to fetch playbooks
// No database lookup
// Just hardcoded array
```

### URL Routing (Convention-Based)
```
/{account}/finance/capex/...     → CapEx playbook
/{account}/finance/budget/...    → Budget playbook
/{account}/engineering/field/... → Field Ops playbook
```

**Playbook is inferred from URL path, not from database!**

---

## 🎯 The Gap: What's Missing

### Scenario: Enable/Disable Playbooks Per Workspace

**Current Reality** ❌:
- ALL playbooks are enabled for ALL workspaces
- No way to disable CapEx for a workspace
- No way to control which workspace has which playbook
- No UI to enable/disable playbooks

**Desired State** ✅:
```
Workspace: GHAI
✅ CapEx (enabled)
✅ Budget (enabled)
❌ Field Operations (not enabled)

Workspace: GEMS
✅ CapEx (enabled)
❌ Budget (not enabled)
✅ Field Operations (enabled)
```

**To Achieve This, We Need**:
1. `playbooks` table (system-wide definitions)
2. `workspace_playbooks` table (enablement per workspace)
3. API to check if playbook is enabled for workspace
4. UI to enable/disable playbooks per workspace

---

## 📊 Comparison: Current vs Desired

| Feature | Current | Desired |
|---------|---------|---------|
| **Playbook Definitions** | Hardcoded in code | Database table |
| **Workspace Enablement** | All enabled always | Configurable per workspace |
| **Adding New Playbook** | Code changes required | Admin UI + config |
| **Playbook Settings** | N/A | Per-workspace settings in JSONB |
| **Playbook Check** | URL path parsing | Database lookup |
| **Dynamic Loading** | No | Yes (load only enabled playbooks) |

---

## 🛠️ Implementation Plan for Playbooks

### Phase 1: Create Playbook Tables (Week 1)

#### PR 1: Create Playbooks Table
```sql
CREATE TABLE playbooks (
    id VARCHAR(50) PRIMARY KEY,  -- 'capex', 'budget', 'field'
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    icon VARCHAR(50),
    route_base VARCHAR(200),
    category VARCHAR(50),  -- 'finance', 'engineering', 'hr'
    features JSONB,  -- {workflows: [], knowledge: [], ai: [], integrations: []}
    is_system BOOLEAN DEFAULT true,  -- System playbooks vs custom
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

-- Seed system playbooks
INSERT INTO playbooks VALUES
('capex', 'CapEx', 'capex', 'Capital Expenditure Management', 'DollarSign', 'finance/capex', 'finance', '...', true, now(), now()),
('budget', 'Budget', 'budget', 'Budget Planning & Allocation', 'PieChart', 'finance/budget', 'finance', '...', true, now(), now()),
('field', 'Field Operations', 'field-ops', 'Field Operations Management', 'Wrench', 'engineering/field', 'engineering', '...', true, now(), now());
```

**Lines**: ~150
**Risk**: Low (new table, doesn't affect existing code)

---

#### PR 2: Create WorkspacePlaybooks Table
```sql
CREATE TABLE workspace_playbooks (
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    playbook_id VARCHAR(50) NOT NULL REFERENCES playbooks(id) ON DELETE CASCADE,
    enabled_at TIMESTAMP NOT NULL DEFAULT now(),
    enabled_by UUID REFERENCES users(id),
    settings JSONB DEFAULT '{}',  -- Playbook-specific config per workspace
    created_at TIMESTAMP DEFAULT now(),
    updated_at TIMESTAMP DEFAULT now(),
    PRIMARY KEY (workspace_id, playbook_id)
);

CREATE INDEX idx_workspace_playbooks_workspace ON workspace_playbooks(workspace_id);
CREATE INDEX idx_workspace_playbooks_playbook ON workspace_playbooks(playbook_id);
```

**Lines**: ~150
**Risk**: Low (new table)

---

#### PR 3: Seed Existing Workspaces with All Playbooks
```sql
-- Migrate: Enable all playbooks for all existing workspaces
-- (backward compatibility)
INSERT INTO workspace_playbooks (workspace_id, playbook_id, enabled_by)
SELECT w.id, p.id, NULL
FROM workspaces w
CROSS JOIN playbooks p;
```

**Lines**: ~100
**Risk**: Low (data migration, reversible)

---

### Phase 2: Create Services (Week 2)

#### PR 4: Create PlaybookRepository + Service
```python
class PlaybookRepository(BaseRepository):
    async def get_by_slug(slug: str) -> Playbook
    async def list_all() -> List[Playbook]
    async def get_system_playbooks() -> List[Playbook]

class PlaybookService:
    async def is_playbook_enabled(
        workspace_id: UUID,
        playbook_id: str
    ) -> bool:
        # Check workspace_playbooks table

    async def enable_playbook(
        workspace_id: UUID,
        playbook_id: str,
        user_id: UUID
    ) -> None:
        # Add to workspace_playbooks

    async def disable_playbook(
        workspace_id: UUID,
        playbook_id: str
    ) -> None:
        # Remove from workspace_playbooks

    async def get_workspace_playbooks(
        workspace_id: UUID
    ) -> List[Playbook]:
        # Get all enabled playbooks for workspace
```

**Lines**: ~300
**Risk**: Low (new service)

---

### Phase 3: Add playbook_id to Entities (Week 3)

#### PR 5-7: Add playbook_id Column to Entities
```sql
-- Add to proposals
ALTER TABLE capex_proposals
ADD COLUMN playbook_id VARCHAR(50) DEFAULT 'capex';

-- Add to approvals
ALTER TABLE capex_approvals
ADD COLUMN playbook_id VARCHAR(50) DEFAULT 'capex';

-- Add to projects
ALTER TABLE capex_projects
ADD COLUMN playbook_id VARCHAR(50) DEFAULT 'capex';

-- etc.
```

**Per PR**: ~100 lines
**Risk**: Low (nullable/default column)

---

### Phase 4: API Integration (Week 4)

#### PR 8: Add Playbook Check to Middleware
```python
class PlaybookMiddleware:
    async def check_playbook_access(
        request: Request,
        workspace_id: UUID,
        playbook_id: str
    ):
        # 1. Check if playbook exists
        playbook = await playbook_service.get_by_id(playbook_id)
        if not playbook:
            raise HTTPException(404, "Playbook not found")

        # 2. Check if enabled for workspace
        if not await playbook_service.is_playbook_enabled(workspace_id, playbook_id):
            raise HTTPException(403, "Playbook not enabled for workspace")

        # 3. Check user permissions for playbook
        # (RLAC - Resource Level Access Control)
```

**Lines**: ~200
**Risk**: Medium (affects API access)

---

#### PR 9: Add Playbook API Endpoints
```python
# Get all playbooks (system-wide)
GET /api/v1/playbooks

# Get enabled playbooks for workspace
GET /api/v1/workspaces/{workspace_id}/playbooks

# Enable playbook for workspace
POST /api/v1/workspaces/{workspace_id}/playbooks/{playbook_id}/enable

# Disable playbook for workspace
POST /api/v1/workspaces/{workspace_id}/playbooks/{playbook_id}/disable

# Get playbook settings for workspace
GET /api/v1/workspaces/{workspace_id}/playbooks/{playbook_id}/settings
PUT /api/v1/workspaces/{workspace_id}/playbooks/{playbook_id}/settings
```

**Lines**: ~400
**Risk**: Low (new endpoints)

---

### Phase 5: Frontend Integration (Week 5)

#### PR 10: Dynamic Playbook Loading
```typescript
// Replace hardcoded PLAYBOOKS array
export function usePlaybooks() {
  const { data: playbooks } = useQuery({
    queryKey: ['playbooks'],
    queryFn: async () => {
      const response = await fetch('/api/v1/playbooks');
      return response.json();
    }
  });

  return { playbooks, loading, error };
}

export function useWorkspacePlaybooks(workspaceId: string) {
  const { data: playbooks } = useQuery({
    queryKey: ['workspace-playbooks', workspaceId],
    queryFn: async () => {
      const response = await fetch(`/api/v1/workspaces/${workspaceId}/playbooks`);
      return response.json();
    }
  });

  return { playbooks, loading, error };
}
```

**Lines**: ~200
**Risk**: Low (replace hardcoded with API)

---

#### PR 11: Playbook Management UI
```typescript
// Admin UI to enable/disable playbooks per workspace
<Dialog>
  <DialogTitle>Manage Playbooks for {workspace.name}</DialogTitle>
  <DialogContent>
    {playbooks.map(playbook => (
      <div key={playbook.id}>
        <Switch
          checked={isEnabled(playbook.id)}
          onChange={() => togglePlaybook(playbook.id)}
        />
        <span>{playbook.name}</span>
        <span>{playbook.description}</span>
      </div>
    ))}
  </DialogContent>
</Dialog>
```

**Lines**: ~300
**Risk**: Low (new UI)

---

## ✅ Benefits of Database-Driven Playbooks

### 1. **Dynamic Enablement** ✅
- Admin can enable/disable playbooks per workspace
- No code changes needed
- Instant effect

### 2. **Scalability** ✅
- Add new playbooks without code changes
- Just insert into `playbooks` table
- Configure via admin UI

### 3. **Workspace Isolation** ✅
- Different workspaces can have different playbooks
- Sales team only sees CRM playbook
- Engineering team only sees Field Ops playbook

### 4. **Per-Workspace Settings** ✅
- Each workspace can configure playbook differently
- Example: CapEx approval thresholds per workspace
- Stored in `workspace_playbooks.settings` JSONB

### 5. **Licensing/Billing** ✅
- Enable premium playbooks only for paid accounts
- Track which workspaces use which playbooks
- Usage-based billing

### 6. **Security** ✅
- Check playbook enablement in middleware
- Prevent access to disabled playbooks
- Audit trail of enablement changes

---

## 🎯 Current vs Future State

### Current (Hardcoded)
```typescript
// Frontend
const PLAYBOOKS = [
  { id: 'capex', ... },
  { id: 'budget', ... },
  { id: 'field', ... }
];

// Backend
# No playbook table
# No enablement check
# All playbooks always available
```

### Future (Database-Driven)
```sql
-- System-wide playbook definitions
SELECT * FROM playbooks;
-- capex, budget, field, crm, hr, procurement, ...

-- Workspace-specific enablement
SELECT * FROM workspace_playbooks WHERE workspace_id = 'ghai';
-- capex (enabled), budget (enabled)

SELECT * FROM workspace_playbooks WHERE workspace_id = 'gems';
-- capex (enabled), field (enabled)
```

```typescript
// Frontend
const { playbooks } = useWorkspacePlaybooks(workspaceId);
// Dynamic, loads from API
```

```python
# Backend
if not await playbook_service.is_playbook_enabled(workspace_id, 'capex'):
    raise HTTPException(403, "CapEx playbook not enabled")
```

---

## 📊 Implementation Summary

| Phase | PRs | Lines | Weeks | Risk |
|-------|-----|-------|-------|------|
| **Phase 1: Tables** | 3 | ~400 | 1 | Low |
| **Phase 2: Services** | 1 | ~300 | 1 | Low |
| **Phase 3: Entity Migrations** | 3+ | ~300 | 1 | Low |
| **Phase 4: API** | 2 | ~600 | 1 | Medium |
| **Phase 5: Frontend** | 2 | ~500 | 1 | Low |
| **Total** | **11 PRs** | **~2,100 lines** | **5 weeks** | **Low-Medium** |

---

## 🚀 Quick Start

**Start with PR 1: Create Playbooks Table**

Why?
- ✅ Foundation for everything else
- ✅ No impact on existing code (new table)
- ✅ Can seed with current playbooks
- ✅ Low risk, high value

```sql
CREATE TABLE playbooks (...);
INSERT INTO playbooks VALUES ('capex', ...);
```

**Lines**: ~150
**Time**: < 1 day
**Risk**: Very low

---

## ✅ Decision: Should We Implement Database-Driven Playbooks?

### Arguments FOR ✅
1. **Flexibility**: Enable/disable playbooks per workspace
2. **Scalability**: Add new playbooks without code changes
3. **Security**: Proper enablement checks
4. **Future-proof**: Supports licensing, billing, custom playbooks
5. **Industry standard**: All SaaS platforms do this

### Arguments AGAINST ❌
1. **Complexity**: Additional tables and services
2. **Migration effort**: ~5 weeks of work
3. **Current system works**: Hardcoded playbooks are functional
4. **Limited benefit short-term**: Only 3 playbooks right now

### Recommendation
**Implement Phase 1-2 Now (Tables + Services)**
- Low effort (~2 weeks)
- High value (foundation for future)
- No impact on existing code
- Can defer Phase 3-5 if needed

**Defer Phase 3-5 (Entities + API + Frontend)**
- Only implement when needed
- When we need per-workspace playbook enablement
- When we add 4th+ playbook

---

Perfect! 🎯

