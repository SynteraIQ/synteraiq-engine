# Space Allocation & HOTO Module - Playbook Design

## Overview
Automate the end-to-end process of space allocation at airport facilities, from request initiation to final handover, as well as the Hand-over/Take-over (HOTO) of space with integrated approval workflows. The system manages commercial spaces, offices, warehouses, lounges, and operational areas across the airport terminal and landside facilities.

## Playbook Metadata
```json
{
  "playbook_id": "space_allocation_hoto",
  "playbook_name": "Space Allocation & HOTO Module",
  "version": "1.0.0",
  "domain": "aeronautical_operations",
  "description": "Automated space allocation requests, approvals, inspections, and handover/takeover with digital documentation",
  "owner_department": "facility_management",
  "status": "active"
}
```

## 1. Entities

### 1.1 Space / Area
**Purpose**: Physical spaces available at the airport facility
```json
{
  "entity_id": "space",
  "schema": {
    "space_id": {"type": "uuid", "required": true, "primary_key": true},
    "space_code": {"type": "string", "required": true, "unique": true},
    "space_name": {"type": "string", "required": true},
    "space_category": {
      "type": "enum",
      "values": ["commercial_retail", "commercial_fnb", "office", "warehouse", "lounge", "airline_counter", "cargo", "parking", "advertising", "operational"],
      "required": true
    },
    "space_type": {"type": "string", "required": true},
    "terminal": {"type": "string", "required": false},
    "level_floor": {"type": "string", "required": true},
    "zone": {"type": "string", "required": false},
    "location_description": {"type": "text", "required": false},
    "carpet_area_sqft": {"type": "decimal", "precision": 10, "scale": 2, "required": true},
    "super_built_up_area_sqft": {"type": "decimal", "precision": 10, "scale": 2},
    "frontage_feet": {"type": "decimal", "precision": 8, "scale": 2},
    "ceiling_height_feet": {"type": "decimal", "precision": 5, "scale": 2},
    "has_washroom": {"type": "boolean", "default": false},
    "has_pantry": {"type": "boolean", "default": false},
    "has_ac": {"type": "boolean", "default": true},
    "power_load_kw": {"type": "decimal", "precision": 8, "scale": 2},
    "water_connection": {"type": "boolean", "default": false},
    "is_corner_unit": {"type": "boolean", "default": false},
    "entrance_type": {"type": "enum", "values": ["main_concourse", "side_entrance", "backside", "internal"], "required": false},
    "status": {
      "type": "enum",
      "values": ["available", "allocated", "occupied", "under_maintenance", "reserved", "disputed"],
      "default": "available"
    },
    "current_occupant_id": {"type": "uuid", "required": false},
    "current_allocation_id": {"type": "uuid", "required": false},
    "monthly_license_fee": {"type": "decimal", "precision": 15, "scale": 2},
    "revenue_share_percentage": {"type": "decimal", "precision": 5, "scale": 2},
    "minimum_guarantee": {"type": "decimal", "precision": 15, "scale": 2},
    "last_inspection_date": {"type": "date", "required": false},
    "last_handover_date": {"type": "date", "required": false},
    "gis_coordinates": {"type": "json", "schema": {"latitude": "float", "longitude": "float"}},
    "floor_plan_path": {"type": "string", "required": false},
    "photos": {"type": "array", "items": {"type": "string"}},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["space_code", "space_category", "status", "terminal", "level_floor"],
  "validation_rules": {
    "area_consistency": {
      "condition": "super_built_up_area_sqft >= carpet_area_sqft"
    }
  }
}
```

### 1.2 Space Allocation Request
**Purpose**: Request from tenant/department for space allocation
```json
{
  "entity_id": "space_allocation_request",
  "schema": {
    "request_id": {"type": "uuid", "required": true, "primary_key": true},
    "request_number": {"type": "string", "required": true, "unique": true},
    "request_type": {
      "type": "enum",
      "values": ["new_allocation", "expansion", "relocation", "renewal", "temporary"],
      "required": true
    },
    "requester_type": {
      "type": "enum",
      "values": ["tenant", "airline", "concessionaire", "internal_department", "government_agency"],
      "required": true
    },
    "requester_id": {"type": "uuid", "required": true},
    "requester_name": {"type": "string", "required": true},
    "requester_contact_person": {"type": "string", "required": true},
    "requester_email": {"type": "email", "required": true},
    "requester_phone": {"type": "string", "required": true},
    "business_type": {"type": "string", "required": false},
    "space_category_required": {"type": "enum", "values": ["commercial_retail", "commercial_fnb", "office", "warehouse", "lounge", "airline_counter", "cargo", "parking", "advertising", "operational"]},
    "min_area_required_sqft": {"type": "decimal", "precision": 10, "scale": 2, "required": true},
    "max_area_required_sqft": {"type": "decimal", "precision": 10, "scale": 2},
    "preferred_terminal": {"type": "string", "required": false},
    "preferred_floor": {"type": "string", "required": false},
    "preferred_zone": {"type": "string", "required": false},
    "required_from_date": {"type": "date", "required": true},
    "required_until_date": {"type": "date", "required": false},
    "duration_months": {"type": "integer", "required": false},
    "specific_requirements": {"type": "text", "required": false},
    "requires_modifications": {"type": "boolean", "default": false},
    "modification_details": {"type": "text", "required": false},
    "justification": {"type": "text", "required": true},
    "budget_monthly": {"type": "decimal", "precision": 15, "scale": 2},
    "attached_documents": {"type": "array", "items": {"type": "string"}},
    "status": {
      "type": "enum",
      "values": ["draft", "submitted", "under_review", "awaiting_space_availability", "approved", "rejected", "allocated", "withdrawn"],
      "default": "draft"
    },
    "priority": {"type": "enum", "values": ["low", "medium", "high", "urgent"], "default": "medium"},
    "submitted_date": {"type": "datetime", "required": false},
    "reviewed_by_user_id": {"type": "uuid", "required": false},
    "reviewed_date": {"type": "datetime", "required": false},
    "rejection_reason": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["request_number", "status", "requester_id", "space_category_required"],
  "validation_rules": {
    "area_range": {
      "condition": "max_area_required_sqft IS NULL OR max_area_required_sqft >= min_area_required_sqft"
    },
    "dates_valid": {
      "condition": "required_from_date >= CURRENT_DATE"
    }
  }
}
```

