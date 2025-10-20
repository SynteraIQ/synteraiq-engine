# Entity Associations - The Complete Model

## 🎯 Core Entity Associations

### Every Playbook Entity Has 4 Associations:

```python
class PlaybookEntity:
    """Base pattern for all playbook entities (Proposals, Projects, Documents, etc.)"""
    
    # 1. ACCOUNT (Always Required) - Tenant Boundary
    account_id: UUID  # Which company/organization
    
    # 2. WORKSPACE (Usually Required) - Data Isolation
    workspace_id: Optional[UUID]  # WHO can see it (null = account-wide)
    
    # 3. PLAYBOOK (Always Required) - Business Process
    playbook_id: str  # WHAT business process (capex, budget, field)
    
    # 4. DEPARTMENT (Optional) - Budget + Knowledge
    department_id: Optional[UUID]  # Budget tracking + categorization
    
    # Standard fields
    created_by: UUID
    created_at: DateTime
    updated_at: DateTime
```

---

## 📊 Complete Data Model

### Core Associations Table

| Entity | account_id | workspace_id | playbook_id | department_id | Notes |
|--------|------------|--------------|-------------|---------------|-------|
| **Proposal** | ✅ Required | ✅ Required | ✅ Required | ⚠️ Optional | Budget tracking |
| **Project** | ✅ Required | ✅ Required | ✅ Required | ⚠️ Optional | Budget tracking |
| **Approval** | ✅ Required | ✅ Required | ✅ Required | ⚠️ Optional | Inherited from proposal |
| **Document** | ✅ Required | ⚠️ Optional | ⚠️ Optional | ⚠️ Optional | See document modes below |
| **Workflow Run** | ✅ Required | ✅ Required | ✅ Required | ❌ No | Workflow metadata |
| **Budget Allocation** | ✅ Required | ⚠️ Optional | ✅ budget | ✅ Required | Department is primary |

---

## 🔍 Detailed Examples

### 1. CapEx Proposal
```sql
capex_proposals
├── id: uuid
├── account_id: uuid          ✅ ALWAYS - Which tenant
├── workspace_id: uuid        ✅ ALWAYS - Data isolation (who can see)
├── playbook_id: 'capex'      ✅ ALWAYS - Which playbook
├── department_id: uuid       ⚠️  OPTIONAL - Budget tracking
├── name: string
├── amount: decimal
├── status: enum
├── created_by: uuid
└── created_at: timestamp

Example:
├── account_id: Acme Corp
├── workspace_id: North Region      ← Only North Region sees
├── playbook_id: capex              ← CapEx playbook
├── department_id: Marketing        ← Marketing budget
└── amount: ₹5,00,000
```

### 2. Document (3 Modes)

#### Mode A: Workspace-Specific Document
```sql
documents
├── id: uuid
├── account_id: Acme Corp         ✅ ALWAYS
├── workspace_id: North Region    ✅ SET - Only North Region sees
├── playbook_id: capex            ✅ SET - CapEx knowledge base
├── department_id: IT             ⚠️  OPTIONAL - IT category
└── file_path: "network-arch.pdf"

Use Case: Team-specific technical documentation
```

#### Mode B: Account-Wide Policy Document
```sql
documents
├── id: uuid
├── account_id: Acme Corp         ✅ ALWAYS
├── workspace_id: NULL            ⚠️  NULL - Everyone sees
├── playbook_id: capex            ✅ SET - CapEx knowledge base
├── department_id: IT             ⚠️  OPTIONAL - IT category
└── file_path: "capex-policy.pdf"

Use Case: Company-wide policies visible to all
```

#### Mode C: General Account Document
```sql
documents
├── id: uuid
├── account_id: Acme Corp         ✅ ALWAYS
├── workspace_id: NULL            ⚠️  NULL - Everyone sees
├── playbook_id: NULL             ⚠️  NULL - Not playbook-specific
├── department_id: HR             ⚠️  OPTIONAL - HR category
└── file_path: "employee-handbook.pdf"

Use Case: Generic company documents (HR policies, etc.)
```

