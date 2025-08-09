-- Workflow Tables for SynteraIQ Engine
-- Aligned with the CapEx approval workflow structure

-- 1. Workflow Definitions (stores canonical workflow templates)
CREATE TABLE IF NOT EXISTS workflow_definitions (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    workspace_id UUID,
    
    -- Core metadata
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(255) NOT NULL,
    version VARCHAR(50) NOT NULL DEFAULT '1.0.0',
    status VARCHAR(20) DEFAULT 'draft',  -- draft, published, archived
    
    -- The complete workflow JSON structure
    schema_json JSONB NOT NULL,  -- Contains step_groups, flow, metadata
    
    -- Domain and categorization
    domain VARCHAR(50),  -- finance, hr, procurement
    use_case VARCHAR(50),  -- capex, expense, leave
    category VARCHAR(50),
    
    -- DoP and threshold configuration for CapEx
    dop_rules JSONB,  -- Delegation of Power rules
    auto_threshold DECIMAL(20, 2),
    enterprise_threshold DECIMAL(20, 2),
    board_threshold DECIMAL(20, 2),
    
    -- Default configurations
    default_approvers JSONB DEFAULT '{}',
    department_approvers JSONB DEFAULT '{}',
    role_mappings JSONB DEFAULT '{}',  -- Maps roles to actual users/groups
    
    -- UI configuration
    ui_config JSONB DEFAULT '{}',  -- show_sla, show_meeting_and_comments, etc.
    
    -- Audit fields
    created_by UUID NOT NULL,
    updated_by UUID,
    published_at TIMESTAMP,
    published_by UUID,
    archived_at TIMESTAMP,
    archived_by UUID,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP,
    
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id),
    FOREIGN KEY(workspace_id) REFERENCES workspaces (id),
    FOREIGN KEY(created_by) REFERENCES users (id),
    FOREIGN KEY(updated_by) REFERENCES users (id),
    FOREIGN KEY(published_by) REFERENCES users (id),
    FOREIGN KEY(archived_by) REFERENCES users (id),
    CONSTRAINT uq_workflow_def_account_slug_version UNIQUE (account_id, slug, version)
);

-- 2. Workflow Runs (execution instances)
CREATE TABLE IF NOT EXISTS workflow_runs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    
    -- Link to definition
    definition_id UUID NOT NULL,
    definition_version VARCHAR(50) NOT NULL,
    definition_snapshot JSONB NOT NULL,  -- Immutable snapshot at execution time
    
    -- Target entity
    target_entity_type VARCHAR(100) NOT NULL,  -- CapexProposal, ExpenseReport, etc.
    target_entity_id UUID NOT NULL,
    
    -- Multi-tenancy
    account_id UUID NOT NULL,
    workspace_id UUID,
    
    -- Execution state
    status VARCHAR(50) NOT NULL DEFAULT 'pending',  -- pending, running, completed, failed, cancelled
    current_group_id VARCHAR(255),  -- Current step group being executed
    current_step_id VARCHAR(255),   -- Current step being executed
    
    -- Context and results
    context JSONB DEFAULT '{}',  -- Runtime context (proposal data, user info, etc.)
    outputs JSONB DEFAULT '{}',  -- Accumulated outputs from all steps
    error_message TEXT,
    
    -- Resubmission tracking
    parent_run_id UUID,  -- For resubmissions
    revision_number INTEGER DEFAULT 0,
    
    -- Timing
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP,
    
    -- User tracking
    initiated_by UUID NOT NULL,
    
    PRIMARY KEY (id),
    FOREIGN KEY(definition_id) REFERENCES workflow_definitions (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id),
    FOREIGN KEY(workspace_id) REFERENCES workspaces (id),
    FOREIGN KEY(initiated_by) REFERENCES users (id),
    FOREIGN KEY(parent_run_id) REFERENCES workflow_runs (id)
);

