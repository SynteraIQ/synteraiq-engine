-- CapEx Approval Status Migration V2
-- This creates a comprehensive approval workflow with no conversion needed

BEGIN;

-- Step 1: Create new enum type with all statuses
CREATE TYPE capex_approval_status_v2 AS ENUM (
    'DRAFT',
    'SUBMITTED',
    'UNDER_REVIEW',
    'CLARIFICATION_REQUIRED',
    'MEETING_SCHEDULED',
    'APPROVED_L1',
    'APPROVED_L2',
    'APPROVED_L3',
    'APPROVED_L4',
    'APPROVED',
    'REJECTED',
    'REVISION_REQUESTED',
    'RESUBMITTED',
    'ON_HOLD',
    'WITHDRAWN',
    'EXPIRED',
    'CANCELLED'
);

-- Step 2: Add new columns for enhanced workflow
ALTER TABLE capex_proposals 
ADD COLUMN IF NOT EXISTS approval_status_new capex_approval_status_v2,
ADD COLUMN IF NOT EXISTS approval_level_required INTEGER DEFAULT 1,
ADD COLUMN IF NOT EXISTS current_approval_level INTEGER DEFAULT 0,
ADD COLUMN IF NOT EXISTS clarification_notes TEXT,
ADD COLUMN IF NOT EXISTS meeting_date TIMESTAMP,
ADD COLUMN IF NOT EXISTS hold_reason TEXT,
ADD COLUMN IF NOT EXISTS revision_notes TEXT,
ADD COLUMN IF NOT EXISTS status_changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
ADD COLUMN IF NOT EXISTS status_changed_by VARCHAR(255);

-- Step 3: Migrate existing data
UPDATE capex_proposals 
SET approval_status_new = 
    CASE 
        WHEN approval_status = 'PENDING' THEN 'UNDER_REVIEW'::capex_approval_status_v2
        WHEN approval_status = 'APPROVED' THEN 'APPROVED'::capex_approval_status_v2
        WHEN approval_status = 'REJECTED' THEN 'REJECTED'::capex_approval_status_v2
        WHEN approval_status = 'CANCELLED' THEN 'CANCELLED'::capex_approval_status_v2
        WHEN approval_status = 'RETURNED' THEN 'REVISION_REQUESTED'::capex_approval_status_v2
        WHEN approval_status = 'ESCALATED' THEN 'APPROVED_L1'::capex_approval_status_v2
        ELSE 'DRAFT'::capex_approval_status_v2
    END;

-- Step 4: Drop old column and rename new one
ALTER TABLE capex_proposals DROP COLUMN IF EXISTS approval_status;
ALTER TABLE capex_proposals RENAME COLUMN approval_status_new TO approval_status;

-- Step 5: Set NOT NULL constraint and default
ALTER TABLE capex_proposals 
ALTER COLUMN approval_status SET NOT NULL,
ALTER COLUMN approval_status SET DEFAULT 'DRAFT'::capex_approval_status_v2;

-- Step 6: Drop old enum type and rename new one
DROP TYPE IF EXISTS approvalstatus CASCADE;
ALTER TYPE capex_approval_status_v2 RENAME TO capex_approval_status;

-- Step 7: Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_capex_approval_status ON capex_proposals(approval_status);
CREATE INDEX IF NOT EXISTS idx_capex_status_changed_at ON capex_proposals(status_changed_at);
CREATE INDEX IF NOT EXISTS idx_capex_approval_levels ON capex_proposals(current_approval_level, approval_level_required);

-- Step 8: Create status history table for audit trail
CREATE TABLE IF NOT EXISTS capex_approval_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id UUID NOT NULL REFERENCES capex_proposals(id),
    from_status capex_approval_status,
    to_status capex_approval_status NOT NULL,
    changed_by VARCHAR(255) NOT NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    comments TEXT,
    context JSONB,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_approval_history_proposal ON capex_approval_history(proposal_id);
CREATE INDEX IF NOT EXISTS idx_approval_history_changed_at ON capex_approval_history(changed_at);

COMMIT;

-- Verification queries
-- SELECT DISTINCT approval_status, COUNT(*) FROM capex_proposals GROUP BY approval_status;
-- SELECT enumlabel FROM pg_enum WHERE enumtypid = (SELECT oid FROM pg_type WHERE typname = 'capex_approval_status') ORDER BY enumsortorder;