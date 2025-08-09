# ADR-001: Workflow Definition Versioning Strategy

**Status**: Proposed  
**Date**: 2024-01-20  
**Decision Makers**: Engineering Team, Product Team

## Context

The SynteraIQ Engine needs to manage workflow definitions for critical business processes like CapEx approvals. These workflows must support:

1. **Version Control**: Track changes over time
2. **Auditability**: Maintain complete history for compliance
3. **User Choice**: Allow users to select specific versions
4. **Atomicity**: Prevent partial updates and data corruption
5. **Immutability**: Ensure executed workflows cannot be altered

### Current Problem

The initial design allowed updating WorkflowDefinition records in place, which creates:
- **Atomicity Issues**: Version history could be created without the main record being updated
- **Audit Concerns**: Original definitions could be lost when updated
- **Concurrency Issues**: Multiple updates could cause race conditions

## Decision

We will implement **immutable workflow definitions** where each version is a separate, unchangeable record.

### Option 1: Mutable Definitions (Current/Rejected)

```python
# Single record updated for each version
class WorkflowDefinition:
    id: UUID
    version: str  # Updated in place
    schema: dict  # Modified directly
    
# Separate history table
class WorkflowDefinitionVersion:
    definition_id: UUID  # FK to main record
    version: str
    snapshot: dict
```

**Pros:**
- Less storage (single current record)
- Simpler queries for current version

**Cons:**
- ❌ Atomicity issues during updates
- ❌ Risk of losing audit trail
- ❌ Complex transaction management
- ❌ Race conditions possible

### Option 2: Immutable Definitions (Chosen)

```python
# Each version is a new record
class WorkflowDefinition:
    id: UUID  # New UUID for each version
    slug: str  # Identifies the workflow
    version: str  # Part of the record
    schema: dict  # Never modified after creation
    status: str  # draft|published|archived
    parent_version_id: UUID  # Links versions
```

**Pros:**
- ✅ Atomic operations (create or not)
- ✅ Complete audit trail
- ✅ No update conflicts
- ✅ Natural version history
- ✅ Can run any version

**Cons:**
- More storage (record per version)
- Need to manage status transitions

## Consequences

### Positive

1. **Data Integrity**: No partial updates possible
2. **Audit Compliance**: Every version preserved
3. **User Flexibility**: Can select any version
4. **Simpler Code**: No complex update logic
5. **Performance**: No locking for updates

### Negative

1. **Storage**: More database records
2. **Migration**: Need to migrate existing data
3. **Complexity**: Status management across versions

### Neutral

1. **Queries**: Different patterns for version selection
2. **UI Changes**: Need version selector component

## Implementation Plan

### Phase 1: Create New Schema (Week 1)
- Create `workflow_definitions_v2` table
- Implement `WorkflowVersionManager`
- Add version selection APIs

### Phase 2: Dual Support (Week 2-3)
- Support both v1 and v2 in `WorkflowRun`
- Update UI to show versions
- Create migration tools

### Phase 3: Migration (Week 4)
- Migrate existing definitions to v2
- Update all APIs to use v2
- Test with production data

### Phase 4: Cleanup (Week 5)
- Remove v1 code
- Archive old tables
- Update documentation

## Sample Code

### Creating a New Version
```python
# Atomic operation - single record creation
new_version = WorkflowDefinition(
    id=uuid4(),  # New ID
    slug="capex-approval",
    version="2.0.0",
    parent_version_id=current.id,
    schema={...},  # New schema
    status="draft",
    change_summary="Added board approval for >10M"
)
session.add(new_version)
await session.commit()  # Either succeeds or fails completely
```

### Publishing a Version (Atomic)
```python
async with session.begin():
    # All in one transaction
    # 1. Archive current published
    await archive_published(slug)
    # 2. Publish new version  
    new_version.status = "published"
    new_version.published_at = now()
    # 3. Update latest flag
    new_version.is_latest = True
# Commits or rollbacks everything
```

### Selecting a Version
```python
# Default: use published
definition = get_published("capex-approval")

# User choice: specific version
definition = get_version("capex-approval", "1.2.0")

# List all available
versions = list_versions("capex-approval")
# Returns: [2.0.0 (published), 1.2.0 (archived), 1.0.0 (archived)]
```

## Alternatives Considered

### Alternative 1: Event Sourcing
Store all changes as events and rebuild current state.

**Rejected because:**
- Too complex for current needs
- Performance overhead
- Difficult to query

### Alternative 2: Git-style Versioning
Use content-addressable storage with Git-like commits.

**Rejected because:**
- Over-engineered for workflow definitions
- Complex for non-technical users
- Hard to integrate with SQL

### Alternative 3: Soft Updates
Keep single record but track all changes in JSON columns.

**Rejected because:**
- Still has atomicity issues
- Complex JSON queries
- Difficult to rollback

## References

- [Martin Fowler: Immutable Objects](https://martinfowler.com/bliki/ImmutableObject.html)
- [Event Sourcing Pattern](https://docs.microsoft.com/en-us/azure/architecture/patterns/event-sourcing)
- [Semantic Versioning](https://semver.org/)

## Decision Outcome

**Approved**: We will implement immutable workflow definitions where each version is a new record, ensuring atomicity, auditability, and user flexibility.

**Approval Date**: 2024-01-20  
**Approved By**: [Engineering Lead, Product Manager]