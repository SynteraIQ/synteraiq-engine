# Playbook System - Implementation Plan (Small PRs)

**Date:** 2025-01-22
**Status:** APPROVED FOR IMPLEMENTATION
**Goal:** Build playbook system with CapEx as the first complete playbook

---

## 🎯 Overall Strategy

### What We're Building
1. **Playbook Infrastructure** - Core system for managing playbooks
2. **Storage Architecture** - Semantic document storage
3. **Complete CapEx Playbook** - First fully functional playbook
4. **Foundation for 12+ Custom Use Cases** - Enable future playbooks

### Timeline
- **Phase 1 (Foundation):** 2-3 weeks (PRs 1-8)
- **Phase 2 (CapEx Completion):** 4-6 weeks (PRs 9-20)
- **Phase 3 (Custom Playbooks):** 4+ weeks (PRs 21+)

### Approach
- ✅ Small, focused PRs (1-2 days each)
- ✅ Each PR is deployable
- ✅ Backwards compatible
- ✅ Test-driven
- ✅ No big-bang releases

---

## 📊 PR Breakdown

## PHASE 1: FOUNDATION (Weeks 1-3)

### PR #1: Playbook Core Entities
**Goal:** Create basic playbook tables
**Time:** 1 day
**Files:**
- `core_platform/entities/playbook/playbook.py`
- `alembic/versions/xxx_create_playbooks.py`

**Schema:**
```python
class Playbook(BaseEntity):
    """Playbook instance for a workspace"""
    __tablename__ = "playbooks"

    # Ownership
    account_id: UUID
    workspace_id: Optional[UUID]  # NULL = account-level

    # Identity
    name: str                     # "CapEx Management"
    slug: str                     # "capex"
    domain: str                   # "finance"

    # Template
    created_from_template: Optional[str]  # "capex-template"

    # Status
    status: str                   # "active", "draft", "archived"

    # Configuration
    settings: JSONB

    # Constraints
    UNIQUE(account_id, workspace_id, slug)
```

**Testing:**
- Create playbook
- Query by slug
- Test unique constraint
- Migration up/down

**Review Focus:**
- Schema correct?
- Indexes appropriate?
- Supports account + workspace level?

---

### PR #2: Playbook Components Entity
**Goal:** Create components within playbooks
**Time:** 1 day
**Files:**
- `core_platform/entities/playbook/playbook_component.py`
- `alembic/versions/xxx_create_playbook_components.py`

**Schema:**
```python
class PlaybookComponent(BaseEntity):
    """Component within a playbook (e.g., AOP, Proposals)"""
    __tablename__ = "playbook_components"

    # Parent
    playbook_id: UUID  # FK to playbooks

    # Identity
    name: str          # "Annual Operating Plan"
    slug: str          # "aop"
    type: str          # "document_upload", "workflow", "form", "ai_agent"

    # Status
    status: str        # "active", "disabled"

    # Configuration
    configuration: JSONB

    # Constraints
    UNIQUE(playbook_id, slug)
```

**Testing:**
- Create components for playbook
- Query components by playbook
- Test cascade delete
- Migration up/down

**Review Focus:**
- Relationship to playbook correct?
- Component types extensible?

---

### PR #3: Playbook Repositories
**Goal:** Data access layer
**Time:** 1 day
**Files:**
- `core_platform/repositories/playbook/playbook_repository.py`
- `core_platform/repositories/playbook/playbook_component_repository.py`
- `tests/unit/repositories/test_playbook_repository.py`

**Key Methods:**
```python
class PlaybookRepository:
    async def get_by_slug(
        account_id: UUID,
        slug: str,
        workspace_id: Optional[UUID] = None
    ) -> Optional[Playbook]

    async def list_available_for_workspace(
        account_id: UUID,
        workspace_id: UUID
    ) -> List[Playbook]  # Returns workspace + account-level

    async def create(playbook: Playbook) -> Playbook
    async def update(playbook: Playbook) -> Playbook
    async def delete(playbook_id: UUID) -> bool

class PlaybookComponentRepository:
    async def get_by_slug(
        playbook_id: UUID,
        slug: str
    ) -> Optional[PlaybookComponent]

    async def list_by_playbook(
        playbook_id: UUID
    ) -> List[PlaybookComponent]
```

**Testing:**
- Unit tests for all methods
- Test workspace-level preference logic
- Test cascade behaviors

---