### 3. Workflow Run
```sql
workflow_runs
├── id: uuid
├── account_id: Acme Corp         ✅ ALWAYS
├── workspace_id: North Region    ✅ ALWAYS - Tied to workspace
├── playbook_id: capex            ✅ ALWAYS - Which playbook's workflow
├── department_id: NULL           ❌ NO - Not needed for workflows
├── entity_type: proposal
├── entity_id: <proposal-uuid>
└── status: running

Links to:
├── Proposal (workspace_id + playbook_id match)
└── Workflow steps with approvers
```

### 4. Budget Allocation
```sql
budget_allocations
├── id: uuid
├── account_id: Acme Corp         ✅ ALWAYS
├── workspace_id: North Region    ⚠️  OPTIONAL - Can be workspace-specific or account-wide
├── playbook_id: budget           ✅ ALWAYS - Budget playbook
├── department_id: Marketing      ✅ REQUIRED - Department is the primary entity
├── fiscal_year: 2025
├── allocated_amount: ₹50,00,000
└── spent_amount: ₹30,00,000

Note: Department is the PRIMARY association for budget
```

---

## 🔐 Query Patterns

### Standard Query Pattern
```python
async def list_entities(
    current_user: CurrentUser,
    entity_type: str,
    playbook_id: str
) -> List[Entity]:
    """
    Standard query pattern for playbook entities
    """
    query = select(Entity)
    
    # 1. ACCOUNT filter (ALWAYS)
    query = query.where(Entity.account_id == current_user.account_id)
    
    # 2. PLAYBOOK filter (if route-specific)
    if playbook_id:
        query = query.where(Entity.playbook_id == playbook_id)
    
    # 3. WORKSPACE filter (unless admin)
    if not current_user.is_admin:
        if current_user.current_workspace_id:
            # Specific workspace selected
            query = query.where(
                Entity.workspace_id == current_user.current_workspace_id
            )
        else:
            # Multiple workspaces - show all user's workspaces
            query = query.where(
                Entity.workspace_id.in_(current_user.workspace_ids)
            )
    
    # 4. DEPARTMENT filter (OPTIONAL - for grouping/filtering only)
    # Note: Department is NOT a data isolation boundary
    # if department_id:
    #     query = query.where(Entity.department_id == department_id)
    
    return await session.execute(query)
```

### Document Query Pattern (Special Case)
```python
async def list_documents(
    current_user: CurrentUser,
    playbook_id: Optional[str] = None,
    department_id: Optional[UUID] = None
) -> List[Document]:
    """
    Documents can be workspace-specific OR account-wide
    """
    query = select(Document)
    
    # 1. ACCOUNT filter (ALWAYS)
    query = query.where(Document.account_id == current_user.account_id)
    
    # 2. PLAYBOOK filter (if provided)
    if playbook_id:
        query = query.where(
            (Document.playbook_id == playbook_id) | 
            (Document.playbook_id.is_(None))  # Include general docs
        )
    
    # 3. WORKSPACE filter (special logic)
    if not current_user.is_admin:
        query = query.where(
            # Either workspace-specific (user has access)
            (Document.workspace_id.in_(current_user.workspace_ids)) |
            # OR account-wide (null workspace)
            (Document.workspace_id.is_(None))
        )
    
    # 4. DEPARTMENT filter (for browsing/search)
    if department_id:
        query = query.where(Document.department_id == department_id)
    
    return await session.execute(query)
```

---

## 🎯 Association Rules

### Rule 1: Account is ALWAYS Required
```python
# EVERY entity must have account_id
account_id: UUID = Field(..., nullable=False)

# Used for:
# - Tenant isolation (never see other accounts)
# - Billing, quotas, limits
# - Data sovereignty
```

### Rule 2: Workspace Controls Visibility
```python
# Most entities have workspace_id
workspace_id: Optional[UUID] = Field(...)

# Required for:
# - Proposals, Projects, Approvals
# - Workflow runs
# - Workspace-specific documents

# Optional (can be null) for:
# - Account-wide documents
# - Global settings
# - Company policies

# Query rule:
# WHERE workspace_id IN (user's workspaces) OR workspace_id IS NULL
```

### Rule 3: Playbook Defines the Domain
```python
# Most entities have playbook_id
playbook_id: Optional[str] = Field(...)

# Required for:
# - Proposals, Projects, Approvals
# - Playbook-specific documents
# - Workflow runs

# Optional (can be null) for:
# - Generic documents
# - Cross-playbook entities

# Used for:
# - Filtering (show only CapEx proposals)
# - AI context (CapEx knowledge base)
# - Permission checks (capex.proposals.create)
```

