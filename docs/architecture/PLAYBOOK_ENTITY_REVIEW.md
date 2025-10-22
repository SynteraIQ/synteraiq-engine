# Playbook Entity Design Review

**Date:** 2025-01-22
**Purpose:** Review and finalize Playbook entity design before implementation

---

## 🎯 Core Requirements

### What is a Playbook?
A playbook is a **business use case** with associated configuration:
- CapEx Management (pre-built)
- Budget Tracking (pre-built)
- PO Tracker (custom)
- UCR System (custom)

### Key Requirements
1. ✅ Support account-level (shared) and workspace-level (specific) playbooks
2. ✅ Link to playbook templates (for pre-built playbooks)
3. ✅ Store configuration (AI agent, workflows, forms, etc.)
4. ✅ Enable/disable playbooks
5. ✅ Track who created/modified
6. ✅ Support domain organization (finance, hr, operations)

---

## 🏗️ Design Options

## Option 1: Minimal Entity (Storage-Focused)

**Use Case:** Just need to organize documents by playbook

```python
class Playbook(BaseEntity):
    """Minimal playbook for document organization"""
    __tablename__ = "playbooks"

    # Ownership
    account_id: UUID
    workspace_id: Optional[UUID]  # NULL = account-level

    # Identity
    name: str                     # "Capital Expenditure Management"
    slug: str                     # "capex" (used in storage paths)
    domain: str                   # "finance", "hr", "operations"

    # Status
    status: str                   # "active", "archived"

    # Simple configuration
    settings: JSONB               # Flexible JSON blob

    # Audit
    created_by: UUID
    created_at: datetime
    updated_at: datetime

    # Constraints
    UNIQUE(account_id, workspace_id, slug)
```

**Pros:**
- ✅ Simple, easy to understand
- ✅ Gets us started quickly
- ✅ JSONB allows flexibility later

**Cons:**
- ❌ No template concept
- ❌ No distinction between pre-built vs custom
- ❌ All configuration in unstructured JSONB
- ❌ Hard to query specific features

---

## Option 2: Full-Featured Entity (Platform-Ready)

**Use Case:** Complete playbook system with templates, AI agents, workflows

```python
class Playbook(BaseEntity):
    """Full-featured playbook for enterprise platform"""
    __tablename__ = "playbooks"

    # Ownership
    account_id: UUID
    workspace_id: Optional[UUID]  # NULL = account-level
    department_id: Optional[UUID]  # Which department owns this

    # Identity
    name: str                      # "CapEx Management"
    slug: str                      # "capex"
    domain: str                    # "finance", "hr", "operations"
    description: Optional[str]     # User-friendly description

    # Visual Identity
    icon: Optional[str]            # "DollarSign", "TrendingUp"
    color: Optional[str]           # "#3b82f6" (hex color)

    # Template & Type
    created_from_template: Optional[str]  # "capex-template", null for custom
    playbook_type: str             # "pre_built", "custom", "ai_generated"

    # Status
    status: str                    # "active", "draft", "archived", "disabled"
    priority: Optional[int]        # Display order

    # Configuration (Structured)
    ai_agent_config: JSONB         # AI agent settings
    workflow_config: JSONB         # Workflow definitions
    form_config: JSONB             # Form templates
    connector_config: JSONB        # Integration settings
    analytics_config: JSONB        # Dashboard configs

    # General Settings
    settings: JSONB                # Additional settings

    # Audit
    created_by: UUID
    updated_by: Optional[UUID]
    created_at: datetime
    updated_at: datetime

    # Constraints
    UNIQUE(account_id, workspace_id, slug)
```

**Pros:**
- ✅ Complete solution from day one
- ✅ Clear separation of concerns (AI, workflows, forms)
- ✅ Template tracking built-in
- ✅ Rich metadata for UI (icon, color)
- ✅ Department ownership

**Cons:**
- ❌ More complex upfront
- ❌ Many nullable fields initially
- ❌ Need to understand all config types now

---

## Option 3: Hybrid Entity (Recommended)

**Use Case:** Start simple, but structured for growth

