# TPSP NOC Workflow Automation - Playbook Design

## Overview
Automate the complete lifecycle of Third-Party Service Provider (TPSP) management including onboarding, NOC (No Objection Certificate) issuance, billing, payment tracking, royalty calculations, agreement monitoring, and revenue analytics. The system ensures compliance, secure document handling, and centralized digital platform for all TPSP operations at the airport.

## Playbook Metadata
```json
{
  "playbook_id": "tpsp_noc_workflow",
  "playbook_name": "TPSP NOC Workflow Automation",
  "version": "1.0.0",
  "domain": "aeronautical_operations",
  "description": "Complete TPSP lifecycle management from onboarding to revenue tracking with automated NOC issuance and compliance monitoring",
  "owner_department": "commercial_operations",
  "status": "active"
}
```

## 1. Entities

### 1.1 TPSP (Third Party Service Provider)
**Purpose**: Master record for third-party service providers
```json
{
  "entity_id": "tpsp",
  "schema": {
    "tpsp_id": {"type": "uuid", "required": true, "primary_key": true},
    "tpsp_code": {"type": "string", "required": true, "unique": true},
    "company_name": {"type": "string", "required": true},
    "legal_name": {"type": "string", "required": true},
    "service_type": {
      "type": "enum",
      "values": ["ground_handling", "catering", "retail", "fnb", "lounge", "cargo", "cleaning", "security", "advertising", "parking", "baggage_trolley", "porter_service", "forex", "banking", "insurance"],
      "required": true
    },
    "service_subcategory": {"type": "string", "required": false},
    "registration_number": {"type": "string", "required": true},
    "incorporation_date": {"type": "date", "required": false},
    "gstin": {"type": "string", "required": true},
    "pan": {"type": "string", "required": true},
    "tan": {"type": "string", "required": false},
    "registered_address": {"type": "text", "required": true},
    "operational_address": {"type": "text", "required": false},
    "contact_person_name": {"type": "string", "required": true},
    "contact_person_designation": {"type": "string", "required": false},
    "contact_email": {"type": "email", "required": true},
    "contact_phone": {"type": "string", "required": true},
    "alternate_contact_phone": {"type": "string", "required": false},
    "website": {"type": "string", "required": false},
    "bank_name": {"type": "string", "required": false},
    "bank_account_number": {"type": "string", "required": false, "encrypted": true},
    "bank_ifsc_code": {"type": "string", "required": false},
    "bank_branch": {"type": "string", "required": false},
    "onboarding_date": {"type": "date", "required": false},
    "status": {
      "type": "enum",
      "values": ["application_submitted", "under_verification", "documents_pending", "approved", "active", "suspended", "blacklisted", "terminated"],
      "default": "application_submitted"
    },
    "noc_status": {
      "type": "enum",
      "values": ["not_issued", "issued", "expired", "revoked"],
      "default": "not_issued"
    },
    "current_noc_id": {"type": "uuid", "required": false, "foreign_key": "noc_document.noc_id"},
    "compliance_status": {
      "type": "enum",
      "values": ["compliant", "minor_issues", "major_issues", "non_compliant"],
      "default": "compliant"
    },
    "last_compliance_check_date": {"type": "date", "required": false},
    "total_revenue_generated": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "total_royalty_paid": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "is_blacklisted": {"type": "boolean", "default": false},
    "blacklist_reason": {"type": "text", "required": false},
    "blacklist_date": {"type": "date", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["tpsp_code", "company_name", "service_type", "status", "noc_status", "compliance_status"]
}
```

### 1.2 NOC Application
**Purpose**: Application for No Objection Certificate
```json
{
  "entity_id": "noc_application",
  "schema": {
    "application_id": {"type": "uuid", "required": true, "primary_key": true},
    "application_number": {"type": "string", "required": true, "unique": true},
    "tpsp_id": {"type": "uuid", "required": true, "foreign_key": "tpsp.tpsp_id"},
    "application_type": {
      "type": "enum",
      "values": ["new", "renewal", "amendment"],
      "required": true
    },
    "service_type": {"type": "string", "required": true},
    "service_description": {"type": "text", "required": true},
    "proposed_location": {"type": "text", "required": false},
    "proposed_space_required_sqft": {"type": "decimal", "precision": 10, "scale": 2},
    "proposed_start_date": {"type": "date", "required": true},
    "proposed_duration_months": {"type": "integer", "required": true},
    "estimated_monthly_revenue": {"type": "decimal", "precision": 15, "scale": 2},
    "royalty_model": {
      "type": "enum",
      "values": ["percentage_of_revenue", "fixed_monthly", "minimum_guarantee_plus_revenue_share", "per_transaction"],
      "required": true
    },
    "proposed_royalty_percentage": {"type": "decimal", "precision": 5, "scale": 2},
    "proposed_minimum_guarantee": {"type": "decimal", "precision": 15, "scale": 2},
    "number_of_employees": {"type": "integer", "required": false},
    "submitted_date": {"type": "datetime", "required": true},
    "submitted_by_user_id": {"type": "uuid", "required": false},
    "status": {
      "type": "enum",
      "values": ["draft", "submitted", "under_review", "documents_verification", "eligibility_check", "approved", "rejected", "on_hold"],
      "default": "draft"
    },
    "assigned_to_user_id": {"type": "uuid", "required": false},
    "review_started_date": {"type": "datetime", "required": false},
    "review_completed_date": {"type": "datetime", "required": false},
    "approval_date": {"type": "datetime", "required": false},
    "rejection_reason": {"type": "text", "required": false},
    "approval_conditions": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["application_number", "tpsp_id", "status", "submitted_date"]
}
```

### 1.3 Document Submission
**Purpose**: Documents submitted by TPSP for verification
```json
{
  "entity_id": "document_submission",
  "schema": {
    "submission_id": {"type": "uuid", "required": true, "primary_key": true},
    "application_id": {"type": "uuid", "required": true, "foreign_key": "noc_application.application_id"},
    "tpsp_id": {"type": "uuid", "required": true, "foreign_key": "tpsp.tpsp_id"},
    "document_type": {
      "type": "enum",
      "values": [
        "incorporation_certificate",
        "gstin_certificate",
        "pan_card",
        "service_license",
        "trade_license",
        "insurance_policy",
        "liability_insurance",
        "fire_noc",
        "health_license",
        "pollution_clearance",
        "employee_list",
        "police_verification",
        "bank_guarantee",
        "financial_statements",
        "audited_balance_sheet",
        "other"
      ],
      "required": true
    },
    "document_name": {"type": "string", "required": true},
    "document_file_path": {"type": "string", "required": true},
    "document_file_type": {"type": "enum", "values": ["pdf", "jpg", "png", "docx"]},
    "document_number": {"type": "string", "required": false},
    "issue_date": {"type": "date", "required": false},
    "expiry_date": {"type": "date", "required": false},
    "issuing_authority": {"type": "string", "required": false},
    "is_verified": {"type": "boolean", "default": false},
    "verification_status": {
      "type": "enum",
      "values": ["pending", "in_progress", "verified", "rejected", "expired"],
      "default": "pending"
    },
    "verified_by_user_id": {"type": "uuid", "required": false},
    "verified_at": {"type": "datetime", "required": false},
    "verification_notes": {"type": "text", "required": false},
    "rejection_reason": {"type": "text", "required": false},
    "expiry_reminder_sent": {"type": "boolean", "default": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["application_id", "tpsp_id", "document_type", "verification_status", "expiry_date"]
}
```

