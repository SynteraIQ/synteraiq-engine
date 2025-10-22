# Vendor Recommendations from ENFA Repository - Playbook Design

## Overview
Leverage existing ENFA (Expression of Interest/Notice for Award) documents from Outlook email repository to recommend potential vendors for specific projects or initiatives. The system extracts vendor information from historical ENFAs, builds a comprehensive vendor knowledge base, and uses AI to recommend the most suitable vendors based on historical data, past performance, domain expertise, and contextual relevance.

## Playbook Metadata
```json
{
  "playbook_id": "vendor_recommendations_enfa",
  "playbook_name": "Vendor Recommendations from ENFA Repository",
  "version": "1.0.0",
  "domain": "procurement",
  "description": "Automated vendor recommendation system leveraging historical ENFA documents and performance data",
  "owner_department": "procurement",
  "status": "active"
}
```

## 1. Entities

### 1.1 ENFA Document
**Purpose**: Historical ENFA/NFA documents from email repository
```json
{
  "entity_id": "enfa_document",
  "schema": {
    "enfa_document_id": {"type": "uuid", "required": true, "primary_key": true},
    "enfa_number": {"type": "string", "required": true},
    "enfa_type": {
      "type": "enum",
      "values": ["enfa", "nfa", "loi", "work_order", "purchase_order"],
      "required": true
    },
    "email_message_id": {"type": "string", "required": false},
    "email_subject": {"type": "string", "required": false},
    "email_received_date": {"type": "datetime", "required": false},
    "email_sender": {"type": "string", "required": false},
    "document_file_path": {"type": "string", "required": true},
    "document_file_type": {"type": "enum", "values": ["pdf", "docx", "xlsx"], "required": true},
    "project_name": {"type": "string", "required": false},
    "project_description": {"type": "text", "required": false},
    "project_category": {"type": "string", "required": false},
    "project_value": {"type": "decimal", "precision": 15, "scale": 2},
    "award_date": {"type": "date", "required": false},
    "completion_date": {"type": "date", "required": false},
    "awarded_vendor_id": {"type": "uuid", "required": false, "foreign_key": "vendor_profile.vendor_id"},
    "awarded_vendor_name": {"type": "string", "required": false},
    "award_value": {"type": "decimal", "precision": 15, "scale": 2},
    "scope_of_work": {"type": "text", "required": false},
    "key_deliverables": {"type": "array", "items": {"type": "string"}},
    "technical_specifications": {"type": "text", "required": false},
    "extracted_data": {"type": "json"},
    "extraction_status": {
      "type": "enum",
      "values": ["pending", "processing", "extracted", "failed", "manually_reviewed"],
      "default": "pending"
    },
    "extraction_confidence": {"type": "float", "min": 0, "max": 1},
    "manually_verified": {"type": "boolean", "default": false},
    "verified_by_user_id": {"type": "uuid", "required": false},
    "verified_at": {"type": "datetime", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["enfa_number", "email_received_date", "awarded_vendor_id", "project_category", "extraction_status"]
}
```

### 1.2 Vendor Profile
**Purpose**: Comprehensive vendor profile built from ENFA history
```json
{
  "entity_id": "vendor_profile",
  "schema": {
    "vendor_id": {"type": "uuid", "required": true, "primary_key": true},
    "vendor_code": {"type": "string", "required": false, "unique": true},
    "vendor_name": {"type": "string", "required": true},
    "vendor_name_variations": {"type": "array", "items": {"type": "string"}},
    "legal_name": {"type": "string", "required": false},
    "vendor_type": {"type": "enum", "values": ["manufacturer", "supplier", "contractor", "consultant", "service_provider"]},
    "registration_number": {"type": "string", "required": false},
    "gstin": {"type": "string", "required": false},
    "pan": {"type": "string", "required": false},
    "contact_email": {"type": "email", "required": false},
    "contact_phone": {"type": "string", "required": false},
    "address": {"type": "text", "required": false},
    "website": {"type": "string", "required": false},
    "primary_categories": {"type": "array", "items": {"type": "string"}},
    "secondary_categories": {"type": "array", "items": {"type": "string"}},
    "capabilities": {"type": "array", "items": {"type": "string"}},
    "certifications": {"type": "array", "items": {"type": "string"}},
    "total_projects_completed": {"type": "integer", "default": 0},
    "total_value_awarded": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "average_project_value": {"type": "decimal", "precision": 15, "scale": 2},
    "first_enfa_date": {"type": "date", "required": false},
    "last_enfa_date": {"type": "date", "required": false},
    "average_performance_score": {"type": "float", "min": 0, "max": 100},
    "quality_rating": {"type": "float", "min": 0, "max": 5},
    "delivery_rating": {"type": "float", "min": 0, "max": 5},
    "price_competitiveness_score": {"type": "float", "min": 0, "max": 100},
    "repeat_business_count": {"type": "integer", "default": 0},
    "project_categories_served": {"type": "json"},
    "typical_project_size": {"type": "enum", "values": ["small", "medium", "large", "enterprise"]},
    "geographic_coverage": {"type": "array", "items": {"type": "string"}},
    "is_blacklisted": {"type": "boolean", "default": false},
    "blacklist_reason": {"type": "text", "required": false},
    "is_preferred_vendor": {"type": "boolean", "default": false},
    "tags": {"type": "array", "items": {"type": "string"}},
    "data_source": {"type": "enum", "values": ["enfa_extraction", "manual_entry", "vendor_registration"], "default": "enfa_extraction"},
    "profile_completeness": {"type": "float", "min": 0, "max": 100},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["vendor_name", "vendor_code", "primary_categories", "is_blacklisted", "is_preferred_vendor"]
}
```

