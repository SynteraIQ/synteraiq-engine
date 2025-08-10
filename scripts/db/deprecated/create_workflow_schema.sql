-- Workflow Schema
-- Generic workflow system that can handle any type of workflow

-- Create enum types
CREATE TYPE step_type AS ENUM (
    'APPROVAL',
    'REVIEW',
    'NOTIFICATION',
    'SYSTEM_ACTION',
    'MANUAL_TASK',
    'CONDITION',
    'PARALLEL_GATEWAY'
);

CREATE TYPE workflow_status AS ENUM (
    'DRAFT',
    'PENDING',
    'IN_PROGRESS',
    'COMPLETED',
    'APPROVED',
    'REJECTED',
    'CANCELLED',
    'EXPIRED',
    'ERROR',
    'ON_HOLD'
);

CREATE TYPE step_status AS ENUM (
    'PENDING',
    'IN_PROGRESS',
    'COMPLETED',
    'SKIPPED',
    'FAILED',
    'EXPIRED',
    'WAITING'
);

CREATE TYPE action_type AS ENUM (
    'APPROVED',
    'REJECTED',
    'COMMENTED',
    'ESCALATED',
    'REASSIGNED',
    'CANCELLED',
    'HOLD',
    'RESUME',
    'DELEGATE',
    'RETURNED',
    'SKIPPED'
);

-- Create reason enums for different action types
CREATE TYPE hold_reason AS ENUM (
    'SCHEDULE_MEETING',
    'MORE_INFO_REQUIRED',
    'BUDGET_CLARIFICATION',
    'TECHNICAL_REVIEW',
    'COMPLIANCE_REVIEW',
    'EXECUTIVE_REVIEW',
    'AWAITING_EXTERNAL_APPROVAL',
    'RESOURCE_UNAVAILABLE',
    'PENDING_DOCUMENTATION',
    'OTHER'
);

CREATE TYPE reject_reason AS ENUM (
    'BUDGET_EXCEEDED',
    'INSUFFICIENT_JUSTIFICATION',
    'NOT_ALIGNED_WITH_STRATEGY',
    'DUPLICATE_REQUEST',
    'INCOMPLETE_INFORMATION',
    'POLICY_VIOLATION',
    'TIMING_ISSUE',
    'ALTERNATIVE_SOLUTION_EXISTS',
    'RISK_TOO_HIGH',
    'OTHER'
);

CREATE TYPE escalate_reason AS ENUM (
    'EXCEEDS_AUTHORITY',
    'URGENT_DECISION_NEEDED',
    'CONFLICT_OF_INTEREST',
    'SPECIAL_APPROVAL_REQUIRED',
    'POLICY_EXCEPTION_NEEDED',
    'RISK_ASSESSMENT_REQUIRED',
    'OTHER'
);

CREATE TYPE cancel_reason AS ENUM (
    'REQUESTER_WITHDREW',
    'DUPLICATE_REQUEST',
    'NO_LONGER_NEEDED',
    'REPLACED_BY_OTHER',
    'BUDGET_FROZEN',
    'PROJECT_CANCELLED',
    'EXPIRED',
    'OTHER'
);

CREATE TYPE return_reason AS ENUM (
    'INCOMPLETE_INFORMATION',
    'INCORRECT_AMOUNT',
    'MISSING_ATTACHMENTS',
    'NEEDS_CLARIFICATION',
    'WRONG_CATEGORY',
    'POLICY_ADJUSTMENTS',
    'OTHER'
);

CREATE TYPE skip_reason AS ENUM (
    'AUTO_APPROVED',
    'NOT_APPLICABLE',
    'ALREADY_APPROVED',
    'THRESHOLD_NOT_MET',
    'DELEGATED_AUTHORITY',
    'OTHER'
);

-- Create workflows table
CREATE TABLE IF NOT EXISTS workflows (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    
    -- Workflow details
    name VARCHAR(255) NOT NULL,
    workflow_type VARCHAR(50) NOT NULL,
    workflow_version VARCHAR(20) DEFAULT '1.0' NOT NULL,
    
    -- External references
    temporal_workflow_id VARCHAR(255) UNIQUE,
    temporal_run_id VARCHAR(255),
    reference_id VARCHAR(100),
    reference_type VARCHAR(50),
    
    -- Status tracking
    status workflow_status DEFAULT 'PENDING' NOT NULL,
    current_step_number INTEGER DEFAULT 1 NOT NULL,
    total_steps INTEGER DEFAULT 0 NOT NULL,
    
    -- Timing
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expected_completion_at TIMESTAMP,
    completed_at TIMESTAMP,
    last_activity_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- Hold support
    on_hold_reason VARCHAR(255),
    on_hold_notes TEXT,
    on_hold_since TIMESTAMP,
    
    -- Flags
    auto_approved BOOLEAN DEFAULT FALSE NOT NULL,
    is_active BOOLEAN DEFAULT TRUE NOT NULL,
    is_test BOOLEAN DEFAULT FALSE NOT NULL,
    
    -- Initiator info
    initiated_by_id UUID NOT NULL,
    initiated_by_name VARCHAR(255),
    initiated_by_email VARCHAR(255),
    
    -- Additional metadata
    workflow_config JSONB,
    context_data JSONB,
    metadata JSONB,
    
    -- Timestamps
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by UUID
);