### 1.3 Space Assignment
**Purpose**: Allocation of specific space to requester
```json
{
  "entity_id": "space_assignment",
  "schema": {
    "assignment_id": {"type": "uuid", "required": true, "primary_key": true},
    "assignment_number": {"type": "string", "required": true, "unique": true},
    "request_id": {"type": "uuid", "required": true, "foreign_key": "space_allocation_request.request_id"},
    "space_id": {"type": "uuid", "required": true, "foreign_key": "space.space_id"},
    "tenant_id": {"type": "uuid", "required": true},
    "tenant_name": {"type": "string", "required": true},
    "assignment_type": {
      "type": "enum",
      "values": ["license", "lease", "temporary_permit", "sub_lease"],
      "required": true
    },
    "start_date": {"type": "date", "required": true},
    "end_date": {"type": "date", "required": false},
    "duration_months": {"type": "integer", "required": false},
    "lock_in_period_months": {"type": "integer", "default": 0},
    "is_renewable": {"type": "boolean", "default": true},
    "license_fee_monthly": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "revenue_share_percentage": {"type": "decimal", "precision": 5, "scale": 2, "default": 0},
    "minimum_guarantee_monthly": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "security_deposit": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "maintenance_charges_monthly": {"type": "decimal", "precision": 15, "scale": 2},
    "electricity_charges_type": {"type": "enum", "values": ["included", "metered", "fixed"], "default": "metered"},
    "water_charges_type": {"type": "enum", "values": ["included", "metered", "fixed"], "default": "included"},
    "payment_terms": {"type": "text", "required": false},
    "special_conditions": {"type": "text", "required": false},
    "permitted_use": {"type": "text", "required": true},
    "restricted_activities": {"type": "text", "required": false},
    "modifications_allowed": {"type": "boolean", "default": false},
    "modification_approval_required": {"type": "boolean", "default": true},
    "status": {
      "type": "enum",
      "values": ["draft", "pending_approval", "approved", "active", "expired", "terminated", "renewed"],
      "default": "draft"
    },
    "agreement_document_path": {"type": "string", "required": false},
    "agreement_signed_date": {"type": "date", "required": false},
    "approved_by_user_id": {"type": "uuid", "required": false},
    "approved_at": {"type": "datetime", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["assignment_number", "request_id", "space_id", "tenant_id", "status", "start_date", "end_date"]
}
```

### 1.4 HOTO (Hand Over Take Over) Record
**Purpose**: Physical handover and takeover documentation
```json
{
  "entity_id": "hoto",
  "schema": {
    "hoto_id": {"type": "uuid", "required": true, "primary_key": true},
    "hoto_number": {"type": "string", "required": true, "unique": true},
    "hoto_type": {
      "type": "enum",
      "values": ["handover_to_tenant", "takeover_from_tenant", "handover_between_tenants", "temporary_handover"],
      "required": true
    },
    "space_id": {"type": "uuid", "required": true, "foreign_key": "space.space_id"},
    "assignment_id": {"type": "uuid", "required": false, "foreign_key": "space_assignment.assignment_id"},
    "handing_over_party": {"type": "string", "required": true},
    "handing_over_representative": {"type": "string", "required": true},
    "taking_over_party": {"type": "string", "required": true},
    "taking_over_representative": {"type": "string", "required": true},
    "scheduled_date": {"type": "date", "required": true},
    "scheduled_time": {"type": "time", "required": false},
    "actual_date": {"type": "date", "required": false},
    "actual_time": {"type": "time", "required": false},
    "inspection_checklist_id": {"type": "uuid", "required": false, "foreign_key": "inspection_checklist.checklist_id"},
    "inspection_completed": {"type": "boolean", "default": false},
    "inspection_score": {"type": "float", "min": 0, "max": 100},
    "defects_found": {"type": "integer", "default": 0},
    "defects_list": {"type": "array", "items": {"type": "string"}},
    "rectification_required": {"type": "boolean", "default": false},
    "rectification_deadline": {"type": "date", "required": false},
    "utilities_meter_readings": {
      "type": "json",
      "schema": {
        "electricity_meter": "string",
        "water_meter": "string",
        "gas_meter": "string"
      }
    },
    "keys_handed_over": {"type": "integer", "default": 0},
    "access_cards_handed_over": {"type": "integer", "default": 0},
    "equipment_handed_over": {"type": "array", "items": {"type": "string"}},
    "photos_before": {"type": "array", "items": {"type": "string"}},
    "photos_after": {"type": "array", "items": {"type": "string"}},
    "inspection_report_path": {"type": "string", "required": false},
    "hoto_document_path": {"type": "string", "required": false},
    "status": {
      "type": "enum",
      "values": ["scheduled", "in_progress", "completed", "completed_with_defects", "cancelled", "rescheduled"],
      "default": "scheduled"
    },
    "completion_notes": {"type": "text", "required": false},
    "witness_1_name": {"type": "string", "required": false},
    "witness_1_signature_path": {"type": "string", "required": false},
    "witness_2_name": {"type": "string", "required": false},
    "witness_2_signature_path": {"type": "string", "required": false},
    "conducted_by_user_id": {"type": "uuid", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["hoto_number", "hoto_type", "space_id", "assignment_id", "status", "scheduled_date"]
}
```

### 1.5 Inspection Checklist
**Purpose**: Checklist template for space inspection during HOTO
```json
{
  "entity_id": "inspection_checklist",
  "schema": {
    "checklist_id": {"type": "uuid", "required": true, "primary_key": true},
    "checklist_name": {"type": "string", "required": true},
    "space_category": {"type": "string", "required": true},
    "checklist_items": {
      "type": "json",
      "schema": {
        "category": "string",
        "items": [
          {
            "item_id": "string",
            "item_description": "string",
            "is_mandatory": "boolean",
            "check_type": "enum",
            "acceptable_values": "array"
          }
        ]
      }
    },
    "is_system_checklist": {"type": "boolean", "default": false},
    "workspace_id": {"type": "uuid", "required": false},
    "created_by_user_id": {"type": "uuid", "required": false},
    "is_active": {"type": "boolean", "default": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["space_category", "is_active"],
  "predefined_checklists": [
    {
      "name": "Commercial Retail Space Checklist",
      "category": "commercial_retail",
      "items": [
        {"category": "Structural", "items": [
          {"id": "STR-001", "description": "Walls - No cracks or damages", "mandatory": true, "type": "pass_fail"},
          {"id": "STR-002", "description": "Flooring - Level and intact", "mandatory": true, "type": "pass_fail"},
          {"id": "STR-003", "description": "Ceiling - No water seepage", "mandatory": true, "type": "pass_fail"},
          {"id": "STR-004", "description": "Glass facade - Clean and undamaged", "mandatory": true, "type": "pass_fail"}
        ]},
        {"category": "Electrical", "items": [
          {"id": "ELC-001", "description": "Power points - All functional", "mandatory": true, "type": "count"},
          {"id": "ELC-002", "description": "Lighting - All fixtures working", "mandatory": true, "type": "pass_fail"},
          {"id": "ELC-003", "description": "AC units - Operational", "mandatory": true, "type": "pass_fail"},
          {"id": "ELC-004", "description": "Meter reading - Record reading", "mandatory": true, "type": "numeric"}
        ]},
        {"category": "Plumbing", "items": [
          {"id": "PLB-001", "description": "Water supply - Adequate pressure", "mandatory": true, "type": "pass_fail"},
          {"id": "PLB-002", "description": "Drainage - No blockages", "mandatory": true, "type": "pass_fail"},
          {"id": "PLB-003", "description": "Washroom fittings - All functional", "mandatory": false, "type": "pass_fail"}
        ]},
        {"category": "Security", "items": [
          {"id": "SEC-001", "description": "Main shutter - Operational", "mandatory": true, "type": "pass_fail"},
          {"id": "SEC-002", "description": "Locks - All keys provided", "mandatory": true, "type": "count"},
          {"id": "SEC-003", "description": "CCTV coverage - Verified", "mandatory": false, "type": "pass_fail"}
        ]},
        {"category": "Safety", "items": [
          {"id": "SAF-001", "description": "Fire extinguisher - Present and valid", "mandatory": true, "type": "pass_fail"},
          {"id": "SAF-002", "description": "Emergency exit - Accessible", "mandatory": true, "type": "pass_fail"},
          {"id": "SAF-003", "description": "Fire alarm - Functional", "mandatory": true, "type": "pass_fail"}
        ]}
      ]
    }
  ]
}
```

