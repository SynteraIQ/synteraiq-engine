# Universal Versioning Strategy

## Overview

All business entities that require audit trails and change tracking should use immutable versioning where **each version is a new record**. This ensures complete audit trails, no mutation issues, and safe concurrent operations.

## Core Principles

1. **Immutability**: Once created, records are never updated (except status fields)
2. **New Record Per Version**: Each change creates a new record with incremented version
3. **Lineage Tracking**: `parent_version_id` links versions together
4. **Current Marker**: `is_current` flag identifies the active version
5. **Audit Metadata**: Rich metadata in JSONB tracks all changes

## Implementation Pattern

### 1. Using the VersionedEntityMixin

```python
from core_platform.entities.core.mixins import VersionedEntityMixin
from core_platform.entities.core.base import BaseEntity

class CapexProposal(BaseEntity, TenantScopedMixin, VersionedEntityMixin):
    """Capital Expenditure Proposal with versioning."""
    
    __tablename__ = "capex_proposals"
    __version_unique_with__ = ['proposal_number']  # What identifies this entity
    
    # Business fields
    proposal_number = Column(String(50), nullable=False)
    title = Column(String(500), nullable=False)
    amount = Column(DECIMAL(15, 2), nullable=False)
    department = Column(String(100))
    
    # Version fields are added by mixin:
    # - version (String)
    # - version_status (draft/published/archived)
    # - is_current (Boolean)
    # - parent_version_id (UUID)
    # - version_metadata (JSONB)
    # - published_at, published_by
    # - archived_at, archived_by, archived_reason
```

### 2. Creating New Versions

```python
# Initial version
proposal_v1 = CapexProposal(
    proposal_number="CPX-2024-001",
    title="New Manufacturing Equipment",
    amount=150000,
    version="1.0.0"
)
session.add(proposal_v1)
await session.commit()

# Create version 2 with changes
proposal_v2 = proposal_v1.create_new_version(
    new_version="1.1.0",
    change_summary="Updated amount after vendor negotiation"
)
proposal_v2.amount = 140000  # Reduced amount
session.add(proposal_v2)

# Publish version 2
proposal_v2.publish(user_id=current_user.id)
await session.commit()
```

### 3. Querying Versions

```python
# Get current version
current = await session.execute(
    select(CapexProposal)
    .where(CapexProposal.proposal_number == "CPX-2024-001")
    .where(CapexProposal.is_current == True)
)

# Get version history
history = await session.execute(
    select(CapexProposal)
    .where(CapexProposal.proposal_number == "CPX-2024-001")
    .order_by(CapexProposal.version)
)

# Get version lineage
def get_version_lineage(proposal_id):
    WITH RECURSIVE lineage AS (
        SELECT * FROM capex_proposals WHERE id = :proposal_id
        UNION ALL
        SELECT p.* FROM capex_proposals p
        JOIN lineage l ON p.id = l.parent_version_id
    )
    SELECT * FROM lineage ORDER BY created_at;
```

## Entities to Version

### High Priority (Financial Impact)
1. **CapexProposal** - Track all changes to capital requests
2. **AOPProject** - Annual operating plan changes
3. **Budget** - Budget allocations and adjustments
4. **Contract** - Contract terms and amendments
5. **PurchaseOrder** - Order modifications

### Medium Priority (Operational Impact)
6. **WorkflowTemplate** - Workflow pattern changes
7. **WorkflowDefinition** - Workflow instance versions (already done)
8. **Policy** - Company policy updates
9. **Product** - Product catalog changes
10. **Pricing** - Price list versions

### Lower Priority (Reference Data)
11. **Vendor** - Vendor information updates
12. **Customer** - Customer data changes
13. **Employee** - Employee record updates
14. **Department** - Org structure changes

## Database Impact

### Storage Considerations
```sql
-- Before: Updates overwrite data
UPDATE capex_proposals SET amount = 140000 WHERE id = ?;

-- After: New record for each version
INSERT INTO capex_proposals (
    parent_version_id, version, amount, ...
) VALUES (?, '1.1.0', 140000, ...);
```

### Performance Optimizations
```sql
-- Indexes for versioned entities
CREATE INDEX idx_proposal_current ON capex_proposals(proposal_number) 
WHERE is_current = true;

CREATE INDEX idx_proposal_versions ON capex_proposals(proposal_number, version);

-- Partial index for active records only
CREATE INDEX idx_active_proposals ON capex_proposals(account_id, status) 
WHERE version_status = 'published' AND is_current = true;
```

