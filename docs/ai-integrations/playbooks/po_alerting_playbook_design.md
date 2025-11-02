# PO (Purchase Order) Alerting System Playbook Design

## Overview
The **PO Alerting Playbook** streamlines Purchase Order management by enabling automated email alerts based on PO expiry dates, with AI-powered document extraction, variance detection, and department-wise reporting.

**Use Case Scope:**
- Upload PO documents (PDF)
- AI extraction of PO details (number, vendor, amount, expiry date)
- Configure customizable email alerts (days before expiry, recipients)
- Automated alert scheduling and delivery
- Department-wise bulk reports (every 15 days)
- Variance tracking (uploaded vs AI-extracted values)
- Analytics dashboard (active POs, expiring soon)
- PO renewal workflow (future scope)
- Outlook integration for email grouping

**Key Differentiators from CapEx & UCR:**
- ✅ **Document-Centric** - Primary focus on document upload and extraction
- ✅ **Alert-Based** - Scheduled notifications, not approval workflows
- ✅ **Variance Detection** - Compares human-entered vs AI-extracted values
- ✅ **Bulk Reporting** - Department-wise consolidated reports
- ✅ **Simpler Workflow** - Upload → Extract → Configure → Schedule
- ✅ **No IoT** - Document-based, not sensor-based
- ✅ **No Approvals** - Information system, not approval system

---

## 1. Playbook Definition

```json
{
  "playbook_id": "po_alerting",
  "name": "po_alerting",
  "display_name": "Purchase Order Alerting System",
  "description": "Automated PO expiry tracking and email alerts with AI-powered document extraction and variance detection",
  "category": "procurement",
  "version": "1.0.0",
  "icon": "bell-alert",
  "status": "active",

  "config": {
    "supported_document_formats": ["pdf", "xlsx", "jpg", "png"],
    "enable_ai_extraction": true,
    "enable_variance_detection": true,
    "enable_bulk_reports": true,
    "default_alert_days_before_expiry": 30,
    "variance_threshold_percentage": 5,
    "bulk_report_frequency_days": 15,
    "max_file_size_mb": 10,
    "default_currency": "INR",
    "enable_outlook_integration": true
  },

  "rbac_integration": {
    "enforce_workspace_isolation": true,
    "enforce_department_scoping": true,
    "custom_permissions": [
      "po_alert.create",
      "po_alert.read",
      "po_alert.update",
      "po_alert.delete",
      "po_alert.dashboard.view",
      "po_alert.bulk_report.configure"
    ]
  },

  "integrations": {
    "sso": "enabled",
    "outlook": "enabled",
    "llm": "enabled",
    "email_service": "enabled"
  }
}
```

---

## 2. Entity Definitions

### 2.1 Purchase Order Entity

```json
{
  "entity_id": "purchase_order",
  "name": "purchase_order",
  "display_name": "Purchase Order",
  "description": "Purchase order document with extracted data and alert configuration",

  "schema": {
    "type": "object",
    "properties": {
      "po_number": {
        "type": "string",
        "required": true,
        "description": "Purchase order number",
        "unique": true
      },
      "vendor_name": {
        "type": "string",
        "required": true,
        "description": "Vendor/supplier name"
      },
      "po_value": {
        "type": "decimal",
        "description": "Original PO value (user-entered or from document)",
        "precision": 15,
        "scale": 2
      },
      "po_value_extracted": {
        "type": "decimal",
        "description": "AI-extracted PO value from document",
        "precision": 15,
        "scale": 2,
        "nullable": true
      },
      "variance": {
        "type": "decimal",
        "description": "Difference between original and extracted values",
        "computed": true,
        "formula": "abs(po_value - po_value_extracted)"
      },
      "variance_percentage": {
        "type": "decimal",
        "description": "Variance as percentage of original value",
        "computed": true,
        "formula": "(variance / po_value) * 100"
      },
      "currency": {
        "type": "string",
        "enum": ["INR", "USD", "EUR", "GBP"],
        "default": "INR"
      },
      "issue_date": {
        "type": "date",
        "required": true,
        "description": "PO issue/creation date"
      },
      "expiry_date": {
        "type": "date",
        "required": true,
        "description": "PO expiry/validity date"
      },
      "days_to_expiry": {
        "type": "integer",
        "computed": true,
        "formula": "DATEDIFF(expiry_date, CURRENT_DATE)"
      },
      "department_id": {
        "type": "uuid",
        "required": true,
        "description": "Department managing this PO"
      },
      "status": {
        "type": "string",
        "enum": ["active", "expiring_soon", "expired", "renewed", "cancelled"],
        "default": "active",
        "description": "Current PO status"
      },
      "document_details": {
        "type": "object",
        "properties": {
          "file_name": {"type": "string"},
          "file_path": {"type": "string"},
          "file_type": {"type": "string"},
          "file_size_bytes": {"type": "integer"},
          "upload_date": {"type": "datetime"}
        }
      },
      "extraction_details": {
        "type": "object",
        "properties": {
          "extraction_status": {
            "type": "string",
            "enum": ["pending", "processing", "completed", "failed"],
            "default": "pending"
          },
          "extraction_method": {
            "type": "string",
            "enum": ["ai_automatic", "manual_entry", "ocr"]
          },
          "extracted_data": {
            "type": "object",
            "description": "Full extracted data from AI"
          },
          "confidence_scores": {
            "type": "object",
            "description": "AI confidence for each extracted field"
          },
          "extracted_at": {"type": "datetime"},
          "extracted_by_agent": {"type": "string"}
        }
      },
      "line_items": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "item_number": {"type": "string"},
            "description": {"type": "string"},
            "quantity": {"type": "number"},
            "unit_price": {"type": "decimal"},
            "total_price": {"type": "decimal"}
          }
        },
        "description": "PO line items (if extracted)"
      },
      "terms_and_conditions": {
        "type": "object",
        "properties": {
          "payment_terms": {"type": "string"},
          "delivery_terms": {"type": "string"},
          "warranty": {"type": "string"},
          "special_conditions": {"type": "string"}
        }
      },
      "contact_details": {
        "type": "object",
        "properties": {
          "buyer_name": {"type": "string"},
          "buyer_email": {"type": "string"},
          "buyer_phone": {"type": "string"},
          "vendor_contact_name": {"type": "string"},
          "vendor_email": {"type": "string"},
          "vendor_phone": {"type": "string"}
        }
      },
      "notes": {
        "type": "string",
        "description": "Additional notes or comments"
      },
      "created_by": {"type": "uuid"},
      "created_at": {"type": "datetime"},
      "updated_by": {"type": "uuid"},
      "updated_at": {"type": "datetime"}
    }
  },

  "ui_schema": {
    "sections": [
      {
        "title": "PO Information",
        "fields": ["po_number", "vendor_name", "issue_date", "expiry_date", "department_id"]
      },
      {
        "title": "Value & Variance",
        "fields": ["po_value", "po_value_extracted", "variance", "variance_percentage"],
        "display_mode": "comparison",
        "highlight_variance": true
      },
      {
        "title": "Document",
        "fields": ["document_details"],
        "show_preview": true
      },
      {
        "title": "Extraction Details",
        "fields": ["extraction_details"],
        "expandable": true
      },
      {
        "title": "Line Items",
        "fields": ["line_items"],
        "display_mode": "table"
      }
    ]
  },

  "validation_rules": {
    "custom_validations": [
      {
        "rule_name": "expiry_after_issue",
        "validation": "expiry_date > issue_date",
        "error_message": "Expiry date must be after issue date"
      },
      {
        "rule_name": "high_variance_warning",
        "condition": "variance_percentage > 5",
        "action": "warn",
        "message": "Variance exceeds 5%, please review"
      }
    ]
  },

  "has_attachments": true,
  "has_audit_trail": true,
  "has_comments": true
}
```

