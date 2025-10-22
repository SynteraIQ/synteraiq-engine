# Cash Flow Reports from Bank Statements - Playbook Design

## Overview
Automate the generation of cash flow reports in Excel by extracting and categorizing transactions from bank statements. The system handles multiple bank formats, intelligently categorizes transactions, learns from user corrections, and generates comprehensive Excel reports with visualizations.

## Playbook Metadata
```json
{
  "playbook_id": "cashflow_reports",
  "playbook_name": "Cash Flow Reports from Bank Statements",
  "version": "1.0.0",
  "domain": "finance",
  "description": "Automated bank statement processing, transaction categorization, and cash flow report generation",
  "owner_department": "finance",
  "status": "active"
}
```

## 1. Entities

### 1.1 Bank Account
**Purpose**: Represents bank accounts being monitored
```json
{
  "entity_id": "bank_account",
  "schema": {
    "bank_account_id": {"type": "uuid", "required": true, "primary_key": true},
    "account_number": {"type": "string", "required": true, "encrypted": true},
    "account_name": {"type": "string", "required": true},
    "bank_name": {"type": "string", "required": true},
    "bank_code": {"type": "string", "required": false},
    "account_type": {"type": "enum", "values": ["current", "savings", "credit_card", "loan"], "required": true},
    "currency": {"type": "string", "required": true, "default": "INR"},
    "opening_balance": {"type": "decimal", "precision": 15, "scale": 2},
    "current_balance": {"type": "decimal", "precision": 15, "scale": 2},
    "last_statement_date": {"type": "date", "required": false},
    "statement_format": {
      "type": "enum",
      "values": ["pdf_standard", "pdf_icici", "pdf_hdfc", "pdf_sbi", "excel", "csv"],
      "required": false
    },
    "auto_categorization_enabled": {"type": "boolean", "default": true},
    "workspace_id": {"type": "uuid", "required": true},
    "department_id": {"type": "uuid", "required": false},
    "is_active": {"type": "boolean", "default": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["account_number", "workspace_id", "is_active"],
  "validation_rules": {
    "unique_account_per_workspace": {
      "condition": "UNIQUE(workspace_id, account_number, bank_name)"
    }
  }
}
```

### 1.2 Bank Statement
**Purpose**: Uploaded bank statement document
```json
{
  "entity_id": "bank_statement",
  "schema": {
    "bank_statement_id": {"type": "uuid", "required": true, "primary_key": true},
    "bank_account_id": {"type": "uuid", "required": true, "foreign_key": "bank_account.bank_account_id"},
    "statement_period_start": {"type": "date", "required": true},
    "statement_period_end": {"type": "date", "required": true},
    "statement_file_path": {"type": "string", "required": true},
    "statement_file_type": {"type": "enum", "values": ["pdf", "excel", "csv"], "required": true},
    "statement_file_size_bytes": {"type": "integer", "required": true},
    "uploaded_by_user_id": {"type": "uuid", "required": true},
    "uploaded_at": {"type": "datetime", "required": true},
    "processing_status": {
      "type": "enum",
      "values": ["uploaded", "parsing", "parsed", "categorizing", "categorized", "reviewing", "approved", "failed"],
      "default": "uploaded"
    },
    "opening_balance": {"type": "decimal", "precision": 15, "scale": 2},
    "closing_balance": {"type": "decimal", "precision": 15, "scale": 2},
    "total_credits": {"type": "decimal", "precision": 15, "scale": 2},
    "total_debits": {"type": "decimal", "precision": 15, "scale": 2},
    "total_transactions_count": {"type": "integer", "default": 0},
    "extraction_confidence": {"type": "float", "min": 0, "max": 1},
    "balance_verified": {"type": "boolean", "default": false},
    "discrepancy_amount": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "reviewed_by_user_id": {"type": "uuid", "required": false},
    "reviewed_at": {"type": "datetime", "required": false},
    "error_message": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["bank_account_id", "statement_period_start", "processing_status", "workspace_id"],
  "validation_rules": {
    "no_overlapping_periods": {
      "condition": "NOT EXISTS (SELECT 1 FROM bank_statement WHERE bank_account_id = NEW.bank_account_id AND statement_period_start <= NEW.statement_period_end AND statement_period_end >= NEW.statement_period_start AND bank_statement_id != NEW.bank_statement_id)"
    },
    "period_end_after_start": {
      "condition": "statement_period_end >= statement_period_start"
    }
  }
}
```

### 1.3 Transaction
**Purpose**: Individual bank transaction extracted from statement
```json
{
  "entity_id": "transaction",
  "schema": {
    "transaction_id": {"type": "uuid", "required": true, "primary_key": true},
    "bank_statement_id": {"type": "uuid", "required": true, "foreign_key": "bank_statement.bank_statement_id"},
    "bank_account_id": {"type": "uuid", "required": true, "foreign_key": "bank_account.bank_account_id"},
    "transaction_date": {"type": "date", "required": true},
    "value_date": {"type": "date", "required": false},
    "description": {"type": "text", "required": true},
    "reference_number": {"type": "string", "required": false},
    "cheque_number": {"type": "string", "required": false},
    "transaction_type": {"type": "enum", "values": ["debit", "credit"], "required": true},
    "amount": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "balance_after_transaction": {"type": "decimal", "precision": 15, "scale": 2, "required": false},
    "category_id": {"type": "uuid", "required": false, "foreign_key": "transaction_category.category_id"},
    "subcategory": {"type": "string", "required": false},
    "categorization_method": {
      "type": "enum",
      "values": ["ai_auto", "rule_based", "manual", "learning"],
      "required": false
    },
    "categorization_confidence": {"type": "float", "min": 0, "max": 1},
    "merchant_name": {"type": "string", "required": false},
    "is_recurring": {"type": "boolean", "default": false},
    "recurrence_pattern": {"type": "string", "required": false},
    "is_anomaly": {"type": "boolean", "default": false},
    "anomaly_reason": {"type": "text", "required": false},
    "tags": {"type": "array", "items": {"type": "string"}},
    "notes": {"type": "text", "required": false},
    "manually_reviewed": {"type": "boolean", "default": false},
    "reviewed_by_user_id": {"type": "uuid", "required": false},
    "reviewed_at": {"type": "datetime", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["bank_statement_id", "bank_account_id", "transaction_date", "category_id", "is_anomaly"],
  "validation_rules": {
    "amount_positive": {
      "condition": "amount > 0"
    }
  }
}
```

### 1.4 Transaction Category
**Purpose**: Category master for classifying transactions
```json
{
  "entity_id": "transaction_category",
  "schema": {
    "category_id": {"type": "uuid", "required": true, "primary_key": true},
    "category_name": {"type": "string", "required": true},
    "category_type": {"type": "enum", "values": ["income", "expense", "transfer", "investment", "loan", "tax"], "required": true},
    "parent_category_id": {"type": "uuid", "required": false, "foreign_key": "transaction_category.category_id"},
    "color_code": {"type": "string", "required": false},
    "icon": {"type": "string", "required": false},
    "is_system_category": {"type": "boolean", "default": false},
    "workspace_id": {"type": "uuid", "required": false},
    "is_active": {"type": "boolean", "default": true},
    "display_order": {"type": "integer", "default": 0},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["category_type", "workspace_id", "is_active"],
  "predefined_categories": [
    {"name": "Salary & Wages", "type": "income"},
    {"name": "Interest Income", "type": "income"},
    {"name": "Refunds", "type": "income"},
    {"name": "Other Income", "type": "income"},
    {"name": "Office Rent", "type": "expense"},
    {"name": "Utilities", "type": "expense"},
    {"name": "Salaries & Benefits", "type": "expense"},
    {"name": "Professional Fees", "type": "expense"},
    {"name": "Travel & Conveyance", "type": "expense"},
    {"name": "Office Supplies", "type": "expense"},
    {"name": "Marketing & Advertising", "type": "expense"},
    {"name": "Insurance", "type": "expense"},
    {"name": "Bank Charges", "type": "expense"},
    {"name": "Taxes & Compliance", "type": "tax"},
    {"name": "Inter-account Transfer", "type": "transfer"},
    {"name": "Loan Repayment", "type": "loan"},
    {"name": "Loan Disbursement", "type": "loan"},
    {"name": "Fixed Deposit", "type": "investment"},
    {"name": "Equity Investment", "type": "investment"}
  ]
}
```

