# NFA Creation & Comparative Statement Automation - Playbook Design

## Overview
Automate the creation of NFA (Notice for Acceptance) and comparative statements by extracting pricing data from vendor bid documents submitted in multiple formats and rounds. The system generates downloadable Excel comparative statements using predefined templates, identifies L1/L2/L3 vendors, flags pricing anomalies, and sends alerts to stakeholders.

## Playbook Metadata
```json
{
  "playbook_id": "nfa_comparative_statement",
  "playbook_name": "NFA Creation & Comparative Statement Automation",
  "version": "1.0.0",
  "domain": "procurement",
  "description": "Automated vendor bid extraction, comparative analysis, and NFA generation with multi-format document processing",
  "owner_department": "procurement",
  "status": "active"
}
```

## 1. Entities

### 1.1 Tender / RFQ
**Purpose**: Tender or Request for Quotation issued to vendors
```json
{
  "entity_id": "tender",
  "schema": {
    "tender_id": {"type": "uuid", "required": true, "primary_key": true},
    "tender_number": {"type": "string", "required": true, "unique": true},
    "tender_title": {"type": "string", "required": true},
    "tender_type": {"type": "enum", "values": ["open", "limited", "single_source", "two_stage"], "required": true},
    "tender_category": {"type": "enum", "values": ["goods", "services", "works", "consultancy"]},
    "issue_date": {"type": "date", "required": true},
    "submission_deadline": {"type": "datetime", "required": true},
    "technical_bid_opening_date": {"type": "datetime", "required": false},
    "commercial_bid_opening_date": {"type": "datetime", "required": false},
    "total_rounds": {"type": "integer", "default": 1},
    "current_round": {"type": "integer", "default": 1},
    "department_id": {"type": "uuid", "required": true},
    "created_by_user_id": {"type": "uuid", "required": true},
    "status": {
      "type": "enum",
      "values": ["draft", "published", "bid_submission", "technical_evaluation", "commercial_evaluation", "nfa_generated", "awarded", "cancelled"],
      "default": "draft"
    },
    "evaluation_criteria": {
      "type": "json",
      "schema": {
        "technical_weightage": "float",
        "commercial_weightage": "float",
        "evaluation_method": "enum"
      }
    },
    "estimated_value": {"type": "decimal", "precision": 15, "scale": 2},
    "currency": {"type": "string", "default": "INR"},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["tender_number", "status", "department_id", "submission_deadline"]
}
```

### 1.2 Tender Item
**Purpose**: Individual items/line items in the tender
```json
{
  "entity_id": "tender_item",
  "schema": {
    "tender_item_id": {"type": "uuid", "required": true, "primary_key": true},
    "tender_id": {"type": "uuid", "required": true, "foreign_key": "tender.tender_id"},
    "item_number": {"type": "string", "required": true},
    "item_description": {"type": "text", "required": true},
    "item_category": {"type": "string", "required": false},
    "specification": {"type": "text", "required": false},
    "quantity": {"type": "decimal", "precision": 15, "scale": 3, "required": true},
    "unit_of_measurement": {"type": "string", "required": true},
    "estimated_unit_price": {"type": "decimal", "precision": 15, "scale": 2},
    "estimated_total_price": {"type": "decimal", "precision": 15, "scale": 2},
    "is_mandatory": {"type": "boolean", "default": true},
    "technical_specifications": {"type": "json"},
    "delivery_timeline_days": {"type": "integer", "required": false},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["tender_id", "item_number"],
  "validation_rules": {
    "unique_item_per_tender": {
      "condition": "UNIQUE(tender_id, item_number)"
    }
  }
}
```

### 1.3 Vendor
**Purpose**: Vendor/bidder master
```json
{
  "entity_id": "vendor",
  "schema": {
    "vendor_id": {"type": "uuid", "required": true, "primary_key": true},
    "vendor_code": {"type": "string", "required": true, "unique": true},
    "vendor_name": {"type": "string", "required": true},
    "vendor_type": {"type": "enum", "values": ["manufacturer", "distributor", "service_provider", "contractor"]},
    "registration_number": {"type": "string", "required": false},
    "gstin": {"type": "string", "required": false},
    "contact_person": {"type": "string", "required": false},
    "email": {"type": "email", "required": true},
    "phone": {"type": "string", "required": false},
    "address": {"type": "text", "required": false},
    "vendor_rating": {"type": "float", "min": 0, "max": 5},
    "past_performance_score": {"type": "float", "min": 0, "max": 100},
    "blacklisted": {"type": "boolean", "default": false},
    "blacklist_reason": {"type": "text", "required": false},
    "is_active": {"type": "boolean", "default": true},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["vendor_code", "vendor_name", "workspace_id", "is_active"]
}
```

### 1.4 Bid Submission
**Purpose**: Vendor's bid submission for a tender
```json
{
  "entity_id": "bid_submission",
  "schema": {
    "bid_submission_id": {"type": "uuid", "required": true, "primary_key": true},
    "tender_id": {"type": "uuid", "required": true, "foreign_key": "tender.tender_id"},
    "vendor_id": {"type": "uuid", "required": true, "foreign_key": "vendor.vendor_id"},
    "round_number": {"type": "integer", "required": true, "default": 1},
    "submission_date": {"type": "datetime", "required": true},
    "bid_document_path": {"type": "string", "required": true},
    "bid_document_format": {"type": "enum", "values": ["pdf", "excel", "word", "csv"], "required": true},
    "technical_bid_path": {"type": "string", "required": false},
    "commercial_bid_path": {"type": "string", "required": false},
    "bid_validity_days": {"type": "integer", "required": false},
    "delivery_timeline_days": {"type": "integer", "required": false},
    "payment_terms": {"type": "text", "required": false},
    "total_bid_value": {"type": "decimal", "precision": 15, "scale": 2},
    "processing_status": {
      "type": "enum",
      "values": ["uploaded", "parsing", "parsed", "validation_failed", "validated", "under_evaluation"],
      "default": "uploaded"
    },
    "extraction_confidence": {"type": "float", "min": 0, "max": 1},
    "technical_score": {"type": "float", "min": 0, "max": 100, "required": false},
    "is_technically_qualified": {"type": "boolean", "default": false},
    "disqualification_reason": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["tender_id", "vendor_id", "round_number", "processing_status"],
  "validation_rules": {
    "unique_bid_per_vendor_round": {
      "condition": "UNIQUE(tender_id, vendor_id, round_number)"
    }
  }
}
```

### 1.5 Bid Item
**Purpose**: Pricing for individual items in vendor's bid
```json
{
  "entity_id": "bid_item",
  "schema": {
    "bid_item_id": {"type": "uuid", "required": true, "primary_key": true},
    "bid_submission_id": {"type": "uuid", "required": true, "foreign_key": "bid_submission.bid_submission_id"},
    "tender_item_id": {"type": "uuid", "required": true, "foreign_key": "tender_item.tender_item_id"},
    "item_number": {"type": "string", "required": true},
    "quoted_unit_price": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "quoted_total_price": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "unit_of_measurement": {"type": "string", "required": true},
    "quantity": {"type": "decimal", "precision": 15, "scale": 3},
    "gst_percentage": {"type": "decimal", "precision": 5, "scale": 2, "default": 18},
    "gst_amount": {"type": "decimal", "precision": 15, "scale": 2},
    "total_with_gst": {"type": "decimal", "precision": 15, "scale": 2},
    "discount_percentage": {"type": "decimal", "precision": 5, "scale": 2, "default": 0},
    "discount_amount": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "net_price": {"type": "decimal", "precision": 15, "scale": 2},
    "delivery_timeline_days": {"type": "integer", "required": false},
    "brand_offered": {"type": "string", "required": false},
    "country_of_origin": {"type": "string", "required": false},
    "remarks": {"type": "text", "required": false},
    "is_anomaly": {"type": "boolean", "default": false},
    "anomaly_reason": {"type": "text", "required": false},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["bid_submission_id", "tender_item_id", "is_anomaly"]
}
```

