# Playbook Backend Implementation Plan

## 🎯 Overview
This document outlines the plan to add Playbook backend entities and APIs. This is a **future enhancement** after RBAC is delivered and tested.

## 📅 Timeline
- **Now:** RBAC delivery without playbooks (permissions.json has playbook structure)
- **Later:** Add playbook backend when building marketplace or need per-account playbook control

---

## 🏗️ Architecture

### Current State (Phase 1 - RBAC Only)
```
✅ permissions.json - Organized by playbook categories
✅ Frontend - Hardcoded playbooks in usePlaybooks.ts
✅ RBAC - Works with playbook-specific permissions
✅ All accounts have access to all playbooks
```

### Future State (Phase 2 - Playbook Backend)
```
🔮 Playbook entity in database
🔮 Account-Playbook enablement
🔮 Playbook-specific settings
🔮 Playbook marketplace support
```

---

## 📊 Database Schema

### 1. Playbooks Table
```sql
CREATE TABLE playbooks (
    -- Core fields
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(50) UNIQUE NOT NULL,
    description TEXT,

    -- Visual identity
    icon VARCHAR(50),
    color VARCHAR(7),  -- Hex color

    -- System fields
    is_system BOOLEAN DEFAULT true,  -- System vs custom playbooks
    is_active BOOLEAN DEFAULT true,

    -- Configuration
    settings JSONB DEFAULT '{}',

    -- Audit
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    created_by UUID REFERENCES users(id),
    updated_by UUID REFERENCES users(id)
);

-- Indexes
CREATE INDEX idx_playbooks_slug ON playbooks(slug);
CREATE INDEX idx_playbooks_is_active ON playbooks(is_active);
CREATE INDEX idx_playbooks_is_system ON playbooks(is_system);
```

### 2. Account_Playbooks Junction Table
```sql
CREATE TABLE account_playbooks (
    -- Primary key
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Foreign keys
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    playbook_id UUID NOT NULL REFERENCES playbooks(id) ON DELETE CASCADE,

    -- Enablement
    is_enabled BOOLEAN DEFAULT true,
    enabled_at TIMESTAMP,
    disabled_at TIMESTAMP,

    -- Account-specific settings
    settings JSONB DEFAULT '{}',

    -- Audit
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    enabled_by UUID REFERENCES users(id),
    disabled_by UUID REFERENCES users(id),

    -- Constraints
    UNIQUE(account_id, playbook_id)
);

-- Indexes
CREATE INDEX idx_account_playbooks_account ON account_playbooks(account_id);
CREATE INDEX idx_account_playbooks_playbook ON account_playbooks(playbook_id);
CREATE INDEX idx_account_playbooks_enabled ON account_playbooks(is_enabled);
```

### 3. Workspace_Playbooks Junction Table (Optional)
```sql
-- For workspace-level playbook control (future)
CREATE TABLE workspace_playbooks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    playbook_id UUID NOT NULL REFERENCES playbooks(id) ON DELETE CASCADE,
    is_enabled BOOLEAN DEFAULT true,
    settings JSONB DEFAULT '{}',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(workspace_id, playbook_id)
);
```

---

## 🔧 Backend Implementation

### 1. Entities

```python
# core_platform/entities/core/playbook.py

from sqlalchemy import Column, String, Boolean, TIMESTAMP, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from core_platform.entities.base import BaseEntity
import uuid

class Playbook(BaseEntity):
    __tablename__ = "playbooks"

    # Core
    name = Column(String(100), nullable=False)
    slug = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(Text)

    # Visual
    icon = Column(String(50))
    color = Column(String(7))

    # System
    is_system = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    # Configuration
    settings = Column(JSONB, default={})

    # Audit
    created_by = Column(UUID(as_uuid=True))
    updated_by = Column(UUID(as_uuid=True))


class AccountPlaybook(BaseEntity):
    __tablename__ = "account_playbooks"

    # Foreign keys
    account_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    playbook_id = Column(UUID(as_uuid=True), nullable=False, index=True)

    # Enablement
    is_enabled = Column(Boolean, default=True, nullable=False, index=True)
    enabled_at = Column(TIMESTAMP)
    disabled_at = Column(TIMESTAMP)

    # Settings
    settings = Column(JSONB, default={})

    # Audit
    enabled_by = Column(UUID(as_uuid=True))
    disabled_by = Column(UUID(as_uuid=True))

    __table_args__ = (
        UniqueConstraint('account_id', 'playbook_id', name='uq_account_playbook'),
    )
```

### 2. Contracts

