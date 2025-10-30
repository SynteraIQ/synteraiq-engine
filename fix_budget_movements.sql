-- Fix: Add missing created_by and updated_by columns to capex_budget_movements
-- Run this SQL in your PostgreSQL database

-- Add the missing columns
ALTER TABLE capex_budget_movements
ADD COLUMN IF NOT EXISTS created_by UUID,
ADD COLUMN IF NOT EXISTS updated_by UUID;

-- Add foreign keys if they don't exist
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_capex_budget_mov_created_by'
    ) THEN
        ALTER TABLE capex_budget_movements
        ADD CONSTRAINT fk_capex_budget_mov_created_by
        FOREIGN KEY (created_by) REFERENCES users(id);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_capex_budget_mov_updated_by'
    ) THEN
        ALTER TABLE capex_budget_movements
        ADD CONSTRAINT fk_capex_budget_mov_updated_by
        FOREIGN KEY (updated_by) REFERENCES users(id);
    END IF;
END $$;

-- Verify the columns exist
SELECT column_name, data_type
FROM information_schema.columns
WHERE table_name = 'capex_budget_movements'
  AND column_name IN ('created_by', 'updated_by');

