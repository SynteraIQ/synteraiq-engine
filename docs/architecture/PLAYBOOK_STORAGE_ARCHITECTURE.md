# Playbook Storage Architecture

**Date:** 2025-01-22
**Status:** DRAFT - Architecture Design
**Authors:** Architecture Team
**Related:** PLAYBOOK_BACKEND_PLAN.md

---

## Table of Contents

1. [Context & Motivation](#context--motivation)
2. [Design Decisions](#design-decisions)
3. [Architecture Overview](#architecture-overview)
4. [Entity Structure](#entity-structure)
5. [Storage Paths](#storage-paths)
6. [Integration Points](#integration-points)
7. [Migration Strategy](#migration-strategy)
8. [Implementation Plan](#implementation-plan)

---

## Context & Motivation

### Problem Statement

Currently, operational documents (AOP uploads, proposal attachments, approval documents) lack a proper organizational structure:

- ❌ No semantic storage paths (using UUIDs: `0607-9592-0703/workspace-id/finance/...`)
- ❌ No connection to business context (playbooks)
- ❌ Files stored separately from knowledge system
- ❌ No referential integrity for playbook documents
- ❌ AI cannot understand document context from paths

### Goals

1. **Semantic Storage Paths:** `gmr-airports/finance/capex/documents/aop-upload/file.xlsx`
2. **Unified Knowledge System:** All documents (general + playbook-specific) in one system
3. **Referential Integrity:** Playbooks → Components → Documents
4. **AI-Ready:** Storage paths and metadata enable AI understanding
5. **Scalable:** Support dynamic playbook generation by AI
6. **Flexible Ownership:** Support both account-level (shared) and workspace-level (specific) playbooks

---

## Design Decisions

### Decision 1: Single Table vs Separate Tables

**Question:** Should playbook documents use a separate table from general knowledge?

**Decision:** ✅ **Single Table (kb_items extended)**

**Rationale:**
- Both are documents with file storage
- JSONB flexibility allows differentiation via metadata
- Reuse existing KnowledgeIQ infrastructure
- Can query across all documents
- Simpler architecture

**Trade-offs:**
- Mixed concerns in one table (acceptable with proper indexing)
- More complex queries (mitigated with proper indexes)

### Decision 2: Component as String vs Entity

**Question:** Should playbook components be strings or database entities?

**Decision:** ✅ **Entity Type (playbook_components table)**

**Rationale:**
- Supports AI-generated playbook components
- Component-level permissions and configuration
- Referential integrity
- Can enable/disable components per account
- Future-proof for dynamic playbook creation

**Trade-offs:**
- More complexity (acceptable given future requirements)
- Extra joins (mitigated with proper indexing)

### Decision 3: Storage Structure

**Question:** How should storage paths be organized?

**Decision:** ✅ **Domain → Playbook → Documents → Type**

**Structure:**
```
{account_slug}/finance/capex/documents/aop-upload/{filename}
{account_slug}/{workspace_slug}/finance/capex/documents/proposal-attachment/{filename}
```

**Rationale:**
- Human-readable paths
- Aligns with business domain model
- AI can understand context from path
- Natural hierarchy

### Decision 4: Backwards Compatibility

**Question:** How to maintain compatibility with existing S3 storage?

**Decision:** ✅ **Fallback Configuration**

**Implementation:**
```python
STORAGE_BUCKET_NAME = os.getenv("STORAGE_BUCKET_NAME",
                      os.getenv("S3_BUCKET_NAME", "synteraiq"))
```

**Rationale:**
- Zero impact on existing services (knowledge, documents)
- Gradual migration possible
- Same bucket, different path structure

---

## Architecture Overview

### High-Level Structure

```
┌──────────────────────────────────────────────────────────┐
│                      ACCOUNTS                            │
└────────────────┬─────────────────────────────────────────┘
                 │
         ┌───────┴────────┐
         │                │
    ┌────▼─────┐    ┌────▼────────┐
    │ PLAYBOOKS│    │  WORKSPACES │
    └────┬─────┘    └─────────────┘
         │
    ┌────▼──────────────┐
    │ PLAYBOOK          │
    │ COMPONENTS        │
    └────┬──────────────┘
         │
    ┌────▼──────────────┐
    │ KNOWLEDGE ITEMS   │
    │ (Documents)       │
    └───────────────────┘
```

### Storage Structure

```
s3://synteraiq/
└── gmr-airports/                        ← account.slug
    ├── knowledge/                       ← General knowledge (existing)
    │   ├── training/
    │   └── manuals/
    │
    ├── finance/                         ← domain
    │   └── capex/                       ← playbook.slug
    │       └── documents/               ← playbook documents
    │           ├── aop-upload/         ← document_type
    │           │   └── 20250122_143521_projects.xlsx
    │           ├── proposal-attachment/
    │           └── approval-document/
    │
    └── bangalore-ops/                   ← workspace.slug (optional)
        └── finance/
            └── capex/
                └── documents/
```

---

## Entity Structure

### 1. Playbook Entity

**Purpose:** Represents a business playbook (e.g., Capital Expenditure Management)

**Key Design:** Playbooks can exist at **account level** (shared) or **workspace level** (specific)

```python
class Playbook(BaseEntity):
    """Business playbook definition"""
    __tablename__ = "playbooks"

    # Ownership
    account_id: UUID                     # Which account owns this playbook
    workspace_id: Optional[UUID]         # NULL = account-level, Value = workspace-level

    # Identity
    name: str                            # "Capital Expenditure Management"
    slug: str                            # "capex" (URL-safe, used in paths)
    domain: str                          # "finance", "hr", "operations"

    # Status
    status: str                          # "active", "archived", "draft"

    # Configuration
    metadata: JSONB                      # AI-generated config, workflows, etc.

    # Relationships
    components: List[PlaybookComponent]
    documents: List[KnowledgeItem]
    workspace: Optional[Workspace]

    # Constraints
    UNIQUE(account_id, workspace_id, slug)  # workspace_id can be NULL
```

**Example Data:**

**Account-level Playbook (Shared across all workspaces):**
```json
{
  "id": "uuid-capex-playbook",
  "account_id": "uuid-gmr-account",
  "workspace_id": null,
  "name": "Capital Expenditure Management",
  "slug": "capex",
  "domain": "finance",
  "status": "active",
  "metadata": {
    "description": "Standard CapEx playbook for all business units",
    "version": "1.0",
    "shared": true,
    "ai_generated": false
  }
}
```

**Workspace-level Playbook (Specific to one workspace):**
```json
{
  "id": "uuid-bangalore-capex",
  "account_id": "uuid-gmr-account",
  "workspace_id": "uuid-bangalore-workspace",
  "name": "Bangalore CapEx - Customized",
  "slug": "capex",
  "domain": "finance",
  "status": "active",
  "metadata": {
    "description": "Customized CapEx workflow for Bangalore operations",
    "version": "1.0",
    "shared": false,
    "parent_playbook_id": "uuid-capex-playbook",
    "ai_generated": false
  }
}
```

### 2. PlaybookComponent Entity

**Purpose:** Represents a component/feature within a playbook (e.g., AOP, Proposals)

```python
class PlaybookComponent(BaseEntity):
    """Component within a playbook"""
    __tablename__ = "playbook_components"

    # Parent relationship
    playbook_id: UUID                    # FK to playbooks

    # Identity
    name: str                            # "Annual Operating Plan"
    slug: str                            # "aop"

    # Status & Config
    status: str                          # "active", "disabled"
    configuration: JSONB                 # Component-specific config

    # Relationships
    playbook: Playbook
    documents: List[KnowledgeItem]

    # Constraints
    UNIQUE(playbook_id, slug)
```

**Example Data:**
```json
{
  "id": "uuid-aop-component",
  "playbook_id": "uuid-capex-playbook",
  "name": "Annual Operating Plan",
  "slug": "aop",
  "status": "active",
  "configuration": {
    "document_types": ["aop-upload", "aop-export"],
    "permissions": {
      "upload": ["finance.capex.aop.upload"],
      "read": ["finance.capex.aop.read"]
    }
  }
}
```

### 3. KnowledgeItem Entity (Extended)

**Purpose:** Unified entity for all documents (general knowledge + playbook documents)

```python
class KnowledgeItem(BaseEntity):
    """Extended to support playbook context"""
    __tablename__ = "kb_items"

    # ... existing fields (workspace_id, title, type, etc.) ...

    # NEW: Playbook context (nullable - NULL for general knowledge)
    playbook_id: Optional[UUID]          # FK to playbooks
    component_id: Optional[UUID]         # FK to playbook_components
    document_type: Optional[str]         # "aop-upload", "proposal-attachment"

    # Entity linking (for operational documents)
    related_entity_type: Optional[str]   # "aop_upload_history", "capex_proposal"
    related_entity_id: Optional[UUID]    # ID of related entity

    # Relationships
    playbook: Optional[Playbook]
    component: Optional[PlaybookComponent]
```

**Categorization Logic:**
```python
# General knowledge:
knowledge_item.playbook_id == NULL

# Playbook document:
knowledge_item.playbook_id != NULL
knowledge_item.component_id != NULL
```

### 4. AOPUploadHistory (Modified)

**Purpose:** Link AOP business logic to stored document

```python
class AOPUploadHistory(BaseEntity):
    """AOP upload metadata"""
    __tablename__ = "aop_upload_history"

    # Link to stored document
    knowledge_item_id: UUID              # FK to kb_items

    # AOP-specific fields
    projects_created: int
    projects_updated: int
    success_rate: int
    # ...

    # Relationship
    knowledge_item: KnowledgeItem
```

---

## Storage Paths

### Path Generation Logic

```python
def generate_storage_path(
    account: Account,
    playbook: Playbook,
    document_type: str,
    filename: str,
    workspace: Optional[Workspace] = None
) -> str:
    """
    Generate semantic storage path for playbook documents.

    Account-level:
        {account.slug}/{playbook.domain}/{playbook.slug}/documents/{document_type}/{filename}

    Workspace-level:
        {account.slug}/{workspace.slug}/{playbook.domain}/{playbook.slug}/documents/{document_type}/{filename}
    """

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_filename = sanitize_filename(filename)
    timestamped_filename = f"{timestamp}_{safe_filename}"

    base_path = [account.slug]

    if workspace:
        base_path.append(workspace.slug)

    base_path.extend([
        playbook.domain,
        playbook.slug,
        "documents",
        document_type,
        timestamped_filename
    ])

    return "/".join(base_path)
```

### Examples

**Account-level AOP Upload:**
```
Input:
  - account: GMR Airports (slug: "gmr-airports")
  - playbook: CapEx (domain: "finance", slug: "capex")
  - document_type: "aop-upload"
  - filename: "projects_Q4_2024.xlsx"

Output:
  gmr-airports/finance/capex/documents/aop-upload/20250122_143521_projects_Q4_2024.xlsx
```

**Workspace-level Proposal Attachment:**
```
Input:
  - account: GMR Airports (slug: "gmr-airports")
  - workspace: Bangalore Operations (slug: "bangalore-ops")
  - playbook: CapEx (domain: "finance", slug: "capex")
  - document_type: "proposal-attachment"
  - filename: "proposal_123.pdf"

Output:
  gmr-airports/bangalore-ops/finance/capex/documents/proposal-attachment/20250122_150030_proposal_123.pdf
```

---

## Query Patterns

### Getting Playbooks for a Workspace

When a user is working in a specific workspace, they should see:
1. Workspace-specific playbooks (workspace_id = their workspace)
2. Account-level playbooks (workspace_id = NULL)

**Query Logic:**
```python
async def get_available_playbooks(
    account_id: UUID,
    workspace_id: UUID
) -> List[Playbook]:
    """Get all playbooks available to a workspace."""
    return await session.execute(
        select(Playbook)
        .where(
            Playbook.account_id == account_id,
            or_(
                Playbook.workspace_id == workspace_id,  # Workspace-specific
                Playbook.workspace_id.is_(None)         # Account-level (shared)
            )
        )
    )
```

### Getting a Specific Playbook (Lookup Pattern)

When looking up a playbook by slug, prefer workspace-specific over account-level:

```python
async def get_playbook_for_operation(
    account_id: UUID,
    workspace_id: UUID,
    slug: str
) -> Optional[Playbook]:
    """
    Get playbook with workspace-specific preference.

    Priority:
    1. Workspace-specific playbook (if exists)
    2. Account-level playbook (fallback)
    """

    # Try workspace-specific first
    playbook = await playbook_repo.get_by_slug(
        account_id=account_id,
        workspace_id=workspace_id,
        slug=slug
    )

    if playbook:
        return playbook

    # Fallback to account-level
    return await playbook_repo.get_by_slug(
        account_id=account_id,
        workspace_id=None,
        slug=slug
    )
```

### Account-Level Operations

When listing all playbooks for an account (admin view):

```python
async def list_all_account_playbooks(account_id: UUID) -> List[Playbook]:
    """Get all playbooks (account + all workspace-specific)."""
    return await session.execute(
        select(Playbook)
        .where(Playbook.account_id == account_id)
        .order_by(Playbook.workspace_id.is_(None).desc(), Playbook.name)
    )
```

---

## Integration Points

### 1. AOP Upload Service

**Current Flow:**
```
Upload AOP → Parse → Create Projects → (File lost)
```

**New Flow:**
```
Upload AOP
  ↓
Store via KnowledgeIQ
  ├─ Create KnowledgeItem (playbook_id, component_id, document_type)
  ├─ Store file in S3 (semantic path)
  └─ Create ContentBlob (file metadata)
  ↓
Parse & Create Projects
  ↓
Create AOPUploadHistory
  └─ Link to KnowledgeItem (knowledge_item_id)
```

**Service Integration:**
```python
async def upload_aop(file, filename, account_id, workspace_id, user_id):
    # 1. Get CapEx playbook - try workspace-specific first, then account-level
    capex_playbook = await playbook_repo.get_by_slug(
        account_id=account_id,
        workspace_id=workspace_id,  # Try workspace-specific first
        slug="capex"
    )

    if not capex_playbook:
        # Fallback to account-level (shared) playbook
        capex_playbook = await playbook_repo.get_by_slug(
            account_id=account_id,
            workspace_id=None,  # Account-level
            slug="capex"
        )

    if not capex_playbook:
        raise ValueError("CapEx playbook not found for this account")

    aop_component = await component_repo.get_by_slug(capex_playbook.id, "aop")

    # 2. Store document via KnowledgeIQ
    # Note: workspace_id in knowledge_item determines storage path
    knowledge_item = await knowledge_iq.ingest_document(
        file=file,
        workspace_id=workspace_id,          # Used for storage path
        playbook_id=capex_playbook.id,
        component_id=aop_component.id,
        document_type="aop-upload",
        title=f"AOP Upload - {filename}",
        owner_id=user_id,
        attributes={
            "fiscal_year": fiscal_year,
            "component": "aop",
            "playbook_level": "workspace" if capex_playbook.workspace_id else "account"
        }
    )

    # 3. Parse and create projects
    rows = await self._parse_file_content(file, filename)
    projects = await self._create_projects(rows)

    # 4. Create upload history with link
    upload_history = AOPUploadHistory(
        knowledge_item_id=knowledge_item.id,
        projects_created=len(projects),
        # ...
    )
```

### 2. Download Endpoint

```python
@router.get("/aop/uploads/{upload_id}/download")
async def download_aop_file(upload_id: UUID):
    # 1. Get upload history
    upload = await aop_upload_repo.get_by_id(upload_id)

    # 2. Get linked knowledge item
    knowledge_item = upload.knowledge_item

    # 3. Download file via KnowledgeIQ
    file_content = await knowledge_iq.get_document_file(
        knowledge_item.id
    )

    return Response(content=file_content, ...)
```

### 3. Storage Service

**Extend S3Storage to support playbook paths:**

```python
class S3Storage(BaseStorage):
    async def store_file(
        self,
        file_content: bytes,
        filename: str,
        workspace_id: UUID,
        # NEW parameters:
        playbook: Optional[Playbook] = None,
        document_type: Optional[str] = None,
        **kwargs
    ) -> StorageResult:

        # Generate path based on context
        if playbook:
            s3_key = self.generate_playbook_path(
                playbook, workspace_id, document_type, filename
            )
        else:
            s3_key = self.generate_knowledge_path(
                workspace_id, filename
            )

        # Store file
        # ...
```

---

## Migration Strategy

### Phase 1: Foundation (Non-Breaking)

**Goal:** Create entities without affecting existing code

1. Create `playbooks` table
2. Create `playbook_components` table
3. Extend `kb_items` with nullable playbook fields
4. Add indexes

**Impact:** Zero - existing code continues to work

**Testing:**
- Run migrations
- Verify existing knowledge upload/download works
- Verify existing AOP upload works (without new features)

### Phase 2: Seed Data

**Goal:** Create initial playbook structure

1. Create account-level "CapEx" playbook for each account (workspace_id=NULL)
2. Create "AOP", "Proposals", "Approvals" components for account-level playbook
3. Verify referential integrity
4. Do NOT create workspace-level playbooks (created on-demand via API)

**Impact:** Zero - data exists but not used yet

**Seeding Strategy:**
- Account-level playbooks: Seeded (shared defaults)
- Workspace-level playbooks: NOT seeded (created as needed)

**Testing:**
- Query playbooks and components
- Verify workspace_id is NULL for seeded playbooks
- Verify unique constraints (account_id, workspace_id, slug)
- Test cascade deletes (in test environment)
- Verify account-level playbooks accessible from all workspaces

### Phase 3: Storage Integration

**Goal:** Use playbook paths for new uploads

1. Extend S3Storage with playbook path generation
2. Update KnowledgeIQ to accept playbook context
3. Keep backwards compatibility for non-playbook docs

**Impact:** Low - new feature, old code unchanged

**Testing:**
- Upload general knowledge doc → old path ✓
- Upload with playbook context → new path ✓
- Verify S3 paths are correct

### Phase 4: AOP Integration

**Goal:** Link AOP uploads to knowledge items

1. Add `knowledge_item_id` to `aop_upload_history`
2. Update AOP upload service to create knowledge item
3. Update download endpoint to use knowledge item

**Impact:** Medium - changes AOP flow

**Testing:**
- Upload AOP file → Creates knowledge item ✓
- Upload AOP file → Stored in playbook path ✓
- Download AOP file → Retrieves from knowledge ✓
- Verify upload history links correctly

### Phase 5: Backfill (Optional)

**Goal:** Migrate existing AOP uploads to new structure

1. For each existing AOPUploadHistory:
   - Create corresponding KnowledgeItem
   - Link via knowledge_item_id
2. Keep old storage paths (don't move files)

**Impact:** Low - just adds metadata links

---

## Implementation Plan

### PR #1: Playbook Entities
**Goal:** Create foundation entities
**Files:**
- `core_platform/entities/playbook/playbook.py`
- `core_platform/entities/playbook/playbook_component.py`
- `alembic/versions/xxx_create_playbooks.py`

**Testing:**
- Unit tests for entities
- Migration up/down
- Basic CRUD operations

**Review Focus:**
- Entity relationships correct?
- Indexes appropriate?
- Constraints enforce data integrity?

---

### PR #2: Playbook Repositories
**Goal:** Data access layer
**Files:**
- `core_platform/repositories/playbook/playbook_repository.py`
- `core_platform/repositories/playbook/playbook_component_repository.py`

**Key Methods:**
```python
class PlaybookRepository:
    async def get_by_slug(
        self,
        account_id: UUID,
        slug: str,
        workspace_id: Optional[UUID] = None
    ) -> Optional[Playbook]:
        """
        Get playbook by slug, supporting both levels:
        - workspace_id provided: get workspace-specific playbook
        - workspace_id=None: get account-level playbook
        """
        pass

    async def list_by_account(
        self,
        account_id: UUID,
        workspace_id: Optional[UUID] = None
    ) -> List[Playbook]:
        """
        List playbooks:
        - workspace_id provided: return workspace-specific + account-level
        - workspace_id=None: return only account-level
        """
        pass
```

**Testing:**
- Repository tests (get_by_slug with/without workspace_id)
- Test account-level vs workspace-level queries
- Test cascade behaviors
- Performance tests with indexes

**Review Focus:**
- Repository patterns consistent?
- Proper use of async/await?
- Error handling correct?
- Query logic handles both levels correctly?

---

### PR #3: Seed Initial Playbooks
**Goal:** Create CapEx playbook for testing
**Files:**
- `alembic/versions/xxx_seed_capex_playbook.py`
- Seed script for dev/test environments

**Seeding Approach:**
- **Account-level:** Seed standard CapEx playbook (workspace_id=NULL) for each account
- **Workspace-level:** Do NOT seed automatically - created via UI/API as needed
- **Components:** Seed standard components (AOP, Proposals, Approvals) for account-level playbook

**Rationale:**
- Account-level playbooks provide shared defaults
- Workspace-level playbooks are customizations created on-demand
- Keeps seeding simple and predictable

**Testing:**
- Run seed in dev environment
- Verify account-level playbook and components created
- Verify workspace_id is NULL for seeded playbooks
- Test with multiple accounts
- Verify unique constraints work correctly

**Review Focus:**
- Seed data correct?
- Safe for production (idempotent)?
- Handles existing data?
- Only creates account-level playbooks?

---

### PR #4: Extend KnowledgeItem
**Goal:** Add playbook context to knowledge
**Files:**
- `core_platform/entities/knowledge/knowledge_item.py` (add fields)
- `alembic/versions/xxx_extend_knowledge_items.py`

**Testing:**
- Migration up/down
- Existing knowledge items unaffected
- New fields nullable and work correctly

**Review Focus:**
- Backwards compatible?
- Indexes added?
- Relationships correct?

---

### PR #5: Storage Path Generation
**Goal:** Support playbook-based storage paths
**Files:**
- `core_platform/services/iq_framework/components/storage/s3_storage.py`
- `core_platform/services/iq_framework/components/storage/base_storage.py`

**Testing:**
- Generate paths with playbook context
- Generate paths without playbook (backwards compat)
- Verify paths are semantic and correct

**Review Focus:**
- Path generation logic correct?
- Backwards compatible?
- Handles edge cases (null workspace, etc.)?

---

### PR #6: KnowledgeIQ Playbook Support
**Goal:** Allow knowledge ingest with playbook context
**Files:**
- `core_platform/services/knowledge/knowledge_iq.py`
- Add `playbook_id`, `component_id` parameters

**Testing:**
- Ingest document with playbook context
- Ingest document without playbook (existing flow)
- Verify storage paths correct
- Verify knowledge item created correctly

**Review Focus:**
- API backwards compatible?
- Playbook validation correct?
- Error handling comprehensive?

---

### PR #7: Link AOPUploadHistory
**Goal:** Connect AOP uploads to knowledge items
**Files:**
- `core_platform/entities/finance/capex/aop_upload_history.py`
- `alembic/versions/xxx_link_aop_to_knowledge.py`

**Testing:**
- Migration adds column
- Existing records unaffected (nullable FK)
- New uploads can link

**Review Focus:**
- Migration safe for production?
- Nullable FK appropriate?
- Cascade behavior correct?

---

### PR #8: AOP Upload Integration
**Goal:** Use KnowledgeIQ for AOP uploads
**Files:**
- `core_platform/services/finance/capex/aop_upload_service.py`

**Testing:**
- Upload AOP → Creates knowledge item ✓
- Upload AOP → Stored in semantic path ✓
- Upload AOP → Links to upload history ✓
- Download works correctly ✓
- Existing behavior preserved ✓

**Review Focus:**
- Integration clean?
- Error handling robust?
- Transaction boundaries correct?

---

### PR #9: Download Endpoint Update
**Goal:** Download files via knowledge system
**Files:**
- `api_gateway/routers/finance/capex/aop.py`

**Testing:**
- Download by upload_id works
- Access control enforced
- File retrieved correctly
- Error cases handled

**Review Focus:**
- Security correct?
- Error messages appropriate?
- Performance acceptable?

---

## Testing Strategy

### Unit Tests
- Entity creation and relationships
- Repository operations
- Path generation logic
- Service methods

### Integration Tests
- Full upload flow (file → knowledge → AOP)
- Download flow (AOP → knowledge → file)
- Cross-service integration

### Migration Tests
- Migration up/down
- Data integrity maintained
- No data loss

### Performance Tests
- Query performance with indexes
- Large file uploads
- Concurrent uploads

### Security Tests
- Access control (account, workspace level)
- File download permissions
- SQL injection protection

---

## Rollback Plan

### If PR #1-3 Need Rollback
- Drop playbook tables
- No impact on existing functionality

### If PR #4-6 Need Rollback
- Remove playbook fields from kb_items (nullable, safe)
- Revert storage path logic
- No data loss

### If PR #7-9 Need Rollback
- Remove knowledge_item_id from aop_upload_history
- Revert AOP service changes
- Existing uploads still work (don't use knowledge system)

---

## Future Enhancements

### Phase 2 Features
- AI-generated playbooks
- Component-level permissions
- Playbook templates
- Playbook versioning

### Phase 3 Features
- Playbook analytics
- Cross-playbook queries
- Playbook marketplace
- Custom playbook UI builder

---

## Questions & Decisions Log

### Q1: Should we backfill existing AOP uploads?
**Decision:** Optional, not required for MVP. Can add later if needed.

### Q2: What about existing S3 paths (UUID-based)?
**Decision:** Leave them. New uploads use new paths. No migration needed.

### Q3: How to handle playbook deletion?
**Decision:** SET NULL on knowledge_items (don't cascade delete documents).

### Q4: Should workspace be required for playbook documents?
**Decision:** No, support both account-level and workspace-level.

### Q5: How do account-level and workspace-level playbooks work together?
**Decision:** Workspace-level playbooks override/customize account-level ones.

**Details:**
- **Account-level (workspace_id=NULL):** Shared playbooks visible to all workspaces
- **Workspace-level (workspace_id set):** Customized playbooks specific to one workspace
- **Lookup priority:** Workspace-specific first, then account-level fallback
- **Seeding:** Only account-level playbooks are seeded (defaults)
- **Storage paths:** Include workspace slug for workspace-level docs
- **Use case:** Start with account-level standard playbooks, customize per workspace as needed

### Q6: Can same slug exist at both account and workspace level?
**Decision:** Yes, enforced by unique constraint: UNIQUE(account_id, workspace_id, slug)

**Example:**
```
account_id=A, workspace_id=NULL, slug="capex"   ✓ Account-level
account_id=A, workspace_id=W1, slug="capex"     ✓ Workspace-level for W1
account_id=A, workspace_id=W2, slug="capex"     ✓ Workspace-level for W2
```

### Q7: How do document storage paths work with both levels?
**Decision:** workspace_id in KnowledgeItem determines path, not playbook level.

**Examples:**
- Account-level playbook + workspace upload: `account/workspace/domain/playbook/...`
- Workspace-level playbook + workspace upload: `account/workspace/domain/playbook/...`
- Account-level playbook + account upload: `account/domain/playbook/...`

**Rationale:** Document context (which workspace uploaded it) determines storage location, not playbook definition level.

---

## References

- [PLAYBOOK_BACKEND_PLAN.md](./PLAYBOOK_BACKEND_PLAN.md) - Original playbook backend design
- [Existing S3Storage](../../core_platform/services/iq_framework/components/storage/s3_storage.py)
- [KnowledgeIQ Service](../../core_platform/services/knowledge/knowledge_iq.py)
- [AOPUploadService](../../core_platform/services/finance/capex/aop_upload_service.py)

---

## Approval & Sign-off

**Architecture Review:** [ ] Pending
**Security Review:** [ ] Pending
**Performance Review:** [ ] Pending
**Final Approval:** [ ] Pending

---

**Last Updated:** 2025-01-22
**Next Review:** Before PR #1 implementation