### PR #4: Extend KnowledgeItem for Playbooks
**Goal:** Link documents to playbooks
**Time:** 1 day
**Files:**
- `core_platform/entities/knowledge/knowledge_item.py`
- `alembic/versions/xxx_extend_knowledge_items_playbook.py`

**Changes:**
```python
class KnowledgeItem(BaseEntity):
    # ... existing fields ...

    # NEW: Playbook context (all nullable)
    playbook_id: Optional[UUID]          # FK to playbooks
    component_id: Optional[UUID]         # FK to playbook_components
    document_type: Optional[str]         # "aop-upload", "proposal-attachment"

    # Entity linking (for operational documents)
    related_entity_type: Optional[str]   # "aop_upload_history"
    related_entity_id: Optional[UUID]
```

**Testing:**
- Migration up/down
- Create knowledge item with playbook context
- Create knowledge item without playbook (existing flow)
- Query by playbook_id
- Query by component_id

**Review Focus:**
- Backwards compatible?
- Indexes added?
- Nullable constraints correct?

---

### PR #5: Storage Path Generation (S3)
**Goal:** Generate semantic paths for playbook documents
**Time:** 1-2 days
**Files:**
- `core_platform/services/iq_framework/components/storage/base_storage.py`
- `core_platform/services/iq_framework/components/storage/s3_storage.py`
- `tests/unit/services/storage/test_playbook_paths.py`

**Implementation:**
```python
class S3Storage(BaseStorage):
    def generate_playbook_path(
        self,
        account: Account,
        playbook: Playbook,
        document_type: str,
        filename: str,
        workspace: Optional[Workspace] = None
    ) -> str:
        """
        Account-level:
          gmr-airports/finance/capex/documents/aop-upload/20250122_file.xlsx

        Workspace-level:
          gmr-airports/bangalore-ops/finance/capex/documents/aop-upload/20250122_file.xlsx
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_filename = sanitize_filename(filename)

        parts = [account.slug]
        if workspace:
            parts.append(workspace.slug)

        parts.extend([
            playbook.domain,
            playbook.slug,
            "documents",
            document_type,
            f"{timestamp}_{safe_filename}"
        ])

        return "/".join(parts)
```

**Testing:**
- Generate path for account-level playbook
- Generate path for workspace-level playbook
- Generate path without playbook (existing behavior)
- Test filename sanitization
- Test timestamp format

---

### PR #6: KnowledgeIQ Playbook Integration
**Goal:** Allow document ingestion with playbook context
**Time:** 1-2 days
**Files:**
- `core_platform/services/knowledge/knowledge_iq.py`
- `tests/integration/services/test_knowledge_iq_playbook.py`

**Changes:**
```python
async def ingest_document(
    self,
    file: UploadFile,
    workspace_id: UUID,
    title: str,
    owner_id: UUID,
    # NEW parameters:
    playbook_id: Optional[UUID] = None,
    component_id: Optional[UUID] = None,
    document_type: Optional[str] = None,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[UUID] = None,
    **kwargs
) -> KnowledgeItem:
    """
    Ingest document with optional playbook context.

    If playbook_id provided:
    - Store in playbook-based path
    - Link to component
    - Set document type

    If playbook_id is None:
    - Use existing knowledge path (backwards compatible)
    """
    pass
```

**Testing:**
- Ingest with playbook context → playbook path
- Ingest without playbook → existing path
- Verify KnowledgeItem fields set correctly
- Test S3 upload to correct path
- Test error handling

---

### PR #7: Seed CapEx Playbook
**Goal:** Create CapEx playbook for all accounts
**Time:** 1 day
**Files:**
- `alembic/versions/xxx_seed_capex_playbook.py`
- `core_platform/configuration/playbook_seeds.py`

**Seeding:**
```python
# For each account, create account-level CapEx playbook
for account in accounts:
    capex_playbook = Playbook(
        account_id=account.id,
        workspace_id=None,  # Account-level
        name="Capital Expenditure Management",
        slug="capex",
        domain="finance",
        status="active",
        settings={
            "description": "Complete CapEx planning and approval",
            "features": ["aop", "proposals", "approvals", "analytics"]
        }
    )

    # Create components
    components = [
        PlaybookComponent(
            playbook_id=capex_playbook.id,
            name="Annual Operating Plan",
            slug="aop",
            type="document_upload",
            status="active"
        ),
        PlaybookComponent(
            playbook_id=capex_playbook.id,
            name="Proposals",
            slug="proposals",
            type="workflow",
            status="active"
        ),
        PlaybookComponent(
            playbook_id=capex_playbook.id,
            name="Approvals",
            slug="approvals",
            type="workflow",
            status="active"
        )
    ]
```