### 1.6 Inspection Response
**Purpose**: Actual inspection responses during HOTO
```json
{
  "entity_id": "inspection_response",
  "schema": {
    "response_id": {"type": "uuid", "required": true, "primary_key": true},
    "hoto_id": {"type": "uuid", "required": true, "foreign_key": "hoto.hoto_id"},
    "checklist_id": {"type": "uuid", "required": true, "foreign_key": "inspection_checklist.checklist_id"},
    "item_responses": {
      "type": "json",
      "schema": {
        "item_id": "string",
        "response_value": "string",
        "status": "enum",
        "remarks": "string",
        "photo_evidence": "array"
      }
    },
    "overall_score": {"type": "float", "min": 0, "max": 100},
    "defects_identified": {"type": "integer", "default": 0},
    "critical_issues": {"type": "array", "items": {"type": "string"}},
    "inspector_user_id": {"type": "uuid", "required": true},
    "inspection_date": {"type": "datetime", "required": true},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["hoto_id", "checklist_id"]
}
```

### 1.7 Space Modification Request
**Purpose**: Requests for modifications/alterations to allocated space
```json
{
  "entity_id": "space_modification_request",
  "schema": {
    "modification_request_id": {"type": "uuid", "required": true, "primary_key": true},
    "request_number": {"type": "string", "required": true, "unique": true},
    "assignment_id": {"type": "uuid", "required": true, "foreign_key": "space_assignment.assignment_id"},
    "space_id": {"type": "uuid", "required": true, "foreign_key": "space.space_id"},
    "tenant_id": {"type": "uuid", "required": true},
    "modification_type": {
      "type": "enum",
      "values": ["structural", "electrical", "plumbing", "hvac", "interior_fitout", "signage", "other"],
      "required": true
    },
    "modification_description": {"type": "text", "required": true},
    "reason": {"type": "text", "required": true},
    "proposed_start_date": {"type": "date", "required": true},
    "estimated_completion_date": {"type": "date", "required": true},
    "estimated_cost": {"type": "decimal", "precision": 15, "scale": 2},
    "contractor_name": {"type": "string", "required": false},
    "contractor_license": {"type": "string", "required": false},
    "drawings_documents": {"type": "array", "items": {"type": "string"}},
    "requires_structural_approval": {"type": "boolean", "default": false},
    "requires_fire_safety_approval": {"type": "boolean", "default": false},
    "status": {
      "type": "enum",
      "values": ["submitted", "under_review", "approved", "rejected", "in_progress", "completed"],
      "default": "submitted"
    },
    "reviewed_by_user_id": {"type": "uuid", "required": false},
    "approval_conditions": {"type": "text", "required": false},
    "rejection_reason": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["request_number", "assignment_id", "space_id", "status"]
}
```

### 1.8 Space Occupancy History
**Purpose**: Historical record of space occupancy
```json
{
  "entity_id": "space_occupancy_history",
  "schema": {
    "occupancy_id": {"type": "uuid", "required": true, "primary_key": true},
    "space_id": {"type": "uuid", "required": true, "foreign_key": "space.space_id"},
    "tenant_id": {"type": "uuid", "required": true},
    "tenant_name": {"type": "string", "required": true},
    "occupancy_start_date": {"type": "date", "required": true},
    "occupancy_end_date": {"type": "date", "required": false},
    "assignment_id": {"type": "uuid", "required": false, "foreign_key": "space_assignment.assignment_id"},
    "handover_hoto_id": {"type": "uuid", "required": false, "foreign_key": "hoto.hoto_id"},
    "takeover_hoto_id": {"type": "uuid", "required": false, "foreign_key": "hoto.hoto_id"},
    "termination_reason": {"type": "text", "required": false},
    "total_revenue_generated": {"type": "decimal", "precision": 15, "scale": 2},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["space_id", "tenant_id", "occupancy_start_date", "occupancy_end_date"]
}
```

## 2. Workflows