### 1.3 Vendor Performance Record
**Purpose**: Track vendor performance on specific projects
```json
{
  "entity_id": "vendor_performance_record",
  "schema": {
    "performance_id": {"type": "uuid", "required": true, "primary_key": true},
    "enfa_document_id": {"type": "uuid", "required": true, "foreign_key": "enfa_document.enfa_document_id"},
    "vendor_id": {"type": "uuid", "required": true, "foreign_key": "vendor_profile.vendor_id"},
    "project_name": {"type": "string", "required": true},
    "project_category": {"type": "string", "required": true},
    "award_value": {"type": "decimal", "precision": 15, "scale": 2},
    "award_date": {"type": "date", "required": true},
    "planned_completion_date": {"type": "date", "required": false},
    "actual_completion_date": {"type": "date", "required": false},
    "delivery_status": {
      "type": "enum",
      "values": ["on_time", "delayed", "early", "in_progress", "unknown"],
      "default": "unknown"
    },
    "delay_days": {"type": "integer", "default": 0},
    "quality_score": {"type": "float", "min": 0, "max": 100},
    "delivery_score": {"type": "float", "min": 0, "max": 100},
    "compliance_score": {"type": "float", "min": 0, "max": 100},
    "overall_score": {"type": "float", "min": 0, "max": 100},
    "issues_reported": {"type": "array", "items": {"type": "string"}},
    "issues_count": {"type": "integer", "default": 0},
    "escalations_count": {"type": "integer", "default": 0},
    "penalties_applied": {"type": "boolean", "default": false},
    "penalty_amount": {"type": "decimal", "precision": 15, "scale": 2, "default": 0},
    "positive_feedback": {"type": "text", "required": false},
    "negative_feedback": {"type": "text", "required": false},
    "would_recommend": {"type": "boolean", "default": true},
    "data_source": {"type": "enum", "values": ["enfa_extraction", "manual_evaluation", "system_inference"]},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["enfa_document_id", "vendor_id", "project_category", "award_date"]
}
```

### 1.4 Project Requirement
**Purpose**: New project for which vendor recommendations are needed
```json
{
  "entity_id": "project_requirement",
  "schema": {
    "requirement_id": {"type": "uuid", "required": true, "primary_key": true},
    "requirement_number": {"type": "string", "required": true, "unique": true},
    "project_name": {"type": "string", "required": true},
    "project_description": {"type": "text", "required": true},
    "project_category": {"type": "string", "required": true},
    "project_subcategory": {"type": "string", "required": false},
    "scope_of_work": {"type": "text", "required": true},
    "key_deliverables": {"type": "array", "items": {"type": "string"}},
    "technical_requirements": {"type": "text", "required": false},
    "quality_standards": {"type": "text", "required": false},
    "estimated_budget": {"type": "decimal", "precision": 15, "scale": 2},
    "budget_range_min": {"type": "decimal", "precision": 15, "scale": 2},
    "budget_range_max": {"type": "decimal", "precision": 15, "scale": 2},
    "required_start_date": {"type": "date", "required": false},
    "required_completion_date": {"type": "date", "required": false},
    "project_duration_days": {"type": "integer", "required": false},
    "location": {"type": "string", "required": false},
    "required_certifications": {"type": "array", "items": {"type": "string"}},
    "required_experience_years": {"type": "integer", "required": false},
    "preferred_vendor_characteristics": {"type": "text", "required": false},
    "exclusions": {"type": "text", "required": false},
    "priority": {"type": "enum", "values": ["low", "medium", "high", "urgent"], "default": "medium"},
    "status": {
      "type": "enum",
      "values": ["draft", "submitted", "recommendations_requested", "recommendations_ready", "vendors_shortlisted", "rfp_issued", "closed"],
      "default": "draft"
    },
    "requested_by_user_id": {"type": "uuid", "required": true},
    "requested_by_department": {"type": "string", "required": true},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["requirement_number", "project_category", "status", "requested_by_department"]
}
```

### 1.5 Vendor Recommendation
**Purpose**: AI-generated vendor recommendations for a project
```json
{
  "entity_id": "vendor_recommendation",
  "schema": {
    "recommendation_id": {"type": "uuid", "required": true, "primary_key": true},
    "requirement_id": {"type": "uuid", "required": true, "foreign_key": "project_requirement.requirement_id"},
    "vendor_id": {"type": "uuid", "required": true, "foreign_key": "vendor_profile.vendor_id"},
    "recommendation_rank": {"type": "integer", "required": true},
    "match_score": {"type": "float", "min": 0, "max": 100, "required": true},
    "recommendation_confidence": {"type": "float", "min": 0, "max": 1},
    "match_reasons": {"type": "array", "items": {"type": "string"}},
    "category_match_score": {"type": "float", "min": 0, "max": 100},
    "experience_match_score": {"type": "float", "min": 0, "max": 100},
    "performance_score": {"type": "float", "min": 0, "max": 100},
    "budget_compatibility_score": {"type": "float", "min": 0, "max": 100},
    "similar_projects": {
      "type": "array",
      "items": {
        "enfa_id": "uuid",
        "project_name": "string",
        "project_value": "decimal",
        "similarity_score": "float"
      }
    },
    "similar_projects_count": {"type": "integer", "default": 0},
    "total_relevant_experience": {"type": "integer"},
    "average_past_performance": {"type": "float", "min": 0, "max": 100},
    "price_competitiveness": {"type": "enum", "values": ["very_low", "low", "moderate", "high", "very_high"]},
    "risk_factors": {"type": "array", "items": {"type": "string"}},
    "risk_level": {"type": "enum", "values": ["low", "medium", "high"]},
    "strengths": {"type": "array", "items": {"type": "string"}},
    "weaknesses": {"type": "array", "items": {"type": "string"}},
    "recommendation_notes": {"type": "text", "required": false},
    "is_shortlisted": {"type": "boolean", "default": false},
    "shortlisted_by_user_id": {"type": "uuid", "required": false},
    "shortlisted_at": {"type": "datetime", "required": false},
    "rejection_reason": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["requirement_id", "vendor_id", "recommendation_rank", "match_score", "is_shortlisted"]
}
```

