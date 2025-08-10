-- Migration script to update approval status workflow
-- Run this script to update the database schema

BEGIN;

-- Step 1: Create new enum types
CREATE TYPE approval_status_new AS ENUM (
    'SUBMITTED',
    'QUEUED', 
    'PENDING',
    'APPROVED',
    'REJECTED',
    'HOLD',
    'CANCELLED'
);

CREATE TYPE hold_reason_type AS ENUM (
    'SCHEDULE_MEETING',
    'MORE_INFO_REQUIRED',
    'BUDGET_CLARIFICATION',
    'TECHNICAL_REVIEW',
    'COMPLIANCE_REVIEW',
    'EXECUTIVE_REVIEW'
);

-- Step 2: Add new columns
ALTER TABLE capex_proposals 
ADD COLUMN approval_status_new approval_status_new,
ADD COLUMN hold_reason hold_reason_type NULL,
ADD COLUMN hold_details TEXT NULL;

-- Step 3: Migrate existing data
UPDATE capex_proposals 
SET approval_status_new = 
    CASE 
        WHEN approval_status = 'PENDING' THEN 'PENDING'::approval_status_new
        WHEN approval_status = 'APPROVED' THEN 'APPROVED'::approval_status_new
        WHEN approval_status = 'REJECTED' THEN 'REJECTED'::approval_status_new
        WHEN approval_status = 'CANCELLED' THEN 'CANCELLED'::approval_status_new
        WHEN approval_status = 'RETURNED' THEN 'HOLD'::approval_status_new
        WHEN approval_status = 'ESCALATED' THEN 'HOLD'::approval_status_new
        ELSE 'SUBMITTED'::approval_status_new
    END;

-- Set hold reasons for RETURNED and ESCALATED
UPDATE capex_proposals 
SET hold_reason = 'MORE_INFO_REQUIRED'::hold_reason_type
WHERE approval_status = 'RETURNED';

UPDATE capex_proposals 
SET hold_reason = 'EXECUTIVE_REVIEW'::hold_reason_type
WHERE approval_status = 'ESCALATED';

-- Step 4: Drop old column and rename new one
ALTER TABLE capex_proposals 
DROP COLUMN approval_status;

ALTER TABLE capex_proposals 
RENAME COLUMN approval_status_new TO approval_status;

-- Step 5: Set NOT NULL constraint and default
ALTER TABLE capex_proposals 
ALTER COLUMN approval_status SET NOT NULL,
ALTER COLUMN approval_status SET DEFAULT 'SUBMITTED'::approval_status_new;

-- Step 6: Drop old enum type
DROP TYPE IF EXISTS approvalstatus;

-- Step 7: Rename new enum to standard name
ALTER TYPE approval_status_new RENAME TO approvalstatus;

-- Step 8: Create indexes
CREATE INDEX idx_capex_hold_reason ON capex_proposals(hold_reason) 
WHERE hold_reason IS NOT NULL;

COMMIT;

-- Rollback script (in case needed)
-- BEGIN;
-- ALTER TABLE capex_proposals DROP COLUMN hold_reason;
-- ALTER TABLE capex_proposals DROP COLUMN hold_details;
-- DROP TYPE IF EXISTS hold_reason_type;
-- -- Would need to recreate old approvalstatus enum and migrate data back
-- ROLLBACK;