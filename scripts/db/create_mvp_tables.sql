-- MVP Database Schema for SynteraIQ Engine
-- This file creates all tables needed for MVP

-- Create ENUM types
DO $$ BEGIN
    CREATE TYPE approvalstatus AS ENUM ('pending', 'approved', 'rejected', 'timeout', 'escalated', 'cancelled');
EXCEPTION WHEN duplicate_object THEN null; END $$;

DO $$ BEGIN
    CREATE TYPE proposalstatus AS ENUM ('DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'RETURNED');
EXCEPTION WHEN duplicate_object THEN null; END $$;

DO $$ BEGIN
    CREATE TYPE proposalpriority AS ENUM ('NORMAL', 'URGENT', 'HIGH', 'LOW');
EXCEPTION WHEN duplicate_object THEN null; END $$;

DO $$ BEGIN
    CREATE TYPE attachmenttype AS ENUM ('general', 'quotation', 'specification', 'drawing', 'approval', 'other');
EXCEPTION WHEN duplicate_object THEN null; END $$;

-- Core Tables
CREATE TABLE IF NOT EXISTS accounts (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100) NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    type VARCHAR(20) DEFAULT 'business' NOT NULL,
    tax_id VARCHAR(50),
    industry VARCHAR(50),
    company_size VARCHAR(20),
    regulatory_region VARCHAR(50),
    primary_email VARCHAR(255),
    primary_phone VARCHAR(50),
    status VARCHAR(20) DEFAULT 'active' NOT NULL,
    country VARCHAR(3) DEFAULT 'IND' NOT NULL,
    currency VARCHAR(10) DEFAULT 'INR' NOT NULL,
    timezone VARCHAR(50) DEFAULT 'Asia/Kolkata' NOT NULL,
    language VARCHAR(10) DEFAULT 'en-IN' NOT NULL,
    subscription_tier VARCHAR(50) DEFAULT 'trial' NOT NULL,
    max_workspaces INTEGER DEFAULT 10 NOT NULL,
    max_users INTEGER DEFAULT 50 NOT NULL,
    ui_labels JSON DEFAULT '{}' NOT NULL,
    settings JSON DEFAULT '{}' NOT NULL,
    metadata JSON DEFAULT '{}' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    deleted_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    UNIQUE (slug),
    UNIQUE (tax_id)
);

CREATE TABLE IF NOT EXISTS users (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    email VARCHAR(255) NOT NULL,
    username VARCHAR(100),
    password_hash VARCHAR(255),
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    display_name VARCHAR(255),
    avatar_url VARCHAR(500),
    status VARCHAR(20) DEFAULT 'active' NOT NULL,
    email_verified BOOLEAN DEFAULT false NOT NULL,
    last_login_at TIMESTAMP WITH TIME ZONE,
    last_login_ip VARCHAR(45),
    failed_login_attempts INTEGER DEFAULT 0 NOT NULL,
    locked_until TIMESTAMP WITH TIME ZONE,
    preferences JSON DEFAULT '{}' NOT NULL,
    notification_settings JSON DEFAULT '{}' NOT NULL,
    sso_provider VARCHAR(50),
    sso_id VARCHAR(255),
    metadata JSON DEFAULT '{}' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    deleted_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    UNIQUE (email),
    UNIQUE (username)
);

CREATE TABLE IF NOT EXISTS roles (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    description TEXT,
    account_id UUID,
    is_system BOOLEAN DEFAULT false NOT NULL,
    permissions JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS permissions (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL,
    resource VARCHAR(100) NOT NULL,
    action VARCHAR(50) NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT uq_permission_resource_action UNIQUE (resource, action)
);

CREATE TABLE IF NOT EXISTS user_roles (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    role_id UUID NOT NULL,
    account_id UUID,
    workspace_id UUID,
    granted_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    granted_by UUID,
    expires_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE CASCADE,
    FOREIGN KEY(granted_by) REFERENCES users (id),
    CONSTRAINT uq_user_role_scope UNIQUE (user_id, role_id, account_id, workspace_id)
);

CREATE TABLE IF NOT EXISTS workspaces (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100) NOT NULL,
    description TEXT,
    type VARCHAR(50) DEFAULT 'team' NOT NULL,
    display_name_override VARCHAR(100),
    parent_id UUID,
    metadata JSON DEFAULT '{}' NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    deleted_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE,
    FOREIGN KEY(parent_id) REFERENCES workspaces (id),
    CONSTRAINT uq_workspace_account_slug UNIQUE (account_id, slug)
);

-- Account Configuration Tables
CREATE TABLE IF NOT EXISTS account_ai_configs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    assistant_settings JSON,
    ai_preferences JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE,
    UNIQUE (account_id)
);

CREATE TABLE IF NOT EXISTS account_compliance_configs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    regulations JSON,
    audit_settings JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE,
    UNIQUE (account_id)
);