### 1.5 Categorization Rule
**Purpose**: Rules for automatic transaction categorization
```json
{
  "entity_id": "categorization_rule",
  "schema": {
    "rule_id": {"type": "uuid", "required": true, "primary_key": true},
    "rule_name": {"type": "string", "required": true},
    "category_id": {"type": "uuid", "required": true, "foreign_key": "transaction_category.category_id"},
    "rule_type": {"type": "enum", "values": ["keyword", "regex", "amount_range", "merchant", "reference", "composite"], "required": true},
    "pattern": {"type": "string", "required": true},
    "transaction_type_filter": {"type": "enum", "values": ["debit", "credit", "both"], "default": "both"},
    "amount_min": {"type": "decimal", "precision": 15, "scale": 2, "required": false},
    "amount_max": {"type": "decimal", "precision": 15, "scale": 2, "required": false},
    "priority": {"type": "integer", "default": 100},
    "is_case_sensitive": {"type": "boolean", "default": false},
    "workspace_id": {"type": "uuid", "required": false},
    "created_by_user_id": {"type": "uuid", "required": true},
    "usage_count": {"type": "integer", "default": 0},
    "accuracy_score": {"type": "float", "min": 0, "max": 1, "default": 1.0},
    "is_active": {"type": "boolean", "default": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["category_id", "rule_type", "workspace_id", "is_active", "priority"],
  "predefined_rules": [
    {"name": "Salary Credits", "category": "Salary & Wages", "type": "keyword", "pattern": "salary|payroll|wages", "transaction_type": "credit"},
    {"name": "ATM Withdrawals", "category": "Cash Withdrawal", "type": "keyword", "pattern": "ATM|Cash Withdrawal", "transaction_type": "debit"},
    {"name": "NEFT/RTGS Transfer", "category": "Inter-account Transfer", "type": "keyword", "pattern": "NEFT|RTGS|IMPS", "transaction_type": "both"},
    {"name": "GST Payments", "category": "Taxes & Compliance", "type": "keyword", "pattern": "GST|GSTN", "transaction_type": "debit"},
    {"name": "Bank Charges", "category": "Bank Charges", "type": "keyword", "pattern": "service charge|SMS charge|chq return|minimum balance", "transaction_type": "debit"}
  ]
}
```

### 1.6 Cash Flow Report
**Purpose**: Generated Excel cash flow report
```json
{
  "entity_id": "cashflow_report",
  "schema": {
    "report_id": {"type": "uuid", "required": true, "primary_key": true},
    "report_name": {"type": "string", "required": true},
    "report_type": {
      "type": "enum",
      "values": ["single_account", "multi_account", "consolidated", "comparative"],
      "required": true
    },
    "report_period_start": {"type": "date", "required": true},
    "report_period_end": {"type": "date", "required": true},
    "bank_account_ids": {"type": "array", "items": {"type": "uuid"}, "required": true},
    "report_template_id": {"type": "uuid", "required": false, "foreign_key": "report_template.template_id"},
    "excel_file_path": {"type": "string", "required": false},
    "excel_file_size_bytes": {"type": "integer", "required": false},
    "generation_status": {
      "type": "enum",
      "values": ["queued", "generating", "completed", "failed"],
      "default": "queued"
    },
    "total_income": {"type": "decimal", "precision": 15, "scale": 2},
    "total_expenses": {"type": "decimal", "precision": 15, "scale": 2},
    "net_cashflow": {"type": "decimal", "precision": 15, "scale": 2},
    "opening_balance_total": {"type": "decimal", "precision": 15, "scale": 2},
    "closing_balance_total": {"type": "decimal", "precision": 15, "scale": 2},
    "category_breakdown": {
      "type": "json",
      "schema": {
        "category_name": "string",
        "amount": "decimal",
        "percentage": "float"
      }
    },
    "insights": {"type": "array", "items": {"type": "string"}},
    "generated_by_user_id": {"type": "uuid", "required": true},
    "generated_at": {"type": "datetime", "required": false},
    "shared_with_users": {"type": "array", "items": {"type": "uuid"}},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["report_period_start", "generation_status", "workspace_id"]
}
```

