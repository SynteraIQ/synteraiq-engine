-- Drop old approval workflow tables
-- These are replaced by the generic workflow system

BEGIN;

-- Drop tables from approval_workflow.py
DROP TABLE IF EXISTS approval_decisions CASCADE;
DROP TABLE IF EXISTS approval_requests CASCADE;
DROP TABLE IF EXISTS approval_workflow_steps CASCADE;
DROP TABLE IF EXISTS approval_workflows CASCADE;

-- Drop tables from approval.py
DROP TABLE IF EXISTS approval_audits CASCADE;
DROP TABLE IF EXISTS approval_comments CASCADE;
DROP TABLE IF EXISTS approvals CASCADE;
DROP TABLE IF EXISTS approval_templates CASCADE;

-- Drop any indexes that might have been created
DROP INDEX IF EXISTS idx_approval_workflows_account_id;
DROP INDEX IF EXISTS idx_approval_workflows_organization_id;
DROP INDEX IF EXISTS idx_approval_workflows_created_at;
DROP INDEX IF EXISTS idx_workflow_steps_workflow_id;
DROP INDEX IF EXISTS idx_workflow_steps_approval_level;
DROP INDEX IF EXISTS idx_approval_requests_account_id;
DROP INDEX IF EXISTS idx_approval_requests_organization_id;
DROP INDEX IF EXISTS idx_approval_requests_workflow_id;
DROP INDEX IF EXISTS idx_approval_requests_requester_id;
DROP INDEX IF EXISTS idx_approval_requests_status;
DROP INDEX IF EXISTS idx_approval_requests_requested_at;
DROP INDEX IF EXISTS idx_approval_decisions_request_id;
DROP INDEX IF EXISTS idx_approval_decisions_approver_id;
DROP INDEX IF EXISTS idx_approval_decisions_decision;
DROP INDEX IF EXISTS idx_approval_decisions_decided_at;

-- Verification
SELECT 'Old approval workflow tables dropped successfully' as status;

COMMIT;