### 1.6 Category Master
**Purpose**: Project categories and subcategories taxonomy
```json
{
  "entity_id": "category_master",
  "schema": {
    "category_id": {"type": "uuid", "required": true, "primary_key": true},
    "category_name": {"type": "string", "required": true},
    "category_code": {"type": "string", "required": false},
    "parent_category_id": {"type": "uuid", "required": false, "foreign_key": "category_master.category_id"},
    "category_level": {"type": "integer", "required": true},
    "category_path": {"type": "string", "required": false},
    "keywords": {"type": "array", "items": {"type": "string"}},
    "similar_categories": {"type": "array", "items": {"type": "uuid"}},
    "typical_budget_range": {"type": "json", "schema": {"min": "decimal", "max": "decimal"}},
    "typical_duration_days": {"type": "integer", "required": false},
    "is_active": {"type": "boolean", "default": true},
    "workspace_id": {"type": "uuid", "required": false},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["category_name", "parent_category_id", "category_level"],
  "predefined_categories": [
    {
      "name": "Civil Works",
      "subcategories": ["Building Construction", "Renovation", "Interior Fitout", "Landscaping", "Road & Drainage"]
    },
    {
      "name": "Electrical Works",
      "subcategories": ["Electrical Installation", "Lighting Systems", "Power Distribution", "Generator Installation"]
    },
    {
      "name": "IT & Technology",
      "subcategories": ["Software Development", "Hardware Procurement", "Network Infrastructure", "Cloud Services", "Cybersecurity"]
    },
    {
      "name": "Mechanical Works",
      "subcategories": ["HVAC Installation", "Plumbing", "Fire Fighting Systems", "Elevator Installation"]
    },
    {
      "name": "Consulting Services",
      "subcategories": ["Management Consulting", "Technical Consulting", "Legal Advisory", "Financial Advisory"]
    },
    {
      "name": "Security Systems",
      "subcategories": ["CCTV Installation", "Access Control", "Baggage Screening", "Perimeter Security"]
    },
    {
      "name": "Airport Operations",
      "subcategories": ["Ground Handling Equipment", "Passenger Boarding Bridges", "Baggage Handling Systems", "Apron Equipment"]
    }
  ]
}
```

### 1.7 Vendor Shortlist
**Purpose**: Final shortlisted vendors for RFP/tender
```json
{
  "entity_id": "vendor_shortlist",
  "schema": {
    "shortlist_id": {"type": "uuid", "required": true, "primary_key": true},
    "requirement_id": {"type": "uuid", "required": true, "foreign_key": "project_requirement.requirement_id"},
    "shortlist_date": {"type": "date", "required": true},
    "shortlisted_vendors": {"type": "array", "items": {"type": "uuid"}},
    "total_vendors_shortlisted": {"type": "integer", "default": 0},
    "shortlist_criteria": {"type": "text", "required": false},
    "approved_by_user_id": {"type": "uuid", "required": false},
    "approved_at": {"type": "datetime", "required": false},
    "rfp_issued": {"type": "boolean", "default": false},
    "rfp_issue_date": {"type": "date", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true},
    "updated_at": {"type": "datetime", "required": true}
  },
  "indexes": ["requirement_id", "shortlist_date"]
}
```

### 1.8 ENFA Extraction Log
**Purpose**: Track ENFA document processing and extraction
```json
{
  "entity_id": "enfa_extraction_log",
  "schema": {
    "log_id": {"type": "uuid", "required": true, "primary_key": true},
    "enfa_document_id": {"type": "uuid", "required": true, "foreign_key": "enfa_document.enfa_document_id"},
    "extraction_type": {"type": "enum", "values": ["initial", "retry", "manual_correction"]},
    "extraction_agent": {"type": "string", "required": true},
    "extraction_started_at": {"type": "datetime", "required": true},
    "extraction_completed_at": {"type": "datetime", "required": false},
    "extraction_duration_seconds": {"type": "integer", "required": false},
    "extraction_status": {"type": "enum", "values": ["success", "partial", "failed"]},
    "fields_extracted": {"type": "array", "items": {"type": "string"}},
    "fields_failed": {"type": "array", "items": {"type": "string"}},
    "confidence_scores": {"type": "json"},
    "error_message": {"type": "text", "required": false},
    "workspace_id": {"type": "uuid", "required": true},
    "created_at": {"type": "datetime", "required": true}
  },
  "indexes": ["enfa_document_id", "extraction_status", "extraction_started_at"]
}
```

## 2. Workflows

### 2.1 Main Workflow: ENFA Repository Build and Vendor Recommendation
```json
{
  "workflow_id": "enfa_vendor_recommendation_workflow",
  "workflow_name": "ENFA Repository Build and Vendor Recommendation",
  "trigger_type": "event",
  "trigger_event": "project_requirement_created",
  "steps": [
    {
      "step_id": "monitor_outlook_inbox",
      "step_name": "Monitor Outlook for ENFA Documents",
      "task_type": "system",
      "description": "Continuously scan Outlook inbox for ENFA/NFA emails",
      "email_filters": {
        "subject_contains": ["ENFA", "NFA", "Notice for Award", "Letter of Intent", "Work Order"],
        "has_attachments": true,
        "from_domains": ["procurement", "internal"]
      },
      "actions": [
        "identify_enfa_emails",
        "download_attachments",
        "create_enfa_document_records"
      ],
      "runs_continuously": true,
      "next_step": "extract_enfa_data"
    },
    {
      "step_id": "extract_enfa_data",
      "step_name": "AI Extract Data from ENFA Documents",
      "task_type": "ai",
      "agent": "enfa_parser_agent",
      "description": "Extract structured data from ENFA PDFs/documents",
      "input": {
        "document_path": "{{enfa_document.document_file_path}}",
        "document_type": "{{enfa_document.document_file_type}}"
      },
      "output_schema": {
        "enfa_number": "string",
        "project_name": "string",
        "project_description": "string",
        "project_category": "string",
        "awarded_vendor_name": "string",
        "vendor_contact_details": "object",
        "award_value": "decimal",
        "award_date": "date",
        "scope_of_work": "string",
        "key_deliverables": "array",
        "technical_specifications": "string",
        "extraction_confidence": "float"
      },
      "actions": [
        "update_enfa_document_with_extracted_data",
        "create_extraction_log"
      ],
      "next_step": "identify_or_create_vendor"
    },
    {
      "step_id": "identify_or_create_vendor",
      "step_name": "Identify or Create Vendor Profile",
      "task_type": "ai",
      "agent": "vendor_matching_agent",
      "description": "Match extracted vendor to existing profile or create new",
      "input": {
        "vendor_name": "{{extracted_data.awarded_vendor_name}}",
        "vendor_details": "{{extracted_data.vendor_contact_details}}",
        "existing_vendors": "{{all_vendor_profiles}}"
      },
      "output_schema": {
        "is_existing_vendor": "boolean",
        "matched_vendor_id": "uuid",
        "match_confidence": "float",
        "suggested_vendor_name": "string"
      },
      "actions": [
        "match_to_existing_vendor_or_create_new",
        "link_enfa_to_vendor"
      ],
      "next_step": "enrich_vendor_profile"
    },
    {
      "step_id": "enrich_vendor_profile",
      "step_name": "Enrich Vendor Profile",
      "task_type": "ai",
      "agent": "vendor_profiler_agent",
      "description": "Update vendor profile with ENFA data",
      "input": {
        "vendor_id": "{{vendor_id}}",
        "enfa_data": "{{extracted_data}}",
        "existing_profile": "{{vendor_profile}}"
      },
      "output_schema": {
        "updated_categories": "array",
        "updated_capabilities": "array",
        "updated_project_count": "integer",
        "updated_total_value": "decimal",
        "inferred_strengths": "array"
      },
      "actions": [
        "update_vendor_categories",
        "update_vendor_capabilities",
        "increment_project_count",
        "add_to_total_value_awarded",
        "update_geographic_coverage",
        "calculate_profile_completeness"
      ],
      "next_step": "create_performance_record"
    },
    {
      "step_id": "create_performance_record",
      "step_name": "Create Vendor Performance Record",
      "task_type": "system",
      "description": "Create performance tracking record for this project",
      "actions": [
        "create_performance_record",
        "infer_performance_from_enfa_data",
        "link_to_vendor_and_enfa"
      ],
      "next_step": null
    }
  ]
}
```