### 1.7 Report Template
**Purpose**: Excel report templates with customizable formats
```json
{
  "entity_id": "report_template",
  "schema": {
    "template_id": {"type": "uuid", "required": true, "primary_key": true},
    "template_name": {"type": "string", "required": true},
    "description": {"type": "text", "required": false},
    "template_type": {"type": "enum", "values": ["basic", "detailed", "summary", "comparative", "custom"]},
    "include_sections": {
      "type": "json",
      "schema": {
        "summary_sheet": "boolean",
        "transaction_details": "boolean",
        "category_breakdown": "boolean",
        "monthly_trend": "boolean",
        "charts": "boolean",
        "pivot_tables": "boolean"
      }
    },
    "chart_types": {"type": "array", "items": {"type": "string"}},
    "grouping_level": {"type": "enum", "values": ["daily", "weekly", "monthly"], "default": "monthly"},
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

### 1.8 Monthly Summary
**Purpose**: Pre-aggregated monthly cash flow data
```json
{
  "entity_id": "monthly_summary",
  "schema": {
    "summary_id": {"type": "uuid", "required": true, "primary_key": true},
    "bank_account_id": {"type": "uuid", "required": true, "foreign_key": "bank_account.bank_account_id"},
    "month": {"type": "integer", "required": true, "min": 1, "max": 12},
    "year": {"type": "integer", "required": true},
    "opening_balance": {"type": "decimal", "precision": 15, "scale": 2},
    "closing_balance": {"type": "decimal", "precision": 15, "scale": 2},
    "total_income": {"type": "decimal", "precision": 15, "scale": 2},
    "total_expenses": {"type": "decimal", "precision": 15, "scale": 2},
    "net_cashflow": {"type": "decimal", "precision": 15, "scale": 2},
    "transaction_count": {"type": "integer", "default": 0},
    "category_totals": {
      "type": "json",
      "schema": {
        "category_id": "uuid",
        "category_name": "string",
        "total_amount": "decimal"
      }
    },
    "top_expenses": {"type": "json"},
    "recurring_transactions_count": {"type": "integer", "default": 0},
    "anomalies_count": {"type": "integer", "default": 0},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["bank_account_id", "year", "month", "workspace_id"],
  "validation_rules": {
    "unique_month_per_account": {
      "condition": "UNIQUE(bank_account_id, year, month)"
    }
  }
}
```

## 2. Workflows

### 2.1 Main Workflow: Statement Processing and Report Generation
```json
{
  "workflow_id": "statement_processing_workflow",
  "workflow_name": "Bank Statement Processing and Cash Flow Report Generation",
  "trigger_entity": "bank_statement",
  "trigger_event": "create",
  "steps": [
    {
      "step_id": "upload_statement",
      "step_name": "Upload Bank Statement",
      "task_type": "human",
      "description": "User uploads bank statement file",
      "form_fields": [
        {"field": "bank_account_id", "type": "select", "required": true},
        {"field": "statement_file", "type": "file_upload", "required": true, "accepted_formats": ["pdf", "xlsx", "csv"]},
        {"field": "statement_period_start", "type": "date", "required": true},
        {"field": "statement_period_end", "type": "date", "required": true}
      ],
      "actions": [
        "upload_to_s3",
        "create_bank_statement_record",
        "set_status_to_uploaded"
      ],
      "next_step": "parse_statement"
    },
    {
      "step_id": "parse_statement",
      "step_name": "AI Parse Bank Statement",
      "task_type": "ai",
      "agent": "statement_parser_agent",
      "description": "Extract transactions from bank statement",
      "input": {
        "file_path": "{{bank_statement.statement_file_path}}",
        "file_type": "{{bank_statement.statement_file_type}}",
        "bank_name": "{{bank_account.bank_name}}",
        "account_number": "{{bank_account.account_number}}"
      },
      "output_schema": {
        "transactions": {
          "type": "array",
          "items": {
            "transaction_date": "date",
            "description": "string",
            "reference_number": "string",
            "cheque_number": "string",
            "transaction_type": "enum",
            "amount": "decimal",
            "balance": "decimal"
          }
        },
        "opening_balance": "decimal",
        "closing_balance": "decimal",
        "extraction_confidence": "float"
      },
      "actions": [
        "create_transaction_records",
        "update_bank_statement_totals",
        "set_status_to_parsed"
      ],
      "error_handling": {
        "low_confidence": {
          "threshold": 0.7,
          "action": "flag_for_manual_review"
        }
      },
      "next_step": "verify_balance"
    },
    {
      "step_id": "verify_balance",
      "step_name": "Verify Opening/Closing Balance",
      "task_type": "system",
      "description": "Verify mathematical consistency of transactions",
      "validation": {
        "formula": "opening_balance + sum(credits) - sum(debits) == closing_balance",
        "tolerance": 0.01
      },
      "actions": [
        "calculate_discrepancy",
        "update_balance_verified_flag"
      ],
      "next_step_condition": {
        "if_balanced": "categorize_transactions",
        "if_discrepancy": "flag_discrepancy_and_continue"
      }
    },
    {
      "step_id": "categorize_transactions",
      "step_name": "AI Categorize Transactions",
      "task_type": "ai",
      "agent": "transaction_categorizer_agent",
      "description": "Automatically categorize transactions using rules and AI",
      "processing_mode": "batch",
      "batch_size": 100,
      "input": {
        "transactions": "{{transactions}}",
        "categorization_rules": "{{active_categorization_rules}}",
        "historical_patterns": "{{past_categorizations}}"
      },
      "output_schema": {
        "transaction_id": "uuid",
        "category_id": "uuid",
        "subcategory": "string",
        "confidence": "float",
        "method": "enum",
        "merchant_name": "string"
      },
      "actions": [
        "update_transaction_categories",
        "update_categorization_confidence",
        "set_status_to_categorized"
      ],
      "next_step": "detect_anomalies"
    },
    {
      "step_id": "detect_anomalies",
      "step_name": "Detect Transaction Anomalies",
      "task_type": "ai",
      "agent": "anomaly_detector_agent",
      "description": "Identify unusual transactions",
      "input": {
        "transactions": "{{transactions}}",
        "historical_data": "{{past_6_months_transactions}}",
        "account_patterns": "{{account_spending_patterns}}"
      },
      "output_schema": {
        "anomalies": {
          "type": "array",
          "items": {
            "transaction_id": "uuid",
            "anomaly_type": "enum",
            "reason": "string",
            "severity": "enum"
          }
        }
      },
      "actions": [
        "flag_anomalous_transactions",
        "create_anomaly_alerts_if_high_severity"
      ],
      "next_step": "detect_recurring"
    },
    {
      "step_id": "detect_recurring",
      "step_name": "Detect Recurring Transactions",
      "task_type": "system",
      "description": "Identify recurring payments and income",
      "pattern_detection": {
        "monthly_threshold": 3,
        "amount_variance_percentage": 5,
        "date_variance_days": 5
      },
      "actions": [
        "mark_recurring_transactions",
        "store_recurrence_patterns"
      ],
      "next_step": "review_categorization"
    },
    {
      "step_id": "review_categorization",
      "step_name": "Review and Correct Categories",
      "task_type": "human",
      "description": "User reviews AI categorization and makes corrections",
      "optional": true,
      "ui_view": "transaction_grid",
      "filters": ["uncategorized", "low_confidence", "anomalies"],
      "bulk_actions": ["bulk_categorize", "bulk_tag"],
      "form_fields": [
        {"field": "category_id", "type": "select", "per_transaction": true},
        {"field": "subcategory", "type": "text", "per_transaction": true},
        {"field": "tags", "type": "multi_select", "per_transaction": true},
        {"field": "notes", "type": "textarea", "per_transaction": true}
      ],
      "actions": [
        "update_transaction_categories",
        "mark_as_manually_reviewed",
        "learn_from_corrections",
        "set_status_to_reviewed"
      ],
      "timeout": {"duration": 24, "unit": "hours", "on_timeout": "auto_approve_high_confidence"},
      "next_step": "update_monthly_summary"
    },
    {
      "step_id": "update_monthly_summary",
      "step_name": "Update Monthly Summary",
      "task_type": "system",
      "description": "Aggregate data into monthly summary",
      "actions": [
        "calculate_monthly_totals",
        "calculate_category_breakdown",
        "identify_top_expenses",
        "upsert_monthly_summary_record"
      ],
      "next_step": "generate_report"
    },
    {
      "step_id": "generate_report",
      "step_name": "Generate Cash Flow Report",
      "task_type": "ai",
      "agent": "report_generator_agent",
      "description": "Generate Excel report with insights",
      "input": {
        "bank_account_id": "{{bank_account.bank_account_id}}",
        "period_start": "{{bank_statement.statement_period_start}}",
        "period_end": "{{bank_statement.statement_period_end}}",
        "transactions": "{{transactions}}",
        "monthly_summary": "{{monthly_summary}}",
        "template_id": "{{user_selected_template_id}}"
      },
      "output_schema": {
        "excel_file_path": "string",
        "insights": "array",
        "key_metrics": "object"
      },
      "actions": [
        "create_excel_workbook",
        "add_summary_sheet",
        "add_transaction_details_sheet",
        "add_category_breakdown_sheet",
        "add_trend_analysis_sheet",
        "generate_charts",
        "create_pivot_tables",
        "upload_to_s3",
        "create_cashflow_report_record",
        "set_status_to_completed"
      ],
      "next_step": "distribute_report"
    },
    {
      "step_id": "distribute_report",
      "step_name": "Distribute Report",
      "task_type": "system",
      "description": "Send report to stakeholders",
      "actions": [
        "send_email_with_attachment",
        "create_in_app_notification",
        "log_distribution"
      ],
      "next_step": "update_learning_model"
    },
    {
      "step_id": "update_learning_model",
      "step_name": "Update ML Learning Model",
      "task_type": "system",
      "description": "Improve categorization model with feedback",
      "actions": [
        "collect_user_corrections",
        "update_categorization_rule_accuracy",
        "retrain_categorization_model_if_threshold_met"
      ],
      "next_step": null
    }
  ]
}
```

### 2.2 Workflow: Scheduled Monthly Report Generation
```json
{
  "workflow_id": "scheduled_monthly_report_workflow",
  "workflow_name": "Scheduled Monthly Cash Flow Report",
  "trigger_type": "scheduled",
  "schedule": "0 9 1 * *",
  "description": "Auto-generate monthly reports on 1st of each month",
  "steps": [
    {
      "step_id": "identify_accounts",
      "step_name": "Identify Accounts for Reporting",
      "task_type": "system",
      "description": "Find all active bank accounts with statements for previous month",
      "query": "bank_accounts WHERE is_active=true AND has_statement_for_previous_month=true",
      "next_step": "generate_reports"
    },
    {
      "step_id": "generate_reports",
      "step_name": "Generate Reports for All Accounts",
      "task_type": "system",
      "description": "Trigger report generation for each account",
      "parallel_execution": true,
      "actions": [
        "create_report_generation_jobs",
        "invoke_report_generator_agent"
      ],
      "next_step": "consolidate_reports"
    },
    {
      "step_id": "consolidate_reports",
      "step_name": "Create Consolidated Report",
      "task_type": "system",
      "description": "Combine all account reports into consolidated view",
      "actions": [
        "aggregate_across_accounts",
        "create_consolidated_excel",
        "generate_executive_summary"
      ],
      "next_step": "send_to_management"
    },
    {
      "step_id": "send_to_management",
      "step_name": "Send to Management",
      "task_type": "system",
      "description": "Email consolidated report to finance team",
      "recipients": ["{{finance_manager}}", "{{cfo}}"],
      "next_step": null
    }
  ]
}
```

### 2.3 Workflow: Email-Based Statement Upload
```json
{
  "workflow_id": "email_statement_upload_workflow",
  "workflow_name": "Process Bank Statement from Email",
  "trigger_type": "event",
  "trigger_source": "email_monitoring",
  "description": "Automatically process bank statements received via email",
  "steps": [
    {
      "step_id": "receive_email",
      "step_name": "Receive Email with Statement",
      "task_type": "system",
      "description": "Monitor inbox for emails with bank statements",
      "email_filters": {
        "from_domains": ["icicibank.com", "hdfcbank.com", "sbi.co.in"],
        "subject_contains": ["statement", "account statement"],
        "has_attachments": true
      },
      "next_step": "extract_attachment"
    },
    {
      "step_id": "extract_attachment",
      "step_name": "Extract Statement from Email",
      "task_type": "system",
      "description": "Download PDF/Excel attachment",
      "actions": [
        "download_attachments",
        "identify_bank_from_sender",
        "match_to_bank_account"
      ],
      "next_step": "auto_create_statement"
    },
    {
      "step_id": "auto_create_statement",
      "step_name": "Auto-Create Statement Record",
      "task_type": "system",
      "description": "Create bank_statement record and trigger processing",
      "actions": [
        "create_bank_statement_record",
        "trigger_statement_processing_workflow"
      ],
      "next_step": null
    }
  ]
}
```

### 2.4 Workflow: Learning from User Corrections
```json
{
  "workflow_id": "learning_workflow",
  "workflow_name": "Learn from User Categorization Corrections",
  "trigger_type": "event",
  "trigger_event": "transaction_category_updated_manually",
  "steps": [
    {
      "step_id": "capture_correction",
      "step_name": "Capture User Correction",
      "task_type": "system",
      "description": "Record what AI suggested vs what user selected",
      "actions": [
        "log_correction_event",
        "extract_transaction_features"
      ],
      "next_step": "analyze_pattern"
    },
    {
      "step_id": "analyze_pattern",
      "step_name": "Analyze Correction Pattern",
      "task_type": "ai",
      "agent": "learning_analyzer_agent",
      "description": "Identify if this correction represents a learnable pattern",
      "input": {
        "transaction": "{{corrected_transaction}}",
        "old_category": "{{ai_suggested_category}}",
        "new_category": "{{user_selected_category}}",
        "similar_past_transactions": "{{similar_transactions}}"
      },
      "output_schema": {
        "is_learnable_pattern": "boolean",
        "suggested_rule": "object",
        "confidence": "float"
      },
      "next_step_condition": {
        "if_learnable": "create_or_update_rule",
        "else": "log_and_close"
      }
    },
    {
      "step_id": "create_or_update_rule",
      "step_name": "Create or Update Categorization Rule",
      "task_type": "system",
      "description": "Add new rule or increase priority of existing rule",
      "actions": [
        "check_existing_rule",
        "create_new_rule_or_update_priority",
        "update_rule_accuracy_score"
      ],
      "next_step": "apply_to_similar"
    },
    {
      "step_id": "apply_to_similar",
      "step_name": "Apply to Similar Uncategorized Transactions",
      "task_type": "system",
      "description": "Retroactively apply learned rule to similar transactions",
      "query": "transactions WHERE category_id IS NULL AND matches_new_rule=true",
      "actions": [
        "bulk_update_categories",
        "notify_user_of_auto_categorizations"
      ],
      "next_step": null
    }
  ]
}
```

## 3. Rules

### 3.1 Balance Verification Rules
```json
{
  "rule_set_id": "balance_verification_rules",
  "rules": [
    {
      "rule_id": "verify_mathematical_balance",
      "description": "Opening balance + credits - debits must equal closing balance",
      "formula": "opening_balance + SUM(credits) - SUM(debits) = closing_balance",
      "tolerance": 0.01,
      "severity": "high",
      "actions": [
        {"action": "flag_discrepancy", "if": "difference > tolerance"}
      ]
    },
    {
      "rule_id": "verify_sequential_balances",
      "description": "Balance after each transaction should match next transaction's opening",
      "validation": "transaction[i].balance_after == transaction[i+1].implied_opening_balance",
      "tolerance": 0.01,
      "severity": "medium"
    }
  ]
}
```

### 3.2 Anomaly Detection Rules
```json
{
  "rule_set_id": "anomaly_detection_rules",
  "rules": [
    {
      "rule_id": "large_transaction_threshold",
      "description": "Flag transactions 3x larger than average monthly spending",
      "conditions": [
        {"field": "amount", "operator": ">", "value": "{{account_monthly_avg}} * 3"}
      ],
      "anomaly_type": "unusually_large",
      "severity": "high",
      "actions": [
        {"action": "flag_as_anomaly"},
        {"action": "send_alert", "if": "amount > 100000"}
      ]
    },
    {
      "rule_id": "duplicate_transaction_detection",
      "description": "Detect potential duplicate transactions",
      "conditions": [
        {"field": "amount", "operator": "==", "value": "{{other_transaction.amount}}"},
        {"field": "transaction_date", "operator": "within_days", "value": 2},
        {"field": "description", "operator": "similarity >", "value": 0.9}
      ],
      "anomaly_type": "potential_duplicate",
      "severity": "medium"
    },
    {
      "rule_id": "off_pattern_spending",
      "description": "Transaction in unusual category for this account",
      "conditions": [
        {"field": "category_id", "operator": "not_in", "value": "{{account_frequent_categories}}"},
        {"field": "amount", "operator": ">", "value": 10000}
      ],
      "anomaly_type": "unusual_category",
      "severity": "low"
    },
    {
      "rule_id": "weekend_large_transaction",
      "description": "Large transaction on weekend (potentially fraudulent)",
      "conditions": [
        {"field": "transaction_date", "operator": "is_weekend"},
        {"field": "amount", "operator": ">", "value": 50000}
      ],
      "anomaly_type": "unusual_timing",
      "severity": "medium"
    }
  ]
}
```

### 3.3 Auto-Categorization Priority Rules
```json
{
  "rule_set_id": "categorization_priority_rules",
  "description": "Order of precedence for categorization methods",
  "priority_order": [
    {
      "method": "manual_override",
      "priority": 1,
      "description": "User's manual categorization takes highest precedence"
    },
    {
      "method": "learned_rules",
      "priority": 2,
      "description": "Rules learned from user corrections"
    },
    {
      "method": "custom_workspace_rules",
      "priority": 3,
      "description": "Workspace-specific categorization rules"
    },
    {
      "method": "merchant_matching",
      "priority": 4,
      "description": "Match based on merchant name"
    },
    {
      "method": "reference_number_pattern",
      "priority": 5,
      "description": "Pattern matching on reference numbers"
    },
    {
      "method": "system_rules",
      "priority": 6,
      "description": "Pre-defined system categorization rules"
    },
    {
      "method": "ai_prediction",
      "priority": 7,
      "description": "AI model prediction"
    }
  ]
}
```

### 3.4 Report Distribution Rules
```json
{
  "rule_set_id": "report_distribution_rules",
  "rules": [
    {
      "rule_id": "auto_send_monthly_to_manager",
      "description": "Automatically send monthly consolidated report to finance manager",
      "conditions": [
        {"field": "report_type", "operator": "==", "value": "consolidated"},
        {"field": "report_period_end", "operator": "is_month_end"}
      ],
      "actions": [
        {"action": "send_email", "recipient": "{{finance_manager}}"}
      ]
    },
    {
      "rule_id": "alert_negative_cashflow",
      "description": "Alert CFO if net cash flow is negative",
      "conditions": [
        {"field": "net_cashflow", "operator": "<", "value": 0}
      ],
      "actions": [
        {"action": "send_alert_email", "recipient": "{{cfo}}"},
        {"action": "create_high_priority_notification"}
      ]
    }
  ]
}
```

## 4. AI Agents

### 4.1 Statement Parser Agent
```json
{
  "agent_id": "statement_parser_agent",
  "agent_name": "Bank Statement Parser",
  "description": "Extract transactions from bank statements in various formats (PDF, Excel, CSV)",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at extracting structured transaction data from bank statements. You handle multiple bank formats (ICICI, HDFC, SBI, Axis, etc.) and file types (PDF, Excel, CSV). Your task is to:\n1. Identify the bank and account from the statement\n2. Extract opening and closing balances\n3. Parse each transaction with date, description, type (debit/credit), amount, and balance\n4. Handle various date formats, number formats (with commas, currency symbols)\n5. Preserve reference numbers, cheque numbers when available\n6. Provide confidence score for extraction quality\n\nFor PDF statements, use OCR carefully and validate extracted numbers. For Excel/CSV, handle different column arrangements.",
  "tools": [
    "pdf_text_extractor",
    "table_detector",
    "date_parser",
    "amount_parser",
    "balance_calculator"
  ],
  "input_schema": {
    "file_path": "string",
    "file_type": "enum",
    "bank_name": "string",
    "account_number": "string"
  },
  "output_schema": {
    "transactions": {
      "type": "array",
      "items": {
        "transaction_date": "date",
        "value_date": "date",
        "description": "string",
        "reference_number": "string",
        "cheque_number": "string",
        "transaction_type": {"type": "enum", "values": ["debit", "credit"]},
        "amount": "decimal",
        "balance_after_transaction": "decimal"
      }
    },
    "opening_balance": "decimal",
    "closing_balance": "decimal",
    "statement_period_start": "date",
    "statement_period_end": "date",
    "extraction_confidence": {"type": "float", "min": 0, "max": 1},
    "warnings": "array"
  },
  "temperature": 0.1,
  "max_tokens": 8000
}
```

### 4.2 Transaction Categorizer Agent
```json
{
  "agent_id": "transaction_categorizer_agent",
  "agent_name": "Transaction Categorizer",
  "description": "Intelligently categorize transactions using rules, patterns, and ML",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at categorizing bank transactions. You analyze transaction descriptions, amounts, merchant names, and patterns to assign accurate categories. Use:\n1. Predefined categorization rules (highest priority if matched)\n2. Merchant name recognition\n3. Keywords in description (salary, rent, GST, etc.)\n4. Amount patterns (recurring amounts likely same category)\n5. Historical patterns for this account\n\nProvide category, subcategory, confidence score, and extracted merchant name. For ambiguous cases, prefer the most common category based on historical data.",
  "tools": [
    "rule_matcher",
    "merchant_database_lookup",
    "keyword_extractor",
    "pattern_matcher"
  ],
  "input_schema": {
    "transactions": "array",
    "categorization_rules": "array",
    "historical_patterns": "array"
  },
  "output_schema": {
    "categorized_transactions": {
      "type": "array",
      "items": {
        "transaction_id": "uuid",
        "category_id": "uuid",
        "category_name": "string",
        "subcategory": "string",
        "confidence": {"type": "float", "min": 0, "max": 1},
        "method": {"type": "enum", "values": ["rule_based", "merchant_match", "keyword", "pattern", "ai_prediction"]},
        "merchant_name": "string"
      }
    }
  },
  "temperature": 0.2,
  "max_tokens": 4000,
  "batch_processing": true
}
```

### 4.3 Anomaly Detector Agent
```json
{
  "agent_id": "anomaly_detector_agent",
  "agent_name": "Transaction Anomaly Detector",
  "description": "Detect unusual transactions that deviate from normal patterns",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at detecting anomalies in bank transactions. Analyze transactions against historical patterns to identify:\n1. Unusually large transactions (3x+ normal)\n2. Transactions in unusual categories\n3. Potential duplicates\n4. Unusual timing (weekend, late night for certain transaction types)\n5. Sudden spikes in spending\n6. Fraudulent patterns\n\nFor each anomaly, provide type, reason, and severity (low/medium/high).",
  "tools": [
    "statistical_analyzer",
    "pattern_deviation_detector",
    "duplicate_detector",
    "time_series_analyzer"
  ],
  "input_schema": {
    "transactions": "array",
    "historical_data": "array",
    "account_patterns": "object"
  },
  "output_schema": {
    "anomalies": {
      "type": "array",
      "items": {
        "transaction_id": "uuid",
        "anomaly_type": {"type": "enum", "values": ["unusually_large", "unusual_category", "potential_duplicate", "unusual_timing", "spending_spike"]},
        "reason": "string",
        "severity": {"type": "enum", "values": ["low", "medium", "high"]},
        "confidence": "float"
      }
    },
    "overall_risk_score": {"type": "float", "min": 0, "max": 1}
  },
  "temperature": 0.3,
  "max_tokens": 3000
}
```

### 4.4 Report Generator Agent
```json
{
  "agent_id": "report_generator_agent",
  "agent_name": "Cash Flow Report Generator",
  "description": "Generate comprehensive Excel cash flow reports with insights",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert financial analyst creating cash flow reports. Your task is to:\n1. Generate comprehensive Excel reports with multiple sheets (summary, details, trends)\n2. Create meaningful visualizations (pie charts for category breakdown, line charts for trends)\n3. Provide actionable insights based on cash flow patterns\n4. Highlight key metrics (net cash flow, burn rate, runway)\n5. Compare current period to previous periods\n6. Identify areas of concern and opportunities\n\nUse professional formatting, clear labeling, and executive-friendly language.",
  "tools": [
    "excel_generator",
    "chart_creator",
    "pivot_table_generator",
    "insight_analyzer",
    "trend_calculator"
  ],
  "input_schema": {
    "bank_account_id": "uuid",
    "period_start": "date",
    "period_end": "date",
    "transactions": "array",
    "monthly_summary": "object",
    "template_id": "uuid"
  },
  "output_schema": {
    "excel_file_path": "string",
    "sheets_generated": "array",
    "charts_generated": "array",
    "insights": {
      "type": "array",
      "items": "string"
    },
    "key_metrics": {
      "total_income": "decimal",
      "total_expenses": "decimal",
      "net_cashflow": "decimal",
      "burn_rate_monthly": "decimal",
      "runway_months": "float",
      "top_expense_category": "string"
    }
  },
  "temperature": 0.4,
  "max_tokens": 2000
}
```

### 4.5 Learning Analyzer Agent
```json
{
  "agent_id": "learning_analyzer_agent",
  "agent_name": "Categorization Learning Analyzer",
  "description": "Analyze user corrections to improve categorization rules",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at pattern recognition in transaction categorization. When a user corrects an AI-suggested category, analyze if this represents a learnable pattern. Look for:\n1. Consistent keywords in description\n2. Merchant name patterns\n3. Amount ranges\n4. Reference number patterns\n5. Timing patterns\n\nIf learnable, suggest a new categorization rule with appropriate pattern, priority, and confidence. Avoid creating rules for one-off corrections.",
  "tools": [
    "pattern_extractor",
    "rule_synthesizer",
    "confidence_calculator"
  ],
  "input_schema": {
    "transaction": "object",
    "old_category": "string",
    "new_category": "string",
    "similar_past_transactions": "array"
  },
  "output_schema": {
    "is_learnable_pattern": "boolean",
    "suggested_rule": {
      "rule_name": "string",
      "rule_type": "enum",
      "pattern": "string",
      "category_id": "uuid",
      "priority": "integer"
    },
    "confidence": {"type": "float", "min": 0, "max": 1},
    "reasoning": "string"
  },
  "temperature": 0.3,
  "max_tokens": 1000
}
```

## 5. Triggers

### 5.1 Statement Upload Trigger
```json
{
  "trigger_id": "statement_upload_trigger",
  "trigger_name": "Bank Statement Uploaded",
  "trigger_type": "event",
  "event_source": "bank_statement",
  "event_type": "create",
  "actions": [
    {"action": "start_workflow", "workflow_id": "statement_processing_workflow"}
  ]
}
```

### 5.2 Monthly Report Generation Trigger
```json
{
  "trigger_id": "monthly_report_trigger",
  "trigger_name": "Monthly Report Generation",
  "trigger_type": "time_based",
  "schedule": "0 9 1 * *",
  "description": "Generate reports on 1st of every month at 9 AM",
  "actions": [
    {"action": "start_workflow", "workflow_id": "scheduled_monthly_report_workflow"}
  ]
}
```

### 5.3 Email Statement Received Trigger
```json
{
  "trigger_id": "email_statement_trigger",
  "trigger_name": "Bank Statement Email Received",
  "trigger_type": "event",
  "event_source": "email_monitoring",
  "event_type": "new_email",
  "conditions": [
    {"field": "from_domain", "operator": "in", "value": ["icicibank.com", "hdfcbank.com", "sbi.co.in", "axisbank.com"]},
    {"field": "has_attachments", "operator": "==", "value": true},
    {"field": "subject", "operator": "contains", "value": "statement"}
  ],
  "actions": [
    {"action": "start_workflow", "workflow_id": "email_statement_upload_workflow"}
  ]
}
```

### 5.4 User Correction Trigger
```json
{
  "trigger_id": "user_correction_trigger",
  "trigger_name": "User Corrects Category",
  "trigger_type": "event",
  "event_source": "transaction",
  "event_type": "category_updated",
  "conditions": [
    {"field": "updated_by", "operator": "==", "value": "user"},
    {"field": "previous_category", "operator": "!=", "value": "null"}
  ],
  "actions": [
    {"action": "start_workflow", "workflow_id": "learning_workflow"}
  ]
}
```

### 5.5 Large Transaction Alert Trigger
```json
{
  "trigger_id": "large_transaction_alert_trigger",
  "trigger_name": "Large Transaction Detected",
  "trigger_type": "event",
  "event_source": "transaction",
  "event_type": "create",
  "conditions": [
    {"field": "amount", "operator": ">", "value": 100000},
    {"field": "is_anomaly", "operator": "==", "value": true}
  ],
  "actions": [
    {"action": "send_notification", "notification_template": "large_transaction_alert"}
  ]
}
```

## 6. Notifications

### 6.1 Statement Processing Complete
```json
{
  "notification_id": "statement_processed_notification",
  "notification_name": "Bank Statement Processing Complete",
  "trigger_event": "statement_processing_completed",
  "channels": ["email", "in_app"],
  "recipients": ["{{bank_statement.uploaded_by_user_id}}"],
  "template": {
    "subject": "Bank Statement Processed: {{bank_account.account_name}} ({{bank_statement.statement_period_start}} to {{bank_statement.statement_period_end}})",
    "body": "Your bank statement has been successfully processed.\n\n**Summary:**\n- Transactions extracted: {{bank_statement.total_transactions_count}}\n- Opening balance: {{bank_statement.opening_balance}}\n- Closing balance: {{bank_statement.closing_balance}}\n- Total income: {{bank_statement.total_credits}}\n- Total expenses: {{bank_statement.total_debits}}\n- Balance verified: {{bank_statement.balance_verified}}\n\nPlease review categorizations and generate your cash flow report.",
    "cta_button": "Review Transactions",
    "cta_link": "/cashflow/statements/{{bank_statement.bank_statement_id}}"
  }
}
```

### 6.2 Report Ready Notification
```json
{
  "notification_id": "report_ready_notification",
  "notification_name": "Cash Flow Report Ready",
  "trigger_event": "report_generation_completed",
  "channels": ["email", "in_app"],
  "recipients": ["{{cashflow_report.generated_by_user_id}}"],
  "template": {
    "subject": "Cash Flow Report Ready: {{cashflow_report.report_name}}",
    "body": "Your cash flow report has been generated successfully.\n\n**Key Metrics:**\n- Total income: {{cashflow_report.total_income}}\n- Total expenses: {{cashflow_report.total_expenses}}\n- Net cash flow: {{cashflow_report.net_cashflow}}\n- Report period: {{cashflow_report.report_period_start}} to {{cashflow_report.report_period_end}}\n\n**Top Insights:**\n{{#each cashflow_report.insights}}\n- {{this}}\n{{/each}}\n\nDownload your Excel report using the link below.",
    "cta_button": "Download Report",
    "cta_link": "/cashflow/reports/{{cashflow_report.report_id}}/download",
    "attachments": ["{{cashflow_report.excel_file_path}}"]
  }
}
```

### 6.3 Large Transaction Alert
```json
{
  "notification_id": "large_transaction_alert",
  "notification_name": "Large Transaction Alert",
  "trigger_event": "large_transaction_detected",
  "channels": ["email", "in_app", "sms"],
  "recipients": ["{{bank_account.owner_user_id}}", "{{finance_manager}}"],
  "template": {
    "subject": "ALERT: Large Transaction Detected - {{bank_account.account_name}}",
    "body": "A large transaction has been detected in your bank account.\n\n**Transaction Details:**\n- Date: {{transaction.transaction_date}}\n- Description: {{transaction.description}}\n- Type: {{transaction.transaction_type}}\n- Amount: {{transaction.amount}}\n- Category: {{transaction.category_name}}\n\nThis transaction has been flagged as unusual. Please review and confirm.",
    "cta_button": "Review Transaction",
    "cta_link": "/cashflow/transactions/{{transaction.transaction_id}}",
    "urgency": "high"
  }
}
```

### 6.4 Balance Discrepancy Alert
```json
{
  "notification_id": "balance_discrepancy_alert",
  "notification_name": "Balance Discrepancy Detected",
  "trigger_event": "balance_verification_failed",
  "channels": ["email", "in_app"],
  "recipients": ["{{bank_statement.uploaded_by_user_id}}", "{{finance_manager}}"],
  "template": {
    "subject": "Balance Discrepancy: {{bank_account.account_name}} Statement",
    "body": "A balance discrepancy has been detected in the bank statement.\n\n**Statement Period:** {{bank_statement.statement_period_start}} to {{bank_statement.statement_period_end}}\n**Discrepancy Amount:** {{bank_statement.discrepancy_amount}}\n\n**Calculation:**\nOpening: {{bank_statement.opening_balance}}\n+ Credits: {{bank_statement.total_credits}}\n- Debits: {{bank_statement.total_debits}}\n= Expected: {{expected_closing_balance}}\n\nActual closing: {{bank_statement.closing_balance}}\nDifference: {{bank_statement.discrepancy_amount}}\n\nPlease verify the statement and transactions.",
    "cta_button": "Review Statement",
    "cta_link": "/cashflow/statements/{{bank_statement.bank_statement_id}}",
    "urgency": "high"
  }
}
```

### 6.5 Monthly Report Distribution
```json
{
  "notification_id": "monthly_report_distribution",
  "notification_name": "Monthly Cash Flow Report",
  "trigger_event": "monthly_consolidated_report_ready",
  "channels": ["email"],
  "recipients": ["{{finance_manager}}", "{{cfo}}", "{{department_heads}}"],
  "template": {
    "subject": "Monthly Cash Flow Report - {{month_name}} {{year}}",
    "body": "Dear Team,\n\nPlease find attached the consolidated cash flow report for {{month_name}} {{year}}.\n\n**Executive Summary:**\n- Total income across all accounts: {{total_income}}\n- Total expenses across all accounts: {{total_expenses}}\n- Net cash flow: {{net_cashflow}}\n- Cash runway: {{runway_months}} months\n\n**Key Highlights:**\n{{#each highlights}}\n- {{this}}\n{{/each}}\n\nDetailed report is attached.\n\nBest regards,\nFinance Team",
    "attachments": ["{{consolidated_report.excel_file_path}}"]
  }
}
```

## 7. Integrations

### 7.1 Bank API Integration (Optional)
```json
{
  "integration_id": "bank_api_integration",
  "integration_name": "Bank Account Aggregator API",
  "integration_type": "external_api",
  "description": "Direct integration with banks for automatic statement download",
  "configuration": {
    "aggregator_provider": "setu",
    "api_base_url": "https://api.setu.co/aa",
    "supported_banks": ["ICICI", "HDFC", "SBI", "Axis"],
    "consent_validity_days": 365,
    "auto_fetch_enabled": false
  },
  "authentication": {
    "auth_type": "oauth2",
    "client_id": "{{env.BANK_AA_CLIENT_ID}}",
    "client_secret": "{{env.BANK_AA_CLIENT_SECRET}}"
  },
  "features": {
    "auto_download_statements": true,
    "real_time_balance": true,
    "transaction_notifications": true
  }
}
```

### 7.2 Excel Generation Integration
```json
{
  "integration_id": "excel_generation_integration",
  "integration_name": "Excel Report Generation",
  "integration_type": "library",
  "description": "Generate Excel files with formatting, charts, and pivot tables",
  "configuration": {
    "library": "openpyxl",
    "default_font": "Calibri",
    "default_font_size": 11,
    "enable_charts": true,
    "enable_pivot_tables": true,
    "max_file_size_mb": 50
  },
  "features": {
    "conditional_formatting": true,
    "data_validation": true,
    "formulas": true,
    "charts": ["pie", "bar", "line", "column"],
    "pivot_tables": true
  }
}
```

### 7.3 Document Storage Integration
```json
{
  "integration_id": "document_storage_integration",
  "integration_name": "S3 Document Storage",
  "integration_type": "cloud_storage",
  "description": "Store bank statements and generated reports",
  "configuration": {
    "provider": "aws_s3",
    "bucket": "synteraiq-cashflow-documents",
    "region": "ap-south-1",
    "folder_structure": "{{workspace_id}}/cashflow/{{bank_account_id}}/{{year}}/{{month}}/",
    "retention_policy_days": 2555,
    "encryption": "AES256"
  },
  "authentication": {
    "auth_type": "iam_role"
  }
}
```

### 7.4 Email Monitoring Integration
```json
{
  "integration_id": "email_monitoring_integration",
  "integration_name": "Email Inbox Monitoring",
  "integration_type": "email_imap",
  "description": "Monitor inbox for bank statements received via email",
  "configuration": {
    "imap_server": "outlook.office365.com",
    "imap_port": 993,
    "use_ssl": true,
    "mailbox": "finance@airport.com",
    "folder": "Bank Statements",
    "polling_interval_seconds": 300,
    "mark_as_read": true,
    "move_to_folder_after_processing": "Processed"
  },
  "authentication": {
    "auth_type": "oauth2",
    "oauth_provider": "microsoft"
  }
}
```

### 7.5 LLM Service Integration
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
    "fallback_model": "gpt-4o-mini",
    "max_retries": 3,
    "timeout_seconds": 120
  },
  "authentication": {
    "auth_type": "api_key",
    "api_key": "{{env.OPENAI_API_KEY}}"
  }
}
```

## 8. Dashboard and Metrics

### 8.1 Dashboard Configuration
```json
{
  "dashboard_id": "cashflow_dashboard",
  "dashboard_name": "Cash Flow Management Dashboard",
  "refresh_interval_seconds": 600,
  "widgets": [
    {
      "widget_id": "current_balance_all_accounts",
      "widget_type": "metric_card",
      "title": "Total Current Balance",
      "metric": "sum(bank_account.current_balance) WHERE is_active=true",
      "format": "currency",
      "comparison": "previous_month"
    },
    {
      "widget_id": "mtd_cashflow",
      "widget_type": "metric_card",
      "title": "MTD Net Cash Flow",
      "metric": "sum(monthly_summary.net_cashflow) WHERE month=current_month",
      "format": "currency",
      "alert_threshold": {"operator": "<", "value": 0}
    },
    {
      "widget_id": "pending_statements",
      "widget_type": "metric_card",
      "title": "Pending Statement Reviews",
      "metric": "count(bank_statement) WHERE processing_status='reviewing'",
      "alert_threshold": {"operator": ">", "value": 5}
    },
    {
      "widget_id": "uncategorized_transactions",
      "widget_type": "metric_card",
      "title": "Uncategorized Transactions",
      "metric": "count(transaction) WHERE category_id IS NULL",
      "alert_threshold": {"operator": ">", "value": 50}
    },
    {
      "widget_id": "monthly_trend",
      "widget_type": "line_chart",
      "title": "12-Month Cash Flow Trend",
      "data_source": "monthly_summary",
      "x_axis": "month",
      "y_axes": [
        {"field": "total_income", "label": "Income", "color": "green"},
        {"field": "total_expenses", "label": "Expenses", "color": "red"},
        {"field": "net_cashflow", "label": "Net Cash Flow", "color": "blue"}
      ],
      "period": "last_12_months"
    },
    {
      "widget_id": "expense_breakdown",
      "widget_type": "pie_chart",
      "title": "Expense Breakdown (Current Month)",
      "data_source": "transactions WHERE transaction_type='debit' AND month=current_month GROUP BY category",
      "value_field": "sum(amount)",
      "label_field": "category_name",
      "show_percentage": true
    },
    {
      "widget_id": "income_breakdown",
      "widget_type": "pie_chart",
      "title": "Income Breakdown (Current Month)",
      "data_source": "transactions WHERE transaction_type='credit' AND month=current_month GROUP BY category",
      "value_field": "sum(amount)",
      "label_field": "category_name"
    },
    {
      "widget_id": "top_expenses",
      "widget_type": "bar_chart",
      "title": "Top 10 Expenses (Current Month)",
      "data_source": "transactions WHERE transaction_type='debit' AND month=current_month ORDER BY amount DESC LIMIT 10",
      "x_axis": "description",
      "y_axis": "amount",
      "orientation": "horizontal"
    },
    {
      "widget_id": "recurring_payments",
      "widget_type": "table",
      "title": "Recurring Payments",
      "data_source": "transactions WHERE is_recurring=true AND month=current_month",
      "columns": ["description", "category_name", "amount", "recurrence_pattern", "last_transaction_date"],
      "sort_by": "amount",
      "sort_order": "descending"
    },
    {
      "widget_id": "anomalies",
      "widget_type": "table",
      "title": "Recent Anomalies",
      "data_source": "transactions WHERE is_anomaly=true ORDER BY transaction_date DESC LIMIT 20",
      "columns": ["transaction_date", "description", "amount", "category_name", "anomaly_reason"],
      "highlight_severity": true
    },
    {
      "widget_id": "burn_rate",
      "widget_type": "metric_card",
      "title": "Monthly Burn Rate",
      "metric": "avg(monthly_summary.total_expenses) FROM last_3_months",
      "format": "currency",
      "comparison": "previous_3_months"
    },
    {
      "widget_id": "runway",
      "widget_type": "metric_card",
      "title": "Cash Runway (Months)",
      "metric": "sum(bank_account.current_balance) / avg(monthly_summary.total_expenses FROM last_6_months)",
      "format": "decimal",
      "decimals": 1,
      "alert_threshold": {"operator": "<", "value": 6}
    }
  ]
}
```

### 8.2 Key Metrics
```json
{
  "metrics": [
    {
      "metric_id": "total_statements_processed",
      "metric_name": "Total Bank Statements Processed",
      "calculation": "COUNT(bank_statement) WHERE processing_status='approved'",
      "aggregation_level": ["daily", "weekly", "monthly"],
      "dimensions": ["bank_name", "workspace"]
    },
    {
      "metric_id": "total_transactions_extracted",
      "metric_name": "Total Transactions Extracted",
      "calculation": "COUNT(transaction)",
      "aggregation_level": ["daily", "weekly", "monthly"],
      "dimensions": ["bank_account", "transaction_type"]
    },
    {
      "metric_id": "categorization_accuracy",
      "metric_name": "Auto-Categorization Accuracy",
      "calculation": "COUNT(transaction WHERE categorization_method='ai_auto' AND NOT manually_reviewed) / COUNT(transaction WHERE categorization_method='ai_auto') * 100",
      "target_value": 85,
      "unit": "percentage",
      "aggregation_level": ["weekly", "monthly"]
    },
    {
      "metric_id": "avg_processing_time",
      "metric_name": "Average Statement Processing Time (Minutes)",
      "calculation": "AVG(TIMESTAMPDIFF(MINUTE, bank_statement.created_at, bank_statement.updated_at WHERE processing_status='categorized'))",
      "target_value": 5,
      "aggregation_level": ["daily", "weekly", "monthly"]
    },
    {
      "metric_id": "balance_verification_success_rate",
      "metric_name": "Balance Verification Success Rate",
      "calculation": "COUNT(bank_statement WHERE balance_verified=true) / COUNT(bank_statement) * 100",
      "target_value": 98,
      "unit": "percentage",
      "aggregation_level": ["weekly", "monthly"]
    },
    {
      "metric_id": "reports_generated",
      "metric_name": "Cash Flow Reports Generated",
      "calculation": "COUNT(cashflow_report WHERE generation_status='completed')",
      "aggregation_level": ["daily", "weekly", "monthly"],
      "dimensions": ["report_type"]
    },
    {
      "metric_id": "anomaly_detection_rate",
      "metric_name": "Anomaly Detection Rate",
      "calculation": "COUNT(transaction WHERE is_anomaly=true) / COUNT(transaction) * 100",
      "unit": "percentage",
      "aggregation_level": ["weekly", "monthly"]
    },
    {
      "metric_id": "user_correction_rate",
      "metric_name": "User Correction Rate",
      "calculation": "COUNT(transaction WHERE manually_reviewed=true AND categorization_changed=true) / COUNT(transaction WHERE categorization_method='ai_auto') * 100",
      "unit": "percentage",
      "aggregation_level": ["weekly", "monthly"],
      "trend": "lower_is_better"
    },
    {
      "metric_id": "learning_rules_created",
      "metric_name": "Categorization Rules Learned",
      "calculation": "COUNT(categorization_rule WHERE created_by='learning_workflow')",
      "aggregation_level": ["weekly", "monthly"]
    },
    {
      "metric_id": "monthly_net_cashflow",
      "metric_name": "Monthly Net Cash Flow",
      "calculation": "SUM(monthly_summary.net_cashflow)",
      "aggregation_level": ["monthly"],
      "dimensions": ["bank_account", "workspace"]
    }
  ]
}
```

## 9. Security and Compliance

### 9.1 Access Control
```json
{
  "rbac_rules": [
    {
      "role": "finance_officer",
      "permissions": [
        "bank_statement:create",
        "bank_statement:read:own_workspace",
        "transaction:read:own_workspace",
        "transaction:update:category",
        "cashflow_report:create",
        "cashflow_report:read:own_workspace"
      ]
    },
    {
      "role": "accountant",
      "permissions": [
        "bank_statement:read:own_workspace",
        "transaction:read:own_workspace",
        "transaction:update:category",
        "transaction:add:tags",
        "categorization_rule:create",
        "cashflow_report:read:own_workspace"
      ]
    },
    {
      "role": "finance_manager",
      "permissions": [
        "bank_statement:*:own_workspace",
        "transaction:*:own_workspace",
        "bank_account:read:own_workspace",
        "cashflow_report:*:own_workspace",
        "categorization_rule:*:own_workspace",
        "report_template:create"
      ]
    },
    {
      "role": "cfo",
      "permissions": [
        "bank_statement:read:all",
        "transaction:read:all",
        "bank_account:read:all",
        "cashflow_report:read:all",
        "monthly_summary:read:all",
        "analytics:view"
      ]
    },
    {
      "role": "admin",
      "permissions": [
        "bank_account:*",
        "bank_statement:*",
        "transaction:*",
        "cashflow_report:*",
        "categorization_rule:*",
        "playbook:configure"
      ]
    }
  ]
}
```

### 9.2 Data Protection
```json
{
  "data_protection_rules": [
    {
      "rule_id": "encrypt_account_numbers",
      "description": "Encrypt bank account numbers at rest",
      "scope": ["bank_account.account_number"],
      "encryption_algorithm": "AES-256"
    },
    {
      "rule_id": "encrypt_statements",
      "description": "Encrypt all bank statement files in S3",
      "scope": ["bank_statements"],
      "encryption_algorithm": "AES-256"
    },
    {
      "rule_id": "mask_account_in_ui",
      "description": "Mask account numbers in UI (show last 4 digits only)",
      "scope": ["ui_display"],
      "masking_pattern": "XXXX-XXXX-{{last_4_digits}}"
    },
    {
      "rule_id": "audit_all_access",
      "description": "Log all access to financial data",
      "scope": ["bank_statement:read", "transaction:read", "cashflow_report:read"],
      "retention_days": 2555
    },
    {
      "rule_id": "workspace_isolation",
      "description": "Ensure workspace-level data isolation",
      "enforcement": "row_level_security",
      "filter": "workspace_id = current_user_workspace_id"
    }
  ]
}
```

### 9.3 Audit Trail
```json
{
  "audit_events": [
    "bank_account_created",
    "bank_statement_uploaded",
    "statement_processing_completed",
    "transaction_category_updated",
    "categorization_rule_created",
    "cashflow_report_generated",
    "report_downloaded",
    "anomaly_detected",
    "balance_discrepancy_found",
    "learning_rule_applied"
  ],
  "audit_retention_days": 2555
}
```

## 10. Sample Workflow Execution

### Scenario: ICICI Bank Statement Processing

**Step 1: Upload Statement**
```
User uploads: ICICI_Bank_Statement_Sep2025.pdf
Account: Current Account (ending 4567)
Period: 01-Sep-2025 to 30-Sep-2025
```

**Step 2: AI Parsing**
```json
{
  "transactions_extracted": 142,
  "opening_balance": 1250000.00,
  "closing_balance": 980000.00,
  "total_credits": 3500000.00,
  "total_debits": 3770000.00,
  "extraction_confidence": 0.96
}
```

**Step 3: Balance Verification**
```
Formula: 1,250,000 + 3,500,000 - 3,770,000 = 980,000 ✓
Status: Verified
```

**Step 4: Auto-Categorization**
```
142 transactions processed:
- 128 categorized automatically (90.1% confidence avg)
- 14 low confidence (< 0.7) flagged for review
```

**Sample Categorizations:**
```json
[
  {
    "description": "NEFT-HDFC0001234-SALARY CREDIT-SEP2025",
    "amount": 350000.00,
    "type": "credit",
    "category": "Salary & Wages",
    "method": "rule_based",
    "confidence": 0.99
  },
  {
    "description": "UPI-SWIGGY-FOOD ORDER",
    "amount": 1240.00,
    "type": "debit",
    "category": "Office Supplies",
    "subcategory": "Meals & Refreshments",
    "method": "merchant_match",
    "confidence": 0.95
  },
  {
    "description": "ACH-TATA POWER-ELECTRICITY",
    "amount": 45000.00,
    "type": "debit",
    "category": "Utilities",
    "method": "keyword",
    "confidence": 0.98,
    "is_recurring": true,
    "recurrence_pattern": "monthly"
  }
]
```

**Step 5: Anomaly Detection**
```json
{
  "anomalies_detected": 3,
  "details": [
    {
      "transaction": "NEFT Transfer to ABC Vendors",
      "amount": 500000.00,
      "anomaly_type": "unusually_large",
      "reason": "3.2x larger than average monthly payment to this vendor",
      "severity": "high"
    },
    {
      "transaction": "AWS Services - Cloud Computing",
      "amount": 85000.00,
      "anomaly_type": "unusual_category",
      "reason": "First transaction in 'Cloud Services' category",
      "severity": "medium"
    }
  ]
}
```

**Step 6: User Review**
```
User reviews 14 low-confidence transactions
- 12 approved as-is
- 2 re-categorized:
  * "PO-12345 Payment" → Changed from "Other Expense" to "Office Supplies"
  * "Training Workshop" → Changed from "Travel" to "Professional Development"
```

**Step 7: Learning Applied**
```
Learning Analyzer detects pattern:
- Transactions starting with "PO-" should be categorized as "Office Supplies"
- New rule created with priority 50, confidence 0.85
- Applied to 3 other uncategorized transactions matching pattern
```

**Step 8: Report Generation**
```
Excel Report Generated: "Cash_Flow_Report_Sep2025_ICICI.xlsx"

Sheets:
1. Executive Summary
   - Net Cash Flow: -₹2,70,000
   - Total Income: ₹35,00,000
   - Total Expenses: ₹37,70,000
   - Top Expense: Salaries (₹25,00,000)

2. Transaction Details (142 rows)

3. Category Breakdown
   - Income categories with amounts
   - Expense categories with percentages

4. Trend Analysis
   - 3-month comparison
   - Month-over-month variance

5. Charts
   - Pie: Expense breakdown by category
   - Bar: Top 10 expenses
   - Line: Daily cash flow trend
```

**Step 9: Insights Generated**
```json
{
  "insights": [
    "Net cash flow negative by ₹2.7L this month (last month: +₹1.2L)",
    "Utilities increased 15% compared to last month (₹45K vs ₹39K)",
    "3 recurring payments detected: Rent (₹50K), Electricity (₹45K), Internet (₹5K)",
    "Unusual large payment of ₹5L to ABC Vendors - please verify",
    "Cloud computing expenses started this month (₹85K) - new vendor added"
  ]
}
```

**Step 10: Distribution**
```
Report emailed to:
- Finance Manager
- CFO
- Uploaded to: s3://synteraiq-cashflow-documents/workspace-123/cashflow/account-4567/2025/09/
```

## 11. Future Enhancements

1. **Predictive Cash Flow**: ML model to predict next month's cash flow
2. **Budget vs Actual Comparison**: Link to budgets and show variance
3. **Multi-Currency Support**: Handle foreign currency transactions
4. **Bank Direct Integration**: Auto-fetch statements via Account Aggregator APIs
5. **OCR for Receipts**: Attach and extract data from expense receipts
6. **Approval Workflows**: Require approval for large transactions
7. **Reconciliation Module**: Match transactions across accounts
8. **Tax Category Mapping**: Auto-tag transactions for tax filing (GST, TDS)
9. **Mobile App**: Upload statements and review on mobile
10. **Voice Commands**: "Show me September expenses in Utilities category"
11. **Smart Alerts**: "You're trending 20% over budget in Marketing"
12. **Vendor Master**: Link transactions to vendor database
13. **Payment Scheduling**: Track upcoming scheduled payments
14. **Comparative Analytics**: Compare across departments, periods, accounts

---

**Playbook Version**: 1.0.0
**Last Updated**: 2025-10-21
**Status**: Ready for Implementation