### 1.4 NOC Document
**Purpose**: Issued No Objection Certificate
```json
{
  "entity_id": "noc_document",
  "schema": {
    "noc_id": {"type": "uuid", "required": true, "primary_key": true},
    "noc_number": {"type": "string", "required": true, "unique": true},
    "application_id": {"type": "uuid", "required": true, "foreign_key": "noc_application.application_id"},
    "tpsp_id": {"type": "uuid", "required": true, "foreign_key": "tpsp.tpsp_id"},
    "noc_type": {"type": "enum", "values": ["new", "renewal", "amendment"], "required": true},
    "service_type": {"type": "string", "required": true},
    "service_description": {"type": "text", "required": true},
    "approved_location": {"type": "text", "required": false},
    "approved_space_sqft": {"type": "decimal", "precision": 10, "scale": 2},
    "issue_date": {"type": "date", "required": true},
    "valid_from": {"type": "date", "required": true},
    "valid_until": {"type": "date", "required": true},
    "duration_months": {"type": "integer", "required": true},
    "noc_document_path": {"type": "string", "required": false},
    "royalty_model": {"type": "string", "required": true},
    "royalty_percentage": {"type": "decimal", "precision": 5, "scale": 2},
    "minimum_guarantee_monthly": {"type": "decimal", "precision": 15, "scale": 2},
    "fixed_fee_monthly": {"type": "decimal", "precision": 15, "scale": 2},
    "billing_frequency": {
      "type": "enum",
      "values": ["monthly", "quarterly", "annually"],
      "default": "monthly"
    },
    "payment_due_days": {"type": "integer", "default": 15},
    "conditions": {"type": "array", "items": {"type": "string"}},
    "restrictions": {"type": "array", "items": {"type": "string"}},
    "compliance_requirements": {"type": "array", "items": {"type": "string"}},
    "status": {
      "type": "enum",
      "values": ["draft", "issued", "active", "expired", "revoked", "renewed"],
      "default": "draft"
    },
    "issued_by_user_id": {"type": "uuid", "required": false},
    "approved_by_user_id": {"type": "uuid", "required": false},
    "revocation_date": {"type": "date", "required": false},
    "revocation_reason": {"type": "text", "required": false},
    "renewal_reminder_sent": {"type": "boolean", "default": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["noc_number", "tpsp_id", "status", "valid_until", "issue_date"]
}
```

### 1.5 Service Agreement
**Purpose**: Formal service agreement with TPSP
```json
{
  "entity_id": "service_agreement",
  "schema": {
    "agreement_id": {"type": "uuid", "required": true, "primary_key": true},
    "agreement_number": {"type": "string", "required": true, "unique": true},
    "noc_id": {"type": "uuid", "required": true, "foreign_key": "noc_document.noc_id"},
    "tpsp_id": {"type": "uuid", "required": true, "foreign_key": "tpsp.tpsp_id"},
    "agreement_type": {"type": "enum", "values": ["service_agreement", "license_agreement", "concession_agreement"]},
    "agreement_document_path": {"type": "string", "required": false},
    "start_date": {"type": "date", "required": true},
    "end_date": {"type": "date", "required": true},
    "duration_months": {"type": "integer", "required": true},
    "auto_renewal": {"type": "boolean", "default": false},
    "renewal_notice_period_days": {"type": "integer", "default": 90},
    "financial_terms": {
      "type": "json",
      "schema": {
        "royalty_model": "string",
        "royalty_percentage": "decimal",
        "minimum_guarantee": "decimal",
        "security_deposit": "decimal",
        "billing_frequency": "string"
      }
    },
    "service_level_agreements": {"type": "json"},
    "performance_metrics": {"type": "json"},
    "termination_clauses": {"type": "text", "required": false},
    "dispute_resolution": {"type": "text", "required": false},
    "signed_by_tpsp": {"type": "boolean", "default": false},
    "tpsp_signatory_name": {"type": "string", "required": false},
    "tpsp_signed_date": {"type": "date", "required": false},
    "signed_by_airport": {"type": "boolean", "default": false},
    "airport_signatory_name": {"type": "string", "required": false},
    "airport_signed_date": {"type": "date", "required": false},
    "status": {
      "type": "enum",
      "values": ["draft", "pending_tpsp_signature", "pending_airport_signature", "active", "expired", "terminated"],
      "default": "draft"
    },
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["agreement_number", "tpsp_id", "noc_id", "status", "end_date"]
}
```

### 1.6 Revenue Declaration
**Purpose**: Monthly revenue declaration by TPSP
```json
{
  "entity_id": "revenue_declaration",
  "schema": {
    "declaration_id": {"type": "uuid", "required": true, "primary_key": true},
    "declaration_number": {"type": "string", "required": true, "unique": true},
    "tpsp_id": {"type": "uuid", "required": true, "foreign_key": "tpsp.tpsp_id"},
    "noc_id": {"type": "uuid", "required": true, "foreign_key": "noc_document.noc_id"},
    "declaration_month": {"type": "integer", "required": true, "min": 1, "max": 12},
    "declaration_year": {"type": "integer", "required": true},
    "declaration_period_start": {"type": "date", "required": true},
    "declaration_period_end": {"type": "date", "required": true},
    "gross_revenue": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "deductions": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "net_revenue": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "number_of_transactions": {"type": "integer", "required": false},
    "revenue_breakdown": {"type": "json"},
    "supporting_documents": {"type": "array", "items": {"type": "string"}},
    "submitted_date": {"type": "datetime", "required": false},
    "submitted_by": {"type": "string", "required": false},
    "status": {
      "type": "enum",
      "values": ["draft", "submitted", "under_review", "verified", "discrepancy_found", "approved"],
      "default": "draft"
    },
    "verified_by_user_id": {"type": "uuid", "required": false},
    "verification_date": {"type": "datetime", "required": false},
    "discrepancy_notes": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["tpsp_id", "noc_id", "declaration_year", "declaration_month", "status"],
  "validation_rules": {
    "unique_declaration_per_month": {
      "condition": "UNIQUE(tpsp_id, declaration_year, declaration_month)"
    }
  }
}
```

