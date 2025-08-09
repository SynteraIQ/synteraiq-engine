# Workflow Version Strategy

## Overview

This document outlines the versioning strategy for workflow definitions in the SynteraIQ Engine, addressing critical concerns around atomicity, auditability, and user flexibility.

## Problem Statement

### Requirements
1. **Atomicity**: Version updates must be atomic - no partial updates
2. **Auditability**: Complete history of all versions and what was executed
3. **User Choice**: Users should be able to select which version to use
4. **Immutability**: Once a workflow runs, its definition must never change
5. **Compliance**: Financial regulations require exact audit trails

### Challenges with Mutable Definitions
- Risk of partial updates during version changes
- Race conditions when updating active workflows
- Lost history when definitions are modified
- Compliance issues when audit trail is incomplete

## Solution: Immutable Workflow Definitions

### Core Principle
**Each version is a new, immutable record** - we never update existing workflow definitions.

### Architecture

```mermaid
graph TD
    WD1[WorkflowDefinition v1.0.0<br/>Status: archived]
    WD2[WorkflowDefinition v1.1.0<br/>Status: archived]
    WD3[WorkflowDefinition v2.0.0<br/>Status: published]
    WD4[WorkflowDefinition v2.1.0<br/>Status: draft]
    
    WR1[WorkflowRun<br/>Using v1.0.0]
    WR2[WorkflowRun<br/>Using v1.1.0]
    WR3[WorkflowRun<br/>Using v2.0.0]
    
    WR1 -->|immutable link| WD1
    WR2 -->|immutable link| WD2
    WR3 -->|immutable link| WD3
    
    WD1 -->|parent| WD2
    WD2 -->|parent| WD3
    WD3 -->|parent| WD4
```

## Implementation Details

### 1. Database Schema

```sql
CREATE TABLE workflow_definitions (
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    
    -- Identity
    slug VARCHAR(255) NOT NULL,  -- e.g., "capex-approval"
    version VARCHAR(50) NOT NULL, -- e.g., "1.2.0"
    
    -- Version lineage
    parent_version_id UUID REFERENCES workflow_definitions(id),
    is_latest BOOLEAN DEFAULT FALSE,
    
    -- Status lifecycle
    status VARCHAR(20) NOT NULL, -- draft|published|archived|deprecated
    
    -- Immutable content
    schema_json JSONB NOT NULL,  -- The actual workflow definition
    
    -- Change tracking
    change_summary TEXT,
    change_type VARCHAR(20), -- major|minor|patch
    
    -- Audit
    created_by UUID NOT NULL,
    created_at TIMESTAMP NOT NULL,
    published_at TIMESTAMP,
    published_by UUID,
    
    -- Constraints
    UNIQUE(account_id, slug, version),
    UNIQUE(account_id, slug, status) WHERE status = 'published'
);
```

### 2. Version Lifecycle

```python
# Version States
DRAFT      → Being edited, not usable for execution
PUBLISHED  → Active and available for new workflow runs
ARCHIVED   → Replaced by newer version, kept for history
DEPRECATED → Marked for removal, not recommended for use
```

### 3. Atomic Publishing Process

```python
async def publish_version(definition_id: UUID):
    """Atomically publish a new version."""
    async with session.begin():  # Single transaction
        # 1. Archive current published version
        await archive_current_published(slug)
        
        # 2. Update is_latest flags
        await clear_latest_flags(slug)
        
        # 3. Publish new version
        await set_published(definition_id)
        await set_latest(definition_id)
    # All succeed or all rollback!
```

## Version Selection Strategies

### 1. Default Strategy (Latest Published)
```python
# API uses latest published by default
GET /api/workflows/capex-approval/start
→ Uses version 2.0.0 (latest published)
```

### 2. Explicit Version Selection
```python
# User can specify version
GET /api/workflows/capex-approval/start?version=1.2.0
→ Uses specifically version 1.2.0
```

### 3. UI Version Selector
```typescript
interface VersionSelectorProps {
  slug: string;
  onVersionSelect: (version: string | null) => void;
}

// Shows all available versions
// User can choose:
// - "Latest Published" (null)
// - "v2.0.0 ⭐ ✓" (current)
// - "v1.2.0" (older)
// - "v1.1.0" (older)
```

## Workflow Run Linkage

### Each WorkflowRun MUST Have:

```python
class WorkflowRun:
    # Required links to definition
    definition_id: UUID           # Which definition (immutable)
    definition_version: str       # Version string for quick reference
    definition_snapshot: dict     # Complete copy of definition
    
    # Why all three?
    # - definition_id: For relationships and queries
    # - definition_version: For quick version identification
    # - definition_snapshot: For complete audit trail
```

