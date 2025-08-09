# MVP Workflow System Checklist

## Timeline: 2 Days to Testing

### Day 1: Core Implementation

#### ✅ Entity Structure (Morning)

**1. WorkflowDefinition** (`workflow_definitions`)
- [x] Multi-tenancy: `account_id`, `workspace_id`
- [x] Identity: `slug`, `version`, `name`
- [x] Status: `draft`, `published`, `archived`
- [x] Content: `schema_json` (contains step_groups, flow)
- [x] Configuration: `ui_config`, `dop_rules`, `role_mappings`
- [x] Thresholds: `auto_threshold`, `enterprise_threshold`, `board_threshold`
- [x] Immutable after creation

**2. WorkflowRun** (`workflow_runs`)
- [x] REQUIRED: `definition_id`, `definition_version`, `definition_snapshot`
- [x] Target: `target_entity_type`, `target_entity_id`
- [x] Execution: `status`, `current_group_id`, `current_step_id`
- [x] Context: `context`, `outputs`
- [x] Multi-tenancy: `account_id`, `workspace_id`

**3. StepRun** (`step_runs`)
- [x] Identity: `workflow_run_id`, `group_id`, `step_id`
- [x] Type: `step_type`, `agent_type`
- [x] Assignment: `assigned_to[]`, `min_approvals`
- [x] DoP: `dop_level`, `routed_to`
- [x] Data: `inputs`, `outputs`, `metadata`
- [x] Status: `status`, `error_message`

**4. WorkflowApproval** (`workflow_approvals`)
- [x] Links: `step_run_id`, `workflow_run_id`
- [x] Decision: `action`, `comments`, `attachments`
- [x] Approver: `approver_id`, `approver_role`
- [x] Delegation: `delegated_from`, `delegation_reason`

**5. WorkflowComment** (`workflow_comments`)
- [x] Links: `workflow_run_id`, `step_run_id`
- [x] Content: `comment_type`, `content`, `attachments`
- [x] Meeting: `meeting_requested`, `meeting_scheduled_at`
- [x] Threading: `parent_comment_id`

#### 📋 SQL Schema (Afternoon)

```sql
-- Run this to create all tables
-- Location: scripts/db/workflow_tables.sql
```

Key constraints:
- `workflow_runs.definition_id` NOT NULL
- `workflow_runs.definition_version` NOT NULL
- `workflow_runs.definition_snapshot` NOT NULL
- Unique: `(account_id, slug, version)` on definitions
- Unique: `(workflow_run_id, step_id)` on step_runs

### Day 2: Integration & Testing

#### 🔄 Workflow Creation Flow

1. **Create/Get WorkflowDefinition**
```python
# Either create new or get existing
definition = await workflow_def_repo.create_or_get_capex_definition(
    account_id=account_id,
    slug="capex-approval",
    version="1.0.0",
    schema_json={...}  # From workflow builder
)
```

2. **Create WorkflowRun**
```python
# MUST have all three
workflow_run = await workflow_repo.create_run_with_snapshot(
    definition_id=definition.id,  # Required
    definition_version=definition.version,  # Required
    definition_snapshot=definition.schema_json,  # Required
    target_entity_type="CapexProposal",
    target_entity_id=proposal.id
)
```

3. **Create Initial StepRuns**
```python
step_runs = await workflow_repo.seed_initial_steps(
    run_id=workflow_run.id,
    definition_snapshot=definition.schema_json,
    only_first_group=True  # Start with first group only
)
```

#### 🎯 Critical Validations

**Before Testing:**

1. **Database Constraints**
   - [ ] All NOT NULL constraints in place
   - [ ] Foreign keys properly set
   - [ ] Indexes created for performance

2. **Repository Methods**
   - [ ] `create_run_with_snapshot` validates required fields
   - [ ] `seed_initial_steps` extracts from snapshot correctly
   - [ ] Approval recording updates arrays properly

3. **Workflow Builder**
   - [ ] Generates correct structure with step_groups
   - [ ] Includes all required fields in steps
   - [ ] DoP rules properly configured

4. **API Endpoints**
   - [ ] `/api/capex/proposals` creates all entities
   - [ ] `/api/workflows/{id}` returns full structure
   - [ ] `/api/workflows/steps/{id}/decision` records approvals

#### 🧪 Test Scenarios

**Scenario 1: Basic CapEx Submission**
```python
# 1. Submit proposal for 25L (requires Finance L1)
# 2. Verify WorkflowDefinition created
# 3. Verify WorkflowRun has snapshot
# 4. Verify StepRun created for finance_approval
# 5. Record approval
# 6. Verify next step activated
```

**Scenario 2: High Value CapEx**
```python
# 1. Submit proposal for 2Cr (requires CFO)
# 2. Verify DoP routing to CFO
# 3. Verify escalation steps created
```

**Scenario 3: Resubmission**
```python
# 1. Submit proposal
# 2. Reject at finance level
# 3. Resubmit with changes
# 4. Verify new WorkflowRun created
# 5. Verify links to same WorkflowDefinition
```

#### 🚨 Common Issues to Check

1. **Missing Fields**
   - Ensure all entities have `created_at`, `updated_at`
   - Check BaseEntity inheritance

2. **JSON Structure**
   - Validate `schema_json` has complete structure
   - Ensure `definition_snapshot` is deep copy

3. **Status Management**
   - WorkflowRun status transitions
   - StepRun status updates
   - Proposal status sync

4. **Multi-tenancy**
   - All queries filtered by `account_id`
   - Workspace isolation where applicable

### Final Checklist Before Testing

#### Database Ready
- [ ] Run `task setup:fresh` to create clean schema
- [ ] Verify all tables created
- [ ] Check foreign key relationships

#### Test Data Ready
- [ ] Test account exists (test@example.com)
- [ ] Roles configured (FINANCE_TEAM, CFO, etc.)
- [ ] Role mappings in place

#### API Tested
- [ ] Can create proposal
- [ ] Can retrieve workflow
- [ ] Can submit approval
- [ ] Can add comments

#### Error Handling
- [ ] Validation errors return proper messages
- [ ] Database errors handled gracefully
- [ ] Timeout handling configured

### Quick Verification Script

```python
# Run: python scripts/verify_workflow_setup.py

async def verify_setup():
    # 1. Check tables exist
    tables = ['workflow_definitions', 'workflow_runs', 'step_runs']
    for table in tables:
        assert table_exists(table)
    
    # 2. Create test workflow
    definition = create_test_definition()
    assert definition.id is not None
    
    # 3. Create test run
    run = create_test_run(definition)
    assert run.definition_id == definition.id
    assert run.definition_snapshot is not None
    
    # 4. Create test steps
    steps = create_test_steps(run)
    assert len(steps) > 0
    
    print("✅ All checks passed!")
```

### Support Commands

```bash
# Reset database
task setup:fresh

# Start server
task dev

# Run test
python scripts/test_capex_submission.py

# Check logs
tail -f logs/server.log
```

## Ready for Testing! 🚀

This checklist ensures the workflow system is production-ready for MVP testing. Focus on getting these core pieces right rather than migration strategies.