### 1.7 Billing Record
**Purpose**: Royalty and fee billing to TPSP
```json
{
  "entity_id": "billing_record",
  "schema": {
    "billing_id": {"type": "uuid", "required": true, "primary_key": true},
    "invoice_number": {"type": "string", "required": true, "unique": true},
    "tpsp_id": {"type": "uuid", "required": true, "foreign_key": "tpsp.tpsp_id"},
    "noc_id": {"type": "uuid", "required": true, "foreign_key": "noc_document.noc_id"},
    "revenue_declaration_id": {"type": "uuid", "required": false, "foreign_key": "revenue_declaration.declaration_id"},
    "billing_period_start": {"type": "date", "required": true},
    "billing_period_end": {"type": "date", "required": true},
    "billing_month": {"type": "integer", "required": true},
    "billing_year": {"type": "integer", "required": true},
    "gross_revenue": {"type": "decimal", "precision": 15, "scale": 2},
    "net_revenue": {"type": "decimal", "precision": 15, "scale": 2},
    "royalty_percentage": {"type": "decimal", "precision": 5, "scale": 2},
    "royalty_amount": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "minimum_guarantee": {"type": "decimal", "precision": 15, "scale": 2},
    "fixed_fee": {"type": "decimal", "precision": 15, "scale": 2},
    "additional_charges": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "penalties": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "adjustments": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "subtotal": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "gst_percentage": {"type": "decimal", "precision": 5, "scale": 2, "default": 18},
    "gst_amount": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "total_amount": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "invoice_date": {"type": "date", "required": true},
    "due_date": {"type": "date", "required": true},
    "invoice_document_path": {"type": "string", "required": false},
    "status": {
      "type": "enum",
      "values": ["draft", "generated", "sent", "acknowledged", "paid", "partially_paid", "overdue", "disputed", "cancelled"],
      "default": "draft"
    },
    "sent_date": {"type": "datetime", "required": false},
    "payment_received_date": {"type": "date", "required": false},
    "amount_paid": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "balance_due": {"type": "decimal", "precision": 15, "scale": 2},
    "dispute_reason": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["invoice_number", "tpsp_id", "noc_id", "status", "due_date", "billing_year", "billing_month"]
}
```

### 1.8 Payment Record
**Purpose**: Payment tracking from TPSP
```json
{
  "entity_id": "payment_record",
  "schema": {
    "payment_id": {"type": "uuid", "required": true, "primary_key": true},
    "payment_reference_number": {"type": "string", "required": true, "unique": true},
    "billing_id": {"type": "uuid", "required": true, "foreign_key": "billing_record.billing_id"},
    "tpsp_id": {"type": "uuid", "required": true, "foreign_key": "tpsp.tpsp_id"},
    "payment_date": {"type": "date", "required": true},
    "payment_amount": {"type": "decimal", "precision": 15, "scale": 2, "required": true},
    "payment_mode": {
      "type": "enum",
      "values": ["neft", "rtgs", "imps", "cheque", "dd", "upi", "online_transfer"],
      "required": true
    },
    "transaction_reference": {"type": "string", "required": false},
    "bank_name": {"type": "string", "required": false},
    "cheque_number": {"type": "string", "required": false},
    "cheque_date": {"type": "date", "required": false},
    "payment_proof_path": {"type": "string", "required": false},
    "status": {
      "type": "enum",
      "values": ["pending_verification", "verified", "cleared", "bounced", "rejected"],
      "default": "pending_verification"
    },
    "verified_by_user_id": {"type": "uuid", "required": false},
    "verified_at": {"type": "datetime", "required": false},
    "cleared_date": {"type": "date", "required": false},
    "rejection_reason": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["payment_reference_number", "billing_id", "tpsp_id", "payment_date", "status"]
}
```

### 1.9 Compliance Check
**Purpose**: Periodic compliance verification
```json
{
  "entity_id": "compliance_check",
  "schema": {
    "check_id": {"type": "uuid", "required": true, "primary_key": true},
    "check_number": {"type": "string", "required": true, "unique": true},
    "tpsp_id": {"type": "uuid", "required": true, "foreign_key": "tpsp.tpsp_id"},
    "noc_id": {"type": "uuid", "required": false, "foreign_key": "noc_document.noc_id"},
    "check_type": {
      "type": "enum",
      "values": ["periodic", "renewal", "complaint_based", "random", "annual"],
      "required": true
    },
    "check_date": {"type": "date", "required": true},
    "checklist_items": {
      "type": "json",
      "schema": {
        "item_id": "string",
        "item_description": "string",
        "status": "enum",
        "remarks": "string"
      }
    },
    "documents_reviewed": {"type": "array", "items": {"type": "string"}},
    "expired_documents": {"type": "array", "items": {"type": "string"}},
    "issues_found": {"type": "array", "items": {"type": "string"}},
    "issues_count": {"type": "integer", "default": 0},
    "critical_issues_count": {"type": "integer", "default": 0},
    "compliance_score": {"type": "float", "min": 0, "max": 100},
    "overall_status": {
      "type": "enum",
      "values": ["compliant", "minor_issues", "major_issues", "non_compliant"],
      "required": true
    },
    "recommendations": {"type": "text", "required": false},
    "corrective_actions_required": {"type": "array", "items": {"type": "string"}},
    "corrective_action_deadline": {"type": "date", "required": false},
    "conducted_by_user_id": {"type": "uuid", "required": true},
    "report_document_path": {"type": "string", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["check_number", "tpsp_id", "check_date", "overall_status"]
}
```

### 1.10 Revenue Analytics
**Purpose**: Pre-aggregated revenue analytics
```json
{
  "entity_id": "revenue_analytics",
  "schema": {
    "analytics_id": {"type": "uuid", "required": true, "primary_key": true},
    "period_type": {"type": "enum", "values": ["monthly", "quarterly", "yearly"], "required": true},
    "period_month": {"type": "integer", "required": false},
    "period_quarter": {"type": "integer", "required": false},
    "period_year": {"type": "integer", "required": true},
    "service_type": {"type": "string", "required": false},
    "total_tpsps": {"type": "integer", "default": 0},
    "total_gross_revenue": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "total_net_revenue": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "total_royalty_billed": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "total_royalty_collected": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "collection_efficiency": {"type": "float", "min": 0, "max": 100},
    "top_revenue_generators": {"type": "json"},
    "service_type_breakdown": {"type": "json"},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["period_type", "period_year", "period_month", "service_type"],
  "validation_rules": {
    "unique_analytics_per_period": {
      "condition": "UNIQUE(period_type, period_year, period_month, period_quarter, service_type)"
    }
  }
}
```

## 2. Workflows