### Snapshot Importance

The `definition_snapshot` is critical because:
1. **Immutability**: Even if definition record is deleted, run has complete data
2. **Performance**: No joins needed to get workflow structure
3. **Compliance**: Proves exactly what was executed
4. **Debugging**: Can replay exact workflow logic

## Benefits of This Approach

### ✅ Atomicity
- No partial updates possible
- Version publishing is atomic transaction
- Either complete success or complete rollback

### ✅ Auditability
```sql
-- Complete version history
SELECT version, status, published_at, change_summary
FROM workflow_definitions
WHERE slug = 'capex-approval'
ORDER BY created_at DESC;

-- What was executed for a specific run
SELECT 
    wr.id,
    wd.version,
    wr.definition_snapshot
FROM workflow_runs wr
JOIN workflow_definitions wd ON wr.definition_id = wd.id
WHERE wr.id = ?;
```

### ✅ User Flexibility
- Can run older versions if needed
- Can compare versions before selection
- Can test draft versions (with permission)

### ✅ Compliance
- Immutable audit trail
- Complete execution history
- Regulatory compliance for financial workflows

## Migration Strategy

### Phase 1: Dual Support
```python
class WorkflowRun:
    # Support both old and new
    definition_id_v1 = Column(ForeignKey("workflow_definitions_v1.id"))
    definition_id_v2 = Column(ForeignKey("workflow_definitions_v2.id"))
    
    @property
    def definition(self):
        return self.definition_v2 or self.definition_v1
```

### Phase 2: Migration
1. Create v2 definitions for all active v1 workflows
2. Update UI to use v2 API
3. Migrate existing runs to reference v2 definitions
4. Deprecate v1 tables

### Phase 3: Cleanup
1. Archive v1 tables
2. Remove dual support code
3. Enforce v2 only

## API Examples

### List Available Versions
```http
GET /api/workflow-definitions/capex-approval/versions

Response:
[
  {
    "id": "def-789",
    "version": "2.0.0",
    "status": "published",
    "is_latest": true,
    "published_at": "2024-01-15T10:00:00Z",
    "change_summary": "Added board approval for amounts > 10M"
  },
  {
    "id": "def-456",
    "version": "1.2.0",
    "status": "archived",
    "published_at": "2023-12-01T10:00:00Z",
    "change_summary": "Updated CFO threshold to 5M"
  }
]
```

### Start Workflow with Version
```http
POST /api/workflows/start
{
  "slug": "capex-approval",
  "version": "1.2.0",  // Optional - uses latest if not specified
  "payload": {
    "proposal_id": "prop-123",
    "amount": 5000000
  }
}

Response:
{
  "workflow_run_id": "run-456",
  "definition_version": "1.2.0",
  "status": "running"
}
```

## Best Practices

### 1. Version Numbering
Follow semantic versioning:
- **Major** (1.0.0 → 2.0.0): Breaking changes, different approval flow
- **Minor** (1.0.0 → 1.1.0): New features, additional steps
- **Patch** (1.0.0 → 1.0.1): Bug fixes, threshold adjustments

### 2. Change Documentation
Always include meaningful `change_summary`:
```python
new_version = create_version(
    parent=current_version,
    version="2.0.0",
    change_summary="Added board approval step for amounts exceeding 10M INR"
)
```

### 3. Testing Strategy
```python
# Test with draft version before publishing
draft_version = create_draft_version(...)
test_run = execute_test_workflow(draft_version)
if test_run.successful:
    publish_version(draft_version)
```

### 4. Deprecation Policy
```python
# Mark old versions as deprecated
# But NEVER delete - keep for audit trail
deprecate_version(
    version_id="def-123",
    reason="Security vulnerability in approval logic",
    deprecated_by=admin_user
)
```

## Security Considerations

### 1. Version Access Control
```python
# Only admins can publish
@requires_permission("workflow.publish")
async def publish_version(...)

# Users can only execute published versions
@requires_permission("workflow.execute")
async def start_workflow(version: str = None):
    if version and not is_published(version):
        raise Forbidden("Cannot execute non-published version")
```

### 2. Audit Logging
```python
# Log all version operations
audit_log.record({
    "action": "workflow.version.published",
    "definition_id": definition_id,
    "version": "2.0.0",
    "published_by": user_id,
    "timestamp": datetime.utcnow()
})
```

## Conclusion

The immutable workflow definition strategy provides:
- **Atomicity** through single-record creation
- **Auditability** through complete version history
- **Flexibility** through user version selection
- **Compliance** through immutable snapshots

This approach ensures data integrity while maintaining the flexibility needed for enterprise workflow management.