```python
# api_gateway/contracts/v1/core/playbook.py

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID

class PlaybookResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    description: Optional[str] = None
    icon: Optional[str] = None
    color: Optional[str] = None
    is_system: bool
    is_active: bool
    settings: Dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime

class AccountPlaybookResponse(BaseModel):
    playbook: PlaybookResponse
    is_enabled: bool
    enabled_at: Optional[datetime] = None
    settings: Dict[str, Any] = {}

class EnablePlaybookRequest(BaseModel):
    playbook_slug: str = Field(..., description="Playbook slug to enable")
    settings: Optional[Dict[str, Any]] = Field(default={}, description="Playbook settings")

class UpdatePlaybookSettingsRequest(BaseModel):
    settings: Dict[str, Any] = Field(..., description="Playbook settings")
```

### 3. Service Layer

```python
# core_platform/services/core/playbook_service.py

class PlaybookService:

    async def list_playbooks(
        self,
        is_active: Optional[bool] = None,
        is_system: Optional[bool] = None
    ) -> List[Dict]:
        """List all playbooks"""
        pass

    async def get_account_playbooks(
        self,
        account_id: UUID,
        is_enabled: Optional[bool] = None
    ) -> List[Dict]:
        """Get playbooks enabled for an account"""
        pass

    async def enable_playbook(
        self,
        account_id: UUID,
        playbook_slug: str,
        enabled_by: UUID,
        settings: Optional[Dict] = None
    ) -> Dict:
        """Enable a playbook for an account"""
        pass

    async def disable_playbook(
        self,
        account_id: UUID,
        playbook_slug: str,
        disabled_by: UUID
    ) -> Dict:
        """Disable a playbook for an account"""
        pass

    async def update_playbook_settings(
        self,
        account_id: UUID,
        playbook_slug: str,
        settings: Dict,
        updated_by: UUID
    ) -> Dict:
        """Update playbook settings for an account"""
        pass
```

### 4. API Routes

```python
# api_gateway/routers/core/playbook.py

@router.get("/playbooks")
async def list_playbooks(
    is_active: Optional[bool] = None,
    current_user: User = Depends(get_current_user)
):
    """List all available playbooks"""
    pass

@router.get("/accounts/{account_id}/playbooks")
async def get_account_playbooks(
    account_id: UUID,
    is_enabled: Optional[bool] = None,
    current_user: User = Depends(get_current_user)
):
    """Get playbooks for an account"""
    pass

@router.post("/accounts/{account_id}/playbooks/enable")
async def enable_playbook(
    account_id: UUID,
    request: EnablePlaybookRequest,
    current_user: User = Depends(get_current_user)
):
    """Enable a playbook for an account"""
    pass

@router.post("/accounts/{account_id}/playbooks/{playbook_slug}/disable")
async def disable_playbook(
    account_id: UUID,
    playbook_slug: str,
    current_user: User = Depends(get_current_user)
):
    """Disable a playbook"""
    pass

@router.put("/accounts/{account_id}/playbooks/{playbook_slug}/settings")
async def update_settings(
    account_id: UUID,
    playbook_slug: str,
    request: UpdatePlaybookSettingsRequest,
    current_user: User = Depends(get_current_user)
):
    """Update playbook settings"""
    pass
```

---

## 📱 Frontend Implementation

### 1. API Hooks

```typescript
// apps/admin/src/features/playbooks/api/usePlaybooks.ts

export const useFetchAccountPlaybooks = (accountId: string) => {
  return useQuery({
    queryKey: ['account-playbooks', accountId],
    queryFn: async () => {
      const response = await fetch(`/api/v1/core/accounts/${accountId}/playbooks`);
      return response.json();
    }
  });
};

export const useEnablePlaybook = () => {
  return useMutation({
    mutationFn: async ({ accountId, playbookSlug, settings }) => {
      const response = await fetch(
        `/api/v1/core/accounts/${accountId}/playbooks/enable`,
        {
          method: 'POST',
          body: JSON.stringify({ playbook_slug: playbookSlug, settings })
        }
      );
      return response.json();
    }
  });
};
```

### 2. UI Components

```typescript
// apps/admin/app/[slug]/account/playbooks/page.tsx

export default function AccountPlaybooksPage() {
  const { data: playbooks } = useFetchAccountPlaybooks(accountId);

  return (
    <IQPanelView>
      <div className="grid gap-4 grid-cols-1 md:grid-cols-2 lg:grid-cols-3">
        {playbooks?.map(pb => (
          <PlaybookCard
            key={pb.playbook.slug}
            playbook={pb.playbook}
            isEnabled={pb.is_enabled}
            onToggle={() => togglePlaybook(pb)}
          />
        ))}
      </div>
    </IQPanelView>
  );
}
```

---

## 🌱 Data Seeding

### System Playbooks