### 2.1 Main Workflow: TPSP Onboarding and NOC Issuance
```json
{
  "workflow_id": "tpsp_onboarding_noc_workflow",
  "workflow_name": "TPSP Onboarding and NOC Issuance",
  "trigger_entity": "noc_application",
  "trigger_event": "create",
  "steps": [
    {
      "step_id": "submit_application",
      "step_name": "Submit NOC Application",
      "task_type": "human",
      "description": "TPSP submits application for NOC",
      "form_fields": [
        {"field": "company_name", "type": "text", "required": true},
        {"field": "legal_name", "type": "text", "required": true},
        {"field": "service_type", "type": "select", "required": true},
        {"field": "service_description", "type": "textarea", "required": true},
        {"field": "registration_number", "type": "text", "required": true},
        {"field": "gstin", "type": "text", "required": true},
        {"field": "pan", "type": "text", "required": true},
        {"field": "contact_person_name", "type": "text", "required": true},
        {"field": "contact_email", "type": "email", "required": true},
        {"field": "contact_phone", "type": "text", "required": true},
        {"field": "proposed_start_date", "type": "date", "required": true},
        {"field": "proposed_duration_months", "type": "number", "required": true},
        {"field": "estimated_monthly_revenue", "type": "number", "required": true}
      ],
      "actions": [
        "generate_application_number",
        "create_tpsp_record",
        "create_noc_application_record",
        "set_status_to_submitted"
      ],
      "next_step": "upload_documents"
    },
    {
      "step_id": "upload_documents",
      "step_name": "Upload Required Documents",
      "task_type": "human",
      "description": "TPSP uploads mandatory documents",
      "assigned_to": "{{tpsp.contact_email}}",
      "required_documents": [
        "incorporation_certificate",
        "gstin_certificate",
        "pan_card",
        "service_license",
        "insurance_policy",
        "bank_guarantee",
        "financial_statements"
      ],
      "form_fields": [
        {"field": "documents", "type": "file_upload", "multiple": true, "required": true}
      ],
      "actions": [
        "create_document_submission_records",
        "upload_to_secure_storage",
        "update_application_status_to_under_review"
      ],
      "next_step": "assign_reviewer"
    },
    {
      "step_id": "assign_reviewer",
      "step_name": "Assign Application Reviewer",
      "task_type": "system",
      "description": "Auto-assign to commercial operations team",
      "assignment_logic": "round_robin",
      "actions": [
        "assign_to_available_reviewer",
        "send_assignment_notification"
      ],
      "next_step": "verify_documents"
    },
    {
      "step_id": "verify_documents",
      "step_name": "AI Verify Submitted Documents",
      "task_type": "ai",
      "agent": "document_verifier_agent",
      "description": "Automated document verification",
      "input": {
        "documents": "{{document_submissions}}",
        "tpsp_details": "{{tpsp}}"
      },
      "output_schema": {
        "verification_results": {
          "type": "array",
          "items": {
            "document_id": "uuid",
            "document_type": "string",
            "is_valid": "boolean",
            "issues_found": "array",
            "confidence": "float"
          }
        },
        "overall_status": "enum",
        "missing_documents": "array"
      },
      "actions": [
        "update_document_verification_status",
        "flag_issues_for_manual_review"
      ],
      "next_step_condition": {
        "if_all_verified": "check_eligibility",
        "if_issues_found": "request_document_resubmission"
      }
    },
    {
      "step_id": "request_document_resubmission",
      "step_name": "Request Document Re-submission",
      "task_type": "system",
      "description": "Notify TPSP about document issues",
      "actions": [
        "send_resubmission_request",
        "set_application_status_to_documents_pending"
      ],
      "next_step": "upload_documents"
    },
    {
      "step_id": "check_eligibility",
      "step_name": "AI Check TPSP Eligibility",
      "task_type": "ai",
      "agent": "eligibility_checker_agent",
      "description": "Verify if TPSP meets all criteria",
      "input": {
        "application": "{{noc_application}}",
        "tpsp": "{{tpsp}}",
        "documents": "{{verified_documents}}",
        "service_type_requirements": "{{service_type_criteria}}"
      },
      "output_schema": {
        "is_eligible": "boolean",
        "eligibility_score": "float",
        "criteria_met": "array",
        "criteria_not_met": "array",
        "risk_factors": "array",
        "recommendation": "string"
      },
      "actions": [
        "update_application_with_eligibility_results"
      ],
      "next_step": "manual_review"
    },
    {
      "step_id": "manual_review",
      "step_name": "Manual Review and Decision",
      "task_type": "human",
      "description": "Commercial team reviews application",
      "assigned_to": "{{application.assigned_to_user_id}}",
      "ui_view": "application_review_dashboard",
      "form_fields": [
        {"field": "decision", "type": "radio", "options": ["approve", "reject", "request_clarification"], "required": true},
        {"field": "approved_duration_months", "type": "number", "required_if": "decision=approve"},
        {"field": "royalty_percentage", "type": "number", "required_if": "decision=approve"},
        {"field": "minimum_guarantee", "type": "number", "required_if": "decision=approve"},
        {"field": "special_conditions", "type": "textarea", "required": false},
        {"field": "rejection_reason", "type": "textarea", "required_if": "decision=reject"}
      ],
      "timeout": {"duration": 5, "unit": "days"},
      "actions": [
        "update_application_status",
        "log_review_decision"
      ],
      "next_step_condition": {
        "if_approved": "generate_noc",
        "if_rejected": "notify_rejection",
        "if_clarification": "request_clarification"
      }
    },
    {
      "step_id": "generate_noc",
      "step_name": "Generate NOC Document",
      "task_type": "ai",
      "agent": "noc_generator_agent",
      "description": "Create NOC document with terms",
      "input": {
        "application": "{{noc_application}}",
        "tpsp": "{{tpsp}}",
        "approval_details": "{{manual_review_decision}}"
      },
      "output_schema": {
        "noc_number": "string",
        "noc_document_path": "string",
        "terms_and_conditions": "array"
      },
      "actions": [
        "generate_noc_number",
        "create_noc_pdf",
        "create_noc_record",
        "upload_to_storage"
      ],
      "next_step": "approve_and_issue_noc"
    },
    {
      "step_id": "approve_and_issue_noc",
      "step_name": "Approve and Issue NOC",
      "task_type": "human",
      "description": "Manager approves and issues NOC",
      "assigned_to": "{{commercial_manager}}",
      "form_fields": [
        {"field": "approval", "type": "checkbox", "required": true},
        {"field": "comments", "type": "textarea", "required": false}
      ],
      "actions": [
        "update_noc_status_to_issued",
        "update_tpsp_noc_status",
        "send_noc_to_tpsp"
      ],
      "next_step": "generate_service_agreement"
    },
    {
      "step_id": "generate_service_agreement",
      "step_name": "Generate Service Agreement",
      "task_type": "ai",
      "agent": "agreement_generator_agent",
      "description": "Create formal service agreement",
      "input": {
        "noc": "{{noc_document}}",
        "tpsp": "{{tpsp}}",
        "terms": "{{noc.conditions}}"
      },
      "output_schema": {
        "agreement_number": "string",
        "agreement_document_path": "string"
      },
      "actions": [
        "create_service_agreement_record",
        "generate_agreement_pdf",
        "send_for_signatures"
      ],
      "next_step": "collect_signatures"
    },
    {
      "step_id": "collect_signatures",
      "step_name": "Collect Digital Signatures",
      "task_type": "system",
      "description": "E-signature workflow for agreement",
      "signature_sequence": ["tpsp", "airport"],
      "wait_for_event": "all_signatures_collected",
      "timeout": {"duration": 30, "unit": "days"},
      "actions": [
        "update_signature_status",
        "activate_agreement_when_complete"
      ],
      "next_step": "setup_billing"
    },
    {
      "step_id": "setup_billing",
      "step_name": "Setup Billing Configuration",
      "task_type": "system",
      "description": "Configure billing parameters",
      "actions": [
        "create_billing_schedule",
        "set_royalty_calculation_rules",
        "activate_tpsp_status",
        "send_onboarding_completion_notification"
      ],
      "next_step": null
    }
  ]
}
```