### 2.2 Workflow: Generate Vendor Recommendations
```json
{
  "workflow_id": "generate_vendor_recommendations_workflow",
  "workflow_name": "Generate Vendor Recommendations for New Project",
  "trigger_entity": "project_requirement",
  "trigger_event": "recommendations_requested",
  "steps": [
    {
      "step_id": "submit_project_requirement",
      "step_name": "Submit Project Requirement",
      "task_type": "human",
      "description": "User submits new project requirement",
      "form_fields": [
        {"field": "project_name", "type": "text", "required": true},
        {"field": "project_description", "type": "textarea", "required": true},
        {"field": "project_category", "type": "select", "required": true},
        {"field": "scope_of_work", "type": "textarea", "required": true},
        {"field": "key_deliverables", "type": "array", "required": false},
        {"field": "technical_requirements", "type": "textarea", "required": false},
        {"field": "estimated_budget", "type": "number", "required": true},
        {"field": "required_completion_date", "type": "date", "required": false},
        {"field": "required_certifications", "type": "multi_select", "required": false}
      ],
      "actions": [
        "generate_requirement_number",
        "create_project_requirement_record"
      ],
      "next_step": "analyze_requirement"
    },
    {
      "step_id": "analyze_requirement",
      "step_name": "AI Analyze Project Requirement",
      "task_type": "ai",
      "agent": "requirement_analyzer_agent",
      "description": "Analyze and classify project requirement",
      "input": {
        "requirement": "{{project_requirement}}"
      },
      "output_schema": {
        "primary_category": "string",
        "secondary_categories": "array",
        "extracted_keywords": "array",
        "complexity_level": "enum",
        "estimated_vendor_pool_size": "integer",
        "critical_success_factors": "array"
      },
      "actions": [
        "classify_requirement",
        "extract_keywords",
        "identify_critical_factors"
      ],
      "next_step": "find_similar_projects"
    },
    {
      "step_id": "find_similar_projects",
      "step_name": "Find Similar Historical Projects",
      "task_type": "ai",
      "agent": "similarity_matcher_agent",
      "description": "Find similar past projects from ENFA repository",
      "input": {
        "current_requirement": "{{project_requirement}}",
        "enfa_repository": "{{all_enfa_documents}}",
        "similarity_threshold": 0.6
      },
      "output_schema": {
        "similar_projects": {
          "type": "array",
          "items": {
            "enfa_id": "uuid",
            "project_name": "string",
            "similarity_score": "float",
            "similarity_reasons": "array",
            "awarded_vendor_id": "uuid"
          }
        }
      },
      "actions": [
        "calculate_similarity_scores",
        "rank_similar_projects"
      ],
      "next_step": "generate_vendor_recommendations"
    },
    {
      "step_id": "generate_vendor_recommendations",
      "step_name": "AI Generate Vendor Recommendations",
      "task_type": "ai",
      "agent": "vendor_recommendation_agent",
      "description": "Recommend top vendors based on analysis",
      "input": {
        "requirement": "{{project_requirement}}",
        "similar_projects": "{{similar_projects}}",
        "vendor_profiles": "{{all_vendor_profiles}}",
        "vendor_performance_records": "{{performance_records}}",
        "top_n": 10
      },
      "output_schema": {
        "recommendations": {
          "type": "array",
          "items": {
            "vendor_id": "uuid",
            "match_score": "float",
            "match_reasons": "array",
            "category_match_score": "float",
            "experience_match_score": "float",
            "performance_score": "float",
            "budget_compatibility_score": "float",
            "similar_projects": "array",
            "strengths": "array",
            "weaknesses": "array",
            "risk_factors": "array",
            "recommendation_notes": "string"
          }
        }
      },
      "actions": [
        "create_vendor_recommendation_records",
        "rank_vendors_by_match_score",
        "update_requirement_status_to_recommendations_ready"
      ],
      "next_step": "present_recommendations"
    },
    {
      "step_id": "present_recommendations",
      "step_name": "Present Recommendations to User",
      "task_type": "human",
      "description": "Show vendor recommendations to procurement team",
      "assigned_to": "{{requirement.requested_by_user_id}}",
      "ui_view": "vendor_recommendation_view",
      "form_fields": [
        {"field": "shortlisted_vendor_ids", "type": "multi_select", "options": "{{recommendations}}", "required": true},
        {"field": "additional_vendors", "type": "vendor_search", "required": false},
        {"field": "shortlist_justification", "type": "textarea", "required": false}
      ],
      "actions": [
        "mark_vendors_as_shortlisted",
        "create_vendor_shortlist_record"
      ],
      "next_step": "generate_rfp_invitation"
    },
    {
      "step_id": "generate_rfp_invitation",
      "step_name": "Generate RFP Invitation",
      "task_type": "system",
      "description": "Generate invitation emails for shortlisted vendors",
      "actions": [
        "generate_rfp_documents",
        "send_rfp_invitations_to_shortlisted_vendors",
        "create_calendar_reminders",
        "update_requirement_status_to_rfp_issued"
      ],
      "next_step": null
    }
  ]
}
```