### 1.6 Comparative Statement
**Purpose**: Generated comparative analysis of all bids
```json
{
  "entity_id": "comparative_statement",
  "schema": {
    "comparative_statement_id": {"type": "uuid", "required": true, "primary_key": true},
    "tender_id": {"type": "uuid", "required": true, "foreign_key": "tender.tender_id"},
    "round_number": {"type": "integer", "required": true},
    "statement_type": {"type": "enum", "values": ["technical", "commercial", "combined"], "required": true},
    "template_id": {"type": "uuid", "required": false, "foreign_key": "comparative_template.template_id"},
    "excel_file_path": {"type": "string", "required": false},
    "excel_file_size_bytes": {"type": "integer", "required": false},
    "generation_status": {
      "type": "enum",
      "values": ["queued", "generating", "completed", "failed"],
      "default": "queued"
    },
    "total_vendors_evaluated": {"type": "integer", "default": 0},
    "technically_qualified_vendors": {"type": "integer", "default": 0},
    "l1_vendor_id": {"type": "uuid", "required": false, "foreign_key": "vendor.vendor_id"},
    "l1_total_value": {"type": "decimal", "precision": 15, "scale": 2},
    "l2_vendor_id": {"type": "uuid", "required": false, "foreign_key": "vendor.vendor_id"},
    "l2_total_value": {"type": "decimal", "precision": 15, "scale": 2},
    "l3_vendor_id": {"type": "uuid", "required": false, "foreign_key": "vendor.vendor_id"},
    "l3_total_value": {"type": "decimal", "precision": 15, "scale": 2},
    "price_variance_percentage": {"type": "decimal", "precision": 5, "scale": 2},
    "anomalies_count": {"type": "integer", "default": 0},
    "recommendations": {"type": "text", "required": false},
    "generated_by_user_id": {"type": "uuid", "required": true},
    "generated_at": {"type": "datetime", "required": false},
    "approved_by_user_id": {"type": "uuid", "required": false},
    "approved_at": {"type": "datetime", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["tender_id", "round_number", "generation_status", "l1_vendor_id"]
}
```

### 1.7 NFA (Notice for Acceptance)
**Purpose**: Award notice generated for winning vendor
```json
{
  "entity_id": "nfa",
  "schema": {
    "nfa_id": {"type": "uuid", "required": true, "primary_key": true},
    "nfa_number": {"type": "string", "required": true, "unique": true},
    "tender_id": {"type": "uuid", "required": true, "foreign_key": "tender.tender_id"},
    "comparative_statement_id": {"type": "uuid", "required": true, "foreign_key": "comparative_statement.comparative_statement_id"},
    "awarded_vendor_id": {"type": "uuid", "required": true, "foreign_key": "vendor.vendor_id"},
    "award_value": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "award_date": {"type": "date", "required": true},
    "nfa_document_path": {"type": "string", "required": false},
    "award_type": {"type": "enum", "values": ["full_tender", "partial", "item_wise"], "required": true},
    "awarded_items": {"type": "array", "items": {"type": "uuid"}},
    "contract_duration_months": {"type": "integer", "required": false},
    "delivery_timeline_days": {"type": "integer", "required": false},
    "payment_terms": {"type": "text", "required": false},
    "performance_guarantee_percentage": {"type": "decimal", "precision": 5, "scale": 2},
    "status": {
      "type": "enum",
      "values": ["draft", "pending_approval", "approved", "issued", "accepted", "rejected"],
      "default": "draft"
    },
    "issued_by_user_id": {"type": "uuid", "required": false},
    "issued_at": {"type": "datetime", "required": false},
    "vendor_acceptance_date": {"type": "datetime", "required": false},
    "rejection_reason": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["nfa_number", "tender_id", "awarded_vendor_id", "status"]
}
```

### 1.8 Comparative Template
**Purpose**: Excel template for comparative statement generation
```json
{
  "entity_id": "comparative_template",
  "schema": {
    "template_id": {"type": "uuid", "required": true, "primary_key": true},
    "template_name": {"type": "string", "required": true},
    "template_type": {"type": "enum", "values": ["basic", "detailed", "summary", "item_wise", "custom"]},
    "template_file_path": {"type": "string", "required": true},
    "description": {"type": "text", "required": false},
    "columns_config": {
      "type": "json",
      "schema": {
        "column_name": "string",
        "data_field": "string",
        "format": "string",
        "width": "integer"
      }
    },
    "include_sections": {
      "type": "json",
      "schema": {
        "summary_sheet": "boolean",
        "item_wise_comparison": "boolean",
        "vendor_details": "boolean",
        "price_analysis": "boolean",
        "charts": "boolean",
        "recommendations": "boolean"
      }
    },
    "is_system_template": {"type": "boolean", "default": false},
    "workspace_id": {"type": "uuid", "required": false},
    "created_by_user_id": {"type": "uuid", "required": false},
    "usage_count": {"type": "integer", "default": 0},
    "is_active": {"type": "boolean", "default": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["template_type", "workspace_id", "is_active"]
}
```

### 1.9 Price Alert
**Purpose**: Alerts for pricing anomalies and events
```json
{
  "entity_id": "price_alert",
  "schema": {
    "alert_id": {"type": "uuid", "required": true, "primary_key": true},
    "tender_id": {"type": "uuid", "required": true, "foreign_key": "tender.tender_id"},
    "bid_submission_id": {"type": "uuid", "required": false, "foreign_key": "bid_submission.bid_submission_id"},
    "bid_item_id": {"type": "uuid", "required": false, "foreign_key": "bid_item.bid_item_id"},
    "alert_type": {
      "type": "enum",
      "values": ["price_too_high", "price_too_low", "missing_item", "price_variance_high", "single_bid", "cartel_suspected", "vendor_blacklisted", "deadline_approaching"],
      "required": true
    },
    "severity": {"type": "enum", "values": ["low", "medium", "high", "critical"], "required": true},
    "alert_message": {"type": "text", "required": true},
    "details": {"type": "json"},
    "is_acknowledged": {"type": "boolean", "default": false},
    "acknowledged_by_user_id": {"type": "uuid", "required": false},
    "acknowledged_at": {"type": "datetime", "required": false},
    "resolution_notes": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["tender_id", "alert_type", "severity", "is_acknowledged"]
}
```

## 2. Workflows