### 2.2 Workflow: Monthly Billing Cycle
```json
{
  "workflow_id": "monthly_billing_cycle_workflow",
  "workflow_name": "Monthly Royalty Billing and Collection",
  "trigger_type": "scheduled",
  "schedule": "0 9 1 * *",
  "description": "Generate monthly bills on 1st of every month",
  "steps": [
    {
      "step_id": "request_revenue_declaration",
      "step_name": "Request Revenue Declaration from TPSPs",
      "task_type": "system",
      "description": "Send automated reminders to submit revenue",
      "actions": [
        "identify_active_tpsps",
        "send_revenue_declaration_request",
        "create_draft_declarations"
      ],
      "next_step": "wait_for_declarations"
    },
    {
      "step_id": "wait_for_declarations",
      "step_name": "Wait for Revenue Declarations",
      "task_type": "system",
      "description": "Wait until deadline or all submissions received",
      "wait_condition": "all_declarations_submitted OR deadline_reached",
      "deadline_date": "{{current_month + 5 days}}",
      "next_step": "verify_declarations"
    },
    {
      "step_id": "verify_declarations",
      "step_name": "AI Verify Revenue Declarations",
      "task_type": "ai",
      "agent": "revenue_verifier_agent",
      "description": "Validate declared revenue against historical patterns",
      "input": {
        "declarations": "{{submitted_declarations}}",
        "historical_data": "{{past_6_months_revenue}}"
      },
      "output_schema": {
        "verification_results": {
          "type": "array",
          "items": {
            "declaration_id": "uuid",
            "is_plausible": "boolean",
            "variance_percentage": "float",
            "anomalies": "array",
            "verification_status": "enum"
          }
        }
      },
      "actions": [
        "flag_anomalies_for_manual_review",
        "approve_normal_declarations"
      ],
      "next_step": "calculate_royalty"
    },
    {
      "step_id": "calculate_royalty",
      "step_name": "AI Calculate Royalty Amount",
      "task_type": "ai",
      "agent": "royalty_calculator_agent",
      "description": "Calculate royalty based on model and terms",
      "input": {
        "declarations": "{{verified_declarations}}",
        "noc_terms": "{{noc_documents}}"
      },
      "output_schema": {
        "billing_calculations": {
          "type": "array",
          "items": {
            "tpsp_id": "uuid",
            "gross_revenue": "decimal",
            "net_revenue": "decimal",
            "royalty_amount": "decimal",
            "minimum_guarantee": "decimal",
            "final_amount": "decimal"
          }
        }
      },
      "actions": [
        "create_billing_records"
      ],
      "next_step": "generate_invoices"
    },
    {
      "step_id": "generate_invoices",
      "step_name": "Generate Invoices",
      "task_type": "system",
      "description": "Create PDF invoices",
      "actions": [
        "generate_invoice_numbers",
        "create_invoice_pdfs",
        "upload_to_storage",
        "send_invoices_to_tpsps"
      ],
      "next_step": "track_payments"
    },
    {
      "step_id": "track_payments",
      "step_name": "Track Payment Collection",
      "task_type": "system",
      "description": "Monitor payment status",
      "continuous": true,
      "actions": [
        "send_payment_reminders_before_due_date",
        "mark_overdue_after_due_date",
        "escalate_for_chronic_defaulters"
      ],
      "next_step": null
    }
  ]
}
```

### 2.3 Workflow: Compliance Monitoring
```json
{
  "workflow_id": "compliance_monitoring_workflow",
  "workflow_name": "Periodic TPSP Compliance Check",
  "trigger_type": "scheduled",
  "schedule": "0 10 1 */3 * *",
  "description": "Quarterly compliance checks",
  "steps": [
    {
      "step_id": "identify_tpsps_for_check",
      "step_name": "Identify TPSPs for Compliance Check",
      "task_type": "system",
      "description": "Select TPSPs due for quarterly check",
      "next_step": "review_documents"
    },
    {
      "step_id": "review_documents",
      "step_name": "AI Review Document Validity",
      "task_type": "ai",
      "agent": "compliance_checker_agent",
      "description": "Check document expiries and validity",
      "input": {
        "tpsp_documents": "{{all_documents}}",
        "compliance_requirements": "{{service_type_requirements}}"
      },
      "output_schema": {
        "compliance_results": {
          "type": "array",
          "items": {
            "tpsp_id": "uuid",
            "expired_documents": "array",
            "missing_documents": "array",
            "compliance_score": "float",
            "issues": "array"
          }
        }
      },
      "next_step": "conduct_site_inspection"
    },
    {
      "step_id": "conduct_site_inspection",
      "step_name": "Conduct Physical Inspection",
      "task_type": "human",
      "description": "Field team conducts site visit",
      "optional": true,
      "next_step": "generate_compliance_report"
    },
    {
      "step_id": "generate_compliance_report",
      "step_name": "Generate Compliance Report",
      "task_type": "system",
      "description": "Create compliance check report",
      "actions": [
        "create_compliance_check_record",
        "generate_report_pdf",
        "update_tpsp_compliance_status",
        "send_report_to_tpsp_if_issues"
      ],
      "next_step": null
    }
  ]
}
```

### 2.4 Workflow: NOC Renewal
```json
{
  "workflow_id": "noc_renewal_workflow",
  "workflow_name": "NOC Renewal Process",
  "trigger_type": "time_based",
  "schedule": "0 9 * * *",
  "conditions": [
    {"field": "noc_document.valid_until", "operator": "<=", "value": "NOW() + 90 days"},
    {"field": "noc_document.status", "operator": "==", "value": "active"}
  ],
  "steps": [
    {
      "step_id": "send_renewal_reminder",
      "step_name": "Send Renewal Reminder to TPSP",
      "task_type": "system",
      "description": "Notify TPSP about upcoming NOC expiry",
      "actions": [
        "send_renewal_reminder_email",
        "create_renewal_application_draft"
      ],
      "next_step": null
    }
  ]
}
```

## 3. Rules

### 3.1 Royalty Calculation Rules
```json
{
  "rule_set_id": "royalty_calculation_rules",
  "rules": [
    {
      "rule_id": "percentage_of_revenue_model",
      "description": "Royalty = Net Revenue × Royalty Percentage",
      "model_type": "percentage_of_revenue",
      "formula": "royalty_amount = net_revenue * (royalty_percentage / 100)"
    },
    {
      "rule_id": "minimum_guarantee_plus_revenue_share",
      "description": "Royalty = MAX(Minimum Guarantee, Revenue Share)",
      "model_type": "minimum_guarantee_plus_revenue_share",
      "formula": "royalty_amount = MAX(minimum_guarantee, net_revenue * (royalty_percentage / 100))"
    },
    {
      "rule_id": "fixed_monthly_fee",
      "description": "Fixed monthly fee regardless of revenue",
      "model_type": "fixed_monthly",
      "formula": "royalty_amount = fixed_fee_monthly"
    },
    {
      "rule_id": "per_transaction_model",
      "description": "Fee per transaction",
      "model_type": "per_transaction",
      "formula": "royalty_amount = number_of_transactions * per_transaction_fee"
    }
  ]
}
```