```python
class Playbook(BaseEntity):
    """Playbook - business use case with configuration"""
    __tablename__ = "playbooks"

    # ============================================
    # CORE FIELDS (Always required)
    # ============================================

    # Ownership
    account_id: UUID = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True)
    workspace_id: Optional[UUID] = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=True, index=True)

    # Identity
    name: str = Column(String(255), nullable=False)
    slug: str = Column(String(100), nullable=False, index=True)
    domain: str = Column(String(50), nullable=False, index=True)  # "finance", "hr", "operations"

    # Status
    status: str = Column(String(20), nullable=False, default="active", index=True)  # "active", "draft", "archived"

    # ============================================
    # METADATA (Optional, for rich UI)
    # ============================================

    description: Optional[str] = Column(Text, nullable=True)
    icon: Optional[str] = Column(String(50), nullable=True)  # "DollarSign"
    color: Optional[str] = Column(String(7), nullable=True)  # "#3b82f6"

    # ============================================
    # TEMPLATE & TYPE (For marketplace future)
    # ============================================

    created_from_template: Optional[str] = Column(String(100), nullable=True)  # "capex-template"
    playbook_type: str = Column(String(20), nullable=False, default="custom")  # "pre_built", "custom"

    # ============================================
    # CONFIGURATION (Single JSONB for flexibility)
    # ============================================

    configuration: JSONB = Column(JSONB, nullable=False, default={})
    """
    Configuration structure:
    {
        "ai_agent": {
            "enabled": true,
            "model": "gpt-4",
            "instructions": "...",
            "temperature": 0.7
        },
        "workflows": {
            "approval_chain": {...},
            "custom_workflows": [...]
        },
        "forms": {
            "enabled_forms": ["proposal", "aop"],
            "custom_forms": [...]
        },
        "connectors": {
            "email": {...},
            "slack": {...}
        },
        "analytics": {
            "dashboards": [...]
        },
        "features": ["aop", "proposals", "approvals"]
    }
    """

    # ============================================
    # ADDITIONAL SETTINGS (Catch-all)
    # ============================================

    settings: JSONB = Column(JSONB, nullable=False, default={})
    """
    General settings that don't fit in configuration:
    {
        "display_order": 1,
        "show_in_menu": true,
        "department_id": "uuid",
        "tags": ["finance", "capex"],
        "permissions": {...}
    }
    """

    # ============================================
    # AUDIT FIELDS
    # ============================================

    created_by: UUID = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    updated_by: Optional[UUID] = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at: datetime = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: datetime = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # ============================================
    # RELATIONSHIPS
    # ============================================

    account = relationship("Account", foreign_keys=[account_id])
    workspace = relationship("Workspace", foreign_keys=[workspace_id])
    components = relationship("PlaybookComponent", back_populates="playbook", cascade="all, delete-orphan")
    documents = relationship("KnowledgeItem", back_populates="playbook")

    # ============================================
    # CONSTRAINTS
    # ============================================

    __table_args__ = (
        UniqueConstraint('account_id', 'workspace_id', 'slug', name='uq_playbook_account_workspace_slug'),
        Index('idx_playbook_account_workspace', 'account_id', 'workspace_id'),
        Index('idx_playbook_domain_status', 'domain', 'status'),
    )
```

**Pros:**
- ✅ Balance of simplicity and structure
- ✅ Single `configuration` JSONB (not multiple)
- ✅ Clear separation: metadata, template, config, settings
- ✅ Can start minimal, add to config over time
- ✅ Queryable key fields (status, domain, slug)
- ✅ Flexible JSONB for features we don't know yet

**Cons:**
- ⚠️ Need to document configuration structure
- ⚠️ JSONB queries are slower than columns (but indexed)

---

## 🔍 Key Design Questions

### Q1: Single JSONB vs Multiple JSONB columns?

**Option A: Multiple JSONB columns**
```python
ai_agent_config: JSONB
workflow_config: JSONB
form_config: JSONB
connector_config: JSONB
```

**Pros:**
- Clear separation
- Easier to understand what goes where

**Cons:**
- More columns
- Harder to add new config types
- Empty columns if feature not used

**Option B: Single configuration JSONB** (Recommended)
```python
configuration: JSONB  # Contains ai_agent, workflows, forms, etc.
```

**Pros:**
- Flexible
- Easy to add new config sections
- No empty columns

**Cons:**
- Need documentation of structure
- Less explicit

**Recommendation: Single `configuration` JSONB** ✅
- More flexible for future
- Can document structure in code comments
- Easier to extend

---

### Q2: Template as String or FK?

**Option A: String reference**
```python
created_from_template: Optional[str]  # "capex-template"
```