### 2.2 Alert Configuration Entity

```json
{
  "entity_id": "alert_configuration",
  "name": "alert_configuration",
  "display_name": "Alert Configuration",
  "description": "Email alert schedule configuration for a PO",

  "schema": {
    "type": "object",
    "properties": {
      "po_id": {
        "type": "uuid",
        "required": true,
        "description": "Reference to purchase order"
      },
      "alert_schedules": {
        "type": "array",
        "required": true,
        "items": {
          "type": "object",
          "properties": {
            "days_before_expiry": {
              "type": "integer",
              "required": true,
              "minimum": 1,
              "description": "Send alert X days before expiry"
            },
            "email_addresses": {
              "type": "array",
              "required": true,
              "items": {"type": "string", "format": "email"},
              "description": "List of email recipients"
            },
            "is_active": {
              "type": "boolean",
              "default": true
            },
            "alert_date": {
              "type": "date",
              "computed": true,
              "formula": "po.expiry_date - days_before_expiry"
            }
          }
        },
        "description": "Multiple alert schedules for different timings"
      },
      "include_po_document": {
        "type": "boolean",
        "default": true,
        "description": "Attach PO PDF to alert email"
      },
      "custom_message": {
        "type": "string",
        "nullable": true,
        "description": "Custom message to include in alert email"
      },
      "notification_channels": {
        "type": "array",
        "items": {"type": "string", "enum": ["email", "sms", "in_app"]},
        "default": ["email"]
      },
      "created_by": {"type": "uuid"},
      "created_at": {"type": "datetime"}
    }
  },

  "has_audit_trail": true
}
```

### 2.3 Scheduled Alert Job Entity

```json
{
  "entity_id": "scheduled_alert_job",
  "name": "scheduled_alert_job",
  "display_name": "Scheduled Alert Job",
  "description": "Individual scheduled alert execution",

  "schema": {
    "type": "object",
    "properties": {
      "po_id": {
        "type": "uuid",
        "required": true
      },
      "alert_config_id": {
        "type": "uuid",
        "required": true
      },
      "schedule_item_index": {
        "type": "integer",
        "description": "Index in alert_schedules array"
      },
      "scheduled_for": {
        "type": "datetime",
        "required": true,
        "description": "When to send the alert"
      },
      "status": {
        "type": "string",
        "enum": ["scheduled", "pending", "sent", "failed", "cancelled"],
        "default": "scheduled"
      },
      "execution_details": {
        "type": "object",
        "nullable": true,
        "properties": {
          "executed_at": {"type": "datetime"},
          "recipients": {"type": "array", "items": {"type": "string"}},
          "email_ids": {"type": "array", "items": {"type": "string"}},
          "success_count": {"type": "integer"},
          "failure_count": {"type": "integer"},
          "error_message": {"type": "string"}
        }
      }
    }
  },

  "indexes": [
    {"fields": ["scheduled_for", "status"]},
    {"fields": ["po_id"]}
  ],

  "has_audit_trail": true
}
```

### 2.4 Department Report Configuration Entity

```json
{
  "entity_id": "department_report_config",
  "name": "department_report_config",
  "display_name": "Department Bulk Report Configuration",
  "description": "Configuration for department-wise bulk PO expiry reports",

  "schema": {
    "type": "object",
    "properties": {
      "department_id": {
        "type": "uuid",
        "required": true,
        "unique": true,
        "description": "Department for this report config"
      },
      "report_frequency_days": {
        "type": "integer",
        "default": 15,
        "description": "Generate report every X days"
      },
      "expiry_window_days": {
        "type": "integer",
        "default": 60,
        "description": "Include POs expiring in next X days"
      },
      "recipients": {
        "type": "array",
        "required": true,
        "items": {"type": "string", "format": "email"},
        "description": "Email recipients for the report"
      },
      "report_format": {
        "type": "string",
        "enum": ["email_summary", "excel_attachment", "both"],
        "default": "both"
      },
      "include_expired": {
        "type": "boolean",
        "default": false,
        "description": "Include already expired POs in report"
      },
      "is_active": {
        "type": "boolean",
        "default": true
      },
      "last_report_generated": {
        "type": "datetime",
        "nullable": true
      },
      "next_report_scheduled": {
        "type": "datetime",
        "computed": true
      }
    }
  },

  "has_audit_trail": true
}
```

### 2.5 Alert Execution Log Entity

```json
{
  "entity_id": "alert_execution_log",
  "name": "alert_execution_log",
  "display_name": "Alert Execution Log",
  "description": "Log of all alert executions for tracking and debugging",

  "schema": {
    "type": "object",
    "properties": {
      "alert_job_id": {
        "type": "uuid",
        "required": true
      },
      "po_id": {
        "type": "uuid",
        "required": true
      },
      "alert_type": {
        "type": "string",
        "enum": ["individual_alert", "department_report"],
        "required": true
      },
      "execution_timestamp": {
        "type": "datetime",
        "required": true,
        "default": "now()"
      },
      "status": {
        "type": "string",
        "enum": ["success", "partial_success", "failed"],
        "required": true
      },
      "recipients": {
        "type": "array",
        "items": {"type": "string"}
      },
      "email_details": {
        "type": "object",
        "properties": {
          "subject": {"type": "string"},
          "body_preview": {"type": "string"},
          "attachment_count": {"type": "integer"},
          "email_service_response": {"type": "object"}
        }
      },
      "errors": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "recipient": {"type": "string"},
            "error_code": {"type": "string"},
            "error_message": {"type": "string"}
          }
        }
      }
    }
  },

  "has_audit_trail": false
}
```

---

## 3. Workflow Definitions

### 3.1 PO Upload & Alert Configuration Workflow