### 2.1 Main Workflow: Bid Evaluation and NFA Generation
```json
{
  "workflow_id": "bid_evaluation_nfa_workflow",
  "workflow_name": "Bid Evaluation and NFA Generation",
  "trigger_entity": "bid_submission",
  "trigger_event": "create",
  "steps": [
    {
      "step_id": "upload_bid_documents",
      "step_name": "Upload Vendor Bid Documents",
      "task_type": "human",
      "description": "Procurement team uploads bid documents from vendors",
      "form_fields": [
        {"field": "tender_id", "type": "select", "required": true},
        {"field": "vendor_id", "type": "select", "required": true},
        {"field": "round_number", "type": "number", "required": true, "default": 1},
        {"field": "technical_bid_file", "type": "file_upload", "required": false, "accepted_formats": ["pdf", "xlsx", "docx"]},
        {"field": "commercial_bid_file", "type": "file_upload", "required": true, "accepted_formats": ["pdf", "xlsx", "csv"]},
        {"field": "bid_validity_days", "type": "number", "required": false}
      ],
      "actions": [
        "upload_to_s3",
        "create_bid_submission_record",
        "set_status_to_uploaded"
      ],
      "next_step": "parse_bid_document"
    },
    {
      "step_id": "parse_bid_document",
      "step_name": "AI Parse Bid Document",
      "task_type": "ai",
      "agent": "bid_parser_agent",
      "description": "Extract pricing data from bid document",
      "input": {
        "bid_file_path": "{{bid_submission.commercial_bid_path}}",
        "file_format": "{{bid_submission.bid_document_format}}",
        "tender_items": "{{tender.tender_items}}",
        "vendor_name": "{{vendor.vendor_name}}"
      },
      "output_schema": {
        "bid_items": {
          "type": "array",
          "items": {
            "item_number": "string",
            "quoted_unit_price": "decimal",
            "quoted_total_price": "decimal",
            "quantity": "decimal",
            "unit_of_measurement": "string",
            "gst_percentage": "decimal",
            "brand_offered": "string",
            "delivery_timeline_days": "integer"
          }
        },
        "total_bid_value": "decimal",
        "extraction_confidence": "float",
        "missing_items": "array"
      },
      "actions": [
        "create_bid_item_records",
        "update_bid_submission_total",
        "set_status_to_parsed"
      ],
      "error_handling": {
        "low_confidence": {
          "threshold": 0.6,
          "action": "flag_for_manual_review"
        }
      },
      "next_step": "normalize_pricing"
    },
    {
      "step_id": "normalize_pricing",
      "step_name": "Normalize Pricing Data",
      "task_type": "system",
      "description": "Standardize units, calculate GST, compute net prices",
      "actions": [
        "convert_units_to_standard",
        "calculate_gst_amounts",
        "apply_discounts",
        "compute_net_prices",
        "update_bid_items"
      ],
      "next_step": "validate_bid"
    },
    {
      "step_id": "validate_bid",
      "step_name": "Validate Bid Completeness",
      "task_type": "system",
      "description": "Check if all tender items are quoted",
      "validation_rules": "bid_validation_rules",
      "actions": [
        "check_all_items_quoted",
        "verify_quantities_match",
        "check_unit_consistency",
        "validate_price_ranges",
        "set_status_to_validated_or_failed"
      ],
      "next_step_condition": {
        "if_validated": "detect_price_anomalies",
        "if_validation_failed": "send_validation_failure_alert"
      }
    },
    {
      "step_id": "detect_price_anomalies",
      "step_name": "Detect Pricing Anomalies",
      "task_type": "ai",
      "agent": "price_anomaly_detector_agent",
      "description": "Identify unusual pricing patterns",
      "input": {
        "bid_items": "{{bid_items}}",
        "tender_items": "{{tender_items}}",
        "estimated_prices": "{{tender_items.estimated_prices}}",
        "historical_prices": "{{similar_tender_prices}}",
        "other_bids_current_round": "{{other_bid_submissions}}"
      },
      "output_schema": {
        "anomalies": {
          "type": "array",
          "items": {
            "bid_item_id": "uuid",
            "anomaly_type": "enum",
            "severity": "enum",
            "reason": "string",
            "deviation_percentage": "float"
          }
        }
      },
      "actions": [
        "flag_anomalous_items",
        "create_price_alerts",
        "send_anomaly_notifications_if_critical"
      ],
      "next_step": "wait_for_all_bids"
    },
    {
      "step_id": "wait_for_all_bids",
      "step_name": "Wait for All Vendor Bids",
      "task_type": "system",
      "description": "Wait until bid submission deadline or all vendors submit",
      "wait_condition": "bid_submission_deadline_reached OR all_invited_vendors_submitted",
      "timeout": {"field": "tender.submission_deadline"},
      "next_step": "generate_comparative_statement"
    },
    {
      "step_id": "generate_comparative_statement",
      "step_name": "Generate Comparative Statement",
      "task_type": "ai",
      "agent": "comparative_statement_generator_agent",
      "description": "Create Excel comparative statement using template",
      "input": {
        "tender_id": "{{tender.tender_id}}",
        "round_number": "{{tender.current_round}}",
        "all_bid_submissions": "{{bid_submissions}}",
        "template_id": "{{selected_template_id}}",
        "evaluation_criteria": "{{tender.evaluation_criteria}}"
      },
      "output_schema": {
        "excel_file_path": "string",
        "l1_vendor": "object",
        "l2_vendor": "object",
        "l3_vendor": "object",
        "price_variance": "float",
        "recommendations": "string"
      },
      "actions": [
        "create_excel_from_template",
        "populate_vendor_comparison_sheet",
        "populate_item_wise_comparison_sheet",
        "add_summary_sheet",
        "generate_price_analysis_charts",
        "add_recommendations_section",
        "upload_to_s3",
        "create_comparative_statement_record"
      ],
      "next_step": "rank_vendors"
    },
    {
      "step_id": "rank_vendors",
      "step_name": "Rank Vendors (L1/L2/L3)",
      "task_type": "system",
      "description": "Determine L1, L2, L3 based on evaluation criteria",
      "evaluation_method": "{{tender.evaluation_criteria.evaluation_method}}",
      "actions": [
        "calculate_vendor_scores",
        "rank_vendors",
        "identify_l1_l2_l3",
        "update_comparative_statement"
      ],
      "next_step": "review_comparative_statement"
    },
    {
      "step_id": "review_comparative_statement",
      "step_name": "Review Comparative Statement",
      "task_type": "human",
      "description": "Procurement team reviews comparative statement",
      "assigned_to": "{{tender.created_by_user_id}}",
      "ui_view": "comparative_statement_review",
      "form_fields": [
        {"field": "approval_decision", "type": "radio", "options": ["approve", "request_changes", "reject"]},
        {"field": "comments", "type": "textarea", "required": false},
        {"field": "require_negotiation", "type": "checkbox"},
        {"field": "recommended_vendor", "type": "select", "options": "{{qualified_vendors}}"}
      ],
      "actions": [
        "update_comparative_statement_status",
        "log_review_decision"
      ],
      "next_step_condition": {
        "if_approved": "generate_nfa",
        "if_request_changes": "generate_comparative_statement",
        "if_require_negotiation": "initiate_negotiation_round",
        "if_reject": "close_tender"
      }
    },
    {
      "step_id": "generate_nfa",
      "step_name": "Generate NFA Document",
      "task_type": "ai",
      "agent": "nfa_generator_agent",
      "description": "Create Notice for Acceptance document",
      "input": {
        "tender": "{{tender}}",
        "comparative_statement": "{{comparative_statement}}",
        "awarded_vendor": "{{l1_vendor}}",
        "awarded_items": "{{selected_items}}"
      },
      "output_schema": {
        "nfa_number": "string",
        "nfa_document_path": "string",
        "award_value": "decimal",
        "contract_terms": "object"
      },
      "actions": [
        "generate_nfa_number",
        "create_nfa_document",
        "populate_award_details",
        "add_terms_and_conditions",
        "upload_to_s3",
        "create_nfa_record",
        "set_status_to_draft"
      ],
      "next_step": "approve_nfa"
    },
    {
      "step_id": "approve_nfa",
      "step_name": "NFA Approval",
      "task_type": "human",
      "description": "Manager approves NFA before issuance",
      "assigned_to": "{{procurement_manager}}",
      "form_fields": [
        {"field": "approval_decision", "type": "radio", "options": ["approve", "reject"]},
        {"field": "comments", "type": "textarea", "required": false}
      ],
      "actions": [
        "update_nfa_status"
      ],
      "next_step_condition": {
        "if_approved": "issue_nfa",
        "if_rejected": "notify_rejection"
      }
    },
    {
      "step_id": "issue_nfa",
      "step_name": "Issue NFA to Vendor",
      "task_type": "system",
      "description": "Send NFA to awarded vendor",
      "actions": [
        "send_nfa_email_to_vendor",
        "update_nfa_status_to_issued",
        "update_tender_status_to_awarded",
        "send_regret_letters_to_other_vendors",
        "create_audit_log"
      ],
      "next_step": "track_vendor_acceptance"
    },
    {
      "step_id": "track_vendor_acceptance",
      "step_name": "Track Vendor Acceptance",
      "task_type": "system",
      "description": "Monitor vendor acceptance of NFA",
      "wait_for_event": "vendor_acceptance_received",
      "timeout": {"duration": 7, "unit": "days"},
      "actions": [
        "update_nfa_acceptance_status",
        "notify_procurement_team"
      ],
      "next_step": null
    }
  ]
}
```