**Pros:**
- Simple
- No extra table needed now
- Can add templates table later

**Cons:**
- No referential integrity
- Can't query template details

**Option B: FK to templates table**
```python
template_id: Optional[UUID]  # FK to playbook_templates
```

**Pros:**
- Referential integrity
- Can query template details
- Future-proof for marketplace

**Cons:**
- Need templates table now
- More complexity upfront

**Recommendation: String reference for now** ✅
- Start simple with "capex-template", "budget-template"
- Add templates table in Phase 3 (custom playbooks)
- Can migrate data later

---

### Q3: Department FK or in Settings?

**Option A: Direct column**
```python
department_id: Optional[UUID]  # FK to departments
```

**Pros:**
- Queryable
- Indexed
- Clear ownership

**Cons:**
- Another FK
- Not all playbooks need department

**Option B: In settings JSONB**
```python
settings: {"department_id": "uuid"}
```

**Pros:**
- Flexible
- Optional without column

**Cons:**
- Harder to query by department

**Recommendation: In settings JSONB** ✅
- Not all playbooks have department
- Can add column later if needed
- Keeps core entity simple

---

### Q4: Status Values?

**Proposed:**
- `"active"` - Playbook is live and usable
- `"draft"` - Being configured, not live yet
- `"archived"` - No longer active, but data preserved
- `"disabled"` - Temporarily disabled

**Better Alternative:**
- `"active"` - Live and usable
- `"inactive"` - Not live (covers draft, disabled)
- `"archived"` - Historical record

**Recommendation: Keep it simple** ✅
```python
status: str  # "active", "inactive", "archived"
```

---

### Q5: Icon and Color - Necessary Now?

**For CapEx/Budget:**
- Not critical for MVP
- Can be NULL
- Add later when building UI

**For Future (Custom Playbooks):**
- Important for marketplace
- Visual identity matters

**Recommendation: Include but nullable** ✅
```python
icon: Optional[str]
color: Optional[str]
```
- Add columns now (easier than migration later)
- Leave NULL for now
- Fill in during UI development

---

## 📋 Recommended Entity (Final)

```python
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, UniqueConstraint, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
from typing import Optional

from core_platform.entities.base import BaseEntity


class Playbook(BaseEntity):
    """
    Playbook - A business use case with configuration.

    Examples:
    - CapEx Management (pre-built, account-level)
    - Budget Tracking (pre-built, account-level)
    - PO Tracker (custom, workspace-level)
    - UCR System (custom, workspace-level)

    Ownership Levels:
    - Account-level: workspace_id = NULL (shared across workspaces)
    - Workspace-level: workspace_id = UUID (specific to one workspace)
    """
    __tablename__ = "playbooks"

    # ============================================
    # OWNERSHIP
    # ============================================
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True)

    # ============================================
    # IDENTITY
    # ============================================
    name = Column(String(255), nullable=False)
    slug = Column(String(100), nullable=False, index=True)
    domain = Column(String(50), nullable=False, index=True)
    description = Column(Text, nullable=True)

    # ============================================
    # VISUAL (For UI)
    # ============================================
    icon = Column(String(50), nullable=True)
    color = Column(String(7), nullable=True)

    # ============================================
    # TEMPLATE & TYPE
    # ============================================
    created_from_template = Column(String(100), nullable=True)
    playbook_type = Column(String(20), nullable=False, default="custom")

    # ============================================
    # STATUS
    # ============================================
    status = Column(String(20), nullable=False, default="active", index=True)

    # ============================================
    # CONFIGURATION
    # ============================================
    configuration = Column(JSONB, nullable=False, server_default='{}')
    """
    Configuration structure:
    {
        "ai_agent": {
            "enabled": true,
            "model": "gpt-4",
            "instructions": "You are a CapEx assistant...",
            "temperature": 0.7,
            "tools": ["search", "calculator"]
        },
        "workflows": {
            "enabled": true,
            "approval_chain": {...},
            "custom_workflows": [...]
        },
        "forms": {
            "enabled_forms": ["proposal", "aop"],
            "custom_forms": [...]
        },
        "connectors": {
            "email": {"enabled": true, "config": {...}},
            "slack": {"enabled": false, "config": {...}}
        },
        "analytics": {
            "dashboards": ["overview", "trends"],
            "custom_reports": [...]
        },
        "features": ["aop", "proposals", "approvals", "analytics"]
    }
    """

    settings = Column(JSONB, nullable=False, server_default='{}')
    """
    General settings:
    {
        "department_id": "uuid",
        "display_order": 1,
        "show_in_menu": true,
        "tags": ["finance", "capex"],
        "permissions": {...},
        "metadata": {...}
    }
    """

    # ============================================
    # AUDIT
    # ============================================
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    updated_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # ============================================
    # RELATIONSHIPS
    # ============================================
    account = relationship("Account", foreign_keys=[account_id])
    workspace = relationship("Workspace", foreign_keys=[workspace_id])
    components = relationship("PlaybookComponent", back_populates="playbook", cascade="all, delete-orphan")
    documents = relationship("KnowledgeItem", back_populates="playbook")
    creator = relationship("User", foreign_keys=[created_by])
    updater = relationship("User", foreign_keys=[updated_by])

    # ============================================
    # CONSTRAINTS & INDEXES
    # ============================================
    __table_args__ = (
        UniqueConstraint('account_id', 'workspace_id', 'slug', name='uq_playbook_account_workspace_slug'),
        Index('idx_playbook_account_workspace', 'account_id', 'workspace_id'),
        Index('idx_playbook_domain_status', 'domain', 'status'),
        Index('idx_playbook_type', 'playbook_type'),
    )

    def __repr__(self):
        level = "account" if self.workspace_id is None else "workspace"
        return f"<Playbook(id={self.id}, name={self.name}, slug={self.slug}, level={level})>"

    @property
    def is_account_level(self) -> bool:
        """Check if playbook is account-level (shared)"""
        return self.workspace_id is None

    @property
    def is_workspace_level(self) -> bool:
        """Check if playbook is workspace-specific"""
        return self.workspace_id is not None

    @property
    def is_active(self) -> bool:
        """Check if playbook is active"""
        return self.status == "active"
```