### 2.3 Workflow: Manual Vendor Performance Update
```json
{
  "workflow_id": "manual_performance_update_workflow",
  "workflow_name": "Manual Vendor Performance Update",
  "trigger_type": "manual",
  "description": "Allow users to manually update vendor performance data",
  "steps": [
    {
      "step_id": "select_vendor_project",
      "step_name": "Select Vendor and Project",
      "task_type": "human",
      "description": "User selects vendor and project for performance update",
      "next_step": "update_performance_data"
    },
    {
      "step_id": "update_performance_data",
      "step_name": "Update Performance Data",
      "task_type": "human",
      "description": "User provides performance ratings and feedback",
      "form_fields": [
        {"field": "quality_score", "type": "number", "min": 0, "max": 100},
        {"field": "delivery_score", "type": "number", "min": 0, "max": 100},
        {"field": "compliance_score", "type": "number", "min": 0, "max": 100},
        {"field": "delivery_status", "type": "select"},
        {"field": "issues_reported", "type": "textarea"},
        {"field": "positive_feedback", "type": "textarea"},
        {"field": "negative_feedback", "type": "textarea"},
        {"field": "would_recommend", "type": "checkbox"}
      ],
      "actions": [
        "update_performance_record",
        "recalculate_vendor_average_scores",
        "update_vendor_ratings"
      ],
      "next_step": null
    }
  ]
}
```

## 3. Rules

### 3.1 Vendor Matching Rules
```json
{
  "rule_set_id": "vendor_matching_rules",
  "rules": [
    {
      "rule_id": "exact_name_match",
      "description": "Exact vendor name match (case insensitive)",
      "match_confidence": 0.95,
      "priority": 1
    },
    {
      "rule_id": "fuzzy_name_match",
      "description": "Fuzzy name matching with >80% similarity",
      "match_confidence": 0.75,
      "threshold": 0.8,
      "priority": 2
    },
    {
      "rule_id": "gstin_match",
      "description": "GSTIN exact match",
      "match_confidence": 0.98,
      "priority": 1
    },
    {
      "rule_id": "name_variation_match",
      "description": "Match against known name variations",
      "match_confidence": 0.90,
      "priority": 2
    }
  ]
}
```

### 3.2 Recommendation Scoring Rules
```json
{
  "rule_set_id": "recommendation_scoring_rules",
  "scoring_formula": "match_score = (category_match * 0.30) + (experience_match * 0.25) + (performance_score * 0.30) + (budget_compatibility * 0.15)",
  "rules": [
    {
      "rule_id": "category_exact_match",
      "description": "Vendor has exact category match",
      "category_match_score": 100,
      "weight": 0.30
    },
    {
      "rule_id": "category_related_match",
      "description": "Vendor has related category experience",
      "category_match_score": 70,
      "weight": 0.30
    },
    {
      "rule_id": "experience_calculation",
      "description": "Experience based on number of similar projects",
      "formula": "min((similar_projects_count / 5) * 100, 100)",
      "weight": 0.25
    },
    {
      "rule_id": "performance_threshold",
      "description": "Vendor must have average performance > 60",
      "condition": "vendor.average_performance_score > 60",
      "disqualify_if_false": false,
      "penalty_score": -20
    },
    {
      "rule_id": "blacklist_exclusion",
      "description": "Blacklisted vendors are excluded",
      "condition": "vendor.is_blacklisted == false",
      "disqualify_if_false": true
    },
    {
      "rule_id": "budget_compatibility",
      "description": "Vendor's past project sizes match budget",
      "formula": "calculate_budget_compatibility(vendor.average_project_value, requirement.estimated_budget)",
      "weight": 0.15
    },
    {
      "rule_id": "preferred_vendor_boost",
      "description": "Boost score for preferred vendors",
      "condition": "vendor.is_preferred_vendor == true",
      "bonus_score": 10
    }
  ]
}
```

### 3.3 Similar Project Matching Rules
```json
{
  "rule_set_id": "similar_project_matching_rules",
  "similarity_calculation": "cosine_similarity + keyword_overlap + category_match",
  "rules": [
    {
      "rule_id": "category_must_match",
      "description": "Primary category must match or be related",
      "mandatory": true,
      "minimum_score": 0.5
    },
    {
      "rule_id": "budget_range_similarity",
      "description": "Project budgets should be within same order of magnitude",
      "tolerance_factor": 3,
      "scoring": "budget_similarity = 1 - (abs(log10(budget1) - log10(budget2)) / 2)"
    },
    {
      "rule_id": "keyword_overlap",
      "description": "At least 30% keyword overlap required",
      "minimum_overlap": 0.3
    }
  ]
}
```

## 4. AI Agents

### 4.1 ENFA Parser Agent
```json
{
  "agent_id": "enfa_parser_agent",
  "agent_name": "ENFA Document Parser",
  "description": "Extract structured data from ENFA/NFA documents",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at extracting structured information from ENFA (Expression of Interest/Notice for Award) and NFA (Notice for Award) documents. Extract:\n1. ENFA/NFA number\n2. Project name and description\n3. Project category/type\n4. Awarded vendor name and contact details\n5. Award value and currency\n6. Award date\n7. Project scope of work\n8. Key deliverables\n9. Technical specifications\n10. Timelines and milestones\n11. Payment terms\n12. Performance criteria\n\nHandle multiple document formats (PDF, Word, scanned documents). Be precise with numbers, dates, and vendor names.",
  "tools": [
    "pdf_text_extractor",
    "table_extractor",
    "date_parser",
    "currency_parser",
    "entity_recognizer"
  ],
  "input_schema": {
    "document_path": "string",
    "document_type": "enum"
  },
  "output_schema": {
    "enfa_number": "string",
    "project_name": "string",
    "project_description": "string",
    "project_category": "string",
    "awarded_vendor_name": "string",
    "vendor_contact_details": {
      "email": "string",
      "phone": "string",
      "address": "string",
      "gstin": "string",
      "pan": "string"
    },
    "award_value": "decimal",
    "currency": "string",
    "award_date": "date",
    "scope_of_work": "string",
    "key_deliverables": "array",
    "technical_specifications": "string",
    "planned_start_date": "date",
    "planned_completion_date": "date",
    "payment_terms": "string",
    "extraction_confidence": "float",
    "fields_with_low_confidence": "array"
  },
  "temperature": 0.1,
  "max_tokens": 8000
}
```

