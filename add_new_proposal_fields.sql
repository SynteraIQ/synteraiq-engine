-- Migration script to add new fields to capex_proposals table
-- Run this script to add the new fields: expected_roi, cost_details, attachments

-- Add expected_roi column (ROI percentage)
ALTER TABLE capex_proposals 
ADD COLUMN expected_roi NUMERIC(5, 2);

-- Add cost_details column (JSON for detailed cost breakdown)
ALTER TABLE capex_proposals 
ADD COLUMN cost_details JSON;

-- Add attachments column (JSON for file attachments)
ALTER TABLE capex_proposals 
ADD COLUMN attachments JSON;

-- Add comments for documentation
COMMENT ON COLUMN capex_proposals.expected_roi IS 'Expected Return on Investment percentage';
COMMENT ON COLUMN capex_proposals.cost_details IS 'Detailed cost breakdown in JSON format';
COMMENT ON COLUMN capex_proposals.attachments IS 'File attachments metadata in JSON format';

-- Verify the changes
SELECT column_name, data_type, is_nullable 
FROM information_schema.columns 
WHERE table_name = 'capex_proposals' 
AND column_name IN ('expected_roi', 'cost_details', 'attachments')
ORDER BY column_name; 