# Approval System Cleanup Complete

## Summary
Successfully removed all old approval entities and replaced them with the generic workflow system.

## Files Removed
1. **Entity Files:**
   - `/api/entities/assistants/approval.py` - Old approval entities
   - `/api/entities/assistants/approval_workflow.py` - Old workflow entities

2. **Service Files:**
   - `/api/services/domains/capex/approval_service.py` - Approval service logic

3. **Router Files:**
   - `/api/routers/core/approvals.py` - Core approval router
   - `/api/routers/domains/approvals_router.py` - Domain approval router

4. **Schema Files:**
   - `/api/schemas/domains/capex/approval.py` - Approval schemas

## Files Updated
1. **Import Updates:**
   - `/api/entities/__init__.py` - Removed approval imports
   - `/api/entities/assistants/__init__.py` - Commented out approval imports
   - `/api/schemas/domains/capex/__init__.py` - Removed approval import
   - `/api/routers/domains/__init__.py` - Removed approvals_router export
   - `/api/main.py` - Removed approvals_router import and registration

2. **SQL Scripts:**
   - `/scripts/db/drop_old_approval_tables.sql` - Added all approval tables

## Tables to Drop
From approval.py:
- `approvals`
- `approval_comments`
- `approval_templates`
- `approval_audits`

From approval_workflow.py:
- `approval_workflows`
- `approval_workflow_steps`
- `approval_requests`
- `approval_decisions`

## New Workflow System
All approval functionality is now handled by the generic workflow system in `/api/entities/core/workflow.py`:
- `Workflow` - Generic workflow instances
- `Step` - Workflow steps
- `StepAction` - Actions taken on steps (replaces approvals, comments, audits)
- `WorkflowTemplate` - Pre-defined workflow templates

## Migration Path
1. Run the SQL script to drop old tables:
   ```bash
   psql -U postgres -d synteraiq_engine -f scripts/db/drop_old_approval_tables.sql
   ```

2. Create new workflow tables:
   ```bash
   psql -U postgres -d synteraiq_engine -f scripts/db/create_workflow_schema.sql
   ```

3. Update any existing code that references old approval entities to use the new workflow system.

## Benefits
- Single unified workflow system for all processes
- Generic reason tracking for any action type
- Flexible JSON configuration
- No duplicate or redundant code
- Ready for user-defined workflows