---

## ✅ Validation Examples

### Example 1: Account-level CapEx Playbook
```python
capex = Playbook(
    account_id=gmr_account.id,
    workspace_id=None,  # Account-level
    name="Capital Expenditure Management",
    slug="capex",
    domain="finance",
    description="Complete CapEx planning and approval",
    icon="DollarSign",
    color="#3b82f6",
    created_from_template="capex-template",
    playbook_type="pre_built",
    status="active",
    configuration={
        "features": ["aop", "proposals", "approvals", "analytics"],
        "ai_agent": {
            "enabled": True,
            "model": "gpt-4",
            "instructions": "You are a CapEx assistant..."
        }
    },
    settings={
        "display_order": 1,
        "show_in_menu": True
    },
    created_by=admin_user.id
)
```

### Example 2: Workspace-level PO Tracker
```python
po_tracker = Playbook(
    account_id=gmr_account.id,
    workspace_id=pc_workspace.id,  # P&C workspace
    name="PO Tracker with Alerts",
    slug="po-tracker",
    domain="procurement",
    description="Track purchase orders and send expiry alerts",
    icon="FileText",
    color="#f59e0b",
    created_from_template=None,  # Custom
    playbook_type="custom",
    status="active",
    configuration={
        "features": ["upload", "alerts", "analytics"],
        "ai_agent": {
            "enabled": True,
            "model": "gpt-4",
            "instructions": "You are a PO tracking assistant..."
        },
        "connectors": {
            "email": {"enabled": True, "alert_days": [7, 3, 1]}
        }
    },
    settings={
        "department_id": pc_department.id,
        "display_order": 2
    },
    created_by=user.id
)
```

---

## 🎯 Recommendation

**Use Option 3: Hybrid Entity** ✅

**Why:**
1. ✅ Balanced - not too simple, not too complex
2. ✅ Flexible - JSONB allows growth
3. ✅ Queryable - key fields as columns
4. ✅ Future-proof - can add features without schema changes
5. ✅ Clean - clear separation of concerns

**What's in columns:**
- Core identity (name, slug, domain)
- Ownership (account_id, workspace_id)
- Status (status, type)
- Metadata for UI (icon, color)

**What's in JSONB:**
- All feature configuration
- Settings that vary by playbook
- Anything we might add later

---

## 📝 Next Steps

1. **Approve this design**
2. **Create PR #1 with this entity**
3. **Write comprehensive tests**
4. **Create seed data for CapEx**

**Ready to implement?**