### 3.2 Document Expiry Rules
```json
{
  "rule_set_id": "document_expiry_rules",
  "rules": [
    {
      "rule_id": "remind_90_days_before",
      "description": "Send renewal reminder 90 days before expiry",
      "trigger_days_before_expiry": 90,
      "action": "send_renewal_reminder"
    },
    {
      "rule_id": "remind_30_days_before",
      "description": "Send urgent reminder 30 days before expiry",
      "trigger_days_before_expiry": 30,
      "action": "send_urgent_reminder"
    },
    {
      "rule_id": "suspend_on_expiry",
      "description": "Suspend TPSP operations if critical document expires",
      "critical_documents": ["insurance_policy", "service_license", "fire_noc"],
      "action": "suspend_tpsp_operations"
    }
  ]
}
```

### 3.3 Payment Default Rules
```json
{
  "rule_set_id": "payment_default_rules",
  "rules": [
    {
      "rule_id": "overdue_15_days",
      "description": "Mark as overdue and send first reminder",
      "days_overdue": 15,
      "actions": ["mark_overdue", "send_payment_reminder"]
    },
    {
      "rule_id": "overdue_30_days",
      "description": "Levy late payment penalty",
      "days_overdue": 30,
      "penalty_percentage": 2,
      "actions": ["levy_penalty", "send_final_notice"]
    },
    {
      "rule_id": "overdue_60_days",
      "description": "Suspend operations and initiate recovery",
      "days_overdue": 60,
      "actions": ["suspend_tpsp", "initiate_legal_recovery", "notify_management"]
    }
  ]
}
```

## 4. AI Agents

### 4.1 Document Verifier Agent
```json
{
  "agent_id": "document_verifier_agent",
  "agent_name": "Document Verification Agent",
  "description": "Verify submitted documents for authenticity and validity",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at verifying business documents. Analyze submitted documents to check:\n1. Document authenticity indicators\n2. Completeness of information\n3. Validity dates and expiry\n4. Issuing authority verification\n5. Document format compliance\n6. Cross-reference with TPSP details\n\nFor each document, provide:\n- Verification status (valid/invalid/needs_review)\n- Confidence score\n- Issues found\n- Recommendations",
  "tools": [
    "ocr_extractor",
    "date_validator",
    "gstin_verifier",
    "pan_verifier"
  ],
  "input_schema": {
    "documents": "array",
    "tpsp_details": "object"
  },
  "output_schema": {
    "verification_results": {
      "type": "array",
      "items": {
        "document_id": "uuid",
        "document_type": "string",
        "is_valid": "boolean",
        "issues_found": "array",
        "confidence": "float",
        "extracted_data": "object",
        "verification_notes": "string"
      }
    },
    "overall_status": {"type": "enum", "values": ["all_verified", "some_issues", "major_issues"]},
    "missing_documents": "array"
  },
  "temperature": 0.2,
  "max_tokens": 3000
}
```

### 4.2 Eligibility Checker Agent
```json
{
  "agent_id": "eligibility_checker_agent",
  "agent_name": "TPSP Eligibility Checker",
  "description": "Assess if TPSP meets all eligibility criteria",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at assessing vendor eligibility for airport services. Evaluate based on:\n1. Minimum capital requirements\n2. Required licenses and certifications\n3. Insurance coverage adequacy\n4. Financial stability\n5. Experience in similar services\n6. Compliance history\n7. Blacklist status\n\nProvide eligibility score (0-100), criteria met/not met, risk factors, and recommendation.",
  "tools": [
    "criteria_evaluator",
    "financial_analyzer",
    "risk_assessor"
  ],
  "input_schema": {
    "application": "object",
    "tpsp": "object",
    "documents": "array",
    "service_type_requirements": "object"
  },
  "output_schema": {
    "is_eligible": "boolean",
    "eligibility_score": {"type": "float", "min": 0, "max": 100},
    "criteria_met": "array",
    "criteria_not_met": "array",
    "risk_factors": "array",
    "risk_level": {"type": "enum", "values": ["low", "medium", "high"]},
    "recommendation": "string"
  },
  "temperature": 0.3,
  "max_tokens": 2000
}
```

### 4.3 NOC Generator Agent
```json
{
  "agent_id": "noc_generator_agent",
  "agent_name": "NOC Document Generator",
  "description": "Generate formal NOC documents with terms and conditions",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at creating formal No Objection Certificate (NOC) documents for airport service providers. Generate comprehensive NOC including:\n1. NOC number and reference details\n2. TPSP details\n3. Service authorization details\n4. Validity period\n5. Terms and conditions\n6. Royalty/fee structure\n7. Compliance requirements\n8. Restrictions and limitations\n9. Termination clauses\n10. Standard legal disclaimers\n\nUse formal, legal language appropriate for official documents.",
  "tools": [
    "template_loader",
    "noc_number_generator",
    "pdf_generator"
  ],
  "input_schema": {
    "application": "object",
    "tpsp": "object",
    "approval_details": "object"
  },
  "output_schema": {
    "noc_number": "string",
    "noc_document_path": "string",
    "terms_and_conditions": "array",
    "validity_period": "object"
  },
  "temperature": 0.2,
  "max_tokens": 4000
}
```

### 4.4 Royalty Calculator Agent
```json
{
  "agent_id": "royalty_calculator_agent",
  "agent_name": "Royalty Calculator",
  "description": "Calculate royalty amounts based on revenue and agreement terms",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at calculating royalty and fees for service providers. Handle multiple royalty models:\n1. Percentage of revenue\n2. Minimum guarantee + revenue share\n3. Fixed monthly fee\n4. Per transaction fee\n5. Tiered percentage slabs\n\nPerform accurate calculations, apply GST, handle deductions, and provide detailed breakdown.",
  "tools": [
    "formula_calculator",
    "gst_calculator",
    "deduction_processor"
  ],
  "input_schema": {
    "declarations": "array",
    "noc_terms": "array"
  },
  "output_schema": {
    "billing_calculations": {
      "type": "array",
      "items": {
        "tpsp_id": "uuid",
        "gross_revenue": "decimal",
        "deductions": "decimal",
        "net_revenue": "decimal",
        "royalty_percentage": "decimal",
        "calculated_royalty": "decimal",
        "minimum_guarantee": "decimal",
        "final_royalty_amount": "decimal",
        "gst_amount": "decimal",
        "total_amount_payable": "decimal",
        "calculation_breakdown": "object"
      }
    }
  },
  "temperature": 0.1,
  "max_tokens": 2000
}
```