**Testing:**
- Run seed in dev environment
- Verify playbook created for each account
- Verify workspace_id is NULL
- Verify components created
- Idempotent (can run multiple times)

---

### PR #8: Link AOPUploadHistory to KnowledgeItem
**Goal:** Connect AOP uploads to stored documents
**Time:** 1 day
**Files:**
- `core_platform/entities/finance/capex/aop_upload_history.py`
- `alembic/versions/xxx_link_aop_to_knowledge.py`

**Changes:**
```python
class AOPUploadHistory(BaseEntity):
    # ... existing fields ...

    # NEW: Link to stored document
    knowledge_item_id: Optional[UUID]  # FK to kb_items (nullable for now)

    # Relationship
    knowledge_item: Optional[KnowledgeItem]
```

**Testing:**
- Migration up/down
- Create AOPUploadHistory with knowledge_item_id
- Create AOPUploadHistory without (existing flow)
- Query with relationship loaded
- Verify nullable FK works

---

## PHASE 2: CAPEX COMPLETION (Weeks 4-9)

### PR #9: AOP Upload Service Integration
**Goal:** Store AOP files via KnowledgeIQ
**Time:** 2 days
**Files:**
- `core_platform/services/finance/capex/aop_upload_service.py`
- `tests/integration/services/test_aop_upload_with_storage.py`

**Implementation:**
```python
async def upload_aop(
    self,
    file: UploadFile,
    filename: str,
    account_id: UUID,
    workspace_id: UUID,
    user_id: UUID,
    fiscal_year: int
):
    # 1. Get CapEx playbook (workspace-specific or account-level)
    capex_playbook = await self._get_capex_playbook(account_id, workspace_id)
    aop_component = await self._get_component(capex_playbook.id, "aop")

    # 2. Store document via KnowledgeIQ
    knowledge_item = await self.knowledge_iq.ingest_document(
        file=file,
        workspace_id=workspace_id,
        playbook_id=capex_playbook.id,
        component_id=aop_component.id,
        document_type="aop-upload",
        title=f"AOP Upload - {filename}",
        owner_id=user_id,
        attributes={
            "fiscal_year": fiscal_year,
            "component": "aop"
        }
    )

    # 3. Parse and create projects (existing logic)
    rows = await self._parse_file_content(file, filename)
    projects = await self._create_projects(rows, workspace_id)

    # 4. Create upload history with link
    upload_history = AOPUploadHistory(
        knowledge_item_id=knowledge_item.id,  # NEW: Link to stored file
        workspace_id=workspace_id,
        filename=filename,
        original_filename=filename,
        file_size=len(file.file.read()),
        projects_created=len(projects),
        uploaded_by=user_id,
        uploaded_at=datetime.utcnow(),
        status="SUCCESS"
    )

    return upload_history
```

**Testing:**
- Upload AOP file → Creates knowledge item ✓
- Upload AOP file → Stored in semantic path ✓
- Upload AOP file → Links to upload history ✓
- Upload AOP file → Creates projects ✓
- Error handling (invalid file, parse errors)
- Verify backwards compatibility

**Review Focus:**
- Transaction boundaries correct?
- Error handling comprehensive?
- No data loss on failures?

---

### PR #10: AOP Download Endpoint
**Goal:** Download AOP files from knowledge system
**Time:** 1 day
**Files:**
- `api_gateway/routers/finance/capex/aop.py`
- `tests/integration/api/test_aop_download.py`

**Implementation:**
```python
@router.get("/aop/uploads/{upload_id}/download")
async def download_aop_file(
    upload_id: UUID,
    current_user: User = Depends(get_current_active_user)
):
    # 1. Get upload history
    upload = await aop_upload_service.get_upload_by_id(upload_id)

    if not upload:
        raise HTTPException(404, "Upload not found")

    # 2. Check permissions
    await check_permission(
        current_user.id,
        upload.workspace_id,
        "finance.capex.aop.read"
    )

    # 3. Get knowledge item
    if not upload.knowledge_item_id:
        raise HTTPException(404, "File not found")

    knowledge_item = await knowledge_iq.get_item_by_id(upload.knowledge_item_id)

    # 4. Download file
    file_content = await knowledge_iq.download_file(knowledge_item.id)

    return Response(
        content=file_content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename={upload.original_filename}"
        }
    )
```