```python
# core_platform/configuration/playbook_seeds.py

SYSTEM_PLAYBOOKS = [
    {
        "name": "AI CapEx Assistant",
        "slug": "capex",
        "description": "Capital expenditure planning and approval workflows",
        "icon": "TrendingUp",
        "color": "#3b82f6",  # Blue
        "is_system": True,
        "settings": {
            "features": ["proposals", "approvals", "projects", "workflows", "knowledge", "templates"]
        }
    },
    {
        "name": "AI Field Engineer",
        "slug": "field",
        "description": "Field operations and work order management",
        "icon": "Wrench",
        "color": "#f59e0b",  # Amber
        "is_system": True,
        "settings": {
            "features": ["workflows", "knowledge", "templates"]
        }
    },
    {
        "name": "AI Governed Knowledge",
        "slug": "knowledge",
        "description": "Document management and AI-powered search",
        "icon": "BookOpen",
        "color": "#10b981",  # Green
        "is_system": True,
        "settings": {
            "features": ["upload", "search", "ask"]
        }
    },
    {
        "name": "Budget Tracker",
        "slug": "budget",
        "description": "Budget allocation and tracking",
        "icon": "PiggyBank",
        "color": "#8b5cf6",  # Purple
        "is_system": True,
        "settings": {
            "features": ["allocations"]
        }
    }
]
```

---

## 🔐 Permission Integration

### Link Permissions to Playbooks

```python
# When checking permissions, also check if playbook is enabled

async def check_permission_with_playbook(
    user_id: UUID,
    account_id: UUID,
    permission_key: str
) -> bool:
    # 1. Check if user has permission
    has_permission = await permission_service.check_permission(
        user_id, account_id, permission_key
    )

    if not has_permission:
        return False

    # 2. Extract playbook from permission key (e.g., "capex.proposals.read" -> "capex")
    playbook_slug = permission_key.split('.')[0]

    # 3. Check if playbook is enabled for account
    is_playbook_enabled = await playbook_service.is_playbook_enabled(
        account_id, playbook_slug
    )

    return is_playbook_enabled
```

---

## 📋 Migration Path

### Step 1: Create Tables
```bash
alembic revision --autogenerate -m "add_playbook_tables"
alembic upgrade head
```

### Step 2: Seed System Playbooks
```python
python -m core_platform.scripts.seed_playbooks
```

### Step 3: Enable All Playbooks for Existing Accounts
```python
# Migration script to enable all playbooks for existing accounts
python -m core_platform.scripts.migrate_enable_all_playbooks
```

### Step 4: Deploy Frontend Changes
- Update `usePlaybooks.ts` to fetch from API
- Add playbook management UI
- Update LeftNav to respect enabled playbooks

---

## 🎨 UI/UX Enhancements

### Playbook Management Page
- Grid of playbook cards
- Toggle enable/disable
- Configure playbook settings
- View playbook details

### Account Landing Page
- Show only enabled playbooks
- "Add Playbook" button for admins
- Playbook marketplace preview

### LeftNav
- Only show enabled playbooks
- Hide disabled playbooks

---

## 🚀 Rollout Strategy

### Phase 1: Backend (1 week)
1. Create entities and migrations
2. Implement services
3. Build API routes
4. Seed system playbooks
5. Enable all playbooks for existing accounts

### Phase 2: Frontend (1 week)
1. Create API hooks
2. Update `usePlaybooks.ts`
3. Build playbook management UI
4. Update LeftNav filtering
5. Add playbook settings

### Phase 3: Testing (3 days)
1. Unit tests
2. Integration tests
3. E2E tests
4. Manual testing

### Phase 4: Deployment (1 day)
1. Database migration
2. Backend deployment
3. Frontend deployment
4. Smoke tests

---

## ✅ Success Criteria

- [ ] Playbook entity created
- [ ] Account-Playbook association works
- [ ] API endpoints functional
- [ ] UI can enable/disable playbooks
- [ ] LeftNav respects enabled playbooks
- [ ] Permissions check playbook enablement
- [ ] All tests passing
- [ ] Documentation complete

---

## 🔮 Future Enhancements

1. **Playbook Marketplace**
   - Browse available playbooks
   - Install custom playbooks
   - Pricing tiers

2. **Custom Playbooks**
   - Create your own playbooks
   - Define custom permissions
   - Share with community

3. **Workspace-Level Control**
   - Enable playbooks per workspace
   - Different settings per workspace

4. **Playbook Analytics**
   - Usage metrics
   - ROI tracking
   - Adoption rates

---

## 📝 Notes

- This is a **future enhancement** - not part of current RBAC delivery
- Current RBAC works perfectly without playbook backend
- permissions.json already provides playbook structure
- Add this when building marketplace or need per-account control
- Estimated effort: **2-3 weeks** full implementation

---

**Last Updated:** October 19, 2025
**Status:** Planning / Not Started
**Priority:** Medium (after RBAC delivery)