### 4.5 Compliance Checker Agent
```json
{
  "agent_id": "compliance_checker_agent",
  "agent_name": "Compliance Monitoring Agent",
  "description": "Monitor ongoing compliance with NOC terms and regulations",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at monitoring vendor compliance. Check:\n1. Document validity and expiry\n2. Insurance coverage adequacy\n3. License renewals\n4. Compliance with NOC conditions\n5. Service quality standards\n6. Safety and security requirements\n7. Payment regularity\n\nGenerate compliance score, identify issues (critical vs minor), and recommend corrective actions.",
  "tools": [
    "document_expiry_checker",
    "compliance_rule_matcher",
    "issue_severity_classifier"
  ],
  "input_schema": {
    "tpsp_documents": "array",
    "compliance_requirements": "array",
    "payment_history": "array",
    "noc_terms": "object"
  },
  "output_schema": {
    "compliance_results": {
      "type": "array",
      "items": {
        "tpsp_id": "uuid",
        "expired_documents": "array",
        "expiring_soon_documents": "array",
        "missing_documents": "array",
        "compliance_score": {"type": "float", "min": 0, "max": 100},
        "critical_issues": "array",
        "minor_issues": "array",
        "overall_status": "enum",
        "corrective_actions": "array"
      }
    }
  },
  "temperature": 0.3,
  "max_tokens": 2500
}
```

### 4.6 Revenue Verifier Agent
```json
{
  "agent_id": "revenue_verifier_agent",
  "agent_name": "Revenue Declaration Verifier",
  "description": "Verify plausibility of revenue declarations",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at analyzing revenue patterns and detecting anomalies. Compare declared revenue against:\n1. Historical patterns (previous months)\n2. Seasonal trends\n3. Industry benchmarks\n4. Service capacity\n5. Foot traffic data (if available)\n\nFlag significant variances (>30% deviation), sudden drops, or unrealistic figures. Provide variance analysis and verification recommendation.",
  "tools": [
    "statistical_analyzer",
    "variance_calculator",
    "trend_analyzer"
  ],
  "input_schema": {
    "declarations": "array",
    "historical_data": "array"
  },
  "output_schema": {
    "verification_results": {
      "type": "array",
      "items": {
        "declaration_id": "uuid",
        "tpsp_id": "uuid",
        "declared_revenue": "decimal",
        "expected_range": "object",
        "variance_percentage": "float",
        "is_plausible": "boolean",
        "anomalies": "array",
        "verification_status": "enum",
        "requires_manual_review": "boolean",
        "verification_notes": "string"
      }
    }
  },
  "temperature": 0.3,
  "max_tokens": 2000
}
```

## 5. Triggers

### 5.1 Document Expiry Reminder
```json
{
  "trigger_id": "document_expiry_reminder_trigger",
  "trigger_name": "Document Expiring Soon",
  "trigger_type": "time_based",
  "schedule": "0 9 * * *",
  "conditions": [
    {"field": "document_submission.expiry_date", "operator": "<=", "value": "NOW() + 90 days"},
    {"field": "document_submission.expiry_reminder_sent", "operator": "==", "value": false}
  ],
  "actions": [
    {"action": "send_notification", "notification_template": "document_expiry_reminder"}
  ]
}
```

### 5.2 Payment Overdue Alert
```json
{
  "trigger_id": "payment_overdue_alert_trigger",
  "trigger_name": "Payment Overdue",
  "trigger_type": "time_based",
  "schedule": "0 10 * * *",
  "conditions": [
    {"field": "billing_record.due_date", "operator": "<", "value": "NOW()"},
    {"field": "billing_record.status", "operator": "not_in", "value": ["paid", "cancelled"]}
  ],
  "actions": [
    {"action": "update_status_to_overdue"},
    {"action": "send_notification", "notification_template": "payment_overdue_alert"}
  ]
}
```

### 5.3 NOC Renewal Reminder
```json
{
  "trigger_id": "noc_renewal_reminder_trigger",
  "trigger_name": "NOC Expiring Soon",
  "trigger_type": "time_based",
  "schedule": "0 9 * * *",
  "conditions": [
    {"field": "noc_document.valid_until", "operator": "<=", "value": "NOW() + 90 days"},
    {"field": "noc_document.status", "operator": "==", "value": "active"},
    {"field": "noc_document.renewal_reminder_sent", "operator": "==", "value": false}
  ],
  "actions": [
    {"action": "send_notification", "notification_template": "noc_renewal_reminder"}
  ]
}
```

## 6. Notifications

### 6.1 NOC Issued Notification
```json
{
  "notification_id": "noc_issued_notification",
  "notification_name": "NOC Issued",
  "trigger_event": "noc_issued",
  "channels": ["email", "in_app"],
  "recipients": ["{{tpsp.contact_email}}"],
  "template": {
    "subject": "NOC Issued: {{noc.noc_number}}",
    "body": "Dear {{tpsp.company_name}},\n\nYour No Objection Certificate has been issued successfully.\n\n**NOC Details:**\n- NOC Number: {{noc.noc_number}}\n- Service Type: {{noc.service_type}}\n- Valid From: {{noc.valid_from}}\n- Valid Until: {{noc.valid_until}}\n- Royalty: {{noc.royalty_percentage}}% of net revenue\n{{#if noc.minimum_guarantee_monthly}}\n- Minimum Guarantee: ₹{{noc.minimum_guarantee_monthly}}/month\n{{/if}}\n\n**Next Steps:**\n1. Review and sign the service agreement (attached)\n2. Submit security deposit\n3. Complete operational setup\n\nPlease find the NOC document attached.\n\nBest regards,\nCommercial Operations Team",
    "attachments": ["{{noc.noc_document_path}}"]
  }
}
```

### 6.2 Invoice Generated Notification
```json
{
  "notification_id": "invoice_generated_notification",
  "notification_name": "Monthly Invoice Generated",
  "trigger_event": "invoice_generated",
  "channels": ["email"],
  "recipients": ["{{tpsp.contact_email}}"],
  "template": {
    "subject": "Invoice {{billing.invoice_number}} - {{billing.billing_month}}/{{billing.billing_year}}",
    "body": "Dear {{tpsp.company_name}},\n\nYour royalty invoice for {{billing.billing_month}}/{{billing.billing_year}} has been generated.\n\n**Invoice Details:**\n- Invoice Number: {{billing.invoice_number}}\n- Billing Period: {{billing.billing_period_start}} to {{billing.billing_period_end}}\n- Gross Revenue: ₹{{billing.gross_revenue}}\n- Royalty Amount: ₹{{billing.royalty_amount}}\n- GST @ 18%: ₹{{billing.gst_amount}}\n- **Total Amount Due: ₹{{billing.total_amount}}**\n- Due Date: {{billing.due_date}}\n\n**Payment Details:**\nBank: [Bank Name]\nAccount: [Account Number]\nIFSC: [IFSC Code]\n\nPlease ensure payment by the due date to avoid late payment charges.\n\nInvoice is attached.\n\nBest regards,\nFinance Team",
    "attachments": ["{{billing.invoice_document_path}}"]
  }
}
```