-- Create steps table
CREATE TABLE IF NOT EXISTS steps (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow_id UUID NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    
    -- Step details
    step_number INTEGER NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    step_type step_type NOT NULL,
    
    -- Status
    status step_status DEFAULT 'PENDING' NOT NULL,
    
    -- Assignment
    assigned_to_id UUID,
    assigned_to_name VARCHAR(255),
    assigned_to_email VARCHAR(255),
    assigned_to_role VARCHAR(100),
    assigned_to_group VARCHAR(100),
    
    -- Configuration
    config JSONB,
    
    -- Timing
    timeout_hours INTEGER DEFAULT 72 NOT NULL,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    expires_at TIMESTAMP,
    
    -- Result data
    result_data JSONB,
    
    -- Timestamps
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- Constraints
    CONSTRAINT uq_workflow_step_number UNIQUE (workflow_id, step_number)
);

-- Create step actions table
CREATE TABLE IF NOT EXISTS step_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    step_id UUID NOT NULL REFERENCES steps(id) ON DELETE CASCADE,
    
    -- Action details
    action_type action_type NOT NULL,
    actor_id UUID NOT NULL,
    actor_name VARCHAR(255) NOT NULL,
    actor_email VARCHAR(255),
    actor_role VARCHAR(100),
    
    -- Delegation support
    on_behalf_of_id UUID,
    on_behalf_of_name VARCHAR(255),
    
    -- Action data
    comments TEXT,
    action_reason VARCHAR(50),  -- Generic reason from enum
    specific_reason VARCHAR(100),  -- Workflow-specific reason
    reason_details TEXT,  -- Free-form explanation
    data JSONB,
    attachments JSONB,
    
    -- Timing
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Create workflow templates table
CREATE TABLE IF NOT EXISTS workflow_templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    
    -- Template info
    name VARCHAR(255) NOT NULL,
    description TEXT,
    workflow_type VARCHAR(50) NOT NULL,
    version VARCHAR(20) DEFAULT '1.0' NOT NULL,
    
    -- Template definition
    template_config JSONB NOT NULL,
    
    -- Usage
    is_active BOOLEAN DEFAULT TRUE NOT NULL,
    is_system BOOLEAN DEFAULT FALSE NOT NULL,
    usage_count INTEGER DEFAULT 0 NOT NULL,
    
    -- Metadata
    metadata JSONB,
    
    -- Timestamps
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by UUID,
    
    -- Constraints
    CONSTRAINT uq_workflow_template_type_version UNIQUE (account_id, organization_id, workflow_type, version)
);

-- Create indexes for performance
-- Workflows indexes
CREATE INDEX idx_workflows_account_id ON workflows(account_id);
CREATE INDEX idx_workflows_organization_id ON workflows(organization_id);
CREATE INDEX idx_workflows_created_at ON workflows(created_at);
CREATE INDEX idx_workflows_status ON workflows(status);
CREATE INDEX idx_workflows_type ON workflows(workflow_type);
CREATE INDEX idx_workflows_reference ON workflows(reference_type, reference_id);
CREATE INDEX idx_workflows_initiated_by ON workflows(initiated_by_id);
CREATE INDEX idx_workflows_temporal_id ON workflows(temporal_workflow_id);

-- Steps indexes
CREATE INDEX idx_steps_workflow_id ON steps(workflow_id);
CREATE INDEX idx_steps_status ON steps(status);
CREATE INDEX idx_steps_type ON steps(step_type);
CREATE INDEX idx_steps_expires_at ON steps(expires_at);
CREATE INDEX idx_steps_assigned_to ON steps(assigned_to_id);

-- Step actions indexes
CREATE INDEX idx_step_actions_step_id ON step_actions(step_id);
CREATE INDEX idx_step_actions_actor_id ON step_actions(actor_id);
CREATE INDEX idx_step_actions_created_at ON step_actions(created_at);
CREATE INDEX idx_step_actions_action_type ON step_actions(action_type);
CREATE INDEX idx_step_actions_action_reason ON step_actions(action_reason) WHERE action_reason IS NOT NULL;

