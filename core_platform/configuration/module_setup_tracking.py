"""
Module Setup Tracking Configuration

Defines the setup requirements and tracking for each IQ module.
This configuration is used to determine what setup steps are required
for each module and track their completion status.
"""

from typing import Dict, List, Any
from enum import Enum


class SetupStepStatus(str, Enum):
    """Setup step completion status"""
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class SetupStepType(str, Enum):
    """Types of setup steps"""
    CONFIGURATION = "configuration"
    WORKFLOW = "workflow"
    PERMISSIONS = "permissions"
    INTEGRATION = "integration"
    DATA_IMPORT = "data_import"
    TRAINING = "training"


# Module setup requirements definition
MODULE_SETUP_REQUIREMENTS: Dict[str, List[Dict[str, Any]]] = {
    "foundation": [],  # No setup required - foundational features available immediately
    "capex": [
        {
            "id": "capex_admin_role",
            "name": "Assign CapEx Administrator",
            "description": "Create or invite a CapEx Admin who will manage approvals and budgets",
            "type": SetupStepType.PERMISSIONS,
            "required": True,
            "config_keys": ["capex_admin_user_id", "role_assigned"],
            "validation": {
                "has_capex_admin": True
            },
            "next_step_hint": "Workspace Admin should create a new user with CapEx Admin role or invite an existing user and assign the CapEx Admin role"
        },
        {
            "id": "approval_workflow",
            "name": "Configure Approval Workflow",
            "description": "Set up multi-level approval chains and routing rules",
            "type": SetupStepType.WORKFLOW,
            "required": True,
            "config_keys": ["approval_levels", "routing_rules", "escalation_policy"],
            "validation": {
                "min_approval_levels": 1,
                "max_approval_levels": 10
            },
            "next_step_hint": "CapEx Admin should define approval levels based on proposal amounts and department structures"
        },
        {
            "id": "budget_categories",
            "name": "Define Budget Categories",
            "description": "Set up capital expenditure budget categories and limits",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["categories", "budget_limits", "fiscal_year"],
            "validation": {
                "min_categories": 1
            },
            "next_step_hint": "CapEx Admin should define budget categories like IT, Facilities, Equipment, and set annual limits for each"
        },
        {
            "id": "department_mapping",
            "name": "Map Departments",
            "description": "Link departments to budget allocation and approval routing",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["department_budgets", "approver_mapping"],
            "validation": {
                "all_departments_mapped": True
            },
            "next_step_hint": "Map each department to its budget allocation and assign department heads as approvers"
        },
        {
            "id": "aop_import",
            "name": "Import AOP Data",
            "description": "Import Annual Operating Plan data for the current fiscal year",
            "type": SetupStepType.DATA_IMPORT,
            "required": False,
            "config_keys": ["aop_file_id", "import_date", "fiscal_year"],
            "validation": {},
            "next_step_hint": "Upload your AOP Excel file to establish baseline budgets for all departments and projects"
        },
        {
            "id": "notification_settings",
            "name": "Configure Notifications",
            "description": "Set up email and in-app notification rules",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["notification_channels", "approval_reminders", "escalation_alerts"],
            "validation": {},
            "next_step_hint": "Configure when to send approval reminders and escalation alerts to keep proposals moving"
        }
    ],
    "field": [
        {
            "id": "knowledge_base",
            "name": "Upload Knowledge Base",
            "description": "Upload technical documentation and field manuals",
            "type": SetupStepType.DATA_IMPORT,
            "required": True,
            "config_keys": ["document_ids", "categories", "access_levels"],
            "validation": {
                "min_documents": 1
            }
        },
        {
            "id": "field_permissions",
            "name": "Set Field Access Levels",
            "description": "Configure who can access field engineering features",
            "type": SetupStepType.PERMISSIONS,
            "required": True,
            "config_keys": ["role_access", "department_access"],
            "validation": {}
        }
    ],
    "governance": [
        {
            "id": "rbac_structure",
            "name": "Define RBAC Structure",
            "description": "Set up role hierarchy and permission inheritance",
            "type": SetupStepType.PERMISSIONS,
            "required": True,
            "config_keys": ["role_hierarchy", "permission_inheritance", "delegation_rules"],
            "validation": {
                "has_admin_role": True
            }
        },
        {
            "id": "audit_retention",
            "name": "Configure Audit Retention",
            "description": "Set audit log retention policies and export schedules",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["retention_days", "export_schedule", "archive_location"],
            "validation": {
                "min_retention_days": 30
            }
        },
        {
            "id": "compliance_policies",
            "name": "Set Compliance Policies",
            "description": "Configure compliance rules and monitoring",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["policy_rules", "monitoring_frequency", "alert_thresholds"],
            "validation": {}
        }
    ],
    "analytics": [
        {
            "id": "data_sources",
            "name": "Connect Data Sources",
            "description": "Configure connections to data sources for analytics",
            "type": SetupStepType.INTEGRATION,
            "required": True,
            "config_keys": ["source_connections", "refresh_schedule"],
            "validation": {
                "min_data_sources": 1
            }
        },
        {
            "id": "dashboard_templates",
            "name": "Select Dashboard Templates",
            "description": "Choose and customize dashboard templates",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["selected_templates", "customizations"],
            "validation": {}
        }
    ],
    # Extend Layer Modules
    "integrations": [
        {
            "id": "api_credentials",
            "name": "Configure API Access",
            "description": "Set up API keys and webhook endpoints",
            "type": SetupStepType.INTEGRATION,
            "required": True,
            "config_keys": ["api_keys", "webhook_urls", "rate_limits"],
            "validation": {
                "min_connectors": 1
            },
            "next_step_hint": "Generate API keys for external systems to integrate with your platform"
        },
        {
            "id": "connectors",
            "name": "Configure Connectors",
            "description": "Set up third-party system connectors (ERP, CRM, cloud services)",
            "type": SetupStepType.INTEGRATION,
            "required": False,
            "config_keys": ["connector_types", "connection_settings", "sync_schedules"],
            "validation": {},
            "next_step_hint": "Configure connectors for your enterprise systems like SAP, Salesforce, or Azure"
        },
        {
            "id": "data_pipelines",
            "name": "Set Up Data Pipelines",
            "description": "Configure ETL/ELT pipelines for data synchronization",
            "type": SetupStepType.INTEGRATION,
            "required": False,
            "config_keys": ["pipeline_definitions", "transformation_rules", "scheduling"],
            "validation": {},
            "next_step_hint": "Define data transformation and synchronization pipelines"
        }
    ],
    "insights": [
        {
            "id": "data_sources",
            "name": "Connect Data Sources",
            "description": "Configure data sources for analytics and reporting",
            "type": SetupStepType.INTEGRATION,
            "required": True,
            "config_keys": ["source_connections", "refresh_schedule"],
            "validation": {
                "min_data_sources": 1
            },
            "next_step_hint": "Connect your data sources to enable business intelligence and analytics"
        },
        {
            "id": "dashboard_templates",
            "name": "Configure Dashboards",
            "description": "Set up dashboards and visualization templates",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["selected_templates", "customizations", "kpi_definitions"],
            "validation": {},
            "next_step_hint": "Select pre-built dashboard templates or create custom ones for your KPIs"
        },
        {
            "id": "report_schedules",
            "name": "Schedule Reports",
            "description": "Set up automated report generation and distribution",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["report_types", "schedules", "distribution_lists"],
            "validation": {},
            "next_step_hint": "Configure automated reports to be generated and sent to stakeholders"
        }
    ],
    "notifications": [
        {
            "id": "channels",
            "name": "Configure Notification Channels",
            "description": "Set up email, SMS, and push notification channels",
            "type": SetupStepType.INTEGRATION,
            "required": True,
            "config_keys": ["email_settings", "sms_provider", "push_config"],
            "validation": {
                "min_channels": 1
            },
            "next_step_hint": "Configure at least one notification channel (email is recommended)"
        },
        {
            "id": "templates",
            "name": "Create Notification Templates",
            "description": "Design templates for different notification types",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["template_library", "personalization_rules", "branding"],
            "validation": {},
            "next_step_hint": "Create reusable templates for common notifications"
        },
        {
            "id": "collaboration",
            "name": "Connect Team Collaboration",
            "description": "Integrate with Slack, Microsoft Teams, or other platforms",
            "type": SetupStepType.INTEGRATION,
            "required": False,
            "config_keys": ["slack_webhook", "teams_connector", "collaboration_rules"],
            "validation": {},
            "next_step_hint": "Connect team collaboration tools for real-time notifications"
        }
    ],
    "trust": [
        {
            "id": "ai_safety",
            "name": "Configure AI Safety",
            "description": "Set up hallucination detection and confidence thresholds",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["confidence_threshold", "hallucination_detection"],
            "validation": {
                "min_confidence_threshold": 0.7
            },
            "next_step_hint": "Set minimum confidence levels for AI responses and enable hallucination detection"
        },
        {
            "id": "bias_monitoring",
            "name": "Enable Bias Monitoring",
            "description": "Configure bias detection for fairness",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["bias_categories", "monitoring_enabled"],
            "validation": {},
            "next_step_hint": "Select bias categories to monitor (gender, race, age) and enable monitoring"
        },
        {
            "id": "security_compliance",
            "name": "Set Security Policies",
            "description": "Configure basic security and compliance settings",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["security_level", "compliance_framework"],
            "validation": {},
            "next_step_hint": "Choose security level and compliance framework if applicable"
        }
    ],
    "monitor": [
        {
            "id": "ai_metrics",
            "name": "Configure AI Metrics",
            "description": "Set up AI performance and usage tracking",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["response_time_threshold", "token_limits", "quality_metrics"],
            "validation": {
                "max_response_time_ms": 5000
            },
            "next_step_hint": "Define acceptable response times, token usage limits, and quality score thresholds"
        },
        {
            "id": "usage_tracking",
            "name": "Enable Usage Analytics",
            "description": "Track user interactions and patterns",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["tracking_enabled", "anonymization", "retention_days"],
            "validation": {},
            "next_step_hint": "Enable usage tracking with appropriate privacy settings and data retention"
        },
        {
            "id": "cost_monitoring",
            "name": "Set Cost Alerts",
            "description": "Configure AI usage cost monitoring and alerts",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["budget_limits", "alert_thresholds"],
            "validation": {},
            "next_step_hint": "Set monthly budget limits and configure alerts for cost overruns"
        }
    ],
    "training": [
        {
            "id": "feedback_system",
            "name": "Configure Feedback System",
            "description": "Set up user feedback collection and review process",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["feedback_types", "review_workflow", "approval_process"],
            "validation": {},
            "next_step_hint": "Define feedback categories (helpful/not helpful, correct/incorrect) and review workflow"
        },
        {
            "id": "training_pipeline",
            "name": "Set Training Pipeline",
            "description": "Configure how feedback improves AI models",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["auto_training", "review_threshold", "training_frequency"],
            "validation": {},
            "next_step_hint": "Set up automatic training triggers and human review thresholds"
        },
        {
            "id": "quality_criteria",
            "name": "Define Quality Criteria",
            "description": "Set standards for AI response quality",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["quality_metrics", "acceptance_criteria"],
            "validation": {},
            "next_step_hint": "Define what constitutes a high-quality AI response for your use cases"
        }
    ],
    "knowledge": [
        {
            "id": "knowledge_sources",
            "name": "Configure Knowledge Sources",
            "description": "Set up document sources and ingestion rules",
            "type": SetupStepType.DATA_IMPORT,
            "required": True,
            "config_keys": ["source_types", "ingestion_schedule", "format_support"],
            "validation": {},
            "next_step_hint": "Define which document types to accept (PDF, Word, HTML) and ingestion frequency"
        },
        {
            "id": "search_settings",
            "name": "Configure Search Settings",
            "description": "Set up semantic search and retrieval preferences",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["search_algorithm", "relevance_threshold", "citation_style"],
            "validation": {},
            "next_step_hint": "Configure search sensitivity, relevance scoring, and how sources are cited"
        },
        {
            "id": "access_controls",
            "name": "Set Knowledge Access Controls",
            "description": "Define who can access different knowledge categories",
            "type": SetupStepType.PERMISSIONS,
            "required": False,
            "config_keys": ["access_levels", "category_permissions"],
            "validation": {},
            "next_step_hint": "Set up role-based access to different knowledge categories"
        }
    ],
    "workflows": [
        {
            "id": "workflow_designer",
            "name": "Configure Workflow Designer",
            "description": "Set up visual workflow designer and templates",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["designer_settings", "default_templates", "approval_chains"],
            "validation": {},
            "next_step_hint": "Configure the workflow designer with standard templates for common business processes"
        },
        {
            "id": "approval_routing",
            "name": "Set Up Approval Routing",
            "description": "Configure multi-level approval chains and routing rules",
            "type": SetupStepType.WORKFLOW,
            "required": True,
            "config_keys": ["approval_levels", "routing_rules", "escalation_policies"],
            "validation": {
                "min_approval_levels": 1
            },
            "next_step_hint": "Define approval levels, routing logic, and escalation rules for different workflow types"
        },
        {
            "id": "event_triggers",
            "name": "Configure Event Triggers",
            "description": "Set up event-driven automation triggers",
            "type": SetupStepType.INTEGRATION,
            "required": False,
            "config_keys": ["trigger_events", "webhook_endpoints", "scheduling_rules"],
            "validation": {},
            "next_step_hint": "Configure which events trigger workflows and set up webhook integrations"
        }
    ],
    "templates": [
        {
            "id": "template_library",
            "name": "Initialize Template Library",
            "description": "Set up initial document templates",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["template_categories", "default_templates", "access_controls"],
            "validation": {},
            "next_step_hint": "Create template categories and upload initial document templates"
        },
        {
            "id": "generation_settings",
            "name": "Configure AI Generation",
            "description": "Set up AI content generation parameters",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["ai_model_settings", "generation_limits", "quality_thresholds"],
            "validation": {},
            "next_step_hint": "Configure AI model settings, generation limits, and quality controls"
        },
        {
            "id": "export_formats",
            "name": "Set Export Formats",
            "description": "Configure supported export formats and settings",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["export_formats", "formatting_rules", "branding_settings"],
            "validation": {},
            "next_step_hint": "Set up export formats (PDF, Word, Excel) and branding templates"
        }
    ],
    "rules": [
        {
            "id": "rule_categories",
            "name": "Define Rule Categories",
            "description": "Set up business rule categories and hierarchy",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["rule_categories", "hierarchy", "inheritance_rules"],
            "validation": {},
            "next_step_hint": "Create rule categories for different business domains (finance, HR, operations)"
        },
        {
            "id": "policy_engine",
            "name": "Configure Policy Engine",
            "description": "Set up policy enforcement and compliance rules",
            "type": SetupStepType.CONFIGURATION,
            "required": True,
            "config_keys": ["policy_rules", "enforcement_levels", "exception_handling"],
            "validation": {},
            "next_step_hint": "Define policy rules, enforcement levels, and exception handling procedures"
        },
        {
            "id": "audit_settings",
            "name": "Configure Audit Trail",
            "description": "Set up audit logging for rule execution",
            "type": SetupStepType.CONFIGURATION,
            "required": False,
            "config_keys": ["audit_levels", "retention_period", "reporting_settings"],
            "validation": {},
            "next_step_hint": "Configure what rule executions to audit and retention policies"
        }
    ]
}