### 4.2 Vendor Matching Agent
```json
{
  "agent_id": "vendor_matching_agent",
  "agent_name": "Vendor Name Matching Engine",
  "description": "Match extracted vendor names to existing vendor profiles",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at matching vendor names from documents to existing vendor database. Handle:\n1. Spelling variations (e.g., 'Pvt Ltd' vs 'Private Limited')\n2. Abbreviations (e.g., 'Tech' vs 'Technologies')\n3. Name reordering\n4. Special characters and spacing\n5. Legal entity variations\n\nProvide match confidence score. If no good match found (confidence < 0.7), suggest creating new vendor profile.",
  "tools": [
    "fuzzy_string_matcher",
    "name_normalizer",
    "vendor_database_lookup"
  ],
  "input_schema": {
    "vendor_name": "string",
    "vendor_details": "object",
    "existing_vendors": "array"
  },
  "output_schema": {
    "is_existing_vendor": "boolean",
    "matched_vendor_id": "uuid",
    "match_confidence": "float",
    "matching_method": "enum",
    "suggested_vendor_name": "string",
    "potential_matches": "array"
  },
  "temperature": 0.2,
  "max_tokens": 1000
}
```

### 4.3 Vendor Profiler Agent
```json
{
  "agent_id": "vendor_profiler_agent",
  "agent_name": "Vendor Profile Enrichment Agent",
  "description": "Enrich vendor profiles with data from ENFA documents",
  "agent_type": "llm",
  "model": "gpt-4o-mini",
  "system_prompt": "You are an expert at building comprehensive vendor profiles from historical project data. Analyze ENFA data to:\n1. Identify vendor capabilities and specializations\n2. Categorize vendor expertise (primary and secondary categories)\n3. Infer vendor strengths from project types\n4. Determine typical project size/value range\n5. Identify geographic coverage\n6. Tag vendor with relevant keywords\n\nUse cumulative learning - update existing profile intelligently without losing historical context.",
  "tools": [
    "category_classifier",
    "keyword_extractor",
    "capability_inferencer"
  ],
  "input_schema": {
    "vendor_id": "uuid",
    "enfa_data": "object",
    "existing_profile": "object"
  },
  "output_schema": {
    "updated_categories": "array",
    "updated_capabilities": "array",
    "updated_project_count": "integer",
    "updated_total_value": "decimal",
    "updated_average_value": "decimal",
    "inferred_strengths": "array",
    "suggested_tags": "array",
    "geographic_coverage": "array"
  },
  "temperature": 0.3,
  "max_tokens": 2000
}
```

### 4.4 Requirement Analyzer Agent
```json
{
  "agent_id": "requirement_analyzer_agent",
  "agent_name": "Project Requirement Analyzer",
  "description": "Analyze new project requirements and classify them",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at analyzing project requirements for vendor recommendation. Analyze the requirement to:\n1. Classify into primary and secondary categories\n2. Extract key technical keywords\n3. Identify critical success factors\n4. Assess complexity level\n5. Estimate suitable vendor pool size\n6. Identify special requirements (certifications, experience, etc.)\n\nBe thorough in understanding both explicit and implicit requirements.",
  "tools": [
    "category_classifier",
    "keyword_extractor",
    "complexity_assessor"
  ],
  "input_schema": {
    "requirement": "object"
  },
  "output_schema": {
    "primary_category": "string",
    "secondary_categories": "array",
    "extracted_keywords": "array",
    "complexity_level": {"type": "enum", "values": ["simple", "moderate", "complex", "highly_complex"]},
    "estimated_vendor_pool_size": "integer",
    "critical_success_factors": "array",
    "special_requirements": {
      "certifications_needed": "array",
      "minimum_experience_years": "integer",
      "geographic_constraints": "array"
    }
  },
  "temperature": 0.3,
  "max_tokens": 2000
}
```

### 4.5 Similarity Matcher Agent
```json
{
  "agent_id": "similarity_matcher_agent",
  "agent_name": "Project Similarity Matcher",
  "description": "Find similar historical projects from ENFA repository",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert at finding similar projects based on multi-dimensional similarity. Compare projects on:\n1. Category match (primary and secondary)\n2. Scope of work similarity (semantic understanding)\n3. Technical requirements overlap\n4. Project scale/budget similarity\n5. Deliverables similarity\n6. Keywords overlap\n\nUse semantic understanding to find truly similar projects, not just keyword matches. Provide similarity score (0-1) and clear reasons for match.",
  "tools": [
    "semantic_similarity_calculator",
    "keyword_overlap_calculator",
    "budget_comparator"
  ],
  "input_schema": {
    "current_requirement": "object",
    "enfa_repository": "array",
    "similarity_threshold": "float"
  },
  "output_schema": {
    "similar_projects": {
      "type": "array",
      "items": {
        "enfa_id": "uuid",
        "project_name": "string",
        "project_category": "string",
        "similarity_score": "float",
        "similarity_reasons": "array",
        "awarded_vendor_id": "uuid",
        "awarded_vendor_name": "string",
        "award_value": "decimal"
      }
    }
  },
  "temperature": 0.4,
  "max_tokens": 3000
}
```