-- Workflow templates indexes
CREATE INDEX idx_workflow_templates_type ON workflow_templates(workflow_type);
CREATE INDEX idx_workflow_templates_active ON workflow_templates(is_active);

-- Add foreign key to link CapEx proposals to workflows
ALTER TABLE capex_proposals 
ADD COLUMN IF NOT EXISTS workflow_id UUID REFERENCES workflows(id);

CREATE INDEX IF NOT EXISTS idx_capex_proposals_workflow_id ON capex_proposals(workflow_id);

-- Add comments for documentation
COMMENT ON TABLE workflows IS 'Generic workflow engine supporting any type of business process';
COMMENT ON TABLE steps IS 'Individual steps within a workflow execution';
COMMENT ON TABLE step_actions IS 'Actions taken on workflow steps (approvals, comments, etc.)';
COMMENT ON TABLE workflow_templates IS 'Pre-defined workflow templates for common processes';

COMMENT ON COLUMN workflows.workflow_type IS 'Type of workflow (capex_approval, expense_approval, etc.)';
COMMENT ON COLUMN workflows.reference_id IS 'ID of the entity this workflow is for (proposal ID, etc.)';
COMMENT ON COLUMN workflows.on_hold_reason IS 'Reason why workflow is on hold';
COMMENT ON COLUMN steps.config IS 'Step-specific configuration in JSON format';
COMMENT ON COLUMN step_actions.data IS 'Action-specific data (approved amount, conditions, etc.)';
COMMENT ON COLUMN step_actions.action_reason IS 'Generic reason for the action (from generic reason enums)';
COMMENT ON COLUMN step_actions.specific_reason IS 'Workflow-specific reason (e.g., BUDGET_EXCEEDED for finance workflows)';
COMMENT ON COLUMN step_actions.reason_details IS 'Free-form detailed explanation of the reason';

-- Create a function to validate action reasons
CREATE OR REPLACE FUNCTION validate_action_reason()
RETURNS TRIGGER AS $$
BEGIN
    -- Validate that action_reason matches the appropriate enum based on action_type
    IF NEW.action_reason IS NOT NULL THEN
        CASE NEW.action_type
            WHEN 'HOLD' THEN
                IF NEW.action_reason NOT IN (SELECT enumlabel FROM pg_enum WHERE enumtypid = 'hold_reason'::regtype) THEN
                    RAISE EXCEPTION 'Invalid hold reason: %', NEW.action_reason;
                END IF;
            WHEN 'REJECTED' THEN
                IF NEW.action_reason NOT IN (SELECT enumlabel FROM pg_enum WHERE enumtypid = 'reject_reason'::regtype) THEN
                    RAISE EXCEPTION 'Invalid reject reason: %', NEW.action_reason;
                END IF;
            WHEN 'ESCALATED' THEN
                IF NEW.action_reason NOT IN (SELECT enumlabel FROM pg_enum WHERE enumtypid = 'escalate_reason'::regtype) THEN
                    RAISE EXCEPTION 'Invalid escalate reason: %', NEW.action_reason;
                END IF;
            WHEN 'CANCELLED' THEN
                IF NEW.action_reason NOT IN (SELECT enumlabel FROM pg_enum WHERE enumtypid = 'cancel_reason'::regtype) THEN
                    RAISE EXCEPTION 'Invalid cancel reason: %', NEW.action_reason;
                END IF;
            WHEN 'RETURNED' THEN
                IF NEW.action_reason NOT IN (SELECT enumlabel FROM pg_enum WHERE enumtypid = 'return_reason'::regtype) THEN
                    RAISE EXCEPTION 'Invalid return reason: %', NEW.action_reason;
                END IF;
            WHEN 'SKIPPED' THEN
                IF NEW.action_reason NOT IN (SELECT enumlabel FROM pg_enum WHERE enumtypid = 'skip_reason'::regtype) THEN
                    RAISE EXCEPTION 'Invalid skip reason: %', NEW.action_reason;
                END IF;
            ELSE
                -- For other action types, action_reason should be NULL
                IF NEW.action_type IN ('APPROVED', 'COMMENTED', 'REASSIGNED', 'RESUME', 'DELEGATE') THEN
                    NEW.action_reason := NULL;
                END IF;
        END CASE;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Create trigger to validate action reasons
CREATE TRIGGER validate_action_reason_trigger
BEFORE INSERT OR UPDATE ON step_actions
FOR EACH ROW
EXECUTE FUNCTION validate_action_reason();