### 2.1 Main Workflow: Space Allocation to HOTO
```json
{
  "workflow_id": "space_allocation_hoto_workflow",
  "workflow_name": "Space Allocation Request to Handover",
  "trigger_entity": "space_allocation_request",
  "trigger_event": "create",
  "steps": [
    {
      "step_id": "submit_request",
      "step_name": "Submit Space Allocation Request",
      "task_type": "human",
      "description": "Tenant submits request for space allocation",
      "form_fields": [
        {"field": "requester_type", "type": "select", "required": true},
        {"field": "requester_name", "type": "text", "required": true},
        {"field": "contact_person", "type": "text", "required": true},
        {"field": "email", "type": "email", "required": true},
        {"field": "phone", "type": "text", "required": true},
        {"field": "business_type", "type": "text", "required": false},
        {"field": "space_category_required", "type": "select", "required": true},
        {"field": "min_area_required_sqft", "type": "number", "required": true},
        {"field": "max_area_required_sqft", "type": "number", "required": false},
        {"field": "preferred_terminal", "type": "select", "required": false},
        {"field": "required_from_date", "type": "date", "required": true},
        {"field": "duration_months", "type": "number", "required": false},
        {"field": "specific_requirements", "type": "textarea", "required": false},
        {"field": "justification", "type": "textarea", "required": true},
        {"field": "budget_monthly", "type": "number", "required": false},
        {"field": "documents", "type": "file_upload", "required": false, "multiple": true}
      ],
      "actions": [
        "generate_request_number",
        "create_space_allocation_request",
        "set_status_to_submitted"
      ],
      "next_step": "initial_review"
    },
    {
      "step_id": "initial_review",
      "step_name": "Initial Review by Facility Manager",
      "task_type": "human",
      "description": "Facility manager reviews request for completeness and eligibility",
      "assigned_to": "{{facility_manager}}",
      "form_fields": [
        {"field": "review_decision", "type": "radio", "options": ["approve_for_processing", "request_clarification", "reject"], "required": true},
        {"field": "comments", "type": "textarea", "required": false},
        {"field": "clarifications_needed", "type": "textarea", "required_if": "review_decision=request_clarification"},
        {"field": "rejection_reason", "type": "textarea", "required_if": "review_decision=reject"}
      ],
      "timeout": {"duration": 48, "unit": "hours"},
      "actions": [
        "update_request_status",
        "log_review_decision"
      ],
      "next_step_condition": {
        "if_approved": "find_available_spaces",
        "if_clarification": "send_clarification_request",
        "if_rejected": "notify_rejection"
      }
    },
    {
      "step_id": "find_available_spaces",
      "step_name": "AI Find Suitable Spaces",
      "task_type": "ai",
      "agent": "space_recommendation_agent",
      "description": "Identify available spaces matching requirements",
      "input": {
        "space_category": "{{request.space_category_required}}",
        "min_area": "{{request.min_area_required_sqft}}",
        "max_area": "{{request.max_area_required_sqft}}",
        "preferred_terminal": "{{request.preferred_terminal}}",
        "preferred_floor": "{{request.preferred_floor}}",
        "specific_requirements": "{{request.specific_requirements}}",
        "budget": "{{request.budget_monthly}}"
      },
      "output_schema": {
        "recommended_spaces": {
          "type": "array",
          "items": {
            "space_id": "uuid",
            "space_code": "string",
            "match_score": "float",
            "match_reasons": "array",
            "monthly_cost": "decimal"
          }
        },
        "total_matches": "integer"
      },
      "actions": [
        "rank_spaces_by_suitability",
        "calculate_match_scores"
      ],
      "next_step_condition": {
        "if_spaces_found": "present_options_to_requester",
        "if_no_spaces": "add_to_waitlist"
      }
    },
    {
      "step_id": "present_options_to_requester",
      "step_name": "Present Space Options to Requester",
      "task_type": "human",
      "description": "Show recommended spaces to requester for selection",
      "assigned_to": "{{request.requester_id}}",
      "ui_view": "space_selection_view",
      "form_fields": [
        {"field": "selected_space_id", "type": "radio", "options": "{{recommended_spaces}}", "required": true},
        {"field": "request_site_visit", "type": "checkbox"},
        {"field": "comments", "type": "textarea", "required": false}
      ],
      "timeout": {"duration": 7, "unit": "days"},
      "actions": [
        "record_space_selection"
      ],
      "next_step_condition": {
        "if_site_visit_requested": "schedule_site_visit",
        "else": "prepare_assignment"
      }
    },
    {
      "step_id": "schedule_site_visit",
      "step_name": "Schedule Site Visit",
      "task_type": "system",
      "description": "Coordinate site visit with requester and facility team",
      "actions": [
        "find_available_slots",
        "send_calendar_invites",
        "create_site_visit_record"
      ],
      "next_step": "conduct_site_visit"
    },
    {
      "step_id": "conduct_site_visit",
      "step_name": "Conduct Site Visit",
      "task_type": "human",
      "description": "Facility team conducts site visit with requester",
      "assigned_to": "{{facility_team}}",
      "form_fields": [
        {"field": "visit_completed", "type": "checkbox", "required": true},
        {"field": "requester_satisfied", "type": "radio", "options": ["yes", "no"], "required": true},
        {"field": "requester_feedback", "type": "textarea", "required": false}
      ],
      "next_step_condition": {
        "if_satisfied": "prepare_assignment",
        "if_not_satisfied": "present_options_to_requester"
      }
    },
    {
      "step_id": "prepare_assignment",
      "step_name": "Prepare Space Assignment",
      "task_type": "system",
      "description": "Generate assignment terms and agreement",
      "actions": [
        "generate_assignment_number",
        "calculate_license_fee",
        "calculate_security_deposit",
        "create_space_assignment_record",
        "reserve_space"
      ],
      "next_step": "approval_workflow"
    },
    {
      "step_id": "approval_workflow",
      "step_name": "Multi-Level Approval",
      "task_type": "human",
      "description": "Get approvals from department head and CFO",
      "parallel_execution": false,
      "approval_levels": [
        {
          "level": 1,
          "approver_role": "department_head",
          "required_if": "assignment.license_fee_monthly > 50000"
        },
        {
          "level": 2,
          "approver_role": "cfo",
          "required_if": "assignment.license_fee_monthly > 200000"
        }
      ],
      "form_fields": [
        {"field": "approval_decision", "type": "radio", "options": ["approve", "reject", "request_modification"], "required": true},
        {"field": "comments", "type": "textarea", "required": false}
      ],
      "actions": [
        "update_assignment_status"
      ],
      "next_step_condition": {
        "if_all_approved": "generate_agreement",
        "if_any_rejected": "notify_rejection"
      }
    },
    {
      "step_id": "generate_agreement",
      "step_name": "Generate License Agreement",
      "task_type": "ai",
      "agent": "agreement_generator_agent",
      "description": "Create license/lease agreement document",
      "input": {
        "assignment": "{{space_assignment}}",
        "space": "{{space}}",
        "tenant": "{{requester}}",
        "terms": "{{standard_terms}}"
      },
      "output_schema": {
        "agreement_document_path": "string",
        "key_terms_summary": "object"
      },
      "actions": [
        "generate_agreement_pdf",
        "upload_to_storage",
        "update_assignment_record"
      ],
      "next_step": "send_for_signing"
    },
    {
      "step_id": "send_for_signing",
      "step_name": "Send Agreement for Signing",
      "task_type": "system",
      "description": "Send agreement to tenant for signature",
      "actions": [
        "send_agreement_email",
        "create_signature_request",
        "set_signing_deadline"
      ],
      "next_step": "wait_for_signature"
    },
    {
      "step_id": "wait_for_signature",
      "step_name": "Wait for Agreement Signature",
      "task_type": "system",
      "description": "Wait for tenant to sign agreement",
      "wait_for_event": "agreement_signed",
      "timeout": {"duration": 15, "unit": "days"},
      "next_step_condition": {
        "if_signed": "collect_security_deposit",
        "if_timeout": "send_reminder_or_cancel"
      }
    },
    {
      "step_id": "collect_security_deposit",
      "step_name": "Collect Security Deposit",
      "task_type": "system",
      "description": "Track security deposit payment",
      "wait_for_event": "security_deposit_received",
      "actions": [
        "send_payment_request",
        "verify_payment",
        "issue_receipt"
      ],
      "next_step": "schedule_handover"
    },
    {
      "step_id": "schedule_handover",
      "step_name": "Schedule Handover (HOTO)",
      "task_type": "system",
      "description": "Schedule handover date with tenant",
      "actions": [
        "find_available_date",
        "create_hoto_record",
        "assign_inspection_checklist",
        "send_handover_notification",
        "create_calendar_event"
      ],
      "next_step": "conduct_handover_inspection"
    },
    {
      "step_id": "conduct_handover_inspection",
      "step_name": "Conduct Handover Inspection",
      "task_type": "human",
      "description": "Facility team conducts pre-handover inspection",
      "assigned_to": "{{facility_inspector}}",
      "ui_view": "inspection_checklist_form",
      "form_fields": [
        {"field": "checklist_responses", "type": "dynamic_checklist", "checklist_id": "{{hoto.inspection_checklist_id}}"},
        {"field": "meter_readings", "type": "json", "schema": {"electricity": "number", "water": "number"}},
        {"field": "photos", "type": "file_upload", "multiple": true},
        {"field": "defects_found", "type": "textarea"},
        {"field": "overall_condition", "type": "radio", "options": ["excellent", "good", "fair", "poor"]}
      ],
      "actions": [
        "create_inspection_response",
        "calculate_inspection_score",
        "identify_defects",
        "update_hoto_status"
      ],
      "next_step_condition": {
        "if_no_critical_defects": "physical_handover",
        "if_defects_found": "rectify_defects"
      }
    },
    {
      "step_id": "rectify_defects",
      "step_name": "Rectify Defects",
      "task_type": "system",
      "description": "Create work orders to fix identified defects",
      "actions": [
        "create_defect_work_orders",
        "assign_to_maintenance_team",
        "set_rectification_deadline"
      ],
      "wait_for_event": "defects_rectified",
      "next_step": "re_inspection"
    },
    {
      "step_id": "re_inspection",
      "step_name": "Re-inspect After Rectification",
      "task_type": "human",
      "description": "Verify defects have been fixed",
      "assigned_to": "{{facility_inspector}}",
      "next_step": "physical_handover"
    },
    {
      "step_id": "physical_handover",
      "step_name": "Physical Handover to Tenant",
      "task_type": "human",
      "description": "Conduct formal handover ceremony",
      "assigned_to": "{{facility_manager}}",
      "form_fields": [
        {"field": "tenant_representative_name", "type": "text", "required": true},
        {"field": "tenant_representative_id", "type": "text", "required": true},
        {"field": "keys_handed_over", "type": "number", "required": true},
        {"field": "access_cards_handed_over", "type": "number", "required": true},
        {"field": "equipment_list", "type": "textarea", "required": false},
        {"field": "tenant_signature", "type": "signature", "required": true},
        {"field": "witness_1_name", "type": "text", "required": true},
        {"field": "witness_1_signature", "type": "signature", "required": true},
        {"field": "handover_photos", "type": "file_upload", "multiple": true}
      ],
      "actions": [
        "complete_hoto_record",
        "generate_hoto_certificate",
        "update_space_status_to_occupied",
        "update_assignment_status_to_active",
        "create_occupancy_history_record",
        "send_welcome_email_to_tenant"
      ],
      "next_step": "close_request"
    },
    {
      "step_id": "close_request",
      "step_name": "Close Allocation Request",
      "task_type": "system",
      "description": "Mark request as completed",
      "actions": [
        "update_request_status_to_allocated",
        "send_completion_notification",
        "archive_documents",
        "create_audit_log"
      ],
      "next_step": null
    }
  ]
}
```