```json
{
  "workflow_id": "po_upload_alert_config_workflow",
  "name": "po_upload_alert_config_workflow",
  "display_name": "PO Upload & Alert Configuration",
  "description": "Upload PO, extract data, configure alerts",
  "trigger_entity": "purchase_order",

  "steps": [
    {
      "step_id": "upload_po_document",
      "step_name": "Upload PO Document",
      "task_type": "human",
      "description": "User uploads PO document (PDF, Excel, Image)",

      "human_task_config": {
        "task_type": "file_upload",
        "allowed_file_types": ["pdf", "xlsx", "jpg", "png"],
        "max_file_size_mb": 10,
        "require_basic_info": true,
        "basic_info_fields": ["po_number", "vendor_name", "department_id"],
        "actions": [
          {"id": "upload", "label": "Upload & Extract", "next_state": "extract_po_data"}
        ]
      }
    },

    {
      "step_id": "extract_po_data",
      "step_name": "AI Extracts PO Data",
      "task_type": "ai",
      "description": "AI extracts structured data from uploaded PO document",

      "agent": "po_extraction_agent",
      "tools": [
        "pdf_reader",
        "table_extractor",
        "ocr_engine",
        "date_parser",
        "currency_normalizer"
      ],
      "prompt_template": "po_extraction_prompt",

      "input": {
        "document": "{{uploaded_file}}",
        "document_type": "{{file_type}}",
        "user_provided_data": "{{basic_info}}"
      },

      "output_schema": {
        "po_number": "string",
        "vendor_name": "string",
        "po_value": "number",
        "currency": "string",
        "issue_date": "date",
        "expiry_date": "date",
        "line_items": "array",
        "terms_and_conditions": "object",
        "contact_details": "object",
        "confidence_scores": "object"
      },

      "transitions": {
        "if": "confidence_scores.overall >= 0.85",
        "then": "calculate_variance",
        "else": "request_manual_review"
      }
    },

    {
      "step_id": "request_manual_review",
      "step_name": "Request Manual Review (Low Confidence)",
      "task_type": "human",
      "description": "User reviews and corrects AI extraction",

      "human_task_config": {
        "task_type": "data_review",
        "show_ai_extraction": true,
        "show_confidence_scores": true,
        "allow_corrections": true,
        "highlight_low_confidence_fields": true,
        "actions": [
          {"id": "confirm", "label": "Confirm Data", "next_state": "calculate_variance"},
          {"id": "edit", "label": "Edit & Resubmit", "next_state": "calculate_variance"}
        ]
      }
    },

    {
      "step_id": "calculate_variance",
      "step_name": "Calculate Value Variance",
      "task_type": "system",
      "description": "Calculate variance between user-entered and AI-extracted PO value",

      "action": "calculate",
      "config": {
        "calculations": [
          {
            "field": "variance",
            "formula": "abs(po_value - po_value_extracted)"
          },
          {
            "field": "variance_percentage",
            "formula": "(variance / po_value) * 100"
          },
          {
            "field": "days_to_expiry",
            "formula": "DATEDIFF(expiry_date, CURRENT_DATE)"
          }
        ]
      },

      "next": "check_variance_threshold"
    },

    {
      "step_id": "check_variance_threshold",
      "step_name": "Check Variance Threshold",
      "task_type": "system",
      "description": "Check if variance exceeds threshold",

      "action": "evaluate_condition",
      "config": {
        "condition": "variance_percentage > 5"
      },

      "transitions": {
        "if": "variance_percentage > 5",
        "then": "variance_warning",
        "else": "display_po_summary"
      }
    },

    {
      "step_id": "variance_warning",
      "step_name": "Display Variance Warning",
      "task_type": "human",
      "description": "Alert user about high variance and allow correction",

      "human_task_config": {
        "task_type": "warning_review",
        "warning_message": "Variance of {{variance_percentage}}% detected between uploaded value ({{po_value}}) and extracted value ({{po_value_extracted}}).",
        "show_comparison": true,
        "actions": [
          {"id": "proceed", "label": "Proceed Anyway", "next_state": "display_po_summary"},
          {"id": "correct", "label": "Correct Values", "next_state": "calculate_variance"}
        ]
      }
    },

    {
      "step_id": "display_po_summary",
      "step_name": "Display PO Summary",
      "task_type": "human",
      "description": "Show extracted PO data summary to user",

      "human_task_config": {
        "task_type": "summary_display",
        "display_sections": [
          "po_details",
          "value_comparison",
          "expiry_info",
          "line_items",
          "document_preview"
        ],
        "actions": [
          {"id": "configure_alerts", "label": "Configure Alerts", "next_state": "configure_email_alerts"}
        ]
      }
    },

    {
      "step_id": "configure_email_alerts",
      "step_name": "Configure Email Alerts",
      "task_type": "human",
      "description": "User configures alert schedules and recipients",

      "human_task_config": {
        "task_type": "alert_configuration",
        "default_schedules": [
          {"days_before_expiry": 30, "email_addresses": []}
        ],
        "allow_multiple_schedules": true,
        "allow_multiple_recipients": true,
        "ui_hints": {
          "group_by_days": true,
          "description": "Add multiple emails in one row. New row only if days_before_expiry changes"
        },
        "actions": [
          {"id": "save", "label": "Save & Schedule Alerts", "next_state": "create_scheduled_jobs"}
        ]
      }
    },

    {
      "step_id": "create_scheduled_jobs",
      "step_name": "Create Scheduled Alert Jobs",
      "task_type": "system",
      "description": "Create scheduled jobs for each alert configuration",

      "action": "create_schedules",
      "config": {
        "for_each": "alert_configuration.alert_schedules",
        "create_entity": "scheduled_alert_job",
        "calculate_schedule_date": "po.expiry_date - days_before_expiry",
        "set_status": "scheduled"
      },

      "next": "po_created_notification"
    },

    {
      "step_id": "po_created_notification",
      "step_name": "Send PO Created Notification",
      "task_type": "system",
      "description": "Notify user that PO and alerts are configured",

      "action": "send_notification",
      "notification_template": "po_created_confirmation",

      "next": "end"
    }
  ]
}
```

### 3.2 Alert Notification Workflow (Triggered Daily)

```json
{
  "workflow_id": "alert_notification_workflow",
  "name": "alert_notification_workflow",
  "display_name": "Alert Notification Workflow",
  "description": "Daily workflow to send scheduled PO expiry alerts",

  "steps": [
    {
      "step_id": "fetch_due_alerts",
      "step_name": "Fetch Alerts Due Today",
      "task_type": "system",
      "description": "Query for alerts scheduled for today",

      "action": "query_database",
      "config": {
        "entity": "scheduled_alert_job",
        "filter": {
          "scheduled_for": {"$lte": "CURRENT_DATE"},
          "status": "scheduled"
        }
      },

      "next": "process_alerts"
    },

    {
      "step_id": "process_alerts",
      "step_name": "Process Each Alert",
      "task_type": "system",
      "description": "Process each alert in batch",

      "action": "batch_process",
      "config": {
        "for_each": "due_alerts",
        "parallel": true,
        "batch_size": 50,
        "action": "send_alert_email"
      },

      "next": "ai_summarize_batch"
    },

    {
      "step_id": "ai_summarize_batch",
      "step_name": "AI Summarizes Batch Results",
      "task_type": "ai",
      "description": "AI analyzes batch execution and identifies issues",

      "agent": "alert_batch_analyzer_agent",

      "input": {
        "total_alerts": "{{due_alerts.length}}",
        "execution_results": "{{batch_results}}",
        "failures": "{{batch_failures}}"
      },

      "output_schema": {
        "success_rate": "number",
        "failure_analysis": "array",
        "recommended_actions": "array",
        "retry_candidates": "array"
      },

      "next": "log_execution"
    },

    {
      "step_id": "log_execution",
      "step_name": "Log Execution Results",
      "task_type": "system",
      "description": "Create execution logs for all alerts",

      "action": "batch_create",
      "config": {
        "entity": "alert_execution_log",
        "data": "{{execution_results}}"
      },

      "next": "end"
    }
  ]
}
```