### Rule 4: Department is for Organization Only
```python
# Department is OPTIONAL (except Budget entities)
department_id: Optional[UUID] = Field(None)

# Used for:
# - Budget tracking (where money goes)
# - Knowledge categorization (IT docs, Marketing docs)
# - Grouping/reporting

# NOT used for:
# - Data isolation (no filtering by department)
# - Access control (everyone sees all departments)

# Query rule:
# Department is in SELECT but NOT in WHERE (unless explicit filter)
```

---

## 📋 Database Schema

### Complete Proposal Table Example
```sql
CREATE TABLE capex_proposals (
    -- Primary Key
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- The 4 Core Associations
    account_id UUID NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    workspace_id UUID NOT NULL REFERENCES workspaces(id) ON DELETE RESTRICT,
    playbook_id VARCHAR(50) NOT NULL DEFAULT 'capex',
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    
    -- Business Fields
    name VARCHAR(500) NOT NULL,
    proposal_no VARCHAR(100),
    amount DECIMAL(15,2) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'draft',
    justification TEXT,
    
    -- Audit Fields
    created_by UUID NOT NULL REFERENCES users(id),
    updated_by UUID REFERENCES users(id),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMP WITH TIME ZONE,
    
    -- Indexes for Performance
    CONSTRAINT ck_proposals_status CHECK (status IN ('draft', 'submitted', 'approved', 'rejected')),
    INDEX idx_proposals_account (account_id),
    INDEX idx_proposals_workspace (workspace_id),
    INDEX idx_proposals_playbook (playbook_id),
    INDEX idx_proposals_department (department_id),
    INDEX idx_proposals_created_by (created_by),
    INDEX idx_proposals_status (status),
    
    -- Composite index for common query pattern
    INDEX idx_proposals_account_workspace_playbook (account_id, workspace_id, playbook_id)
);
```

---

## 🔄 Entity Lifecycle

### Creating a Proposal
```python
async def create_proposal(
    data: ProposalCreateRequest,
    current_user: CurrentUser
) -> Proposal:
    """
    Create proposal with all 4 associations
    """
    
    # Validate workspace access
    if not await has_workspace_access(
        current_user.id, 
        current_user.current_workspace_id
    ):
        raise PermissionDenied("No access to workspace")
    
    # Validate playbook enabled for workspace
    if not await is_playbook_enabled(
        current_user.current_workspace_id,
        "capex"
    ):
        raise ValidationError("CapEx playbook not enabled for this workspace")
    
    # Create proposal with all associations
    proposal = Proposal(
        # 1. Account (from user context)
        account_id=current_user.account_id,
        
        # 2. Workspace (from user context)
        workspace_id=current_user.current_workspace_id,
        
        # 3. Playbook (from route/context)
        playbook_id="capex",
        
        # 4. Department (from form, optional)
        department_id=data.department_id,
        
        # Business fields
        name=data.name,
        amount=data.amount,
        created_by=current_user.id
    )
    
    await session.add(proposal)
    await session.commit()
    
    return proposal
```

---

## ✅ Summary

### The 4 Core Associations:

1. **account_id** (Always Required)
   - Tenant boundary
   - Multi-tenancy isolation
   - Billing and quotas

2. **workspace_id** (Usually Required, Sometimes Optional)
   - Data isolation boundary
   - Controls WHO can see
   - Can be NULL for account-wide data

3. **playbook_id** (Usually Required, Sometimes Optional)
   - Business process domain
   - Defines WHAT type of entity
   - Used for AI context and workflows

4. **department_id** (Optional)
   - Budget tracking (WHERE money goes)
   - Knowledge organization (HOW to categorize)
   - NOT for data isolation

### Query Pattern:
```sql
SELECT * FROM proposals
WHERE account_id = ?                          -- ALWAYS
  AND playbook_id = ?                         -- USUALLY
  AND workspace_id IN (?, ?, ?)               -- IF NOT ADMIN
  -- department_id in SELECT, not WHERE
```

### Perfect! 🎯