### 2.2 Workflow: Space Vacation and Takeover
```json
{
  "workflow_id": "space_vacation_takeover_workflow",
  "workflow_name": "Space Vacation and Takeover from Tenant",
  "trigger_type": "manual",
  "description": "Process when tenant vacates space",
  "steps": [
    {
      "step_id": "receive_vacation_notice",
      "step_name": "Receive Vacation Notice",
      "task_type": "human",
      "description": "Tenant submits notice to vacate space",
      "form_fields": [
        {"field": "assignment_id", "type": "select", "required": true},
        {"field": "proposed_vacation_date", "type": "date", "required": true},
        {"field": "reason_for_vacation", "type": "textarea", "required": true},
        {"field": "early_termination", "type": "checkbox"}
      ],
      "actions": [
        "verify_notice_period",
        "check_lock_in_period",
        "calculate_pending_dues"
      ],
      "next_step": "verify_clearances"
    },
    {
      "step_id": "verify_clearances",
      "step_name": "Verify All Clearances",
      "task_type": "system",
      "description": "Check pending payments and clearances",
      "clearance_checks": [
        "license_fee_dues",
        "electricity_charges",
        "water_charges",
        "maintenance_charges",
        "penalty_if_any"
      ],
      "actions": [
        "generate_clearance_report",
        "calculate_refundable_deposit"
      ],
      "next_step_condition": {
        "if_all_clear": "schedule_takeover_inspection",
        "if_pending_dues": "notify_tenant_to_clear_dues"
      }
    },
    {
      "step_id": "schedule_takeover_inspection",
      "step_name": "Schedule Takeover Inspection",
      "task_type": "system",
      "description": "Schedule pre-takeover inspection",
      "actions": [
        "create_hoto_record",
        "assign_inspection_checklist",
        "coordinate_with_tenant",
        "send_inspection_notification"
      ],
      "next_step": "conduct_takeover_inspection"
    },
    {
      "step_id": "conduct_takeover_inspection",
      "step_name": "Conduct Takeover Inspection",
      "task_type": "human",
      "description": "Inspect space condition before takeover",
      "assigned_to": "{{facility_inspector}}",
      "ui_view": "inspection_checklist_form",
      "form_fields": [
        {"field": "checklist_responses", "type": "dynamic_checklist"},
        {"field": "meter_readings", "type": "json"},
        {"field": "damages_found", "type": "textarea"},
        {"field": "missing_items", "type": "textarea"},
        {"field": "restoration_required", "type": "radio", "options": ["yes", "no"]},
        {"field": "photos", "type": "file_upload", "multiple": true}
      ],
      "actions": [
        "create_inspection_response",
        "calculate_damage_charges",
        "update_hoto_status"
      ],
      "next_step_condition": {
        "if_no_damages": "physical_takeover",
        "if_damages_found": "calculate_restoration_cost"
      }
    },
    {
      "step_id": "calculate_restoration_cost",
      "step_name": "Calculate Restoration Cost",
      "task_type": "ai",
      "agent": "restoration_cost_estimator_agent",
      "description": "Estimate cost of repairs and restoration",
      "input": {
        "damages_list": "{{inspection_response.damages_found}}",
        "missing_items": "{{inspection_response.missing_items}}",
        "space_type": "{{space.space_category}}"
      },
      "output_schema": {
        "restoration_cost": "decimal",
        "itemized_estimate": "array"
      },
      "actions": [
        "deduct_from_security_deposit",
        "notify_tenant_of_charges"
      ],
      "next_step": "physical_takeover"
    },
    {
      "step_id": "physical_takeover",
      "step_name": "Physical Takeover from Tenant",
      "task_type": "human",
      "description": "Formal takeover of space",
      "assigned_to": "{{facility_manager}}",
      "form_fields": [
        {"field": "keys_received", "type": "number", "required": true},
        {"field": "access_cards_received", "type": "number", "required": true},
        {"field": "equipment_received", "type": "textarea"},
        {"field": "tenant_representative_signature", "type": "signature", "required": true},
        {"field": "airport_representative_signature", "type": "signature", "required": true}
      ],
      "actions": [
        "complete_hoto_record",
        "generate_takeover_certificate",
        "update_space_status_to_available",
        "update_assignment_status_to_terminated",
        "close_occupancy_history_record"
      ],
      "next_step": "process_deposit_refund"
    },
    {
      "step_id": "process_deposit_refund",
      "step_name": "Process Security Deposit Refund",
      "task_type": "system",
      "description": "Calculate and process deposit refund",
      "actions": [
        "calculate_final_refund_amount",
        "deduct_pending_dues",
        "deduct_damage_charges",
        "initiate_refund_payment",
        "send_refund_statement"
      ],
      "next_step": null
    }
  ]
}
```