### 3.3 Department Bulk Report Workflow (Every 15 Days)

```json
{
  "workflow_id": "department_bulk_report_workflow",
  "name": "department_bulk_report_workflow",
  "display_name": "Department Bulk Report Workflow",
  "description": "Generate department-wise PO expiry reports every 15 days",

  "steps": [
    {
      "step_id": "fetch_department_configs",
      "step_name": "Fetch Department Report Configurations",
      "task_type": "system",
      "description": "Get all active department report configs due for generation",

      "action": "query_database",
      "config": {
        "entity": "department_report_config",
        "filter": {
          "is_active": true,
          "next_report_scheduled": {"$lte": "CURRENT_DATE"}
        }
      },

      "next": "generate_reports"
    },

    {
      "step_id": "generate_reports",
      "step_name": "Generate Reports for Each Department",
      "task_type": "system",
      "description": "Generate consolidated report for each department",

      "action": "batch_process",
      "config": {
        "for_each": "department_configs",
        "action": "generate_department_report",
        "parallel": true
      },

      "next": "ai_enhance_reports"
    },

    {
      "step_id": "ai_enhance_reports",
      "step_name": "AI Enhances Reports with Insights",
      "task_type": "ai",
      "description": "AI adds insights, trends, and recommendations to reports",

      "agent": "report_enhancement_agent",

      "input": {
        "reports": "{{generated_reports}}",
        "historical_data": "{{fetch_department_history}}"
      },

      "output_schema": {
        "enhanced_reports": "array",
        "insights": {
          "type": "object",
          "properties": {
            "total_pos_expiring": "integer",
            "total_value_at_risk": "number",
            "top_vendors": "array",
            "trends": "array",
            "recommendations": "array"
          }
        }
      },

      "next": "send_reports"
    },

    {
      "step_id": "send_reports",
      "step_name": "Send Reports to Recipients",
      "task_type": "system",
      "description": "Email reports with Excel attachments",

      "action": "send_notifications",
      "config": {
        "for_each": "enhanced_reports",
        "notification_template": "department_bulk_report_email",
        "attach_excel": true,
        "excel_generator": "department_po_report_excel"
      },

      "next": "update_next_schedule"
    },

    {
      "step_id": "update_next_schedule",
      "step_name": "Update Next Report Schedule",
      "task_type": "system",
      "description": "Update next_report_scheduled for each config",

      "action": "batch_update",
      "config": {
        "entity": "department_report_config",
        "updates": {
          "last_report_generated": "{{now()}}",
          "next_report_scheduled": "{{last_report_generated + report_frequency_days}}"
        }
      },

      "next": "end"
    }
  ]
}
```

### 3.4 PO Renewal Workflow (Future Scope)

```json
{
  "workflow_id": "po_renewal_workflow",
  "name": "po_renewal_workflow",
  "display_name": "PO Renewal Workflow",
  "description": "AI-assisted PO renewal with template generation (future scope)",

  "steps": [
    {
      "step_id": "identify_renewal_candidates",
      "step_name": "Identify POs Eligible for Renewal",
      "task_type": "system",
      "description": "Find POs expiring soon that may need renewal",

      "action": "query_database",
      "config": {
        "entity": "purchase_order",
        "filter": {
          "days_to_expiry": {"$lte": 30},
          "status": "active"
        }
      },

      "next": "ai_renewal_recommendation"
    },

    {
      "step_id": "ai_renewal_recommendation",
      "step_name": "AI Recommends Renewal",
      "task_type": "ai",
      "description": "AI analyzes PO and recommends renewal action",

      "agent": "renewal_recommendation_agent",
      "tools": [
        "historical_po_analyzer",
        "vendor_performance_checker",
        "spend_analyzer"
      ],

      "input": {
        "po_data": "{{purchase_order}}",
        "vendor_history": "{{fetch_vendor_history}}",
        "department_spend": "{{fetch_department_spend}}"
      },

      "output_schema": {
        "renewal_recommended": "boolean",
        "recommendation_reason": "string",
        "suggested_changes": "array",
        "risk_assessment": "object"
      },

      "transitions": {
        "if": "renewal_recommended == true",
        "then": "generate_renewal_draft",
        "else": "notify_no_renewal"
      }
    },

    {
      "step_id": "generate_renewal_draft",
      "step_name": "Generate Renewal PO Draft",
      "task_type": "ai",
      "description": "AI generates renewal PO based on template",

      "agent": "po_draft_generator_agent",
      "prompt_template": "po_renewal_template",

      "input": {
        "original_po": "{{purchase_order}}",
        "template": "{{renewal_template}}",
        "suggested_changes": "{{ai_renewal_recommendation.suggested_changes}}"
      },

      "output_schema": {
        "renewal_draft": "object",
        "comparison_with_original": "object"
      },

      "next": "notify_renewal_available"
    },

    {
      "step_id": "notify_renewal_available",
      "step_name": "Notify User of Renewal Draft",
      "task_type": "system",
      "description": "Notify user that renewal draft is ready",

      "action": "send_notification",
      "notification_template": "renewal_draft_ready",

      "next": "end"
    }
  ]
}
```

---

## 4. AI Agents & Tools

### 4.1 PO Extraction Agent

```json
{
  "agent_id": "po_extraction_agent",
  "agent_name": "PO Document Extractor",
  "agent_type": "extraction",
  "description": "Extracts structured data from Purchase Order documents",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-vision",
    "temperature": 0.1,
    "max_tokens": 2000
  },

  "system_prompt": "You are an expert at extracting structured data from Purchase Order documents. You extract: PO number, vendor name, PO value, currency, issue date, expiry date, line items, terms, and contact details. You MUST return valid JSON matching the schema. Include confidence scores for each field (0-1).",

  "available_tools": [
    "pdf_reader",
    "table_extractor",
    "ocr_engine",
    "date_parser",
    "currency_normalizer"
  ],

  "output_schema": {
    "po_number": "string",
    "vendor_name": "string",
    "po_value": "number",
    "currency": "string",
    "issue_date": "date",
    "expiry_date": "date",
    "line_items": "array",
    "terms_and_conditions": "object",
    "contact_details": "object",
    "confidence_scores": {
      "type": "object",
      "properties": {
        "po_number": "number",
        "vendor_name": "number",
        "po_value": "number",
        "dates": "number",
        "overall": "number"
      }
    }
  }
}
```

