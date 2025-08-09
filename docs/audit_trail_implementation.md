# Immutable Audit Trail Implementation

## Overview
The system implements an immutable audit trail for compliance through multiple layers of data persistence that ensure every action, decision, and configuration is permanently recorded and cannot be altered.

## Key Components

### 1. Definition Snapshots in Workflow Runs
```python
# When a workflow starts, it captures the EXACT definition at that moment
workflow_run = WorkflowRun(
    definition_id=definition.id,
    definition_version="1.2.0",
    definition_snapshot={  # IMMUTABLE - Never changes after creation
        "name": "CapEx Approval v1.2.0",
        "steps": [...],
        "approval_matrix": {...},
        "sla_days": 5,
        "captured_at": "2024-01-15T10:30:00Z"
    },
    context={...}  # Runtime data
)
```

**Why this matters for compliance:**
- Even if the workflow definition is later modified or deleted, we have the EXACT rules that were applied
- Auditors can see precisely what approval logic was in effect when a decision was made
- Cannot be tampered with after the fact

### 2. Version History Never Deleted
```python
# Every change creates a new version - old versions are NEVER modified
class WorkflowDefinitionVersion:
    schema_snapshot = Column(JSONB, nullable=False)  # Complete definition
    metadata_snapshot = Column(JSONB, nullable=False)  # All metadata
    created_by = Column(UUID, nullable=False)  # Who made this version
    created_at = Column(DateTime, nullable=False)  # When it was created
    
    # No update operations allowed on this table!
```

### 3. Status Transitions are One-Way
```python
@validates('status')
def validate_status_transition(self, key, new_status):
    """Enforce one-way status flow for audit integrity"""
    if old_status == WorkflowDefinitionStatus.PUBLISHED and 
       new_status == WorkflowDefinitionStatus.DRAFT:
        raise ValueError("Cannot move published workflow back to draft")
    
    if old_status == WorkflowDefinitionStatus.DEPRECATED:
        raise ValueError("Cannot change status of deprecated workflow")
```

### 4. Complete Audit Fields
Every entity tracks:
- `created_by` - WHO created it
- `created_at` - WHEN it was created  
- `updated_by` - WHO last modified it
- `updated_at` - WHEN it was last modified
- `published_by` - WHO published it
- `published_at` - WHEN it was published
- `deprecated_by` - WHO deprecated it
- `deprecated_at` - WHEN it was deprecated

### 5. StepRun Audit Trail
```python
class StepRun:
    # Records every action in workflow execution
    workflow_run_id = Column(UUID)  # Links to the run
    step_id = Column(String)  # Which step
    status = Column(Enum)  # What happened
    assigned_to = Column(ARRAY(String))  # Who was assigned
    approvals_received = Column(ARRAY(String))  # Who approved
    started_at = Column(DateTime)  # When it started
    completed_at = Column(DateTime)  # When it finished
    
    # This creates a complete timeline of events
```

## Compliance Scenarios

### Scenario 1: SOX Audit - "Who approved this $5M CapEx?"
```sql
-- Query the immutable audit trail
SELECT 
    wr.definition_snapshot->>'name' as workflow_used,
    wr.definition_snapshot->'approval_matrix' as approval_rules,
    sr.step_id,
    sr.assigned_to,
    sr.approvals_received,
    sr.completed_at,
    u.name as approver_name
FROM workflow_runs wr
JOIN step_runs sr ON sr.workflow_run_id = wr.id
JOIN users u ON u.id = ANY(sr.approvals_received)
WHERE wr.target_entity_id = 'capex-proposal-uuid'
ORDER BY sr.completed_at;
```

Result: Complete chain of who approved what and when, with the EXACT rules in effect at that time.

### Scenario 2: Regulatory Review - "Show all changes to approval workflows"
```sql
-- Every version is preserved
SELECT 
    wdv.version_tag,
    wdv.change_summary,
    wdv.created_by,
    wdv.created_at,
    wdv.schema_snapshot,
    u.name as changed_by
FROM workflow_definition_versions wdv
JOIN users u ON u.id = wdv.created_by
WHERE wdv.definition_id = 'workflow-uuid'
ORDER BY wdv.version_number;
```