### 6.3 Payment Overdue Alert
```json
{
  "notification_id": "payment_overdue_alert",
  "notification_name": "Payment Overdue",
  "trigger_event": "payment_overdue",
  "channels": ["email", "sms"],
  "recipients": ["{{tpsp.contact_email}}", "{{tpsp.contact_phone}}"],
  "template": {
    "subject": "URGENT: Payment Overdue - Invoice {{billing.invoice_number}}",
    "body": "Dear {{tpsp.company_name}},\n\nThis is to inform you that the payment for invoice {{billing.invoice_number}} is overdue.\n\n**Invoice Details:**\n- Invoice Number: {{billing.invoice_number}}\n- Amount Due: ₹{{billing.balance_due}}\n- Due Date: {{billing.due_date}}\n- Days Overdue: {{days_overdue}}\n\n{{#if penalty_applicable}}\n⚠️ Late payment penalty of {{penalty_percentage}}% will be levied.\n{{/if}}\n\nPlease make the payment immediately to avoid:\n- Additional penalties\n- Suspension of operations\n- Legal action\n\nFor any queries, contact our finance team.\n\nBest regards,\nFinance Team",
    "urgency": "high"
  }
}
```

## 7. Dashboard and Metrics

### 7.1 Dashboard Configuration
```json
{
  "dashboard_id": "tpsp_management_dashboard",
  "dashboard_name": "TPSP Management Dashboard",
  "refresh_interval_seconds": 300,
  "widgets": [
    {
      "widget_id": "total_active_tpsps",
      "widget_type": "metric_card",
      "title": "Active TPSPs",
      "metric": "count(tpsp) WHERE status='active'"
    },
    {
      "widget_id": "pending_applications",
      "widget_type": "metric_card",
      "title": "Pending NOC Applications",
      "metric": "count(noc_application) WHERE status IN ('submitted', 'under_review')"
    },
    {
      "widget_id": "monthly_revenue",
      "widget_type": "metric_card",
      "title": "MTD Royalty Collection",
      "metric": "sum(payment_record.payment_amount) WHERE payment_date >= start_of_current_month",
      "format": "currency"
    },
    {
      "widget_id": "overdue_payments",
      "widget_type": "metric_card",
      "title": "Overdue Payments",
      "metric": "sum(billing_record.balance_due) WHERE status='overdue'",
      "format": "currency",
      "alert_threshold": {"operator": ">", "value": 1000000}
    },
    {
      "widget_id": "compliance_status",
      "widget_type": "pie_chart",
      "title": "TPSP Compliance Status",
      "data_source": "count(tpsp) GROUP BY compliance_status"
    },
    {
      "widget_id": "tpsps_by_service_type",
      "widget_type": "bar_chart",
      "title": "TPSPs by Service Type",
      "data_source": "count(tpsp) WHERE status='active' GROUP BY service_type"
    },
    {
      "widget_id": "monthly_revenue_trend",
      "widget_type": "line_chart",
      "title": "Monthly Royalty Collection (12 Months)",
      "data_source": "revenue_analytics WHERE period_type='monthly' LAST 12 months",
      "x_axis": "period_month",
      "y_axis": "total_royalty_collected"
    },
    {
      "widget_id": "collection_efficiency",
      "widget_type": "metric_card",
      "title": "Collection Efficiency",
      "metric": "(total_royalty_collected / total_royalty_billed) * 100",
      "format": "percentage",
      "target_value": 95
    },
    {
      "widget_id": "expiring_nocs",
      "widget_type": "table",
      "title": "NOCs Expiring in 90 Days",
      "data_source": "noc_document WHERE valid_until BETWEEN NOW() AND NOW()+90 days",
      "columns": ["noc_number", "tpsp_name", "valid_until", "days_remaining"]
    }
  ]
}
```

## 8. Sample Workflow Execution

### Scenario: Airport Lounge Service Provider Onboarding

**Step 1: Application Submission**
```
Company: Luxury Lounges Pvt Ltd
Service: Premium Lounge Operations
Proposed Location: Terminal 2, Departure - Level 3
Space Required: 2000 sqft
Duration: 60 months (5 years)
Estimated Monthly Revenue: ₹50,00,000
```

**Step 2: Documents Uploaded**
```
✅ Incorporation Certificate
✅ GSTIN: 29AABCL1234F1Z5
✅ PAN: AABCL1234F
✅ Lounge License (DGCA)
✅ Liability Insurance: ₹5 Crore
✅ Fire NOC
✅ Bank Guarantee: ₹50 Lakhs
✅ Last 3 Years Audited Financials
```

**Step 3: AI Document Verification**
```json
{
  "verification_results": [
    {"document": "GSTIN", "status": "verified", "confidence": 0.98},
    {"document": "Lounge License", "status": "verified", "expiry": "2027-12-31"},
    {"document": "Insurance", "status": "verified", "coverage_adequate": true},
    {"document": "Financials", "status": "verified", "financial_health": "strong"}
  ],
  "overall_status": "all_verified"
}
```

**Step 4: Eligibility Check**
```json
{
  "is_eligible": true,
  "eligibility_score": 87,
  "criteria_met": [
    "Adequate insurance coverage",
    "Valid DGCA lounge license",
    "Strong financial position (Revenue: ₹15Cr/year)",
    "5+ years experience in lounge operations",
    "No compliance violations"
  ],
  "risk_level": "low",
  "recommendation": "Approve with standard terms"
}
```

**Step 5: Manual Review & Approval**
```
Reviewer: Commercial Manager
Decision: Approved
Terms:
- Duration: 60 months
- Royalty: 12% of net revenue
- Minimum Guarantee: ₹3,00,000/month
- Billing: Monthly
```

**Step 6: NOC Generated**
```
NOC Number: NOC/LOUNGE/2025/034
Valid From: 01-Jan-2026
Valid Until: 31-Dec-2030
Royalty: MAX(₹3,00,000, 12% of net revenue)
Conditions: Maintain 4-star amenities, Minimum seating: 80 pax
```

**Step 7: Service Agreement**
```
Agreement signed digitally
Security Deposit: ₹50,00,000 (received)
Status: Active
```

**Monthly Operations (Month 1):**

**Revenue Declaration:**
```
Month: January 2026
Gross Revenue: ₹52,00,000
Deductions: ₹2,00,000 (complimentary services)
Net Revenue: ₹50,00,000
Submitted: 05-Feb-2026
Status: Verified ✓
```

**Royalty Calculation:**
```
Revenue Share: ₹50,00,000 × 12% = ₹6,00,000
Minimum Guarantee: ₹3,00,000
Final Royalty: MAX(₹6,00,000, ₹3,00,000) = ₹6,00,000
GST @ 18%: ₹1,08,000
Total Invoice: ₹7,08,000
```

**Invoice:**
```
Invoice #: INV/LOUNGE/2026/001
Due Date: 20-Feb-2026
Payment Received: 18-Feb-2026 ✓
Status: Paid
```

**Compliance Check (Quarterly):**
```
All documents valid ✓
Insurance renewed ✓
Lounge license valid until 2027 ✓
Compliance Score: 95/100
Status: Compliant ✓
```

---

**Playbook Version**: 1.0.0
**Last Updated**: 2025-10-21
**Status**: Ready for Implementation