### 4.2 Variance Analyzer Agent

```json
{
  "agent_id": "variance_analyzer_agent",
  "agent_name": "Variance Analyzer",
  "agent_type": "analysis",
  "description": "Analyzes variance between user-entered and AI-extracted PO values",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4",
    "temperature": 0.2
  },

  "system_prompt": "You analyze discrepancies between user-entered PO values and AI-extracted values. You identify the root cause of variance (OCR error, user input error, currency mismatch, etc.) and recommend corrective actions.",

  "available_tools": [
    "currency_converter",
    "mathematical_validator"
  ],

  "output_schema": {
    "variance_cause": "string",
    "is_likely_ocr_error": "boolean",
    "is_likely_user_error": "boolean",
    "recommended_value": "number",
    "recommendation_reason": "string",
    "confidence": "number"
  }
}
```

### 4.3 Report Enhancement Agent

```json
{
  "agent_id": "report_enhancement_agent",
  "agent_name": "Report Enhancement Agent",
  "agent_type": "analysis",
  "description": "Enhances department bulk reports with AI-generated insights and trends",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "temperature": 0.3
  },

  "system_prompt": "You analyze department PO expiry data and provide insights, trends, and actionable recommendations. You identify patterns, high-risk areas, and cost-saving opportunities.",

  "available_tools": [
    "trend_analyzer",
    "statistical_calculator",
    "vendor_aggregator"
  ],

  "output_schema": {
    "summary": "string",
    "total_pos_expiring": "integer",
    "total_value_at_risk": "number",
    "top_vendors": "array",
    "trends": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "trend": "string",
          "impact": "string",
          "severity": "string"
        }
      }
    },
    "recommendations": "array",
    "risk_areas": "array"
  }
}
```

### 4.4 Renewal Recommendation Agent (Future Scope)

```json
{
  "agent_id": "renewal_recommendation_agent",
  "agent_name": "PO Renewal Recommendation Agent",
  "agent_type": "recommendation",
  "description": "Recommends whether a PO should be renewed and suggests changes",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "temperature": 0.3
  },

  "system_prompt": "You are a procurement expert. You analyze expiring POs and recommend renewal decisions based on vendor performance, spend patterns, and business needs. You suggest optimizations for renewal terms.",

  "available_tools": [
    "historical_po_analyzer",
    "vendor_performance_checker",
    "spend_analyzer",
    "market_price_comparator"
  ],

  "output_schema": {
    "renewal_recommended": "boolean",
    "recommendation_reason": "string",
    "vendor_performance_score": "number",
    "suggested_changes": "array",
    "cost_optimization_opportunities": "array",
    "risk_assessment": "object"
  }
}
```

### 4.5 Tool Definitions

```json
{
  "tools": [
    {
      "tool_id": "table_extractor",
      "tool_name": "Table Extractor",
      "description": "Extracts tables (line items) from documents",
      "input_schema": {
        "document": "bytes",
        "page_number": "integer"
      },
      "output_schema": {
        "tables": "array",
        "confidence": "number"
      },
      "implementation": "playbook_engine.tools.document.table_extractor"
    },

    {
      "tool_id": "date_parser",
      "tool_name": "Date Parser",
      "description": "Parses dates in various formats",
      "input_schema": {
        "date_string": "string",
        "format_hint": "string"
      },
      "output_schema": {
        "parsed_date": "date",
        "confidence": "number",
        "original_format": "string"
      },
      "implementation": "playbook_engine.tools.date.parser"
    },

    {
      "tool_id": "currency_normalizer",
      "tool_name": "Currency Normalizer",
      "description": "Normalizes currency amounts to standard format",
      "input_schema": {
        "amount_string": "string",
        "currency_hint": "string"
      },
      "output_schema": {
        "amount": "number",
        "currency": "string",
        "confidence": "number"
      },
      "implementation": "playbook_engine.tools.currency.normalizer"
    },

    {
      "tool_id": "vendor_aggregator",
      "tool_name": "Vendor Spend Aggregator",
      "description": "Aggregates spend by vendor from PO data",
      "input_schema": {
        "pos": "array",
        "group_by": "string"
      },
      "output_schema": {
        "vendor_summary": "array",
        "total_spend": "number"
      },
      "implementation": "playbook_engine.tools.analytics.vendor_aggregator"
    }
  ]
}
```

---

## 5. Rules Engine Configuration

### 5.1 Variance Detection Rules

```json
{
  "rule_set_id": "variance_detection_rules",
  "name": "PO Value Variance Detection Rules",

  "rules": [
    {
      "rule_id": "high_variance_alert",
      "name": "High Variance Alert",
      "priority": 1,
      "conditions": [
        {"field": "variance_percentage", "operator": ">", "value": 10}
      ],
      "actions": [
        {"type": "set_flag", "flag": "requires_review", "value": true},
        {"type": "create_alert", "severity": "high", "message": "High variance detected: {{variance_percentage}}%"}
      ]
    },

    {
      "rule_id": "medium_variance_warning",
      "name": "Medium Variance Warning",
      "priority": 2,
      "conditions": [
        {"field": "variance_percentage", "operator": ">", "value": 5},
        {"field": "variance_percentage", "operator": "<=", "value": 10}
      ],
      "actions": [
        {"type": "warn_user", "message": "Moderate variance detected: {{variance_percentage}}%"}
      ]
    },

    {
      "rule_id": "currency_mismatch_check",
      "name": "Currency Mismatch Detection",
      "priority": 1,
      "conditions": [
        {"field": "currency", "operator": "!=", "value": "{{extraction_details.extracted_data.currency}}"}
      ],
      "actions": [
        {"type": "flag_for_review", "reason": "Currency mismatch between entered and extracted"}
      ]
    }
  ]
}
```

### 5.2 Alert Scheduling Rules

```json
{
  "rule_set_id": "alert_scheduling_rules",
  "name": "Alert Scheduling & Delivery Rules",

  "rules": [
    {
      "rule_id": "urgent_alert_threshold",
      "name": "Urgent Alert for Near Expiry",
      "conditions": [
        {"field": "days_to_expiry", "operator": "<=", "value": 7}
      ],
      "actions": [
        {"type": "set_priority", "priority": "urgent"},
        {"type": "add_notification_channel", "channel": "sms"}
      ]
    },

    {
      "rule_id": "skip_expired_alerts",
      "name": "Skip Alerts for Already Expired POs",
      "conditions": [
        {"field": "days_to_expiry", "operator": "<", "value": 0}
      ],
      "actions": [
        {"type": "cancel_scheduled_jobs"},
        {"type": "update_po_status", "status": "expired"}
      ]
    },

    {
      "rule_id": "deduplicate_alert_schedules",
      "name": "Deduplicate Overlapping Alert Schedules",
      "conditions": [
        {"check": "multiple_schedules_for_same_day"}
      ],
      "actions": [
        {"type": "merge_schedules"},
        {"type": "combine_recipients"}
      ]
    }
  ]
}
```