### 2.3 Workflow: Space Modification Approval
```json
{
  "workflow_id": "space_modification_workflow",
  "workflow_name": "Space Modification Request Approval",
  "trigger_entity": "space_modification_request",
  "trigger_event": "create",
  "steps": [
    {
      "step_id": "submit_modification_request",
      "step_name": "Submit Modification Request",
      "task_type": "human",
      "description": "Tenant submits modification request",
      "next_step": "technical_review"
    },
    {
      "step_id": "technical_review",
      "step_name": "Technical Review",
      "task_type": "human",
      "description": "Engineering team reviews proposed modifications",
      "assigned_to": "{{technical_team}}",
      "form_fields": [
        {"field": "structural_impact", "type": "radio", "options": ["none", "minor", "major"]},
        {"field": "safety_compliance", "type": "radio", "options": ["compliant", "requires_changes", "non_compliant"]},
        {"field": "approval_decision", "type": "radio", "options": ["approve", "approve_with_conditions", "reject"]},
        {"field": "conditions", "type": "textarea", "required_if": "approval_decision=approve_with_conditions"}
      ],
      "next_step_condition": {
        "if_approved": "notify_tenant_approval",
        "if_rejected": "notify_tenant_rejection"
      }
    }
  ]
}
```

## 3. Rules

### 3.1 Space Allocation Rules
```json
{
  "rule_set_id": "space_allocation_rules",
  "rules": [
    {
      "rule_id": "area_match_tolerance",
      "description": "Recommended space area can vary by ±20% of requested area",
      "formula": "space.carpet_area_sqft >= (request.min_area_required_sqft * 0.8) AND space.carpet_area_sqft <= (request.max_area_required_sqft * 1.2)"
    },
    {
      "rule_id": "budget_compatibility",
      "description": "Recommended space should be within budget",
      "condition": "space.monthly_license_fee <= request.budget_monthly * 1.1",
      "severity": "medium"
    },
    {
      "rule_id": "category_match",
      "description": "Space category must match requested category",
      "condition": "space.space_category == request.space_category_required",
      "mandatory": true
    },
    {
      "rule_id": "blacklist_check",
      "description": "Requester must not be blacklisted",
      "condition": "requester.blacklisted == false",
      "failure_action": "auto_reject"
    }
  ]
}
```

### 3.2 HOTO Inspection Rules
```json
{
  "rule_set_id": "hoto_inspection_rules",
  "rules": [
    {
      "rule_id": "critical_items_must_pass",
      "description": "All mandatory checklist items must pass",
      "condition": "ALL(checklist_items WHERE is_mandatory=true).status == 'pass'",
      "failure_action": "flag_for_rectification"
    },
    {
      "rule_id": "minimum_score_required",
      "description": "Inspection score must be >= 70%",
      "condition": "inspection_score >= 70",
      "failure_action": "require_rectification"
    },
    {
      "rule_id": "no_critical_defects",
      "description": "No critical defects allowed for handover",
      "condition": "COUNT(defects WHERE severity='critical') == 0",
      "failure_action": "postpone_handover"
    }
  ]
}
```

### 3.3 Notice Period Rules
```json
{
  "rule_set_id": "notice_period_rules",
  "rules": [
    {
      "rule_id": "commercial_notice_period",
      "description": "Commercial spaces require 3 months notice",
      "conditions": [
        {"field": "space.space_category", "operator": "in", "value": ["commercial_retail", "commercial_fnb"]}
      ],
      "required_notice_days": 90
    },
    {
      "rule_id": "office_notice_period",
      "description": "Office spaces require 2 months notice",
      "conditions": [
        {"field": "space.space_category", "operator": "==", "value": "office"}
      ],
      "required_notice_days": 60
    },
    {
      "rule_id": "lock_in_period_check",
      "description": "Cannot vacate during lock-in period",
      "condition": "DATEDIFF(vacation_date, assignment.start_date) > assignment.lock_in_period_months * 30",
      "failure_action": "apply_penalty"
    }
  ]
}
```

## 4. AI Agents

### 4.1 Space Recommendation Agent
```json
{
  "agent_id": "space_recommendation_agent",
  "agent_name": "Space Recommendation Engine",
  "description": "Recommend suitable spaces based on tenant requirements",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at matching tenant requirements to available airport spaces. Analyze the request and recommend the best-fit spaces considering:\n1. Area requirements (match within ±20% tolerance)\n2. Space category match\n3. Location preferences (terminal, floor, zone)\n4. Budget compatibility\n5. Specific requirements (AC, washroom, frontage, etc.)\n6. Business type compatibility\n7. Foot traffic (for retail)\n8. Proximity to gates/facilities (for operational spaces)\n\nRank spaces by match score (0-100) and provide clear reasons for each recommendation.",
  "tools": [
    "space_database_query",
    "match_score_calculator",
    "location_analyzer"
  ],
  "input_schema": {
    "space_category": "string",
    "min_area": "decimal",
    "max_area": "decimal",
    "preferred_terminal": "string",
    "preferred_floor": "string",
    "specific_requirements": "string",
    "budget": "decimal"
  },
  "output_schema": {
    "recommended_spaces": {
      "type": "array",
      "items": {
        "space_id": "uuid",
        "space_code": "string",
        "space_name": "string",
        "match_score": {"type": "float", "min": 0, "max": 100},
        "match_reasons": "array",
        "area_sqft": "decimal",
        "monthly_cost": "decimal",
        "location": "string",
        "key_features": "array"
      }
    },
    "total_matches": "integer"
  },
  "temperature": 0.3,
  "max_tokens": 2000
}
```