-- 3. Step Runs (individual step execution tracking)
CREATE TABLE IF NOT EXISTS step_runs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    workflow_run_id UUID NOT NULL,
    
    -- Step identification
    group_id VARCHAR(255) NOT NULL,  -- g_initiation_checks, g_hod_review, etc.
    step_id VARCHAR(255) NOT NULL,   -- validate_payload, hod_approval, etc.
    step_name VARCHAR(255) NOT NULL,
    step_type VARCHAR(50) NOT NULL,  -- validation, approval, notification, integration
    agent_type VARCHAR(50) NOT NULL, -- validation, approval, notification, transform
    
    -- Execution state
    status VARCHAR(50) NOT NULL DEFAULT 'pending',  -- pending, running, completed, failed, skipped
    
    -- For approval steps
    assigned_to JSONB DEFAULT '[]',  -- Array of user IDs or emails
    approvals_received JSONB DEFAULT '[]',  -- Array of {user_id, action, timestamp, comments}
    min_approvals INTEGER,
    
    -- Step data
    inputs JSONB DEFAULT '{}',   -- Step input configuration
    outputs JSONB DEFAULT '{}',  -- Step execution outputs
    error_message TEXT,
    
    -- DoP routing (for approval steps)
    dop_level VARCHAR(50),  -- L1, L2, CFO, etc.
    routed_to VARCHAR(255), -- Actual role/user it was routed to
    
    -- Timing
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    timeout_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP,
    
    PRIMARY KEY (id),
    FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id) ON DELETE CASCADE,
    CONSTRAINT uq_step_run_workflow_step UNIQUE (workflow_run_id, step_id)
);

-- 4. Workflow Approvals (detailed approval tracking)
CREATE TABLE IF NOT EXISTS workflow_approvals (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    step_run_id UUID NOT NULL,
    workflow_run_id UUID NOT NULL,
    
    -- Approver
    approver_id UUID NOT NULL,
    approver_role VARCHAR(100),  -- DEPT_HEAD, FINANCE_TEAM, CFO, etc.
    
    -- Decision
    action VARCHAR(50) NOT NULL,  -- approve, reject, request_meeting, add_comments
    comments TEXT,
    attachments JSONB DEFAULT '[]',
    
    -- Delegation tracking
    delegated_from UUID,
    delegation_reason TEXT,
    
    -- Timing
    assigned_at TIMESTAMP NOT NULL,
    decided_at TIMESTAMP,
    reminder_sent_at TIMESTAMP,
    escalated_at TIMESTAMP,
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    
    PRIMARY KEY (id),
    FOREIGN KEY(step_run_id) REFERENCES step_runs (id) ON DELETE CASCADE,
    FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id) ON DELETE CASCADE,
    FOREIGN KEY(approver_id) REFERENCES users (id),
    FOREIGN KEY(delegated_from) REFERENCES users (id)
);

-- 5. Workflow Comments and Meetings
CREATE TABLE IF NOT EXISTS workflow_comments (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    workflow_run_id UUID NOT NULL,
    step_run_id UUID,
    
    -- Comment details
    user_id UUID NOT NULL,
    comment_type VARCHAR(50) DEFAULT 'general',  -- general, clarification, meeting_request
    content TEXT NOT NULL,
    attachments JSONB DEFAULT '[]',
    
    -- For meeting requests
    meeting_requested BOOLEAN DEFAULT false,
    meeting_scheduled_at TIMESTAMP,
    meeting_attendees JSONB DEFAULT '[]',
    
    -- Threading
    parent_comment_id UUID,
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at TIMESTAMP,
    
    PRIMARY KEY (id),
    FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id) ON DELETE CASCADE,
    FOREIGN KEY(step_run_id) REFERENCES step_runs (id) ON DELETE CASCADE,
    FOREIGN KEY(user_id) REFERENCES users (id),
    FOREIGN KEY(parent_comment_id) REFERENCES workflow_comments (id)
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_workflow_def_account_status ON workflow_definitions (account_id, status);
CREATE INDEX IF NOT EXISTS idx_workflow_def_slug ON workflow_definitions (slug);
CREATE INDEX IF NOT EXISTS idx_workflow_run_target ON workflow_runs (target_entity_type, target_entity_id);
CREATE INDEX IF NOT EXISTS idx_workflow_run_status ON workflow_runs (status, created_at);
CREATE INDEX IF NOT EXISTS idx_workflow_run_account ON workflow_runs (account_id, status);
CREATE INDEX IF NOT EXISTS idx_step_run_workflow_status ON step_runs (workflow_run_id, status);
CREATE INDEX IF NOT EXISTS idx_step_run_assigned ON step_runs (assigned_to);
CREATE INDEX IF NOT EXISTS idx_workflow_approval_approver ON workflow_approvals (approver_id, decided_at);
CREATE INDEX IF NOT EXISTS idx_workflow_comment_run ON workflow_comments (workflow_run_id);

-- Add workflow_definition_id to capex_proposals
ALTER TABLE capex_proposals 
ADD COLUMN IF NOT EXISTS workflow_definition_id UUID REFERENCES workflow_definitions(id);

CREATE INDEX IF NOT EXISTS idx_capex_workflow_def ON capex_proposals(workflow_definition_id);