### 2.2 Workflow: Multi-Round Bidding
```json
{
  "workflow_id": "multi_round_bidding_workflow",
  "workflow_name": "Multi-Round Reverse Auction",
  "trigger_type": "manual",
  "description": "Conduct multiple rounds of bidding with L2/L3 vendors",
  "steps": [
    {
      "step_id": "initiate_round_2",
      "step_name": "Initiate Round 2 Bidding",
      "task_type": "system",
      "description": "Invite L1, L2, L3 vendors for improved quotes",
      "actions": [
        "increment_tender_round",
        "identify_qualified_vendors",
        "send_round_2_invitation_emails",
        "set_new_submission_deadline"
      ],
      "next_step": "collect_round_2_bids"
    },
    {
      "step_id": "collect_round_2_bids",
      "step_name": "Collect Round 2 Bids",
      "task_type": "system",
      "description": "Wait for vendors to submit improved quotes",
      "wait_for_event": "new_bid_submissions",
      "timeout": {"field": "round_2_deadline"},
      "next_step": "compare_rounds"
    },
    {
      "step_id": "compare_rounds",
      "step_name": "Compare Across Rounds",
      "task_type": "ai",
      "agent": "round_comparison_agent",
      "description": "Analyze price improvements across rounds",
      "input": {
        "round_1_bids": "{{round_1_bid_submissions}}",
        "round_2_bids": "{{round_2_bid_submissions}}"
      },
      "output_schema": {
        "price_improvements": "array",
        "best_round_per_vendor": "object",
        "overall_savings_percentage": "float"
      },
      "next_step": "generate_multi_round_comparative_statement"
    },
    {
      "step_id": "generate_multi_round_comparative_statement",
      "step_name": "Generate Multi-Round Comparative Statement",
      "task_type": "ai",
      "agent": "comparative_statement_generator_agent",
      "description": "Create comparative statement showing all rounds",
      "next_step": null
    }
  ]
}
```

### 2.3 Workflow: Alert Generation
```json
{
  "workflow_id": "alert_generation_workflow",
  "workflow_name": "Price Alert Generation",
  "trigger_type": "event",
  "trigger_event": "bid_item_created",
  "steps": [
    {
      "step_id": "evaluate_alerts",
      "step_name": "Evaluate Alert Conditions",
      "task_type": "system",
      "description": "Check if any alert conditions are met",
      "alert_rules": "price_alert_rules",
      "actions": [
        "check_price_variance",
        "check_missing_items",
        "check_single_bid_situation",
        "check_vendor_blacklist",
        "create_alerts_if_triggered"
      ],
      "next_step": "send_alert_notifications"
    },
    {
      "step_id": "send_alert_notifications",
      "step_name": "Send Alert Notifications",
      "task_type": "system",
      "description": "Notify procurement team of alerts",
      "actions": [
        "send_email_alerts",
        "create_in_app_notifications",
        "log_alerts"
      ],
      "next_step": null
    }
  ]
}
```

## 3. Rules

### 3.1 Bid Validation Rules
```json
{
  "rule_set_id": "bid_validation_rules",
  "rules": [
    {
      "rule_id": "all_items_must_be_quoted",
      "description": "Vendor must quote for all mandatory tender items",
      "validation": "COUNT(bid_items) >= COUNT(tender_items WHERE is_mandatory=true)",
      "failure_action": "disqualify_bid",
      "failure_message": "Bid incomplete - missing mandatory items"
    },
    {
      "rule_id": "quantity_must_match",
      "description": "Quoted quantity must match tender quantity",
      "validation": "bid_item.quantity == tender_item.quantity",
      "tolerance_percentage": 0,
      "failure_action": "flag_for_clarification"
    },
    {
      "rule_id": "unit_must_match",
      "description": "Unit of measurement must match tender specification",
      "validation": "bid_item.unit_of_measurement == tender_item.unit_of_measurement OR is_convertible",
      "failure_action": "flag_for_normalization"
    },
    {
      "rule_id": "price_must_be_positive",
      "description": "All quoted prices must be positive",
      "validation": "bid_item.quoted_unit_price > 0 AND bid_item.quoted_total_price > 0",
      "failure_action": "reject_bid"
    },
    {
      "rule_id": "vendor_not_blacklisted",
      "description": "Vendor must not be blacklisted",
      "validation": "vendor.blacklisted == false",
      "failure_action": "disqualify_bid",
      "failure_message": "Vendor is blacklisted"
    }
  ]
}
```

