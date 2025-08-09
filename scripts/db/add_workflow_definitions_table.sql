-- Add workflow_definitions and workflow_definition_versions tables

-- Create workflow definition status enum
DO $$ BEGIN
    CREATE TYPE workflow_definition_status AS ENUM ('draft', 'published', 'deprecated');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- Create workflow_definitions table
CREATE TABLE IF NOT EXISTS workflow_definitions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id UUID,
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(255) NOT NULL,
    description TEXT,
    current_version VARCHAR(50) NOT NULL DEFAULT '1.0.0',
    status workflow_definition_status NOT NULL DEFAULT 'draft',
    schema_json JSONB NOT NULL,
    tags JSONB DEFAULT '[]'::jsonb,
    category VARCHAR(100),
    created_by UUID,
    updated_by UUID,
    published_at TIMESTAMP WITH TIME ZONE,
    published_by UUID,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_workflow_definition_slug UNIQUE (account_id, slug)
);

-- Create indexes for workflow_definitions
CREATE INDEX IF NOT EXISTS idx_workflow_definitions_account_status 
    ON workflow_definitions(account_id, status);
CREATE INDEX IF NOT EXISTS idx_workflow_definitions_category 
    ON workflow_definitions(category);
CREATE INDEX IF NOT EXISTS idx_workflow_definitions_tags 
    ON workflow_definitions USING gin(tags);
CREATE INDEX IF NOT EXISTS idx_workflow_definitions_created_at 
    ON workflow_definitions(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_workflow_definitions_updated_at 
    ON workflow_definitions(updated_at DESC);

-- Create workflow_definition_versions table
CREATE TABLE IF NOT EXISTS workflow_definition_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    definition_id UUID NOT NULL REFERENCES workflow_definitions(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    version_tag VARCHAR(50) NOT NULL,
    schema_json JSONB NOT NULL,
    change_summary TEXT,
    is_published BOOLEAN DEFAULT FALSE,
    published_at TIMESTAMP WITH TIME ZONE,
    created_by UUID,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_definition_version UNIQUE (definition_id, version_number),
    CONSTRAINT uq_definition_version_tag UNIQUE (definition_id, version_tag)
);

-- Create indexes for workflow_definition_versions
CREATE INDEX IF NOT EXISTS idx_workflow_versions_definition 
    ON workflow_definition_versions(definition_id);
CREATE INDEX IF NOT EXISTS idx_workflow_versions_published 
    ON workflow_definition_versions(definition_id, is_published);
CREATE INDEX IF NOT EXISTS idx_workflow_versions_created_at 
    ON workflow_definition_versions(created_at DESC);

-- Add trigger to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_workflow_definitions_updated_at 
    BEFORE UPDATE ON workflow_definitions 
    FOR EACH ROW 
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_workflow_definition_versions_updated_at 
    BEFORE UPDATE ON workflow_definition_versions 
    FOR EACH ROW 
    EXECUTE FUNCTION update_updated_at_column();

-- Insert sample global workflow definitions
INSERT INTO workflow_definitions (
    account_id,
    name,
    slug,
    description,
    current_version,
    status,
    schema_json,
    tags,
    category
) VALUES 
(
    NULL, -- Global workflow
    'Standard CapEx Approval',
    'standard-capex-approval',
    'Standard capital expenditure approval workflow with multi-level approvals',
    '1.0.0',
    'published',
    '{
        "name": "Standard CapEx Approval",
        "description": "Standard capital expenditure approval workflow",
        "version": "1.0.0",
        "steps": [],
        "step_groups": [
            {
                "id": "validation",
                "name": "Validation",
                "execution_type": "parallel",
                "steps": [
                    {
                        "id": "validate_proposal",
                        "name": "Validate Proposal",
                        "type": "validation",
                        "agent_type": "validation",
                        "inputs": {
                            "required_fields": ["project_name", "amount", "currency"]
                        }
                    }
                ]
            },
            {
                "id": "approvals",
                "name": "Approvals",
                "execution_type": "sequential",
                "steps": [
                    {
                        "id": "manager_approval",
                        "name": "Manager Approval",
                        "type": "approval",
                        "agent_type": "approval",
                        "inputs": {
                            "level": "manager",
                            "auto_approve_below": 10000
                        }
                    },
                    {
                        "id": "director_approval",
                        "name": "Director Approval",
                        "type": "approval",
                        "agent_type": "approval",
                        "inputs": {
                            "level": "director",
                            "required_above": 50000
                        }
                    }
                ]
            }
        ],
        "metadata": {
            "category": "finance",
            "compliance": ["SOX", "ISO"]
        }
    }'::jsonb,
    '["finance", "capex", "approval"]'::jsonb,
    'finance'
),
(
    NULL, -- Global workflow
    'Simple Purchase Order',
    'simple-purchase-order',
    'Simple purchase order approval workflow',
    '1.0.0',
    'published',
    '{
        "name": "Simple Purchase Order",
        "description": "Simple purchase order approval workflow",
        "version": "1.0.0",
        "steps": [
            {
                "id": "validate_po",
                "name": "Validate PO",
                "type": "validation",
                "agent_type": "validation",
                "inputs": {
                    "required_fields": ["vendor", "amount", "items"]
                }
            },
            {
                "id": "approve_po",
                "name": "Approve PO",
                "type": "approval",
                "agent_type": "approval",
                "inputs": {
                    "auto_approve_below": 5000
                }
            }
        ],
        "step_groups": [],
        "metadata": {
            "category": "procurement"
        }
    }'::jsonb,
    '["procurement", "purchase-order", "approval"]'::jsonb,
    'procurement'
);

-- Add initial versions for the sample workflows
INSERT INTO workflow_definition_versions (
    definition_id,
    version_number,
    version_tag,
    schema_json,
    change_summary,
    is_published
)
SELECT 
    id,
    1,
    '1.0.0',
    schema_json,
    'Initial version',
    true
FROM workflow_definitions
WHERE slug IN ('standard-capex-approval', 'simple-purchase-order');