## Migration Strategy

### Phase 1: Add Versioning Fields (Week 1)
```sql
ALTER TABLE capex_proposals ADD COLUMN version VARCHAR(50) DEFAULT '1.0.0';
ALTER TABLE capex_proposals ADD COLUMN version_status VARCHAR(20) DEFAULT 'published';
ALTER TABLE capex_proposals ADD COLUMN is_current BOOLEAN DEFAULT true;
ALTER TABLE capex_proposals ADD COLUMN parent_version_id UUID;
ALTER TABLE capex_proposals ADD COLUMN version_metadata JSONB DEFAULT '{}';
```

### Phase 2: Update Application Code (Week 2)
- Add VersionedEntityMixin to entities
- Update services to handle versions
- Update queries to filter by is_current

### Phase 3: Historical Data (Week 3)
- Mark existing records as version 1.0.0
- Set is_current = true for active records
- Archive old deleted records

## Benefits

1. **Complete Audit Trail**: Every change is preserved
2. **Time Travel**: Can see entity state at any point
3. **Compliance**: Meets regulatory requirements
4. **Rollback Capability**: Can revert to previous versions
5. **Concurrent Editing**: Multiple drafts can exist
6. **Change Attribution**: Know who changed what when

## Example: CapEx Proposal Lifecycle

```python
# Day 1: Initial submission
proposal = CapexProposal(
    proposal_number="CPX-2024-001",
    amount=150000,
    version="1.0.0",
    version_status="draft"
)

# Day 3: Submit for approval
proposal.publish(user_id)
# version="1.0.0", version_status="published", is_current=True

# Day 5: Finance requests changes
proposal_v2 = proposal.create_new_version("1.1.0", "Finance adjustments")
proposal_v2.amount = 140000
proposal_v2.justification += "\nCost optimization per finance review"

# Day 7: Approve updated version
proposal_v2.publish(user_id)
# v1: is_current=False
# v2: is_current=True

# Day 30: Audit review
audit_trail = get_version_history("CPX-2024-001")
# Returns: v1.0.0 (original) -> v1.1.0 (current)
```

## Best Practices

1. **Semantic Versioning**: Use MAJOR.MINOR.PATCH
   - MAJOR: Significant changes (1.0.0 -> 2.0.0)
   - MINOR: Regular updates (1.0.0 -> 1.1.0)
   - PATCH: Small fixes (1.0.0 -> 1.0.1)

2. **Change Summaries**: Always provide meaningful descriptions
   ```python
   new_version = entity.create_new_version(
       "2.0.0",
       change_summary="Restructured payment terms per legal review"
   )
   ```

3. **Metadata Tracking**: Use version_metadata for rich context
   ```python
   version_metadata = {
       'change_request_id': 'CR-2024-123',
       'approvers': ['user-1', 'user-2'],
       'review_notes': 'Approved by finance committee',
       'related_documents': ['doc-1', 'doc-2']
   }
   ```

4. **Query Optimization**: Always filter by is_current for active records
   ```python
   # Good - uses index
   SELECT * FROM capex_proposals 
   WHERE is_current = true AND account_id = ?
   
   # Avoid - scans all versions
   SELECT * FROM capex_proposals 
   WHERE account_id = ?
   ```

## Reporting & Analytics

### Version Analytics
```sql
-- Version creation frequency
SELECT 
    DATE_TRUNC('month', created_at) as month,
    COUNT(*) as new_versions
FROM capex_proposals
GROUP BY month;

-- Average versions per proposal
SELECT 
    proposal_number,
    COUNT(*) as version_count
FROM capex_proposals
GROUP BY proposal_number;

-- Change velocity
SELECT 
    proposal_number,
    MAX(version) as latest_version,
    COUNT(*) as total_changes,
    MAX(created_at) - MIN(created_at) as lifecycle_duration
FROM capex_proposals
GROUP BY proposal_number;
```

## Conclusion

Universal versioning provides:
- **Immutable history** for audit and compliance
- **Safe concurrent operations** without conflicts
- **Rich metadata** for change tracking
- **Flexible rollback** capabilities
- **Clear change attribution**

Apply this pattern to any entity that needs change tracking, audit trails, or compliance requirements.