CREATE TABLE IF NOT EXISTS account_integration_configs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    erp_settings JSON,
    api_settings JSON,
    webhook_settings JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE,
    UNIQUE (account_id)
);

CREATE TABLE IF NOT EXISTS account_security_configs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    password_policy JSON,
    mfa_settings JSON,
    session_settings JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE,
    UNIQUE (account_id)
);

CREATE TABLE IF NOT EXISTS account_workflow_configs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    default_workflows JSON,
    approval_hierarchy JSON,
    notification_settings JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE,
    UNIQUE (account_id)
);

CREATE TABLE IF NOT EXISTS workspace_configs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    workspace_id UUID NOT NULL,
    workflow_preferences JSON,
    ai_preferences JSON,
    notification_preferences JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(workspace_id) REFERENCES workspaces (id) ON DELETE CASCADE,
    UNIQUE (workspace_id)
);

-- Workflow Tables
CREATE TABLE IF NOT EXISTS workflows (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    definition JSON NOT NULL,
    version INTEGER DEFAULT 1 NOT NULL,
    is_active BOOLEAN DEFAULT true NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS workflow_templates (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    category VARCHAR(100),
    description TEXT,
    definition JSON NOT NULL,
    parameters JSON,
    is_public BOOLEAN DEFAULT false NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS workflow_runs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    workflow_id UUID NOT NULL,
    account_id UUID NOT NULL,
    workspace_id UUID,
    initiated_by UUID NOT NULL,
    status VARCHAR(50) NOT NULL,
    context JSON,
    result JSON,
    error TEXT,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(workflow_id) REFERENCES workflows (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id),
    FOREIGN KEY(workspace_id) REFERENCES workspaces (id),
    FOREIGN KEY(initiated_by) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS step_runs (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    workflow_run_id UUID NOT NULL,
    step_id VARCHAR(255) NOT NULL,
    step_name VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL,
    input_data JSON,
    output_data JSON,
    error TEXT,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS step_rules (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    workflow_id UUID NOT NULL,
    step_id VARCHAR(255) NOT NULL,
    rule_type VARCHAR(50) NOT NULL,
    condition JSON NOT NULL,
    action JSON NOT NULL,
    priority INTEGER DEFAULT 0 NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    FOREIGN KEY(workflow_id) REFERENCES workflows (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS workflow_approval_requests (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    workflow_run_id VARCHAR(255) NOT NULL,
    step_id VARCHAR(255) NOT NULL,
    approver VARCHAR(255) NOT NULL,
    approver_role VARCHAR(100),
    amount FLOAT,
    currency VARCHAR(3) DEFAULT 'INR',
    status approvalstatus NOT NULL DEFAULT 'pending',
    decision BOOLEAN,
    decision_by VARCHAR(255),
    decision_at TIMESTAMP WITH TIME ZONE,
    decision_comment VARCHAR(1000),
    timeout_at TIMESTAMP WITH TIME ZONE NOT NULL,
    escalation_path JSON,
    escalation_level INTEGER DEFAULT 0,
    context JSON NOT NULL,
    metadata JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    last_polled_at TIMESTAMP WITH TIME ZONE,
    poll_count INTEGER DEFAULT 0,
    PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS workflow_executions (
    id VARCHAR(255) NOT NULL,
    workflow_name VARCHAR(255) NOT NULL,
    workflow_definition JSON,
    state VARCHAR(50) NOT NULL,
    context JSON NOT NULL,
    pending_steps JSON,
    pending_approval_ids JSON,
    resume_from_step VARCHAR(255),
    resume_from_group INTEGER,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    paused_at TIMESTAMP WITH TIME ZONE,
    resumed_at TIMESTAMP WITH TIME ZONE,
    completed_at TIMESTAMP WITH TIME ZONE,
    last_updated TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id)
);

-- Finance Tables
CREATE TABLE IF NOT EXISTS aop_projects (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    workspace_id UUID,
    project_code VARCHAR(50) NOT NULL,
    project_name VARCHAR(255) NOT NULL,
    description TEXT,
    category VARCHAR(100),
    department VARCHAR(100),
    owner VARCHAR(255),
    status VARCHAR(50) NOT NULL DEFAULT 'active',
    total_budget NUMERIC(15, 2),
    budget_currency VARCHAR(3) DEFAULT 'INR',
    metadata JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE,
    FOREIGN KEY(workspace_id) REFERENCES workspaces (id),
    CONSTRAINT uq_aop_project_code UNIQUE (account_id, project_code)
);

CREATE TABLE IF NOT EXISTS aop_project_years (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    project_id UUID NOT NULL,
    fiscal_year INTEGER NOT NULL,
    allocated_budget NUMERIC(15, 2) NOT NULL,
    utilized_budget NUMERIC(15, 2) DEFAULT 0 NOT NULL,
    committed_budget NUMERIC(15, 2) DEFAULT 0 NOT NULL,
    available_budget NUMERIC(15, 2) NOT NULL,
    budget_currency VARCHAR(3) DEFAULT 'INR' NOT NULL,
    metadata JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES aop_projects (id) ON DELETE CASCADE,
    CONSTRAINT uq_project_year UNIQUE (project_id, fiscal_year)
);

CREATE TABLE IF NOT EXISTS capex_proposals (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    workspace_id UUID,
    proposal_number VARCHAR(50) NOT NULL,
    title VARCHAR(500) NOT NULL,
    description TEXT,
    justification TEXT,
    category VARCHAR(100),
    department VARCHAR(100),
    priority proposalpriority NOT NULL DEFAULT 'NORMAL',
    requested_amount NUMERIC(15, 2) NOT NULL,
    requested_currency VARCHAR(3) NOT NULL DEFAULT 'INR',
    approved_amount NUMERIC(15, 2),
    approved_currency VARCHAR(3),
    utilized_amount NUMERIC(15, 2) DEFAULT 0,
    utilized_currency VARCHAR(3),
    aop_project_id UUID,
    aop_project_year_id UUID,
    status proposalstatus NOT NULL DEFAULT 'DRAFT',
    workflow_run_id UUID,
    submitted_by UUID,
    submitted_at TIMESTAMP WITH TIME ZONE,
    approved_by UUID,
    approved_at TIMESTAMP WITH TIME ZONE,
    approval_comments TEXT,
    vendor_details JSON,
    financial_analysis JSON,
    implementation_timeline JSON,
    metadata JSON,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE CASCADE,
    FOREIGN KEY(workspace_id) REFERENCES workspaces (id),
    FOREIGN KEY(aop_project_id) REFERENCES aop_projects (id),
    FOREIGN KEY(aop_project_year_id) REFERENCES aop_project_years (id),
    FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs (id),
    FOREIGN KEY(submitted_by) REFERENCES users (id),
    FOREIGN KEY(approved_by) REFERENCES users (id),
    CONSTRAINT uq_capex_proposal_number UNIQUE (account_id, proposal_number)
);

CREATE TABLE IF NOT EXISTS capex_proposal_attachments (
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    proposal_id UUID NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    file_size BIGINT NOT NULL,
    mime_type VARCHAR(100),
    attachment_type attachmenttype NOT NULL,
    description TEXT,
    uploaded_by UUID NOT NULL,
    uploaded_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    metadata JSON,
    PRIMARY KEY (id),
    FOREIGN KEY(proposal_id) REFERENCES capex_proposals (id) ON DELETE CASCADE,
    FOREIGN KEY(uploaded_by) REFERENCES users (id)
);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_account_slug ON accounts (slug);
CREATE INDEX IF NOT EXISTS idx_user_email ON users (email);
CREATE INDEX IF NOT EXISTS idx_role_account ON roles (account_id);
CREATE INDEX IF NOT EXISTS idx_workspace_account ON workspaces (account_id);
CREATE INDEX IF NOT EXISTS idx_workflow_account ON workflows (account_id);
CREATE INDEX IF NOT EXISTS idx_workflow_run_status ON workflow_runs (status);
CREATE INDEX IF NOT EXISTS idx_step_run_workflow ON step_runs (workflow_run_id);
CREATE INDEX IF NOT EXISTS idx_pending_approvals ON workflow_approval_requests (status, timeout_at);
CREATE INDEX IF NOT EXISTS idx_workflow_approvals ON workflow_approval_requests (workflow_run_id, status);
CREATE INDEX IF NOT EXISTS idx_approver_pending ON workflow_approval_requests (approver, status, created_at);
CREATE INDEX IF NOT EXISTS idx_polling ON workflow_approval_requests (status, last_polled_at);
CREATE INDEX IF NOT EXISTS idx_execution_state ON workflow_executions (state, last_updated);
CREATE INDEX IF NOT EXISTS idx_paused_executions ON workflow_executions (state, paused_at);
CREATE INDEX IF NOT EXISTS idx_aop_project_account ON aop_projects (account_id);
CREATE INDEX IF NOT EXISTS idx_capex_proposal_account ON capex_proposals (account_id);
CREATE INDEX IF NOT EXISTS idx_capex_proposal_status ON capex_proposals (status);
CREATE INDEX IF NOT EXISTS idx_capex_attachment_proposal ON capex_proposal_attachments (proposal_id);

-- Create alembic version table
CREATE TABLE IF NOT EXISTS alembic_version (
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Mark as migrated
INSERT INTO alembic_version (version_num) VALUES ('b12b26a06819') ON CONFLICT DO NOTHING;