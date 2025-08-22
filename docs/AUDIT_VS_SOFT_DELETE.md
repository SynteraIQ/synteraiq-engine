# Soft Delete vs Audit Trail: Comprehensive Analysis

## Executive Summary

**Recommendation**: Use **BOTH** - Soft Delete for operational needs + Audit Trail for compliance

## Comparison Matrix

| Aspect | Soft Delete Only | Audit Trail Only | Both (Recommended) |
|--------|-----------------|------------------|-------------------|
| **Track Deletions** | ✅ Yes | ✅ Yes | ✅ Yes |
| **Track Updates** | ❌ No | ✅ Yes | ✅ Yes |
| **Track Creates** | ❌ No | ✅ Yes | ✅ Yes |
| **Restore Capability** | ✅ Easy | ⚠️ Complex | ✅ Easy |
| **Referential Integrity** | ✅ Preserved | ❌ Broken | ✅ Preserved |
| **Query Performance** | ✅ Good | ⚠️ Requires JOINs | ✅ Good |
| **Storage Overhead** | ✅ Minimal | ⚠️ High | ⚠️ Moderate |
| **Compliance Ready** | ⚠️ Limited | ✅ Full | ✅ Full |
| **Change History** | ❌ No | ✅ Complete | ✅ Complete |
| **Who/When/Why** | ⚠️ Delete only | ✅ All actions | ✅ All actions |

## Three Approaches Detailed

### 1. Soft Delete Only (Basic)

```python
class Entity(BaseEntity, SoftDeleteMixin):
    pass

# Tracks:
# - When deleted
# - Who deleted
# - Why deleted
# - Can restore

# Doesn't track:
# - Updates history
# - Previous values
# - Multiple deletes/restores
```

**Use When:**
- Simple CRUD applications
- No compliance requirements
- Limited audit needs
- Performance is critical

### 2. Audit Trail Only (Complex)

```python
class Entity(BaseEntity, AuditMixin):
    pass

# Tracks:
# - All changes
# - Complete history
# - Who/when/why for everything

# Issues:
# - Breaks foreign keys on delete
# - Complex restore logic
# - Performance overhead
```

**Use When:**
- Read-heavy systems
- Compliance is critical
- Don't need to restore
- Can handle broken references

### 3. Both: Soft Delete + Audit Trail (Recommended)

```python
class Entity(BaseEntity, SoftDeleteMixin, AuditMixin):
    pass

# Benefits:
# - Operational efficiency (soft delete)
# - Complete audit trail (compliance)
# - Easy restoration
# - Preserved integrity
# - Best of both worlds
```

**Use When:**
- Financial systems (CapEx)
- Healthcare systems
- Government systems
- Any system needing compliance

## Implementation Strategy for CapEx System

### Phase 1: Soft Delete (Immediate)
Add `SoftDeleteMixin` to critical entities:
- CapExProposal
- ApprovalStep
- WorkflowDefinition
- Department
- User (already has it)
- Account (already has it)

### Phase 2: Audit Trail (Next Sprint)
Add `AuditMixin` for compliance:
- Track all changes
- Store in separate audit_logs table
- Immutable records
- Query optimization

### Phase 3: Versioning (Future)
Add `VersionedEntityMixin` for:
- Contracts
- Approval rules
- Workflow definitions
- Critical documents

## Code Examples

### 1. Entity with Soft Delete
```python
from core_platform.entities.audit_mixins import SoftDeleteMixin

class CapExProposal(BaseEntity, SoftDeleteMixin):
    """Proposal with soft delete capability."""
    proposal_no: str
    amount: Decimal
    status: str
```

### 2. Repository Integration
```python
class ProposalRepository(BaseRepository[CapExProposal]):
    async def delete_proposal(
        self,
        proposal_id: UUID,
        user_id: UUID,
        reason: str
    ) -> bool:
        """Delete with audit trail."""
        proposal = await self.get_by_id(proposal_id)
        if not proposal:
            return False
        
        # Soft delete with metadata
        proposal.soft_delete(user_id=user_id, reason=reason)
        
        # Create audit entry
        audit = proposal.track_delete(user_id=user_id, reason=reason)
        self.session.add(audit)
        
        await self.flush()
        return True
```

### 3. Service Layer
```python
class ProposalService:
    @transactional()
    async def delete_proposal(
        self,
        proposal_id: UUID,
        user: User,
        reason: str
    ):
        """Business logic for deletion."""
        proposal = await self.repo.get_by_id(proposal_id)
        
        # Check permissions
        if not user.can_delete(proposal):
            raise PermissionDenied()
        
        # Check business rules
        if proposal.status == "APPROVED":
            raise ValidationException("Cannot delete approved proposals")
        
        # Perform soft delete with audit
        await self.repo.delete_proposal(
            proposal_id,
            user.id,
            reason
        )
        
        # Send notifications
        await self.notify_deletion(proposal, user, reason)
```