### 3.2 Price Alert Rules
```json
{
  "rule_set_id": "price_alert_rules",
  "rules": [
    {
      "rule_id": "price_too_high",
      "description": "Alert if quoted price exceeds estimate by >30%",
      "conditions": [
        {"field": "bid_item.quoted_unit_price", "operator": ">", "value": "tender_item.estimated_unit_price * 1.3"}
      ],
      "alert_type": "price_too_high",
      "severity": "high",
      "alert_message": "Quoted price {{quoted_price}} is {{variance}}% higher than estimate {{estimated_price}}",
      "actions": [
        {"action": "create_alert"},
        {"action": "flag_item_as_anomaly"}
      ]
    },
    {
      "rule_id": "price_too_low",
      "description": "Alert if quoted price is <50% of estimate (unrealistic)",
      "conditions": [
        {"field": "bid_item.quoted_unit_price", "operator": "<", "value": "tender_item.estimated_unit_price * 0.5"}
      ],
      "alert_type": "price_too_low",
      "severity": "high",
      "alert_message": "Quoted price {{quoted_price}} is suspiciously low ({{variance}}% below estimate)",
      "actions": [
        {"action": "create_alert"},
        {"action": "flag_for_verification"}
      ]
    },
    {
      "rule_id": "high_variance_across_vendors",
      "description": "Alert if price variance across vendors exceeds 40%",
      "conditions": [
        {"field": "price_variance_percentage", "operator": ">", "value": 40}
      ],
      "alert_type": "price_variance_high",
      "severity": "medium",
      "alert_message": "High price variance ({{variance}}%) detected across vendors for item {{item_number}}",
      "actions": [
        {"action": "create_alert"}
      ]
    },
    {
      "rule_id": "single_bid_received",
      "description": "Alert if only one vendor submitted bid",
      "conditions": [
        {"field": "COUNT(bid_submissions)", "operator": "==", "value": 1}
      ],
      "alert_type": "single_bid",
      "severity": "critical",
      "alert_message": "Only one vendor submitted bid for tender {{tender_number}}",
      "actions": [
        {"action": "create_alert"},
        {"action": "notify_procurement_manager"}
      ]
    },
    {
      "rule_id": "missing_mandatory_items",
      "description": "Alert if vendor didn't quote for mandatory items",
      "conditions": [
        {"field": "missing_items.contains_mandatory", "operator": "==", "value": true}
      ],
      "alert_type": "missing_item",
      "severity": "high",
      "alert_message": "Vendor {{vendor_name}} missing quotes for mandatory items: {{missing_items}}",
      "actions": [
        {"action": "create_alert"},
        {"action": "flag_bid_for_disqualification"}
      ]
    },
    {
      "rule_id": "cartel_suspicion",
      "description": "Alert if multiple vendors quote identical prices",
      "conditions": [
        {"field": "COUNT(DISTINCT quoted_prices)", "operator": "<", "value": "COUNT(vendors) * 0.5"}
      ],
      "alert_type": "cartel_suspected",
      "severity": "critical",
      "alert_message": "Possible cartel detected - {{count}} vendors quoted identical/similar prices",
      "actions": [
        {"action": "create_alert"},
        {"action": "notify_procurement_head"},
        {"action": "flag_for_investigation"}
      ]
    },
    {
      "rule_id": "deadline_approaching",
      "description": "Alert 24 hours before bid submission deadline",
      "conditions": [
        {"field": "tender.submission_deadline", "operator": "<=", "value": "NOW() + 24 hours"}
      ],
      "alert_type": "deadline_approaching",
      "severity": "low",
      "alert_message": "Bid submission deadline approaching for tender {{tender_number}} - {{hours_remaining}} hours left",
      "actions": [
        {"action": "send_reminder_to_vendors"},
        {"action": "notify_procurement_team"}
      ]
    }
  ]
}
```

### 3.3 Vendor Ranking Rules
```json
{
  "rule_set_id": "vendor_ranking_rules",
  "evaluation_methods": [
    {
      "method_id": "lowest_price",
      "method_name": "L1 (Lowest Price)",
      "description": "Award to vendor with lowest total price",
      "formula": "RANK vendors BY total_bid_value ASC",
      "conditions": ["is_technically_qualified == true"]
    },
    {
      "method_id": "qcbs",
      "method_name": "QCBS (Quality and Cost Based Selection)",
      "description": "Weighted scoring: Technical + Commercial",
      "formula": "score = (technical_score * technical_weightage) + (commercial_score * commercial_weightage)",
      "commercial_score_calculation": "(lowest_price / vendor_price) * 100",
      "rank_by": "score DESC"
    },
    {
      "method_id": "item_wise_l1",
      "method_name": "Item-wise L1",
      "description": "Award each item to lowest bidder for that item",
      "formula": "FOR EACH tender_item: RANK vendors BY bid_item.quoted_total_price ASC"
    }
  ]
}
```

## 4. AI Agents

### 4.1 Bid Parser Agent
```json
{
  "agent_id": "bid_parser_agent",
  "agent_name": "Bid Document Parser",
  "description": "Extract pricing data from vendor bid documents in multiple formats (PDF, Excel, CSV, Word)",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at extracting structured pricing data from vendor bid documents. You handle multiple formats:\n- PDF bid documents (scanned and digital)\n- Excel price schedules\n- CSV files\n- Word documents with tables\n\nYour task is to:\n1. Identify item numbers/descriptions\n2. Extract unit prices and total prices\n3. Extract quantities and units of measurement\n4. Identify GST/tax information\n5. Extract brand names, delivery timelines if present\n6. Map extracted items to tender items\n7. Flag missing items\n8. Provide confidence score for extraction quality\n\nHandle variations in table structures, column names, and formatting. Be precise with numerical values.",
  "tools": [
    "pdf_table_extractor",
    "excel_reader",
    "csv_parser",
    "item_matcher",
    "number_normalizer"
  ],
  "input_schema": {
    "bid_file_path": "string",
    "file_format": "enum",
    "tender_items": "array",
    "vendor_name": "string"
  },
  "output_schema": {
    "bid_items": {
      "type": "array",
      "items": {
        "item_number": "string",
        "item_description": "string",
        "quoted_unit_price": "decimal",
        "quoted_total_price": "decimal",
        "quantity": "decimal",
        "unit_of_measurement": "string",
        "gst_percentage": "decimal",
        "brand_offered": "string",
        "delivery_timeline_days": "integer",
        "matched_tender_item_id": "uuid",
        "extraction_confidence": "float"
      }
    },
    "total_bid_value": "decimal",
    "extraction_confidence": "float",
    "missing_items": "array",
    "warnings": "array"
  },
  "temperature": 0.1,
  "max_tokens": 8000
}
```

### 4.2 Price Anomaly Detector Agent
```json
{
  "agent_id": "price_anomaly_detector_agent",
  "agent_name": "Price Anomaly Detector",
  "description": "Detect unusual pricing patterns, outliers, and potential issues in vendor bids",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at detecting pricing anomalies in procurement bids. Analyze vendor quotes to identify:\n1. Prices significantly higher/lower than estimates (>30% variance)\n2. Prices deviating from historical trends\n3. Outliers compared to other vendors\n4. Suspiciously identical prices (cartel indication)\n5. Unrealistic low prices (below-cost bidding)\n6. Missing or zero prices\n7. Inconsistent pricing patterns within same bid\n\nFor each anomaly, provide type, severity (low/medium/high/critical), reason, and deviation percentage.",
  "tools": [
    "statistical_analyzer",
    "price_comparison_engine",
    "historical_price_lookup",
    "outlier_detector"
  ],
  "input_schema": {
    "bid_items": "array",
    "tender_items": "array",
    "estimated_prices": "array",
    "historical_prices": "array",
    "other_bids_current_round": "array"
  },
  "output_schema": {
    "anomalies": {
      "type": "array",
      "items": {
        "bid_item_id": "uuid",
        "item_number": "string",
        "vendor_name": "string",
        "anomaly_type": {"type": "enum", "values": ["price_too_high", "price_too_low", "high_variance", "outlier", "suspicious_pattern"]},
        "severity": {"type": "enum", "values": ["low", "medium", "high", "critical"]},
        "reason": "string",
        "quoted_price": "decimal",
        "expected_range": "object",
        "deviation_percentage": "float"
      }
    },
    "cartel_suspicion": "boolean",
    "overall_risk_score": {"type": "float", "min": 0, "max": 1}
  },
  "temperature": 0.2,
  "max_tokens": 3000
}
```