**Testing:**
- Download AOP file by upload_id
- Verify file content matches uploaded
- Test permission enforcement
- Test file not found errors
- Test missing knowledge_item_id

---

### PR #11: Playbook Service Layer
**Goal:** Business logic for playbook management
**Time:** 2 days
**Files:**
- `core_platform/services/playbook/playbook_service.py`
- `tests/unit/services/test_playbook_service.py`

**Methods:**
```python
class PlaybookService:
    async def get_available_playbooks(
        account_id: UUID,
        workspace_id: UUID
    ) -> List[Playbook]:
        """Get playbooks available to a workspace (workspace + account-level)"""

    async def get_playbook_by_slug(
        account_id: UUID,
        workspace_id: UUID,
        slug: str
    ) -> Optional[Playbook]:
        """Get playbook with workspace-specific preference"""

    async def get_playbook_components(
        playbook_id: UUID
    ) -> List[PlaybookComponent]:
        """Get all components for a playbook"""

    async def get_component_by_slug(
        playbook_id: UUID,
        slug: str
    ) -> Optional[PlaybookComponent]:
        """Get specific component"""

    async def create_playbook(
        account_id: UUID,
        workspace_id: Optional[UUID],
        name: str,
        slug: str,
        domain: str,
        created_by: UUID
    ) -> Playbook:
        """Create new playbook"""

    async def update_playbook_settings(
        playbook_id: UUID,
        settings: Dict[str, Any]
    ) -> Playbook:
        """Update playbook settings"""
```

**Testing:**
- Test all service methods
- Test workspace-level preference logic
- Test error handling
- Test permission checks

---

### PR #12: Playbook API Contracts
**Goal:** API request/response models
**Time:** 1 day
**Files:**
- `api_gateway/contracts/v1/playbook/playbook.py`

**Contracts:**
```python
class PlaybookResponse(BaseModel):
    id: UUID
    account_id: UUID
    workspace_id: Optional[UUID]
    name: str
    slug: str
    domain: str
    status: str
    settings: Dict[str, Any]
    created_at: datetime
    updated_at: datetime

class PlaybookComponentResponse(BaseModel):
    id: UUID
    playbook_id: UUID
    name: str
    slug: str
    type: str
    status: str
    configuration: Dict[str, Any]

class PlaybookListResponse(BaseModel):
    playbooks: List[PlaybookResponse]
    total: int

class CreatePlaybookRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., pattern="^[a-z0-9-]+$")
    domain: str
    workspace_id: Optional[UUID] = None
    settings: Dict[str, Any] = {}

class UpdatePlaybookSettingsRequest(BaseModel):
    settings: Dict[str, Any]
```

---

### PR #13: Playbook API Endpoints
**Goal:** REST API for playbook management
**Time:** 2 days
**Files:**
- `api_gateway/routers/core/playbook.py`
- `tests/integration/api/test_playbook_api.py`

**Endpoints:**
```python
# List playbooks for workspace
GET /api/v1/playbooks?workspace_id={workspace_id}

# Get specific playbook
GET /api/v1/playbooks/{playbook_id}

# Get playbook components
GET /api/v1/playbooks/{playbook_id}/components

# Create playbook (admin only)
POST /api/v1/playbooks

# Update playbook settings
PUT /api/v1/playbooks/{playbook_id}/settings

# Delete playbook
DELETE /api/v1/playbooks/{playbook_id}
```

**Testing:**
- Test all endpoints
- Test permission enforcement
- Test validation
- Test error cases

---

### PR #14: Add playbook_id to CapEx Entities
**Goal:** Link existing CapEx data to playbooks
**Time:** 1 day
**Files:**
- `core_platform/entities/finance/capex/capex_proposal.py`
- `core_platform/entities/finance/capex/capex_project.py`
- `alembic/versions/xxx_add_playbook_to_capex.py`

**Changes:**
```python
class CapExProposal(BaseEntity):
    # ... existing fields ...

    # NEW: Link to playbook
    playbook_id: Optional[UUID]  # FK to playbooks (nullable for migration)

class CapExProject(BaseEntity):
    # ... existing fields ...

    # NEW: Link to playbook
    playbook_id: Optional[UUID]
```

**Migration:**
```sql
-- Add columns
ALTER TABLE capex_proposals ADD COLUMN playbook_id UUID REFERENCES playbooks(id);
ALTER TABLE capex_projects ADD COLUMN playbook_id UUID REFERENCES playbooks(id);

-- Backfill existing data to CapEx playbook
UPDATE capex_proposals p SET playbook_id = (
    SELECT id FROM playbooks pb
    WHERE pb.account_id = p.account_id
    AND pb.slug = 'capex'
    AND pb.workspace_id IS NULL
    LIMIT 1
);

-- Add indexes
CREATE INDEX idx_capex_proposals_playbook ON capex_proposals(playbook_id);
CREATE INDEX idx_capex_projects_playbook ON capex_projects(playbook_id);
```

