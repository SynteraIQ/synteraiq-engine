-- CapEx Schema Creation Script
-- Creates all CapEx-related tables and enums with simplified approval workflow

-- Create enum types
CREATE TYPE capex_approval_status AS ENUM (
    'DRAFT',
    'SUBMITTED',
    'IN_REVIEW',
    'HOLD',
    'AWAITING_INFO',
    'APPROVED',
    'REJECTED',
    'REVISION_REQUIRED',
    'WITHDRAWN',
    'EXPIRED'
);

CREATE TYPE capex_hold_reason AS ENUM (
    'SCHEDULE_MEETING',
    'MORE_INFO_REQUIRED',
    'BUDGET_CLARIFICATION',
    'TECHNICAL_REVIEW',
    'COMPLIANCE_REVIEW',
    'EXECUTIVE_REVIEW'
);

CREATE TYPE project_type AS ENUM (
    'equipment',
    'software',
    'infrastructure',
    'building',
    'vehicle',
    'technology',
    'renovation',
    'other'
);

CREATE TYPE risk_level AS ENUM (
    'low',
    'medium',
    'high',
    'critical'
);

CREATE TYPE approval_level AS ENUM (
    'auto',
    'manager',
    'director',
    'executive'
);

-- Create AOP Projects table
CREATE TABLE IF NOT EXISTS aop_projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    
    -- Project Details
    project_name VARCHAR(255) NOT NULL,
    department VARCHAR(100) NOT NULL,
    budget_amount NUMERIC(15, 2) NOT NULL,
    project_type project_type,
    
    -- Excel Import Metadata
    excel_row_number INTEGER,
    excel_sheet_name VARCHAR(100),
    import_batch_id VARCHAR(50),
    
    -- Additional Details
    description TEXT,
    fiscal_year INTEGER,
    priority VARCHAR(50),
    
    -- Status
    is_active BOOLEAN DEFAULT TRUE NOT NULL,
    
    -- Metadata
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by UUID,
    metadata JSONB,
    
    -- Constraints
    CONSTRAINT uq_aop_project_account_org_name_year UNIQUE (account_id, organization_id, project_name, fiscal_year)
);

-- Create CapEx Proposals table
CREATE TABLE IF NOT EXISTS capex_proposals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    
    -- Proposal Details
    proposal_id VARCHAR(50) UNIQUE NOT NULL,
    project_name VARCHAR(255) NOT NULL,
    department VARCHAR(100) NOT NULL,
    amount NUMERIC(15, 2) NOT NULL,
    description TEXT,
    
    -- Link to AOP Project
    aop_project_id UUID REFERENCES aop_projects(id),
    
    -- Project Classification
    project_type project_type,
    category VARCHAR(100),
    risk_level risk_level,
    
    -- Timeline and Planning
    timeline_months INTEGER,
    start_date TIMESTAMP,
    end_date TIMESTAMP,
    
    -- Processing Results
    validation_result JSONB,
    budget_result JSONB,
    aop_match_result JSONB,
    overall_status VARCHAR(50),
    
    -- Approval
    approval_level approval_level,
    approval_status capex_approval_status DEFAULT 'DRAFT' NOT NULL,
    
    -- Temporal workflow tracking
    workflow_id VARCHAR(255),
    workflow_run_id VARCHAR(255),
    current_step INTEGER DEFAULT 0 NOT NULL,
    total_steps INTEGER,
    current_approver VARCHAR(255),
    
    -- Status context fields
    hold_reason capex_hold_reason,
    hold_notes TEXT,
    awaiting_info_reason TEXT,
    revision_notes TEXT,
    rejection_reason TEXT,
    
    -- Timestamps
    submitted_at TIMESTAMP,
    approved_at TIMESTAMP,
    rejected_at TIMESTAMP,
    status_changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL,
    status_changed_by VARCHAR(255),
    
    -- Analysis and Recommendations
    recommendations JSONB,
    compliance_notes TEXT,
    business_case TEXT,
    
    -- Financial Analysis
    expected_roi NUMERIC(5, 2),
    cost_details JSONB,
    attachments JSONB,
    
    -- Metadata
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by UUID,
    metadata JSONB,
    
    -- Constraints
    CONSTRAINT uq_capex_proposal_account_org_id UNIQUE (account_id, organization_id, proposal_id)
);

-- Create approval history table
CREATE TABLE IF NOT EXISTS capex_approval_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id UUID NOT NULL REFERENCES capex_proposals(id),
    step_number INTEGER NOT NULL,
    approver VARCHAR(255) NOT NULL,
    decision VARCHAR(50) NOT NULL,
    comments TEXT,
    decided_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    metadata JSONB,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for performance
-- AOP Projects indexes
CREATE INDEX idx_aop_project_name_dept ON aop_projects(project_name, department);
CREATE INDEX idx_aop_fiscal_year ON aop_projects(fiscal_year);
CREATE INDEX idx_aop_is_active ON aop_projects(is_active);
CREATE INDEX idx_aop_created_at ON aop_projects(created_at);
CREATE INDEX idx_aop_import_batch ON aop_projects(import_batch_id);

-- CapEx Proposals indexes
CREATE INDEX idx_capex_proposal_id ON capex_proposals(proposal_id);
CREATE INDEX idx_capex_project_name ON capex_proposals(project_name);
CREATE INDEX idx_capex_department ON capex_proposals(department);
CREATE INDEX idx_capex_status ON capex_proposals(approval_status);
CREATE INDEX idx_capex_amount ON capex_proposals(amount);
CREATE INDEX idx_capex_created_at ON capex_proposals(created_at);
CREATE INDEX idx_capex_aop_project ON capex_proposals(aop_project_id);
CREATE INDEX idx_capex_workflow_id ON capex_proposals(workflow_id);
CREATE INDEX idx_capex_current_approver ON capex_proposals(current_approver);
CREATE INDEX idx_capex_submitted_at ON capex_proposals(submitted_at);
CREATE INDEX idx_capex_hold_reason ON capex_proposals(hold_reason) WHERE hold_reason IS NOT NULL;

-- Approval History indexes
CREATE INDEX idx_approval_history_proposal ON capex_approval_history(proposal_id);
CREATE INDEX idx_approval_history_approver ON capex_approval_history(approver);

-- Add comments for documentation
COMMENT ON TYPE capex_approval_status IS 'Simplified approval status enum for Temporal-driven workflow';
COMMENT ON TYPE capex_hold_reason IS 'Enumeration of possible reasons for placing a CapEx proposal on hold';
COMMENT ON COLUMN capex_proposals.hold_reason IS 'Specific reason why the proposal is on hold';
COMMENT ON COLUMN capex_proposals.hold_notes IS 'Additional notes explaining the hold status';
COMMENT ON COLUMN capex_proposals.workflow_id IS 'Temporal workflow ID for tracking approval process';
COMMENT ON COLUMN capex_proposals.current_step IS 'Current step in the approval workflow (0-based)';
COMMENT ON COLUMN capex_proposals.current_approver IS 'Email or ID of the current approver';

-- Verification query
SELECT 'CapEx schema created successfully' as status;