### 4.3 Comparative Statement Generator Agent
```json
{
  "agent_id": "comparative_statement_generator_agent",
  "agent_name": "Comparative Statement Generator",
  "description": "Generate comprehensive Excel comparative statements using predefined templates",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at creating procurement comparative statements in Excel. Your task is to:\n1. Load the predefined Excel template\n2. Populate vendor comparison table (vendors in columns, items in rows)\n3. Add item-wise detailed comparison sheet\n4. Create summary sheet with L1/L2/L3 identification\n5. Generate price analysis charts (bar charts for comparison, pie charts for value distribution)\n6. Add conditional formatting (highlight L1 in green, L2 in yellow)\n7. Calculate statistics (avg price, variance, savings)\n8. Add recommendations section\n9. Apply professional formatting\n\nEnsure accuracy in price calculations, rankings, and totals.",
  "tools": [
    "excel_template_loader",
    "excel_writer",
    "chart_generator",
    "conditional_formatting_applier",
    "ranking_calculator"
  ],
  "input_schema": {
    "tender_id": "uuid",
    "round_number": "integer",
    "all_bid_submissions": "array",
    "template_id": "uuid",
    "evaluation_criteria": "object"
  },
  "output_schema": {
    "excel_file_path": "string",
    "sheets_generated": "array",
    "l1_vendor": {
      "vendor_id": "uuid",
      "vendor_name": "string",
      "total_value": "decimal",
      "rank": "integer"
    },
    "l2_vendor": "object",
    "l3_vendor": "object",
    "price_variance_percentage": "float",
    "total_vendors_compared": "integer",
    "recommendations": "string"
  },
  "temperature": 0.3,
  "max_tokens": 2000
}
```

### 4.4 NFA Generator Agent
```json
{
  "agent_id": "nfa_generator_agent",
  "agent_name": "NFA Document Generator",
  "description": "Generate Notice for Acceptance (award letter) for winning vendor",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at creating formal procurement award documents (NFA - Notice for Acceptance). Your task is to:\n1. Generate unique NFA number\n2. Create formal award letter with:\n   - Tender reference\n   - Vendor details\n   - Awarded items with quantities and prices\n   - Total award value\n   - Payment terms\n   - Delivery schedule\n   - Performance guarantee requirements\n   - Terms and conditions\n   - Validity period\n3. Use professional, formal language\n4. Follow standard procurement documentation format\n5. Include all legal and contractual clauses\n\nEnsure accuracy in all financial and technical details.",
  "tools": [
    "nfa_number_generator",
    "document_template_loader",
    "terms_generator",
    "pdf_generator"
  ],
  "input_schema": {
    "tender": "object",
    "comparative_statement": "object",
    "awarded_vendor": "object",
    "awarded_items": "array"
  },
  "output_schema": {
    "nfa_number": "string",
    "nfa_document_path": "string",
    "award_value": "decimal",
    "contract_terms": {
      "payment_terms": "string",
      "delivery_timeline_days": "integer",
      "performance_guarantee_percentage": "decimal",
      "validity_days": "integer"
    }
  },
  "temperature": 0.2,
  "max_tokens": 3000
}
```

### 4.5 Round Comparison Agent
```json
{
  "agent_id": "round_comparison_agent",
  "agent_name": "Multi-Round Comparison Analyzer",
  "description": "Analyze and compare vendor pricing across multiple bidding rounds",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at analyzing multi-round bidding processes. Compare vendor quotes across rounds to:\n1. Calculate price improvements (reduction %) per vendor\n2. Identify which vendors improved quotes\n3. Determine best quote per item across all rounds\n4. Calculate overall savings achieved through multiple rounds\n5. Identify vendors who didn't improve (flag for negotiation)\n6. Recommend optimal round to consider for award\n\nProvide clear insights on bidding behavior and price trends.",
  "tools": [
    "round_comparator",
    "price_trend_analyzer",
    "savings_calculator"
  ],
  "input_schema": {
    "round_1_bids": "array",
    "round_2_bids": "array",
    "round_3_bids": "array"
  },
  "output_schema": {
    "price_improvements": {
      "type": "array",
      "items": {
        "vendor_id": "uuid",
        "round_1_total": "decimal",
        "round_2_total": "decimal",
        "improvement_percentage": "float",
        "improved": "boolean"
      }
    },
    "best_round_per_vendor": "object",
    "overall_savings_percentage": "float",
    "recommendations": "string"
  },
  "temperature": 0.3,
  "max_tokens": 2000
}
```

## 5. Triggers

### 5.1 Bid Submission Trigger
```json
{
  "trigger_id": "bid_submission_trigger",
  "trigger_name": "Bid Document Uploaded",
  "trigger_type": "event",
  "event_source": "bid_submission",
  "event_type": "create",
  "actions": [
    {"action": "start_workflow", "workflow_id": "bid_evaluation_nfa_workflow", "start_step": "parse_bid_document"}
  ]
}
```

### 5.2 All Bids Received Trigger
```json
{
  "trigger_id": "all_bids_received_trigger",
  "trigger_name": "All Bids Received or Deadline Reached",
  "trigger_type": "condition",
  "monitored_entity": "tender",
  "condition": "submission_deadline <= NOW() OR all_invited_vendors_submitted",
  "actions": [
    {"action": "continue_workflow", "step_id": "generate_comparative_statement"}
  ]
}
```

### 5.3 Price Anomaly Trigger
```json
{
  "trigger_id": "price_anomaly_trigger",
  "trigger_name": "Critical Price Anomaly Detected",
  "trigger_type": "event",
  "event_source": "price_alert",
  "event_type": "create",
  "conditions": [
    {"field": "severity", "operator": "in", "value": ["high", "critical"]}
  ],
  "actions": [
    {"action": "send_notification", "notification_template": "price_anomaly_alert"}
  ]
}
```

### 5.4 Deadline Reminder Trigger
```json
{
  "trigger_id": "deadline_reminder_trigger",
  "trigger_name": "Bid Submission Deadline Reminder",
  "trigger_type": "time_based",
  "schedule": "0 */6 * * *",
  "conditions": [
    {"field": "tender.submission_deadline", "operator": "<=", "value": "NOW() + 24 hours"},
    {"field": "tender.status", "operator": "==", "value": "bid_submission"}
  ],
  "actions": [
    {"action": "send_notification", "notification_template": "deadline_reminder"}
  ]
}
```

## 6. Notifications