def get_module_setup_status(workspace_settings: Dict[str, Any], module_id: str) -> Dict[str, Any]:
    """
    Get the setup status for a specific module based on workspace settings.

    Args:
        workspace_settings: The workspace settings JSON field
        module_id: The ID of the module to check

    Returns:
        Dictionary containing setup status information
    """
    # Get module configuration from workspace settings
    module_config = workspace_settings.get("module_configs", {}).get(module_id, {})

    # Get setup requirements for this module
    requirements = MODULE_SETUP_REQUIREMENTS.get(module_id, [])

    if not requirements:
        # Module has no setup requirements
        return {
            "setup_required": False,
            "is_complete": True,
            "progress_percentage": 100,
            "completed_steps": [],
            "pending_steps": [],
            "missing_required_steps": []
        }

    completed_steps = []
    pending_steps = []
    missing_required_steps = []
    next_step = None

    for step in requirements:
        step_config = module_config.get(step["id"], {})
        step_status = step_config.get("status", SetupStepStatus.NOT_STARTED)

        step_info = {
            "id": step["id"],
            "name": step["name"],
            "required": step["required"],
            "status": step_status,
            "description": step.get("description", ""),
            "next_step_hint": step.get("next_step_hint", "")
        }

        if step_status == SetupStepStatus.COMPLETED:
            completed_steps.append(step_info)
        elif step_status == SetupStepStatus.SKIPPED and not step["required"]:
            # Optional step that was skipped counts as complete
            completed_steps.append(step_info)
        else:
            pending_steps.append(step_info)
            if step["required"]:
                missing_required_steps.append(step_info)

            # Set the next step if not already set (first pending step)
            if next_step is None and step_status != SetupStepStatus.IN_PROGRESS:
                next_step = step_info

    total_steps = len(requirements)
    required_steps = [s for s in requirements if s["required"]]
    completed_required = len([s for s in completed_steps if s["required"]])

    # Setup is complete if all required steps are done
    is_complete = len(missing_required_steps) == 0

    # Calculate progress based on all steps (not just required)
    progress_percentage = int((len(completed_steps) / total_steps * 100)) if total_steps > 0 else 0

    return {
        "setup_required": not is_complete,
        "is_complete": is_complete,
        "progress_percentage": progress_percentage,
        "total_steps": total_steps,
        "required_steps_count": len(required_steps),
        "completed_steps": completed_steps,
        "pending_steps": pending_steps,
        "missing_required_steps": missing_required_steps,
        "next_step": next_step
    }