**Testing:**
- Migration up/down
- Verify backfill works
- Create new proposals with playbook_id
- Query by playbook_id

---

### PR #15: Update CapEx Services for Playbooks
**Goal:** CapEx services use playbook context
**Time:** 2 days
**Files:**
- `core_platform/services/finance/capex/proposal_service.py`
- `core_platform/services/finance/capex/project_service.py`

**Changes:**
```python
async def create_proposal(
    self,
    workspace_id: UUID,
    account_id: UUID,
    title: str,
    # ... other fields ...
):
    # Get CapEx playbook
    capex_playbook = await self.playbook_service.get_playbook_by_slug(
        account_id=account_id,
        workspace_id=workspace_id,
        slug="capex"
    )

    if not capex_playbook:
        raise ValueError("CapEx playbook not found")

    # Create proposal with playbook context
    proposal = CapExProposal(
        playbook_id=capex_playbook.id,
        workspace_id=workspace_id,
        title=title,
        # ...
    )

    return await self.proposal_repo.create(proposal)
```

**Testing:**
- Create proposal → Has playbook_id
- List proposals by playbook
- Verify existing proposals still work
- Test error handling

---

### PR #16: Proposal Attachments Storage
**Goal:** Store proposal attachments via KnowledgeIQ
**Time:** 2 days
**Files:**
- `core_platform/services/finance/capex/attachment_service.py`
- `api_gateway/routers/finance/capex/proposal.py`

**Implementation:**
```python
async def attach_document(
    self,
    proposal_id: UUID,
    file: UploadFile,
    filename: str,
    document_category: str,
    uploaded_by: UUID
):
    # Get proposal and playbook
    proposal = await self.proposal_repo.get_by_id(proposal_id)
    playbook = await self.playbook_service.get_by_id(proposal.playbook_id)
    component = await self.playbook_service.get_component_by_slug(
        playbook.id, "proposals"
    )

    # Store via KnowledgeIQ
    knowledge_item = await self.knowledge_iq.ingest_document(
        file=file,
        workspace_id=proposal.workspace_id,
        playbook_id=playbook.id,
        component_id=component.id,
        document_type="proposal-attachment",
        related_entity_type="capex_proposal",
        related_entity_id=proposal.id,
        title=f"Proposal {proposal.proposal_no} - {document_category}",
        owner_id=uploaded_by,
        attributes={
            "category": document_category,
            "proposal_no": proposal.proposal_no
        }
    )

    return knowledge_item
```

**Testing:**
- Upload attachment → Stored in playbook path
- Download attachment
- List attachments by proposal
- Delete attachment

---

### PR #17: CapEx Analytics with Playbook Context
**Goal:** Analytics filtered by playbook
**Time:** 2 days
**Files:**
- `core_platform/services/finance/capex/analytics_service.py`
- `api_gateway/routers/finance/capex/analytics.py`

**Implementation:**
```python
async def get_proposal_metrics(
    self,
    workspace_id: UUID,
    playbook_id: Optional[UUID] = None,
    filters: Dict[str, Any] = None
):
    """
    Get proposal metrics, optionally filtered by playbook.

    This allows analytics for:
    - All playbooks (playbook_id=None)
    - Specific playbook (playbook_id=uuid)
    """
    query = select(CapExProposal).where(
        CapExProposal.workspace_id == workspace_id
    )

    if playbook_id:
        query = query.where(CapExProposal.playbook_id == playbook_id)

    # ... rest of analytics logic
```

**Testing:**
- Get analytics for all playbooks
- Get analytics for specific playbook
- Verify metrics calculations
- Test date range filters

---

### PR #18: Budget Playbook Seed
**Goal:** Create Budget playbook alongside CapEx
**Time:** 1 day
**Files:**
- `alembic/versions/xxx_seed_budget_playbook.py`