### 4.6 Vendor Recommendation Agent
```json
{
  "agent_id": "vendor_recommendation_agent",
  "agent_name": "Vendor Recommendation Engine",
  "description": "Generate intelligent vendor recommendations based on multi-factor analysis",
  "agent_type": "llm",
  "model": "gpt-4o",
  "system_prompt": "You are an expert procurement analyst recommending vendors for projects. Consider:\n1. Category/domain expertise match\n2. Experience with similar projects (quality and quantity)\n3. Historical performance ratings\n4. Budget compatibility (past project sizes)\n5. Delivery track record\n6. Quality ratings\n7. Repeat business (indicates satisfaction)\n8. Risk factors (blacklisting, poor performance, limited experience)\n\nProvide holistic recommendations with:\n- Match score (0-100)\n- Clear reasoning (strengths, weaknesses)\n- Risk assessment\n- Confidence level\n\nBalance experience with performance - a vendor with fewer projects but excellent performance may be better than one with many average projects.",
  "tools": [
    "match_score_calculator",
    "risk_assessor",
    "budget_compatibility_checker"
  ],
  "input_schema": {
    "requirement": "object",
    "similar_projects": "array",
    "vendor_profiles": "array",
    "vendor_performance_records": "array",
    "top_n": "integer"
  },
  "output_schema": {
    "recommendations": {
      "type": "array",
      "items": {
        "vendor_id": "uuid",
        "vendor_name": "string",
        "match_score": "float",
        "recommendation_confidence": "float",
        "match_reasons": "array",
        "category_match_score": "float",
        "experience_match_score": "float",
        "performance_score": "float",
        "budget_compatibility_score": "float",
        "similar_projects": {
          "type": "array",
          "items": {
            "project_name": "string",
            "project_value": "decimal",
            "similarity_score": "float",
            "performance_rating": "float"
          }
        },
        "similar_projects_count": "integer",
        "total_relevant_experience": "integer",
        "average_past_performance": "float",
        "price_competitiveness": "enum",
        "risk_factors": "array",
        "risk_level": "enum",
        "strengths": "array",
        "weaknesses": "array",
        "recommendation_notes": "string"
      }
    }
  },
  "temperature": 0.3,
  "max_tokens": 4000
}
```

## 5. Triggers

### 5.1 ENFA Email Monitoring Trigger
```json
{
  "trigger_id": "enfa_email_monitoring_trigger",
  "trigger_name": "New ENFA Email Received",
  "trigger_type": "event",
  "event_source": "email_monitoring",
  "event_type": "new_email",
  "conditions": [
    {"field": "subject", "operator": "contains_any", "value": ["ENFA", "NFA", "Notice for Award", "Letter of Intent"]},
    {"field": "has_attachments", "operator": "==", "value": true}
  ],
  "actions": [
    {"action": "start_workflow", "workflow_id": "enfa_vendor_recommendation_workflow", "start_step": "extract_enfa_data"}
  ]
}
```

### 5.2 Daily ENFA Processing Trigger
```json
{
  "trigger_id": "daily_enfa_processing_trigger",
  "trigger_name": "Daily ENFA Document Processing",
  "trigger_type": "time_based",
  "schedule": "0 2 * * *",
  "description": "Process any pending ENFA documents daily at 2 AM",
  "conditions": [
    {"field": "enfa_document.extraction_status", "operator": "==", "value": "pending"}
  ],
  "actions": [
    {"action": "batch_process_enfa_documents"}
  ]
}
```

### 5.3 Vendor Profile Update Trigger
```json
{
  "trigger_id": "vendor_profile_update_trigger",
  "trigger_name": "Vendor Profile Updated",
  "trigger_type": "event",
  "event_source": "enfa_document",
  "event_type": "extraction_completed",
  "actions": [
    {"action": "continue_workflow", "step_id": "enrich_vendor_profile"}
  ]
}
```

## 6. Notifications

### 6.1 Vendor Recommendations Ready
```json
{
  "notification_id": "vendor_recommendations_ready",
  "notification_name": "Vendor Recommendations Ready",
  "trigger_event": "vendor_recommendations_generated",
  "channels": ["email", "in_app"],
  "recipients": ["{{requirement.requested_by_user_id}}", "{{procurement_team}}"],
  "template": {
    "subject": "Vendor Recommendations Ready: {{requirement.project_name}}",
    "body": "Vendor recommendations have been generated for your project requirement.\n\n**Project:** {{requirement.project_name}}\n**Category:** {{requirement.project_category}}\n**Budget:** ₹{{requirement.estimated_budget}}\n\n**Top Recommendations:**\n{{#each top_5_recommendations}}\n{{rank}}. {{vendor_name}} - Match Score: {{match_score}}%\n   - {{similar_projects_count}} similar projects\n   - Avg Performance: {{average_performance}}%\n{{/each}}\n\nTotal vendors recommended: {{total_recommendations}}\n\nPlease review and shortlist vendors for RFP.",
    "cta_button": "Review Recommendations",
    "cta_link": "/procurement/requirements/{{requirement.requirement_id}}/recommendations"
  }
}
```

### 6.2 New ENFA Processed
```json
{
  "notification_id": "new_enfa_processed",
  "notification_name": "New ENFA Document Processed",
  "trigger_event": "enfa_extraction_completed",
  "channels": ["in_app"],
  "recipients": ["{{procurement_admin}}"],
  "template": {
    "subject": "ENFA Processed: {{enfa_document.project_name}}",
    "body": "A new ENFA document has been processed and added to the repository.\n\n**Project:** {{enfa_document.project_name}}\n**Vendor:** {{enfa_document.awarded_vendor_name}}\n**Value:** ₹{{enfa_document.award_value}}\n**Category:** {{enfa_document.project_category}}\n\nExtraction Confidence: {{enfa_document.extraction_confidence}}%\n\n{{#if low_confidence}}\n⚠️ Low confidence extraction - manual review recommended\n{{/if}}",
    "cta_button": "Review ENFA",
    "cta_link": "/procurement/enfa/{{enfa_document.enfa_document_id}}"
  }
}
```

## 7. Dashboard and Metrics