### 4.2 Agreement Generator Agent
```json
{
  "agent_id": "agreement_generator_agent",
  "agent_name": "License Agreement Generator",
  "description": "Generate license/lease agreements for space allocation",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at creating formal license and lease agreements for airport space allocation. Generate comprehensive agreements including:\n1. Parties details (Licensor/Lessor and Licensee/Lessee)\n2. Space details (location, area, boundaries)\n3. Term and tenure\n4. License fee/rent and payment terms\n5. Security deposit\n6. Permitted use and restrictions\n7. Maintenance obligations\n8. Modification restrictions\n9. Termination clauses\n10. Force majeure\n11. Dispute resolution\n12. Standard legal clauses\n\nUse formal legal language appropriate for commercial agreements.",
  "tools": [
    "template_loader",
    "clause_generator",
    "pdf_generator"
  ],
  "input_schema": {
    "assignment": "object",
    "space": "object",
    "tenant": "object",
    "terms": "object"
  },
  "output_schema": {
    "agreement_document_path": "string",
    "key_terms_summary": {
      "parties": "object",
      "space_details": "object",
      "financial_terms": "object",
      "duration": "object"
    }
  },
  "temperature": 0.2,
  "max_tokens": 4000
}
```

### 4.3 Inspection Report Analyzer Agent
```json
{
  "agent_id": "inspection_report_analyzer_agent",
  "agent_name": "Inspection Report Analyzer",
  "description": "Analyze inspection responses and generate summary reports",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at analyzing space inspection reports. Review checklist responses to:\n1. Calculate overall inspection score\n2. Identify critical vs non-critical defects\n3. Categorize issues by type (structural, electrical, plumbing, etc.)\n4. Prioritize rectification actions\n5. Generate executive summary\n6. Provide recommendations\n\nBe objective and thorough in assessment.",
  "tools": [
    "score_calculator",
    "defect_classifier",
    "priority_ranker"
  ],
  "input_schema": {
    "inspection_responses": "array",
    "space_type": "string",
    "hoto_type": "string"
  },
  "output_schema": {
    "overall_score": {"type": "float", "min": 0, "max": 100},
    "defects_summary": {
      "critical": "integer",
      "major": "integer",
      "minor": "integer"
    },
    "defects_by_category": "object",
    "priority_actions": "array",
    "handover_recommendation": {"type": "enum", "values": ["proceed", "rectify_and_proceed", "major_rectification_needed"]},
    "executive_summary": "string"
  },
  "temperature": 0.2,
  "max_tokens": 2000
}
```

### 4.4 Restoration Cost Estimator Agent
```json
{
  "agent_id": "restoration_cost_estimator_agent",
  "agent_name": "Restoration Cost Estimator",
  "description": "Estimate restoration costs for damages during space vacation",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at estimating restoration and repair costs for airport spaces. Based on identified damages and missing items:\n1. Categorize damages (painting, flooring, electrical, plumbing, AC, etc.)\n2. Estimate material costs\n3. Estimate labor costs\n4. Add contractor overheads\n5. Provide itemized breakdown\n6. Calculate total restoration cost\n\nUse standard airport maintenance rates and current market prices.",
  "tools": [
    "cost_database_lookup",
    "rate_calculator",
    "itemized_estimator"
  ],
  "input_schema": {
    "damages_list": "array",
    "missing_items": "array",
    "space_type": "string",
    "space_area_sqft": "decimal"
  },
  "output_schema": {
    "restoration_cost": "decimal",
    "itemized_estimate": {
      "type": "array",
      "items": {
        "category": "string",
        "description": "string",
        "quantity": "decimal",
        "unit": "string",
        "unit_rate": "decimal",
        "total_cost": "decimal"
      }
    },
    "timeline_days": "integer"
  },
  "temperature": 0.3,
  "max_tokens": 1500
}
```

### 4.5 Space Conflict Detector Agent
```json
{
  "agent_id": "space_conflict_detector_agent",
  "agent_name": "Space Conflict Detector",
  "description": "Detect conflicts in space allocations and overlapping requests",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at detecting conflicts in space allocation. Analyze to identify:\n1. Double bookings (same space allocated to multiple tenants)\n2. Overlapping timelines\n3. Adjacent space conflicts (noise, incompatible uses)\n4. Regulatory conflicts (e.g., alcohol shop near prayer room)\n5. Competing requests for same space\n\nFlag conflicts with severity levels and suggest resolutions.",
  "tools": [
    "allocation_checker",
    "timeline_analyzer",
    "compatibility_matcher"
  ],
  "input_schema": {
    "new_request": "object",
    "existing_allocations": "array",
    "pending_requests": "array"
  },
  "output_schema": {
    "conflicts_detected": "boolean",
    "conflicts": {
      "type": "array",
      "items": {
        "conflict_type": "enum",
        "severity": "enum",
        "description": "string",
        "affected_parties": "array",
        "resolution_suggestion": "string"
      }
    }
  },
  "temperature": 0.3,
  "max_tokens": 1500
}
```

## 5. Triggers

### 5.1 Assignment Expiry Alert
```json
{
  "trigger_id": "assignment_expiry_alert_trigger",
  "trigger_name": "Space Assignment Expiring Soon",
  "trigger_type": "time_based",
  "schedule": "0 9 * * *",
  "conditions": [
    {"field": "assignment.end_date", "operator": "<=", "value": "NOW() + 90 days"},
    {"field": "assignment.status", "operator": "==", "value": "active"}
  ],
  "actions": [
    {"action": "send_notification", "notification_template": "assignment_expiry_reminder"}
  ]
}
```

### 5.2 HOTO Scheduled Reminder
```json
{
  "trigger_id": "hoto_reminder_trigger",
  "trigger_name": "HOTO Scheduled Reminder",
  "trigger_type": "time_based",
  "schedule": "0 9 * * *",
  "conditions": [
    {"field": "hoto.scheduled_date", "operator": "==", "value": "NOW() + 1 day"},
    {"field": "hoto.status", "operator": "==", "value": "scheduled"}
  ],
  "actions": [
    {"action": "send_notification", "notification_template": "hoto_reminder"}
  ]
}
```

## 6. Notifications

### 6.1 Request Submitted Notification
```json
{
  "notification_id": "request_submitted_notification",
  "notification_name": "Space Allocation Request Submitted",
  "trigger_event": "space_allocation_request_submitted",
  "channels": ["email", "in_app"],
  "recipients": ["{{request.requester_id}}", "{{facility_manager}}"],
  "template": {
    "subject": "Space Allocation Request Submitted: {{request.request_number}}",
    "body": "Dear {{request.requester_name}},\n\nYour space allocation request has been successfully submitted.\n\n**Request Details:**\n- Request Number: {{request.request_number}}\n- Space Category: {{request.space_category_required}}\n- Required Area: {{request.min_area_required_sqft}} - {{request.max_area_required_sqft}} sqft\n- Required From: {{request.required_from_date}}\n- Duration: {{request.duration_months}} months\n\nOur team will review your request and get back to you within 48 hours.\n\nThank you.",
    "cta_button": "Track Request",
    "cta_link": "/space-allocation/requests/{{request.request_id}}"
  }
}
```