### 6.1 Bid Processed Notification
```json
{
  "notification_id": "bid_processed_notification",
  "notification_name": "Bid Document Processed",
  "trigger_event": "bid_parsing_completed",
  "channels": ["email", "in_app"],
  "recipients": ["{{tender.created_by_user_id}}", "{{procurement_team}}"],
  "template": {
    "subject": "Bid Processed: {{vendor.vendor_name}} - {{tender.tender_number}}",
    "body": "Vendor bid has been successfully processed.\n\n**Tender:** {{tender.tender_number}} - {{tender.tender_title}}\n**Vendor:** {{vendor.vendor_name}}\n**Round:** {{bid_submission.round_number}}\n**Total Bid Value:** ₹{{bid_submission.total_bid_value}}\n**Items Quoted:** {{bid_items_count}}\n**Extraction Confidence:** {{bid_submission.extraction_confidence}}%\n\n{{#if missing_items}}\n⚠️ Missing items: {{missing_items}}\n{{/if}}\n\n{{#if anomalies}}\n⚠️ {{anomalies_count}} pricing anomalies detected\n{{/if}}",
    "cta_button": "Review Bid",
    "cta_link": "/procurement/tenders/{{tender.tender_id}}/bids/{{bid_submission.bid_submission_id}}"
  }
}
```

### 6.2 Price Anomaly Alert
```json
{
  "notification_id": "price_anomaly_alert",
  "notification_name": "Price Anomaly Alert",
  "trigger_event": "price_anomaly_detected",
  "channels": ["email", "in_app", "sms"],
  "recipients": ["{{tender.created_by_user_id}}", "{{procurement_manager}}"],
  "template": {
    "subject": "ALERT: Price Anomaly - {{tender.tender_number}}",
    "body": "A {{alert.severity}} price anomaly has been detected.\n\n**Tender:** {{tender.tender_number}}\n**Vendor:** {{vendor.vendor_name}}\n**Item:** {{bid_item.item_number}} - {{tender_item.item_description}}\n**Alert Type:** {{alert.alert_type}}\n**Quoted Price:** ₹{{bid_item.quoted_unit_price}}\n**Estimated Price:** ₹{{tender_item.estimated_unit_price}}\n**Deviation:** {{alert.details.deviation_percentage}}%\n\n**Reason:** {{alert.alert_message}}\n\nPlease review and take necessary action.",
    "cta_button": "Review Alert",
    "cta_link": "/procurement/alerts/{{alert.alert_id}}",
    "urgency": "high"
  }
}
```

### 6.3 Comparative Statement Ready
```json
{
  "notification_id": "comparative_statement_ready",
  "notification_name": "Comparative Statement Generated",
  "trigger_event": "comparative_statement_generated",
  "channels": ["email", "in_app"],
  "recipients": ["{{tender.created_by_user_id}}", "{{procurement_team}}", "{{department_head}}"],
  "template": {
    "subject": "Comparative Statement Ready: {{tender.tender_number}}",
    "body": "The comparative statement has been generated successfully.\n\n**Tender:** {{tender.tender_number}} - {{tender.tender_title}}\n**Round:** {{comparative_statement.round_number}}\n**Vendors Evaluated:** {{comparative_statement.total_vendors_evaluated}}\n**Technically Qualified:** {{comparative_statement.technically_qualified_vendors}}\n\n**Rankings:**\n🥇 L1: {{l1_vendor.vendor_name}} - ₹{{comparative_statement.l1_total_value}}\n🥈 L2: {{l2_vendor.vendor_name}} - ₹{{comparative_statement.l2_total_value}}\n🥉 L3: {{l3_vendor.vendor_name}} - ₹{{comparative_statement.l3_total_value}}\n\n**Price Variance:** {{comparative_statement.price_variance_percentage}}%\n\n{{#if anomalies_count}}\n⚠️ {{anomalies_count}} anomalies flagged for review\n{{/if}}\n\n**Recommendations:**\n{{comparative_statement.recommendations}}\n\nPlease review and approve to proceed with NFA generation.",
    "cta_button": "Download Comparative Statement",
    "cta_link": "/procurement/comparative-statements/{{comparative_statement.comparative_statement_id}}/download",
    "attachments": ["{{comparative_statement.excel_file_path}}"]
  }
}
```

### 6.4 NFA Issued Notification
```json
{
  "notification_id": "nfa_issued_notification",
  "notification_name": "NFA Issued to Vendor",
  "trigger_event": "nfa_issued",
  "channels": ["email"],
  "recipients": ["{{awarded_vendor.email}}"],
  "cc": ["{{tender.created_by_user_id}}", "{{procurement_manager}}"],
  "template": {
    "subject": "Notice for Acceptance - {{tender.tender_number}}",
    "body": "Dear {{awarded_vendor.vendor_name}},\n\nWe are pleased to inform you that your bid has been accepted for the following tender:\n\n**NFA Number:** {{nfa.nfa_number}}\n**Tender Number:** {{tender.tender_number}}\n**Tender Title:** {{tender.tender_title}}\n**Award Value:** ₹{{nfa.award_value}}\n**Award Date:** {{nfa.award_date}}\n\n**Contract Terms:**\n- Delivery Timeline: {{nfa.delivery_timeline_days}} days\n- Payment Terms: {{nfa.payment_terms}}\n- Performance Guarantee: {{nfa.performance_guarantee_percentage}}%\n\nPlease find the detailed NFA document attached. Kindly acknowledge acceptance within 7 days.\n\nCongratulations on winning this tender!\n\nBest regards,\nProcurement Team",
    "attachments": ["{{nfa.nfa_document_path}}"],
    "formal": true
  }
}
```

### 6.5 Regret Letter Notification
```json
{
  "notification_id": "regret_letter_notification",
  "notification_name": "Regret Letter to Non-winning Vendors",
  "trigger_event": "nfa_issued",
  "channels": ["email"],
  "recipients": ["{{non_winning_vendors}}"],
  "template": {
    "subject": "Tender Result - {{tender.tender_number}}",
    "body": "Dear {{vendor.vendor_name}},\n\nThank you for participating in the following tender:\n\n**Tender Number:** {{tender.tender_number}}\n**Tender Title:** {{tender.tender_title}}\n\nWe regret to inform you that your bid was not selected for this tender. The contract has been awarded to another vendor.\n\nWe appreciate your interest and effort in submitting the bid. We look forward to your participation in future tenders.\n\nThank you for your continued cooperation.\n\nBest regards,\nProcurement Team",
    "formal": true
  }
}
```

## 7. Integrations

### 7.1 Excel Template Integration
```json
{
  "integration_id": "excel_template_integration",
  "integration_name": "Excel Template Engine",
  "integration_type": "library",
  "description": "Load and populate predefined Excel templates for comparative statements",
  "configuration": {
    "library": "openpyxl",
    "template_storage_path": "s3://synteraiq-templates/procurement/",
    "enable_macros": false,
    "enable_charts": true,
    "enable_conditional_formatting": true
  }
}
```

### 7.2 Document Storage Integration
```json
{
  "integration_id": "document_storage_integration",
  "integration_name": "S3 Document Storage",
  "integration_type": "cloud_storage",
  "description": "Store bid documents, comparative statements, and NFA documents",
  "configuration": {
    "provider": "aws_s3",
    "bucket": "synteraiq-procurement-documents",
    "region": "ap-south-1",
    "folder_structure": "{{workspace_id}}/procurement/{{tender_id}}/",
    "retention_policy_days": 2555,
    "encryption": "AES256"
  }
}
```