**Seeding:**
```python
# Create Budget playbook for each account
budget_playbook = Playbook(
    account_id=account.id,
    workspace_id=None,  # Account-level
    name="Budget Planning & Tracking",
    slug="budget",
    domain="finance",
    status="active",
    settings={
        "description": "Budget allocation and tracking",
        "features": ["allocations", "tracking", "analytics"]
    }
)

# Create components
components = [
    PlaybookComponent(
        playbook_id=budget_playbook.id,
        name="Budget Allocations",
        slug="allocations",
        type="data_management",
        status="active"
    ),
    PlaybookComponent(
        playbook_id=budget_playbook.id,
        name="Budget Tracking",
        slug="tracking",
        type="analytics",
        status="active"
    )
]
```

**Testing:**
- Run seed
- Verify Budget playbook created
- Verify components created
- Both CapEx and Budget exist

---

### PR #19: Link Budget Entities to Playbook
**Goal:** Add playbook_id to budget tables
**Time:** 1 day
**Files:**
- `core_platform/entities/finance/budget/budget_allocation.py`
- `alembic/versions/xxx_add_playbook_to_budget.py`

**Changes:**
```python
class BudgetAllocation(BaseEntity):
    # ... existing fields ...

    # NEW: Link to playbook
    playbook_id: Optional[UUID]
```

**Migration:**
Similar to CapEx - add column, backfill, add index

---

### PR #20: End-to-End Testing & Documentation
**Goal:** Comprehensive E2E tests and docs
**Time:** 2 days
**Files:**
- `tests/e2e/test_capex_playbook_flow.py`
- `docs/user-guides/CAPEX_PLAYBOOK.md`
- `docs/api/PLAYBOOK_API.md`

**E2E Test Scenarios:**
```python
async def test_complete_capex_flow():
    # 1. Create workspace
    # 2. Verify CapEx playbook exists
    # 3. Upload AOP file → Stored in playbook path
    # 4. Create proposal
    # 5. Attach documents → Stored in playbook path
    # 6. Download documents
    # 7. View analytics
    # All should work end-to-end
```

**Documentation:**
- User guide for CapEx playbook
- API documentation
- Architecture diagrams
- Migration guide

---

## PHASE 3: CUSTOM PLAYBOOKS (Weeks 10+)

### PR #21: Playbook Templates System
**Goal:** Define reusable playbook templates
**Time:** 2 days

### PR #22: Workflow Engine Foundation
**Goal:** Basic workflow execution
**Time:** 3 days

### PR #23: Form Builder Backend
**Goal:** Dynamic form definitions
**Time:** 3 days

### PR #24: AI Agent Configuration
**Goal:** Per-playbook AI agent settings
**Time:** 2 days

### PR #25: Connector Framework
**Goal:** Plugin system for integrations
**Time:** 3 days

### PR #26: Playbook Builder UI (Frontend)
**Goal:** UI to create custom playbooks
**Time:** 5 days

### PR #27+: Additional Features
- Playbook marketplace
- Advanced analytics
- Workflow builder UI
- Form builder UI
- Custom components

---

## 📊 Summary

### Phase 1: Foundation (PRs 1-8)
**Duration:** 2-3 weeks
**Deliverable:** Playbook infrastructure ready, CapEx playbook seeded

### Phase 2: CapEx Completion (PRs 9-20)
**Duration:** 4-6 weeks
**Deliverable:** Complete, production-ready CapEx playbook

### Phase 3: Custom Playbooks (PRs 21+)
**Duration:** 4+ weeks
**Deliverable:** Platform for building 12+ custom use cases

---

## 🎯 Success Criteria

### After Phase 1:
- ✅ Playbooks and components tables exist
- ✅ Knowledge items linked to playbooks
- ✅ Semantic storage paths working
- ✅ CapEx playbook seeded for all accounts

### After Phase 2:
- ✅ AOP uploads stored and downloadable
- ✅ Proposal attachments in semantic paths
- ✅ All CapEx features use playbook context
- ✅ Analytics by playbook working
- ✅ Budget playbook foundation ready
- ✅ Zero breaking changes to existing functionality

### After Phase 3:
- ✅ Users can create custom playbooks
- ✅ 12 use cases can be built
- ✅ True enterprise platform

---

## 🚀 Getting Started

### Step 1: Review & Approve Plan
- [ ] Architecture team review
- [ ] Stakeholder approval
- [ ] Timeline confirmation

### Step 2: Start PR #1
```bash
# Create branch
git checkout -b feature/pr-1-playbook-core-entities

# Create entities
# Write tests
# Submit PR
```

### Step 3: Maintain Momentum
- Ship 1 PR every 1-2 days
- Keep PRs small and focused
- Ensure backwards compatibility
- Comprehensive testing

---

**Let's ship it! 🚀**