def validate_module_config(module_id: str, config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate module configuration against requirements.

    Args:
        module_id: The ID of the module
        config: The configuration to validate

    Returns:
        Dictionary with validation results
    """
    requirements = MODULE_SETUP_REQUIREMENTS.get(module_id, [])
    errors = []
    warnings = []

    for step in requirements:
        step_config = config.get(step["id"], {})

        # Check required fields
        for key in step.get("config_keys", []):
            if key not in step_config:
                if step["required"]:
                    errors.append(f"Missing required config key '{key}' for step '{step['id']}'")
                else:
                    warnings.append(f"Missing optional config key '{key}' for step '{step['id']}'")

        # Run validation rules
        validation = step.get("validation", {})
        for rule, expected in validation.items():
            if rule == "min_approval_levels":
                levels = step_config.get("approval_levels", [])
                if len(levels) < expected:
                    errors.append(f"Minimum {expected} approval levels required")
            elif rule == "max_approval_levels":
                levels = step_config.get("approval_levels", [])
                if len(levels) > expected:
                    warnings.append(f"Maximum {expected} approval levels recommended")
            # Add more validation rules as needed

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings
    }


def get_setup_checklist(module_id: str) -> List[Dict[str, Any]]:
    """
    Get the setup checklist for a module.

    Args:
        module_id: The ID of the module

    Returns:
        List of setup steps with details
    """
    requirements = MODULE_SETUP_REQUIREMENTS.get(module_id, [])

    checklist = []
    for step in requirements:
        checklist.append({
            "id": step["id"],
            "name": step["name"],
            "description": step["description"],
            "type": step["type"],
            "required": step["required"],
            "config_keys": step.get("config_keys", []),
            "validation": step.get("validation", {}),
            "next_step_hint": step.get("next_step_hint", "")
        })

    return checklist