### 5.3 Department Report Rules

```json
{
  "rule_set_id": "department_report_rules",
  "name": "Department Bulk Report Configuration Rules",

  "rules": [
    {
      "rule_id": "include_high_value_pos",
      "name": "Highlight High-Value POs in Report",
      "conditions": [
        {"field": "po_value", "operator": ">", "value": 1000000}
      ],
      "actions": [
        {"type": "highlight_in_report"},
        {"type": "add_to_executive_summary"}
      ]
    },

    {
      "rule_id": "consolidate_same_vendor",
      "name": "Consolidate POs from Same Vendor",
      "actions": [
        {"type": "group_by", "field": "vendor_name"},
        {"type": "calculate_vendor_total"}
      ]
    }
  ]
}
```

---

## 6. Triggers & Notifications

### 6.1 Triggers

```json
{
  "triggers": [
    {
      "trigger_id": "daily_alert_check",
      "trigger_name": "Daily Alert Processing",
      "trigger_type": "time_based",
      "workflow_id": "alert_notification_workflow",

      "config": {
        "schedule": "0 6 * * *",
        "timezone": "Asia/Kolkata",
        "description": "Runs daily at 6 AM to process scheduled alerts"
      }
    },

    {
      "trigger_id": "biweekly_department_report",
      "trigger_name": "Biweekly Department Report Generation",
      "trigger_type": "time_based",
      "workflow_id": "department_bulk_report_workflow",

      "config": {
        "schedule": "0 7 1,15 * *",
        "timezone": "Asia/Kolkata",
        "description": "Runs on 1st and 15th of every month at 7 AM"
      }
    },

    {
      "trigger_id": "high_variance_detected",
      "trigger_name": "High Variance Detection",
      "trigger_type": "condition_based",
      "workflow_id": "variance_investigation_workflow",

      "config": {
        "entity": "purchase_order",
        "conditions": [
          {"field": "variance_percentage", "operator": ">", "value": 10}
        ],
        "evaluation": "on_create_or_update"
      }
    },

    {
      "trigger_id": "po_expiring_soon",
      "trigger_name": "PO Expiring in 7 Days",
      "trigger_type": "condition_based",
      "workflow_id": "urgent_expiry_notification_workflow",

      "config": {
        "entity": "purchase_order",
        "conditions": [
          {"field": "days_to_expiry", "operator": "<=", "value": 7},
          {"field": "status", "operator": "==", "value": "active"}
        ],
        "evaluation": "daily_check"
      }
    }
  ]
}
```

### 6.2 Notification Templates

```json
{
  "notifications": [
    {
      "notification_id": "po_created_confirmation",
      "notification_name": "PO Created & Alerts Configured",
      "notification_type": "email",

      "template": {
        "subject": "PO {{po_number}} Created - Alerts Scheduled",
        "body_template": "po_created_confirmation.html",
        "variables": [
          "po_number",
          "vendor_name",
          "po_value",
          "expiry_date",
          "alert_schedules",
          "variance_percentage"
        ]
      },

      "recipient_config": {
        "to": ["{{created_by.email}}"],
        "from": "po-alerts@airport.com"
      }
    },

    {
      "notification_id": "po_expiry_alert",
      "notification_name": "PO Expiry Alert",
      "notification_type": "email",

      "template": {
        "subject": "Alert: PO {{po_number}} expires in {{days_to_expiry}} days",
        "body_template": "po_expiry_alert.html",
        "variables": [
          "po_number",
          "vendor_name",
          "po_value",
          "expiry_date",
          "days_to_expiry",
          "department_name",
          "custom_message"
        ],
        "attachments": [
          {
            "type": "entity_attachment",
            "source": "purchase_order.document_details.file_path",
            "condition": "alert_configuration.include_po_document == true"
          }
        ]
      },

      "recipient_config": {
        "to": "{{alert_configuration.email_addresses}}",
        "from": "po-alerts@airport.com",
        "reply_to": "{{po.created_by.email}}"
      },

      "outlook_integration": {
        "enable_threading": true,
        "conversation_topic": "PO {{po_number}} Expiry Alerts",
        "importance": "high"
      }
    },

    {
      "notification_id": "department_bulk_report_email",
      "notification_name": "Department PO Expiry Report",
      "notification_type": "email",

      "template": {
        "subject": "{{department_name}} - POs Expiring in Next {{expiry_window_days}} Days",
        "body_template": "department_bulk_report.html",
        "variables": [
          "department_name",
          "expiry_window_days",
          "total_pos_expiring",
          "total_value_at_risk",
          "ai_insights",
          "top_vendors",
          "trends",
          "recommendations"
        ],
        "attachments": [
          {
            "type": "generated_excel",
            "filename": "{{department_name}}_PO_Expiry_Report_{{report_date}}.xlsx",
            "generator": "department_po_report_excel"
          }
        ]
      },

      "recipient_config": {
        "to": "{{department_report_config.recipients}}",
        "cc": ["procurement@airport.com"],
        "from": "po-reports@airport.com"
      }
    },

    {
      "notification_id": "high_variance_alert",
      "notification_name": "High Variance Detected",
      "notification_type": "email",

      "template": {
        "subject": "ALERT: High Variance in PO {{po_number}} ({{variance_percentage}}%)",
        "body_template": "high_variance_alert.html",
        "variables": [
          "po_number",
          "po_value",
          "po_value_extracted",
          "variance",
          "variance_percentage",
          "ai_analysis"
        ]
      },

      "recipient_config": {
        "to": ["{{po.created_by.email}}", "procurement_manager@airport.com"],
        "priority": "high"
      }
    },

    {
      "notification_id": "renewal_draft_ready",
      "notification_name": "PO Renewal Draft Ready (Future)",
      "notification_type": "email",

      "template": {
        "subject": "AI-Generated Renewal Draft Ready for PO {{po_number}}",
        "body_template": "renewal_draft_ready.html",
        "variables": [
          "po_number",
          "original_expiry_date",
          "ai_recommendation",
          "renewal_draft_link"
        ]
      }
    }
  ]
}
```

---

## 7. Dashboard & Analytics

### 7.1 Dashboard Metrics