Result: Complete history of every change, who made it, and what changed.

### Scenario 3: Forensic Analysis - "Was the approval matrix tampered with?"
```python
# The snapshot proves what was in effect
def verify_approval_integrity(workflow_run_id):
    run = session.query(WorkflowRun).get(workflow_run_id)
    
    # Compare snapshot with what should have been in effect
    expected_version = session.query(WorkflowDefinitionVersion).filter(
        WorkflowDefinitionVersion.definition_id == run.definition_id,
        WorkflowDefinitionVersion.version_tag == run.definition_version
    ).first()
    
    # If these don't match, something was tampered with
    return run.definition_snapshot == expected_version.schema_snapshot
```

## Implementation Benefits

### 1. **Legal Defensibility**
- Can prove exactly what rules were in effect for any decision
- Complete chain of custody for all approvals
- Timestamps are server-generated and immutable

### 2. **Regulatory Compliance**
- SOX: Complete audit trail of financial approvals
- ISO 27001: Change management and access control records
- GDPR: Data processing activity records

### 3. **Forensic Capability**
- Can reconstruct exact state at any point in time
- Can detect tampering attempts (snapshots won't match versions)
- Can trace all actions back to specific users

### 4. **Business Continuity**
- Even if current definitions are corrupted, historical runs have complete data
- Can rollback to any previous version using preserved snapshots
- No single point of failure for audit data

## Database-Level Protections

### 1. **JSONB Immutability**
```sql
-- PostgreSQL trigger to prevent updates to snapshots
CREATE TRIGGER prevent_snapshot_update
BEFORE UPDATE ON workflow_runs
FOR EACH ROW
WHEN (OLD.definition_snapshot IS DISTINCT FROM NEW.definition_snapshot)
EXECUTE FUNCTION raise_exception('Definition snapshot cannot be modified');
```

### 2. **Write-Once Tables**
```sql
-- Version tables only allow INSERT, never UPDATE
REVOKE UPDATE ON workflow_definition_versions FROM ALL;
GRANT INSERT, SELECT ON workflow_definition_versions TO app_user;
```

### 3. **Audit Log Table** (Optional Enhancement)
```sql
CREATE TABLE audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    table_name VARCHAR(100) NOT NULL,
    record_id UUID NOT NULL,
    action VARCHAR(20) NOT NULL, -- INSERT, UPDATE, DELETE
    old_data JSONB,
    new_data JSONB,
    user_id UUID NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    ip_address INET,
    session_id VARCHAR(255)
);

-- This table is INSERT-ONLY
REVOKE UPDATE, DELETE ON audit_log FROM ALL;
```

## Verification Queries

### Check Integrity
```sql
-- Verify all workflow runs have snapshots
SELECT COUNT(*) as missing_snapshots
FROM workflow_runs
WHERE definition_snapshot = '{}' OR definition_snapshot IS NULL;

-- Verify version history is complete
SELECT 
    wd.id,
    wd.name,
    COUNT(wdv.id) as version_count,
    MAX(wdv.version_number) as max_version
FROM workflow_definitions wd
LEFT JOIN workflow_definition_versions wdv ON wdv.definition_id = wd.id
GROUP BY wd.id, wd.name
HAVING COUNT(wdv.id) = 0;
```

## Summary

The immutable audit trail is achieved through:

1. **Snapshot Capture**: Every execution captures the complete definition
2. **Version Preservation**: All versions are kept forever
3. **One-Way Status Flow**: Prevents rollback of critical states
4. **Comprehensive Tracking**: Who, what, when for every action
5. **Database Constraints**: Enforced at the lowest level
6. **No Deletions**: Only new records, never modifications

This ensures that for any compliance audit or investigation, we can provide:
- Exact rules in effect at any point in time
- Complete chain of approvals and decisions
- Proof of no tampering or backdating
- Full traceability to individual users
- Reconstruction capability for any historical event