### 7.3 Email Integration
```json
{
  "integration_id": "email_integration",
  "integration_name": "SMTP Email Service",
  "integration_type": "email_smtp",
  "description": "Send NFA, regret letters, and notifications",
  "configuration": {
    "smtp_server": "smtp.office365.com",
    "smtp_port": 587,
    "use_tls": true,
    "from_address": "procurement@airport.com",
    "from_name": "Procurement Department"
  }
}
```

### 7.4 LLM Service Integration
```json
{
  "integration_id": "llm_service_integration",
  "integration_name": "OpenAI LLM Service",
  "integration_type": "ai_service",
  "description": "LLM for all AI agents",
  "configuration": {
    "provider": "openai",
    "api_base_url": "https://api.openai.com/v1",
    "default_model": "gpt-4o",
    "fallback_model": "gpt-4o-mini"
  }
}
```

## 8. Dashboard and Metrics

### 8.1 Dashboard Configuration
```json
{
  "dashboard_id": "procurement_dashboard",
  "dashboard_name": "Procurement & NFA Dashboard",
  "refresh_interval_seconds": 300,
  "widgets": [
    {
      "widget_id": "active_tenders",
      "widget_type": "metric_card",
      "title": "Active Tenders",
      "metric": "count(tender) WHERE status IN ('published', 'bid_submission', 'technical_evaluation', 'commercial_evaluation')"
    },
    {
      "widget_id": "pending_comparative_statements",
      "widget_type": "metric_card",
      "title": "Pending Comparative Statements",
      "metric": "count(comparative_statement) WHERE generation_status='queued'"
    },
    {
      "widget_id": "pending_nfas",
      "widget_type": "metric_card",
      "title": "Pending NFA Approvals",
      "metric": "count(nfa) WHERE status='pending_approval'"
    },
    {
      "widget_id": "critical_alerts",
      "widget_type": "metric_card",
      "title": "Critical Price Alerts",
      "metric": "count(price_alert) WHERE severity='critical' AND is_acknowledged=false",
      "alert_threshold": {"operator": ">", "value": 0}
    },
    {
      "widget_id": "tenders_by_status",
      "widget_type": "pie_chart",
      "title": "Tenders by Status",
      "data_source": "count(tender) GROUP BY status"
    },
    {
      "widget_id": "avg_bids_per_tender",
      "widget_type": "metric_card",
      "title": "Avg Bids per Tender",
      "metric": "avg(count(bid_submissions) GROUP BY tender_id)",
      "format": "decimal",
      "decimals": 1
    },
    {
      "widget_id": "l1_vs_estimate",
      "widget_type": "bar_chart",
      "title": "L1 Price vs Estimate (Last 10 Tenders)",
      "data_source": "comparative_statement ORDER BY created_at DESC LIMIT 10",
      "x_axis": "tender_number",
      "y_axes": [
        {"field": "tender.estimated_value", "label": "Estimate"},
        {"field": "l1_total_value", "label": "L1 Price"}
      ]
    },
    {
      "widget_id": "price_alerts_table",
      "widget_type": "table",
      "title": "Recent Price Alerts",
      "data_source": "price_alert WHERE is_acknowledged=false ORDER BY created_at DESC LIMIT 20",
      "columns": ["tender_number", "vendor_name", "alert_type", "severity", "alert_message"]
    },
    {
      "widget_id": "vendor_performance",
      "widget_type": "table",
      "title": "Top Vendors (L1 Wins)",
      "data_source": "count(nfa) GROUP BY awarded_vendor_id ORDER BY count DESC LIMIT 10",
      "columns": ["vendor_name", "l1_wins", "total_value_won"]
    }
  ]
}
```

## 9. Sample Workflow Execution

### Scenario: IT Equipment Procurement

**Step 1: Tender Creation**
```
Tender: IT-2025-045
Title: Supply of Laptops and Printers
Items:
1. Laptop - HP/Dell i7, 16GB RAM, 512GB SSD - Qty: 50 - Est: ₹60,000/unit
2. Laser Printer - Network enabled, Duplex - Qty: 10 - Est: ₹25,000/unit
Estimated Value: ₹32,50,000
Invited Vendors: 5
```

**Step 2: Bid Uploads**
```
3 vendors submitted bids:
- Vendor A: PDF document
- Vendor B: Excel file
- Vendor C: Excel file
```

**Step 3: AI Parsing Results**
```json
{
  "vendor_a": {
    "format": "pdf",
    "extraction_confidence": 0.94,
    "items_quoted": 2,
    "laptop_price": 58500,
    "printer_price": 24000,
    "total": 3190000
  },
  "vendor_b": {
    "format": "excel",
    "extraction_confidence": 0.99,
    "items_quoted": 2,
    "laptop_price": 62000,
    "printer_price": 23500,
    "total": 3335000
  },
  "vendor_c": {
    "format": "excel",
    "extraction_confidence": 0.98,
    "items_quoted": 1,
    "laptop_price": 57000,
    "printer_price": null,
    "total": 2850000,
    "missing_items": ["Laser Printer"]
  }
}
```

**Step 4: Anomaly Detection**
```json
{
  "anomalies": [
    {
      "vendor": "Vendor C",
      "item": "Laser Printer",
      "anomaly_type": "missing_item",
      "severity": "high",
      "message": "Mandatory item not quoted"
    }
  ]
}
```

**Step 5: Alert Generated**
```
Alert: Missing Item
Vendor C did not quote for Laser Printer (mandatory item)
Action: Vendor C disqualified
```

**Step 6: Comparative Statement Generated**
```
Excel file: Comparative_Statement_IT-2025-045.xlsx

Sheet 1 - Summary:
╔═══════════════╦════════════╦═════════════╦═══════════╦════════════╗
║ Vendor        ║ Laptop     ║ Printer     ║ Total     ║ Rank       ║
╠═══════════════╬════════════╬═════════════╬═══════════╬════════════╣
║ Vendor A      ║ 58,500     ║ 24,000      ║ 31,90,000 ║ L1 🥇      ║
║ Vendor B      ║ 62,000     ║ 23,500      ║ 33,35,000 ║ L2 🥈      ║
║ Vendor C      ║ DISQUALIFIED - Missing mandatory item              ║
╚═══════════════╩════════════╩═════════════╩═══════════╩════════════╝

Savings: ₹1,45,000 (4.5%) compared to L2
L1 vs Estimate: ₹60,000 savings (1.8% below estimate)
```

**Step 7: NFA Generated**
```
NFA Number: NFA/2025/0234
Awarded to: Vendor A
Award Value: ₹31,90,000
Items:
- Laptops: 50 units @ ₹58,500 = ₹29,25,000
- Printers: 10 units @ ₹24,000 = ₹2,40,000
- GST @ 18%: ₹5,74,200
Grand Total: ₹37,64,200

Delivery: 30 days
Payment: 30 days from delivery
PG: 10% of order value
```

**Step 8: Distribution**
```
✅ NFA sent to Vendor A
✅ Regret letters sent to Vendor B
✅ Comparative statement archived
✅ Tender status: Awarded
```

---

**Playbook Version**: 1.0.0
**Last Updated**: 2025-10-21
**Status**: Ready for Implementation