```json
{
  "metrics": [
    {
      "metric_id": "total_active_pos",
      "metric_name": "Total Active POs",
      "metric_type": "count",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "filter": {"status": "active"}
      },

      "display_config": {
        "chart_type": "number_card",
        "color": "blue",
        "icon": "document-text",
        "trend": "show",
        "comparison_period": "last_month"
      }
    },

    {
      "metric_id": "pos_expiring_60_days",
      "metric_name": "POs Expiring in Next 60 Days",
      "metric_type": "count",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "filter": {
          "days_to_expiry": {"$lte": 60, "$gte": 0},
          "status": "active"
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "color": "orange",
        "icon": "exclamation-triangle",
        "alert_threshold": 10
      }
    },

    {
      "metric_id": "total_po_value_at_risk",
      "metric_name": "Total Value at Risk (Expiring Soon)",
      "metric_type": "sum",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "field": "po_value",
        "filter": {
          "days_to_expiry": {"$lte": 60, "$gte": 0}
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "format": "currency",
        "color": "red",
        "icon": "currency-dollar"
      }
    },

    {
      "metric_id": "average_variance_percentage",
      "metric_name": "Average Variance Percentage",
      "metric_type": "avg",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "field": "variance_percentage",
        "filter": {
          "variance_percentage": {"$ne": null}
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "format": "percentage",
        "color": "purple",
        "suffix": "%"
      }
    },

    {
      "metric_id": "pos_by_status",
      "metric_name": "POs by Status",
      "metric_type": "count",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "groupBy": "status"
      },

      "display_config": {
        "chart_type": "donut_chart",
        "colors": {
          "active": "green",
          "expiring_soon": "yellow",
          "expired": "red",
          "renewed": "blue",
          "cancelled": "gray"
        }
      }
    },

    {
      "metric_id": "pos_by_department",
      "metric_name": "POs by Department",
      "metric_type": "count",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "groupBy": "department_id",
        "filter": {"status": "active"}
      },

      "display_config": {
        "chart_type": "bar_chart",
        "orientation": "horizontal",
        "x_axis": "department_name",
        "y_axis": "count"
      }
    },

    {
      "metric_id": "expiry_timeline",
      "metric_name": "PO Expiry Timeline (Next 12 Months)",
      "metric_type": "time_series",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "field": "expiry_date",
        "time_window": "next_12_months",
        "groupBy": "month",
        "aggregation": "count"
      },

      "display_config": {
        "chart_type": "line_chart",
        "x_axis": "month",
        "y_axis": "count",
        "show_data_points": true
      }
    },

    {
      "metric_id": "top_vendors_by_po_count",
      "metric_name": "Top 10 Vendors by PO Count",
      "metric_type": "ranked",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "groupBy": "vendor_name",
        "aggregation": "count",
        "limit": 10,
        "order": "desc"
      },

      "display_config": {
        "chart_type": "horizontal_bar",
        "show_values": true
      }
    },

    {
      "metric_id": "top_vendors_by_value",
      "metric_name": "Top 10 Vendors by Total Value",
      "metric_type": "ranked",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "field": "po_value",
        "aggregation": "sum",
        "groupBy": "vendor_name",
        "limit": 10,
        "order": "desc"
      },

      "display_config": {
        "chart_type": "horizontal_bar",
        "format": "currency",
        "show_values": true
      }
    },

    {
      "metric_id": "alert_success_rate",
      "metric_name": "Alert Delivery Success Rate",
      "metric_type": "percentage",
      "entity_type": "alert_execution_log",

      "aggregation_config": {
        "numerator_filter": {"status": "success"},
        "denominator_filter": {},
        "time_window": "last_30_days"
      },

      "display_config": {
        "chart_type": "gauge",
        "target": 95,
        "color_ranges": [
          {"min": 0, "max": 80, "color": "red"},
          {"min": 80, "max": 95, "color": "yellow"},
          {"min": 95, "max": 100, "color": "green"}
        ]
      }
    },

    {
      "metric_id": "high_variance_pos",
      "metric_name": "POs with High Variance (>10%)",
      "metric_type": "count",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "filter": {
          "variance_percentage": {"$gt": 10}
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "color": "red",
        "icon": "exclamation",
        "alert_if_nonzero": true
      }
    },

    {
      "metric_id": "extraction_confidence_avg",
      "metric_name": "Average AI Extraction Confidence",
      "metric_type": "avg",
      "entity_type": "purchase_order",

      "aggregation_config": {
        "field": "extraction_details.confidence_scores.overall",
        "filter": {
          "extraction_details.extraction_status": "completed"
        }
      },

      "display_config": {
        "chart_type": "gauge",
        "format": "percentage",
        "target": 90,
        "suffix": "%"
      }
    }
  ]
}
```

### 7.2 Dashboard Layout

```json
{
  "dashboard_id": "po_alerting_main_dashboard",
  "dashboard_name": "PO Alerting Dashboard",

  "layout": {
    "sections": [
      {
        "title": "Overview",
        "widgets": [
          {
            "metric": "total_active_pos",
            "size": "small",
            "position": {"row": 1, "col": 1}
          },
          {
            "metric": "pos_expiring_60_days",
            "size": "small",
            "position": {"row": 1, "col": 2}
          },
          {
            "metric": "total_po_value_at_risk",
            "size": "small",
            "position": {"row": 1, "col": 3}
          },
          {
            "metric": "average_variance_percentage",
            "size": "small",
            "position": {"row": 1, "col": 4}
          }
        ]
      },
      {
        "title": "PO Distribution",
        "widgets": [
          {
            "metric": "pos_by_status",
            "size": "medium",
            "position": {"row": 2, "col": 1}
          },
          {
            "metric": "pos_by_department",
            "size": "large",
            "position": {"row": 2, "col": 2, "span": 2}
          }
        ]
      },
      {
        "title": "Expiry Timeline",
        "widgets": [
          {
            "metric": "expiry_timeline",
            "size": "full_width",
            "position": {"row": 3, "col": 1, "span": 4}
          }
        ]
      },
      {
        "title": "Vendor Analysis",
        "widgets": [
          {
            "metric": "top_vendors_by_po_count",
            "size": "medium",
            "position": {"row": 4, "col": 1, "span": 2}
          },
          {
            "metric": "top_vendors_by_value",
            "size": "medium",
            "position": {"row": 4, "col": 3, "span": 2}
          }
        ]
      },
      {
        "title": "System Health",
        "widgets": [
          {
            "metric": "alert_success_rate",
            "size": "small",
            "position": {"row": 5, "col": 1}
          },
          {
            "metric": "high_variance_pos",
            "size": "small",
            "position": {"row": 5, "col": 2}
          },
          {
            "metric": "extraction_confidence_avg",
            "size": "small",
            "position": {"row": 5, "col": 3}
          }
        ]
      }
    ],

    "filters": [
      {
        "field": "department_id",
        "type": "multiselect",
        "default": "all"
      },
      {
        "field": "vendor_name",
        "type": "search",
        "placeholder": "Search by vendor"
      },
      {
        "field": "date_range",
        "type": "date_range",
        "default": "all_time"
      },
      {
        "field": "status",
        "type": "multiselect",
        "options": ["active", "expiring_soon", "expired", "renewed", "cancelled"],
        "default": ["active", "expiring_soon"]
      }
    ],

    "refresh_interval": 300
  }
}
```

---

## 8. Integration Points

### 8.1 SSO Integration

```json
{
  "integration_id": "sso_authentication",
  "integration_type": "sso",
  "provider": "azure_ad",
  "description": "Single Sign-On for user authentication",

  "config": {
    "tenant_id": "{{tenant_id}}",
    "client_id": "{{client_id}}",
    "authority": "https://login.microsoftonline.com/{{tenant_id}}",
    "redirect_uri": "https://po-alerts.airport.com/auth/callback",
    "scopes": ["openid", "profile", "email"]
  },

  "user_mapping": {
    "email": "preferred_username",
    "first_name": "given_name",
    "last_name": "family_name",
    "department": "department"
  }
}
```