### 7.1 Dashboard Configuration
```json
{
  "dashboard_id": "vendor_recommendation_dashboard",
  "dashboard_name": "Vendor Recommendation & ENFA Repository Dashboard",
  "refresh_interval_seconds": 600,
  "widgets": [
    {
      "widget_id": "total_enfa_documents",
      "widget_type": "metric_card",
      "title": "Total ENFA Documents",
      "metric": "count(enfa_document)"
    },
    {
      "widget_id": "total_vendors",
      "widget_type": "metric_card",
      "title": "Vendors in Database",
      "metric": "count(vendor_profile)"
    },
    {
      "widget_id": "pending_extractions",
      "widget_type": "metric_card",
      "title": "Pending Extractions",
      "metric": "count(enfa_document) WHERE extraction_status='pending'"
    },
    {
      "widget_id": "active_recommendations",
      "widget_type": "metric_card",
      "title": "Active Recommendation Requests",
      "metric": "count(project_requirement) WHERE status='recommendations_requested'"
    },
    {
      "widget_id": "enfa_by_category",
      "widget_type": "pie_chart",
      "title": "ENFAs by Project Category",
      "data_source": "count(enfa_document) GROUP BY project_category"
    },
    {
      "widget_id": "top_vendors_by_projects",
      "widget_type": "bar_chart",
      "title": "Top 10 Vendors by Project Count",
      "data_source": "vendor_profile ORDER BY total_projects_completed DESC LIMIT 10",
      "x_axis": "vendor_name",
      "y_axis": "total_projects_completed"
    },
    {
      "widget_id": "avg_recommendation_accuracy",
      "widget_type": "metric_card",
      "title": "Avg Recommendation Accuracy",
      "metric": "avg(recommendation_confidence) WHERE is_shortlisted=true",
      "format": "percentage"
    },
    {
      "widget_id": "enfa_processing_rate",
      "widget_type": "line_chart",
      "title": "ENFA Processing Trend (Last 30 Days)",
      "data_source": "count(enfa_document) WHERE extraction_status='extracted' GROUP BY DATE(created_at) LAST 30 DAYS"
    }
  ]
}
```

## 8. Sample Workflow Execution

### Scenario: IT Infrastructure Upgrade Project

**Background: ENFA Repository Building (Continuous)**
```
System monitors Outlook inbox
Finds email: "NFA - Terminal 2 WiFi Upgrade - TechCom Solutions"
Downloads attachment: NFA_T2_WiFi_2024.pdf
```

**ENFA Extraction:**
```json
{
  "enfa_number": "NFA/IT/2024/156",
  "project_name": "Terminal 2 WiFi Infrastructure Upgrade",
  "project_category": "IT & Technology - Network Infrastructure",
  "awarded_vendor_name": "TechCom Solutions Pvt Ltd",
  "award_value": 4500000,
  "award_date": "2024-08-15",
  "scope_of_work": "Supply, installation and configuration of enterprise WiFi 6 access points, controllers, switches across Terminal 2 departure and arrival areas covering 50,000 sqft",
  "key_deliverables": [
    "150 WiFi 6 access points",
    "5 wireless controllers",
    "Network design and heat mapping",
    "Installation and configuration",
    "3 years AMC"
  ],
  "extraction_confidence": 0.94
}
```

**Vendor Profile Created/Updated:**
```json
{
  "vendor_name": "TechCom Solutions Pvt Ltd",
  "primary_categories": ["IT & Technology", "Network Infrastructure"],
  "capabilities": ["WiFi Installation", "Network Design", "Wireless Solutions"],
  "total_projects_completed": 1,
  "total_value_awarded": 4500000,
  "average_project_value": 4500000
}
```

**New Project Requirement (3 months later):**
```
Project: Terminal 1 Network Upgrade
Category: IT & Technology - Network Infrastructure
Description: Upgrade network infrastructure in Terminal 1 with WiFi 6E and improved backbone switches
Budget: ₹6,000,000
Deliverables:
- WiFi 6E coverage for 60,000 sqft
- Core and distribution switches upgrade
- Network management system
- 24x7 support for 3 years
```

**AI Analysis:**
```json
{
  "primary_category": "IT & Technology - Network Infrastructure",
  "extracted_keywords": ["WiFi 6E", "switches", "network upgrade", "terminal"],
  "complexity_level": "moderate",
  "estimated_vendor_pool_size": 8
}
```

**Similar Projects Found:**
```json
{
  "similar_projects": [
    {
      "enfa_id": "...",
      "project_name": "Terminal 2 WiFi Infrastructure Upgrade",
      "similarity_score": 0.89,
      "similarity_reasons": [
        "Same category: Network Infrastructure",
        "Similar scope: WiFi deployment in terminal",
        "Similar budget range: ₹4.5M vs ₹6M",
        "Similar deliverables: WiFi access points, switches"
      ],
      "awarded_vendor": "TechCom Solutions Pvt Ltd"
    },
    {
      "enfa_id": "...",
      "project_name": "Cargo Terminal Network Setup",
      "similarity_score": 0.72,
      "awarded_vendor": "NetPro Systems"
    }
  ]
}
```

**Vendor Recommendations Generated:**
```
🥇 Rank 1: TechCom Solutions Pvt Ltd
   Match Score: 92/100
   ✅ Strengths:
      - Completed identical WiFi upgrade in Terminal 2 (₹4.5M)
      - Exact category match: Network Infrastructure
      - Recent project (6 months ago) - equipment/pricing knowledge current
      - Budget compatible (avg project ₹4.5M vs required ₹6M)
   ⚠️ Weaknesses:
      - Only 1 completed project (limited track record)
      - No performance rating available yet
   📊 Similar Projects: 1 (WiFi deployment)
   💰 Price Competitiveness: Moderate
   🎯 Risk Level: Low

🥈 Rank 2: NetPro Systems
   Match Score: 78/100
   ✅ Strengths:
      - 5 network infrastructure projects completed
      - Average performance: 87%
      - Experience with airport environments
   ⚠️ Weaknesses:
      - No specific WiFi 6E experience (WiFi 5 only)
   📊 Similar Projects: 2

🥉 Rank 3: Cisco Partners India
   Match Score: 75/100
   ...
```

**User Review & Shortlist:**
```
Shortlisted Vendors (5):
1. TechCom Solutions Pvt Ltd ✓
2. NetPro Systems ✓
3. Cisco Partners India ✓
4. D-Link Solutions ✓
5. Aruba Networks India ✓
```

**RFP Invitations Sent:**
```
✅ RFP emails sent to 5 shortlisted vendors
✅ Submission deadline: 15 days
✅ Calendar reminders created
```

**Timeline:** ENFA ingestion → Vendor recommendation = Continuous learning system

---

**Playbook Version**: 1.0.0
**Last Updated**: 2025-10-21
**Status**: Ready for Implementation