### 6.2 HOTO Scheduled Notification
```json
{
  "notification_id": "hoto_scheduled_notification",
  "notification_name": "Handover/Takeover Scheduled",
  "trigger_event": "hoto_scheduled",
  "channels": ["email", "in_app", "sms"],
  "recipients": ["{{tenant_contact}}", "{{facility_team}}"],
  "template": {
    "subject": "Space {{hoto.hoto_type}} Scheduled - {{space.space_code}}",
    "body": "Dear {{tenant_name}},\n\nThis is to confirm that the {{hoto.hoto_type}} for space {{space.space_code}} has been scheduled.\n\n**HOTO Details:**\n- HOTO Number: {{hoto.hoto_number}}\n- Space: {{space.space_code}} - {{space.space_name}}\n- Type: {{hoto.hoto_type}}\n- Scheduled Date: {{hoto.scheduled_date}}\n- Scheduled Time: {{hoto.scheduled_time}}\n- Location: {{space.location_description}}\n\n**What to bring:**\n{{#if hoto_type == 'takeover_from_tenant'}}\n- All keys and access cards\n- Original agreement copy\n- ID proof\n{{else}}\n- ID proof\n- Security deposit payment proof\n{{/if}}\n\nPlease be present at the scheduled time.\n\nThank you.",
    "cta_button": "View HOTO Details",
    "cta_link": "/space-allocation/hoto/{{hoto.hoto_id}}"
  }
}
```

## 7. Dashboard and Metrics

### 7.1 Dashboard Configuration
```json
{
  "dashboard_id": "space_allocation_dashboard",
  "dashboard_name": "Space Allocation & HOTO Dashboard",
  "refresh_interval_seconds": 300,
  "widgets": [
    {
      "widget_id": "total_spaces",
      "widget_type": "metric_card",
      "title": "Total Spaces",
      "metric": "count(space)"
    },
    {
      "widget_id": "available_spaces",
      "widget_type": "metric_card",
      "title": "Available Spaces",
      "metric": "count(space) WHERE status='available'"
    },
    {
      "widget_id": "occupancy_rate",
      "widget_type": "metric_card",
      "title": "Occupancy Rate",
      "metric": "count(space WHERE status='occupied') / count(space) * 100",
      "format": "percentage"
    },
    {
      "widget_id": "pending_requests",
      "widget_type": "metric_card",
      "title": "Pending Allocation Requests",
      "metric": "count(space_allocation_request) WHERE status IN ('submitted', 'under_review')"
    },
    {
      "widget_id": "pending_hotos",
      "widget_type": "metric_card",
      "title": "Upcoming HOTOs (7 days)",
      "metric": "count(hoto) WHERE scheduled_date BETWEEN NOW() AND NOW() + 7 days"
    },
    {
      "widget_id": "spaces_by_category",
      "widget_type": "pie_chart",
      "title": "Spaces by Category",
      "data_source": "count(space) GROUP BY space_category"
    },
    {
      "widget_id": "spaces_by_status",
      "widget_type": "pie_chart",
      "title": "Spaces by Status",
      "data_source": "count(space) GROUP BY status"
    },
    {
      "widget_id": "monthly_revenue",
      "widget_type": "metric_card",
      "title": "Monthly License Fee Revenue",
      "metric": "sum(assignment.license_fee_monthly WHERE status='active')",
      "format": "currency"
    },
    {
      "widget_id": "avg_turnaround_time",
      "widget_type": "metric_card",
      "title": "Avg Request-to-Allocation Time",
      "metric": "avg(DATEDIFF(assignment.created_at, request.submitted_date))",
      "format": "days"
    },
    {
      "widget_id": "expiring_assignments",
      "widget_type": "table",
      "title": "Assignments Expiring in 90 Days",
      "data_source": "assignment WHERE end_date BETWEEN NOW() AND NOW() + 90 days",
      "columns": ["space_code", "tenant_name", "end_date", "license_fee_monthly"]
    }
  ]
}
```

## 8. Sample Workflow Execution

### Scenario: Retail Store Space Allocation

**Step 1: Request Submission**
```
Requester: Coffee Chain Ltd.
Request Number: SAR-2025-123
Category: Commercial Retail (F&B)
Area Required: 400-500 sqft
Location: Terminal 2, Departure Area
Required From: 01-Dec-2025
Duration: 36 months
Budget: ₹2,00,000/month
```

**Step 2: AI Recommendation**
```json
{
  "recommended_spaces": [
    {
      "space_code": "T2-D-R-045",
      "match_score": 92,
      "area": 450,
      "location": "Terminal 2, Level 3, Departure Concourse",
      "monthly_cost": 180000,
      "match_reasons": [
        "Perfect area match (450 sqft)",
        "High footfall location near gates 12-18",
        "Corner unit with good visibility",
        "Within budget (₹1.8L vs ₹2L)",
        "AC and water connection available"
      ]
    },
    {
      "space_code": "T2-D-R-052",
      "match_score": 85,
      "area": 480,
      "location": "Terminal 2, Level 2, Departure",
      "monthly_cost": 195000
    }
  ]
}
```

**Step 3: Tenant Selection**
```
Selected: T2-D-R-045
Site Visit Requested: Yes
Site Visit Date: 25-Oct-2025
```

**Step 4: Assignment Creation**
```
Assignment Number: ASG-2025-456
License Fee: ₹1,80,000/month
Revenue Share: 8% of gross revenue
Minimum Guarantee: ₹1,80,000/month
Security Deposit: ₹5,40,000 (3 months)
Lock-in: 24 months
```

**Step 5: Approvals**
```
✅ Department Head Approval (1 day)
✅ CFO Approval (2 days)
```

**Step 6: Agreement**
```
Agreement Generated: 28-Oct-2025
Sent for Signature: 28-Oct-2025
Tenant Signed: 30-Oct-2025
Security Deposit Received: 02-Nov-2025
```

**Step 7: HOTO Scheduled**
```
HOTO Number: HOTO-2025-789
Type: Handover to Tenant
Scheduled: 25-Nov-2025 at 10:00 AM
Checklist: Commercial Retail Space Checklist
```

**Step 8: Inspection Conducted**
```
Inspection Score: 95/100
Defects: 2 minor (1 light fixture, 1 drain cover)
Rectification: Completed on 26-Nov-2025
```

**Step 9: Physical Handover**
```
Date: 27-Nov-2025
Keys Handed Over: 3
Access Cards: 2
Meter Readings: Electricity-12450, Water-8920
Status: Completed Successfully
Space Status: Occupied
Assignment Status: Active
```

**Timeline:** Request to Handover = 32 days ✓

---

**Playbook Version**: 1.0.0
**Last Updated**: 2025-10-21
**Status**: Ready for Implementation