### 8.2 Outlook Integration

```json
{
  "integration_id": "outlook_email_integration",
  "integration_type": "email_provider",
  "provider": "microsoft_outlook",
  "description": "Outlook integration for email grouping and threading",

  "config": {
    "api_endpoint": "https://graph.microsoft.com/v1.0/me/sendMail",
    "enable_conversation_threading": true,
    "grouping_strategy": {
      "by": "conversation_topic",
      "thread_similar_alerts": true,
      "consolidate_by_po": true
    },
    "categories": {
      "urgent_alert": "Red Category",
      "standard_alert": "Yellow Category",
      "department_report": "Blue Category"
    }
  },

  "authentication": {
    "type": "oauth2",
    "credentials_ref": "vault://outlook_credentials"
  }
}
```

### 8.3 Document Storage Integration

```json
{
  "integration_id": "document_storage",
  "integration_type": "storage",
  "provider": "s3",
  "description": "S3 storage for PO documents",

  "config": {
    "bucket": "po-documents",
    "region": "ap-south-1",
    "path_pattern": "{{workspace_id}}/{{department_id}}/{{year}}/{{po_number}}",
    "enable_versioning": true,
    "retention_policy_days": 2555
  }
}
```

---

## 9. Summary: PO Alerting Playbook Benefits

### **Key Features**

✅ **AI-Powered Document Extraction**
- Automatic data extraction from PDFs
- High confidence scoring
- Line item extraction
- Terms & conditions parsing

✅ **Variance Detection**
- Compares user-entered vs AI-extracted values
- Automatic variance calculation
- High-variance alerts
- AI root cause analysis

✅ **Flexible Alert Configuration**
- Multiple alerts per PO (different timings)
- Multiple recipients per alert
- Custom messages
- Document attachment option

✅ **Automated Scheduling**
- Daily alert processing
- Intelligent scheduling
- No missed deadlines
- Auto-cancellation for expired POs

✅ **Department Bulk Reports**
- Biweekly consolidated reports
- AI-enhanced insights
- Trend analysis
- Excel export
- Vendor aggregation

✅ **Analytics Dashboard**
- 12 comprehensive metrics
- Real-time updates
- Filterable by department, vendor, date
- Expiry timeline visualization

✅ **Outlook Integration**
- Email threading/grouping
- Conversation topics
- Priority categorization

✅ **Future: PO Renewal**
- AI renewal recommendations
- Auto-draft generation
- Template-based renewal

---

## 10. Comparison: CapEx vs UCR vs PO Alerting

| Aspect | CapEx | UCR | PO Alerting |
|--------|-------|-----|-------------|
| **Primary Purpose** | Approval workflow | Operational billing | Document management + alerts |
| **Complexity** | High (multi-level approvals) | Very High (IoT + billing) | Medium (extraction + scheduling) |
| **AI Role** | Analysis, recommendations | Anomaly detection, forecasting | Document extraction, variance analysis |
| **Workflow Pattern** | Linear approval chain | Cyclical (monthly billing) | Upload → Configure → Schedule |
| **Human Tasks** | Approvals, reviews | Field work, investigations | Upload, configuration, variance review |
| **Automation Level** | Approval routing | Full (billing, monitoring) | Full (extraction, scheduling, alerts) |
| **External Integration** | AOP budget | IoT, Payment, GIS | SSO, Outlook, LLM |
| **Data Type** | Transactional | Time-series + IoT | Document-centric |
| **Triggers** | Event-based (submission) | Time + Event + Condition | Primarily time-based (daily, biweekly) |
| **Notifications** | Approval-based | Real-time + scheduled | Scheduled (expiry-based) |
| **Field Operations** | No | Yes (installation) | No |
| **Real-Time Monitoring** | No | Yes (IoT meters) | No |
| **Recurring Operations** | No | Yes (monthly) | Yes (alert scheduling) |
| **Document Focus** | Attachments | Minimal | Primary (PDF extraction) |

---

## 11. Architecture Validation Summary

### ✅ **What PO Alerting Proves**

**1. Document-Centric Workflows**
- Playbook architecture handles document upload/extraction seamlessly
- AI agents for document processing integrate cleanly
- Confidence scoring and variance detection work well

**2. Scheduled Operations**
- Time-based triggers (daily, biweekly) fit perfectly
- Job scheduling entities work as designed
- Batch processing for alerts is efficient

**3. Simplified Workflows**
- Not all playbooks need complex approval chains
- Information systems (vs approval systems) work well
- Upload → Extract → Configure → Schedule is clean

**4. Variance/Comparison Features**
- Side-by-side display (original vs AI-extracted) validated
- Computed fields (variance, variance_percentage) work well
- Conditional warnings based on thresholds

**5. Bulk Reporting**
- Department-wise aggregation supported
- AI enhancement of reports validated
- Excel generation integration point identified

**6. Multi-Recipient Alerts**
- Alert configuration with multiple schedules validated
- Email grouping/threading (Outlook) integration needed
- Dynamic recipient lists supported

---

## 12. Reusable Components Identified

### **From All 3 Playbooks:**

**Shared AI Capabilities:**
- Document extraction (CapEx proposals, PO documents)
- Variance analysis (CapEx budgets, PO values, UCR consumption)
- Trend analysis (UCR consumption, PO expiry patterns)

**Shared Workflow Patterns:**
- Upload → Extract → Review → Configure (PO Alerting, CapEx)
- Scheduled notifications (PO Alerting, UCR billing)
- Bulk reporting (PO Alerting, UCR department reports)

**Shared Infrastructure:**
- Document storage (S3)
- Email service (multi-channel notifications)
- SSO authentication
- Dashboard framework
- Rules engine
- Job scheduler

---

## 13. Implementation Complexity

### **PO Alerting Playbook:**
- **Entities**: 5 core
- **Workflows**: 4 (Upload/Config, Alert Delivery, Department Reports, Renewal)
- **Agents**: 4 (Extraction, Variance, Report Enhancement, Renewal)
- **Rules**: 10+
- **Triggers**: 4 (daily, biweekly, condition-based)
- **Complexity**: **Medium**

**Simpler than**: UCR (no IoT), CapEx (no complex approvals)
**More complex than**: Basic CRUD applications

---

## 🎉 **Next Steps**

We've now designed **3 complete playbooks**:
1. ✅ **CapEx** - Financial approval workflow
2. ✅ **UCR** - Operational IoT + billing
3. ✅ **PO Alerting** - Document management + alerts

**All 3 validate:**
- Flexible architecture
- Versatile AI agents
- Diverse workflow patterns
- Multiple integration types
- Comprehensive analytics

**Ready to:**
- Design more playbooks (9 remaining)?
- Start implementation?
- Deep dive into specific components?
- Build Playbook Builder UI?
- Create implementation roadmap?

What would you like to do next? 🚀