### 4. Querying with Soft Delete
```python
# BaseRepository automatically excludes deleted
proposals = await repo.find_many(
    filters={"status": "DRAFT"}
)  # Only returns non-deleted

# Include deleted when needed
all_proposals = await repo.find_many(
    filters={"status": "DRAFT"},
    include_deleted=True  # Override default
)

# Find only deleted
deleted = await repo.find_many(
    filters={"deleted_at": {"not": None}}
)
```

### 5. Restoration
```python
@transactional()
async def restore_proposal(
    proposal_id: UUID,
    user_id: UUID
):
    """Restore a deleted proposal."""
    proposal = await repo.get_by_id(
        proposal_id,
        include_deleted=True
    )
    
    if not proposal or not proposal.is_deleted:
        raise ValidationException("Proposal not found or not deleted")
    
    # Restore
    proposal.restore(user_id=user_id)
    
    # Audit the restoration
    audit = proposal.track_restore(user_id=user_id)
    session.add(audit)
    
    await session.flush()
```

## Performance Considerations

### Soft Delete Performance
```sql
-- Automatic index on deleted_at
CREATE INDEX ix_proposals_not_deleted 
ON proposals(deleted_at) 
WHERE deleted_at IS NULL;

-- Query performance: FAST
SELECT * FROM proposals 
WHERE deleted_at IS NULL 
AND status = 'DRAFT';
```

### Audit Trail Performance
```sql
-- Separate table, no JOINs needed for normal queries
-- Audit queries are separate concern

-- Recent changes: FAST with proper index
SELECT * FROM audit_logs 
WHERE entity_type = 'CapExProposal' 
AND entity_id = ? 
ORDER BY timestamp DESC;
```

## Migration SQL

```sql
-- Add soft delete columns to existing tables
ALTER TABLE capex_proposals
ADD COLUMN deleted_at TIMESTAMP WITH TIME ZONE,
ADD COLUMN deleted_by UUID REFERENCES users(id),
ADD COLUMN delete_reason VARCHAR(500);

-- Add partial unique constraint
ALTER TABLE capex_proposals
ADD CONSTRAINT uq_proposal_no_active
UNIQUE (proposal_no)
WHERE deleted_at IS NULL;

-- Create audit table
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type VARCHAR(100) NOT NULL,
    entity_id UUID,
    action VARCHAR(50) NOT NULL,
    user_id UUID REFERENCES users(id),
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    old_values JSONB,
    new_values JSONB,
    reason VARCHAR(500),
    metadata JSONB,
    request_id VARCHAR(100),
    session_id VARCHAR(100),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes for audit table
CREATE INDEX ix_audit_entity ON audit_logs(entity_type, entity_id, timestamp);
CREATE INDEX ix_audit_user ON audit_logs(user_id, timestamp);
CREATE INDEX ix_audit_recent ON audit_logs(timestamp) 
WHERE timestamp > NOW() - INTERVAL '30 days';
```

## Compliance Benefits

### With Both Approaches:

1. **SOX Compliance** ✅
   - Complete audit trail
   - Immutable history
   - Who/when/why tracking

2. **GDPR Compliance** ✅
   - Soft delete preserves data
   - Audit trail for accountability
   - Can implement "right to be forgotten" properly

3. **HIPAA Compliance** ✅
   - Access logging
   - Change tracking
   - Data retention policies

4. **Financial Audits** ✅
   - Complete transaction history
   - Approval trails
   - Restoration capability

## Decision Matrix

| If you need... | Use... |
|---------------|--------|
| Simple delete/undelete | Soft Delete only |
| Complete change history | Audit Trail |
| Compliance + Operations | Both |
| Versioning of documents | VersionedEntityMixin |
| Immutable records | Audit Trail |
| Query performance | Soft Delete |
| Storage efficiency | Soft Delete only |
| Debugging capabilities | Audit Trail |

## Final Recommendation for CapEx System

```python
# For all business entities
class CapExProposal(BaseEntity, SoftDeleteMixin, AuditMixin):
    """Full tracking for compliance and operations."""
    __audit_fields__ = ['amount', 'status', 'approver_id']  # Track specific fields
    
# For reference data
class Department(BaseEntity, SoftDeleteMixin):
    """Simple soft delete for reference data."""
    
# For immutable logs
class WorkflowRun(BaseEntity):
    """No soft delete - these are immutable."""
```

## Summary

✅ **Use Soft Delete for:**
- Operational efficiency
- Easy restoration
- Maintaining referential integrity
- Query performance

✅ **Add Audit Trail for:**
- Compliance requirements
- Change tracking
- Debugging and support
- Security monitoring

✅ **Best Practice:**
- Start with SoftDeleteMixin (immediate benefit)
- Add AuditMixin for critical entities
- Use VersionedEntityMixin for documents
- Keep audit_logs in separate table
- Index appropriately for performance