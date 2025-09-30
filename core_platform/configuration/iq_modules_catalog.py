"""
IQ Modules Catalog Configuration

Enhanced catalog with detailed module information, permissions, and quick actions
for the SynteraIQ platform.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from enum import Enum
from core_platform.configuration.module_setup_tracking import get_module_setup_status


class ModuleStatus(str, Enum):
    """Module availability status"""
    ACTIVE = "active"
    IN_DEVELOPMENT = "in_development"
    COMING_SOON = "coming_soon"


class ModuleCategory(str, Enum):
    """Module category"""
    PRODUCT = "product"
    PLATFORM = "platform"


class PlatformLayer(str, Enum):
    """Platform feature layers"""
    ESSENTIALS = "essentials"
    PRODUCTIVITY = "productivity"
    EXTEND = "extend"


# Complete IQ Modules Catalog
IQ_MODULES_CATALOG: List[Dict[str, Any]] = [
     {
        "id": "capex",
        "name": "CapExIQ",
        "description": "AI CapEx Assistant",
        "slug": "finance/capex",
        "icon": "trending-up",
        "status": ModuleStatus.ACTIVE,
        "category": ModuleCategory.PRODUCT,
        "domain": "Finance",
        "layer": None,
        "features": [
            "AOP",
            "Projects",
            "Proposals",
            "Approvals"
        ],
        "required_permissions": [
            "capex.*"
        ],
        "quick_actions": [
            {
                "id": "create-proposal",
                "label": "Create Proposal",
                "icon": "plus",
                "href": "/{slug}/finance/capex/proposals/new",
                "required_permission": "capex.proposal.create"
            },
            {
                "id": "upload-aop",
                "label": "Upload AOP",
                "icon": "upload",
                "href": "/{slug}/finance/capex/aop",
                "required_permission": "capex.project.upload"
            },
            {
                "id": "view-dashboard",
                "label": "View Dashboard",
                "icon": "bar-chart",
                "href": "/{slug}/finance/capex/dashboard",
                "required_permission": "capex.proposal.read"
            }
        ]
    },
    {
        "id": "field",
        "name": "FieldIQ",
        "description": "AI Field Engineer",
        "slug": "engineering/field",
        "icon": "map-pin",
        "status": ModuleStatus.ACTIVE,
        "category": ModuleCategory.PRODUCT,
        "domain": "Engineering",
        "layer": None,
        "features": [
            "Upload (Ingest)",
            "Ask (Knowledge Ask)",
            "Field operations guidance",
            "Equipment diagnostics"
        ],
        "required_permissions": [],
        "quick_actions": [
            {
                "id": "field-ask",
                "label": "Ask FieldIQ",
                "icon": "message-square",
                "href": "/{slug}/engineering/field/ask",
                "required_permission": None
            },
            {
                "id": "field-upload",
                "label": "Upload (Ingest)",
                "icon": "upload",
                "href": "/{slug}/engineering/field/upload",
                "required_permission": "knowledge.manage"
            }
        ]
    },
    # Platform Modules - Core Infrastructure
    {
        "id": "account",
        "name": "Account",
        "description": "Account settings, workspaces, users and departments",
        "slug": "account",
        "icon": "building",
        "status": ModuleStatus.ACTIVE,
        "category": ModuleCategory.PLATFORM,
        "domain": "platform",
        "layer": PlatformLayer.ESSENTIALS,
        "features": [
            "Account (tenant) isolation and settings",
            "Workspace creation and management",
            "Department hierarchy and structure",
            "User invitations and onboarding",
            "Organizational structure management"
        ],
        "required_permissions": [
            "account.read",
            "workspace.read",
            "department.read",
            "user.read"
        ],
        "quick_actions": [
            {
                "id": "manage-account",
                "label": "Account Settings",
                "icon": "settings",
                "href": "/{slug}/account/settings",
                "required_permission": "account.read"
            },
            {
                "id": "manage-workspaces",
                "label": "Workspaces",
                "icon": "briefcase",
                "href": "/{slug}/account/workspaces",
                "required_permission": "workspace.read"
            },
            {
                "id": "manage-departments",
                "label": "Departments",
                "icon": "users",
                "href": "/{slug}/account/departments",
                "required_permission": "department.read"
            },
            {
                "id": "manage-users",
                "label": "Users",
                "icon": "user-plus",
                "href": "/{slug}/account/users",
                "required_permission": "user.read"
            }
        ]
    },
    {
        "id": "governance",
        "name": "Governance",
        "description": "Policies, and compliance",
        "slug": "account/governance",
        "icon": "shield-check",
        "status": ModuleStatus.ACTIVE,
        "category": ModuleCategory.PLATFORM,
        "domain": "Platform",
        "layer": PlatformLayer.ESSENTIALS,
        "features": [
            "Role definitions and assignments",
            "Permission management",
            "Policy configuration",
            "Audit trail and activity logs",
            "Compliance reporting",
            "Security controls"
        ],
        "required_permissions": [
            "role.read",
            "audit.read"
        ],
        "quick_actions": [
            {
                "id": "manage-roles",
                "label": "Manage Roles",
                "icon": "crown",
                "href": "/{slug}/account/roles",
                "required_permission": "role.read"
            },
            {
                "id": "view-audit-logs",
                "label": "Audit Logs",
                "icon": "eye",
                "href": "/{slug}/account/audit",
                "required_permission": "audit.read"
            }
        ]
    },
    # Platform Modules - AI Infrastructure
    {
        "id": "knowledge",
        "name": "Knowledge",
        "description": "AI-governed organizational knowledge base and document intelligence",
        "slug": "knowledge",
        "icon": "book-open",
        "status": ModuleStatus.ACTIVE,
        "category": ModuleCategory.PRODUCT,
        "domain": "Knowledge",
        "layer": None,
        "features": [
            "Document ingestion and processing",
            "Knowledge graph creation",
            "Semantic search and retrieval",
            "Source verification and citations",
            "Knowledge freshness tracking"
        ],
        "required_permissions": [
            "knowledge.read",
            "knowledge.manage"
        ],
        "quick_actions": [
            {
                "id": "knowledge-base",
                "label": "Knowledge Base",
                "icon": "database",
                "href": "/{slug}/knowledge/base",
                "required_permission": "knowledge.read"
            },
            {
                "id": "document-upload",
                "label": "Upload Documents",
                "icon": "upload",
                "href": "/{slug}/knowledge/upload",
                "required_permission": "knowledge.manage"
            }
        ]
    },
    {
        "id": "training",
        "name": "Training",
        "description": "Continuous AI improvement through review, feedback, and recommendations",
        "slug": "training",
        "icon": "refresh-cw",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "layer": PlatformLayer.ESSENTIALS,
        "features": [
            "User feedback collection",
            "Response quality review",
            "Training data curation",
            "Model improvement recommendations",
            "Learning from corrections"
        ],
        "required_permissions": [
            "ai.training.read",
            "ai.feedback.manage"
        ],
        "quick_actions": [
            {
                "id": "review-feedback",
                "label": "Review Feedback",
                "icon": "message-square",
                "href": "/{slug}/training/feedback",
                "required_permission": "ai.feedback.manage"
            },
            {
                "id": "training-recommendations",
                "label": "Recommendations",
                "icon": "lightbulb",
                "href": "/{slug}/training/recommendations",
                "required_permission": "ai.training.read"
            }
        ]
    },
    {
        "id": "trust",
        "name": "Trust",
        "description": "AI safety, bias detection, and security compliance",
        "slug": "trust",
        "icon": "shield",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "layer": PlatformLayer.ESSENTIALS,
        "features": [
            "AI hallucination detection",
            "Bias and fairness monitoring",
            "Model confidence scoring",
            "Security and compliance",
            "Data privacy protection"
        ],
        "required_permissions": [
            "security.read",
            "ai.trust.read"
        ],
        "quick_actions": [
            {
                "id": "ai-trust-dashboard",
                "label": "AI Trust",
                "icon": "cpu",
                "href": "/{slug}/trust/ai",
                "required_permission": "ai.trust.read"
            },
            {
                "id": "security-dashboard",
                "label": "Security",
                "icon": "shield",
                "href": "/{slug}/trust/security",
                "required_permission": "security.read"
            }
        ]
    },
    {
        "id": "monitor",
        "name": "Monitor",
        "description": "AI performance, usage patterns, and response quality tracking",
        "slug": "monitor",
        "icon": "activity",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "domain": "platform",
        "layer": PlatformLayer.ESSENTIALS,
        "features": [
            "AI response time tracking",
            "Token usage and costs",
            "Model performance metrics",
            "User interaction patterns",
            "Quality score monitoring"
        ],
        "required_permissions": [
            "monitoring.read",
            "ai.metrics.read"
        ],
        "quick_actions": [
            {
                "id": "ai-performance",
                "label": "AI Performance",
                "icon": "activity",
                "href": "/{slug}/monitor/ai-performance",
                "required_permission": "ai.metrics.read"
            },
            {
                "id": "usage-analytics",
                "label": "Usage Analytics",
                "icon": "bar-chart",
                "href": "/{slug}/monitor/usage",
                "required_permission": "monitoring.read"
            }
        ]
    },
    # Platform Modules - Automation
    {
        "id": "workflows",
        "name": "Workflows",
        "description": "AI-driven workflow automation and intelligent process orchestration",
        "slug": "workflows",
        "icon": "git-branch",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "domain": "platform",
        "layer": PlatformLayer.PRODUCTIVITY,
        "features": [
            "Visual workflow designer",
            "AI-powered decision routing",
            "Multi-level approval chains",
            "Event-driven automation",
            "Process optimization recommendations"
        ],
        "required_permissions": [
            "workflow.read",
            "workflow.manage"
        ],
        "quick_actions": [
            {
                "id": "workflow-designer",
                "label": "Workflow Designer",
                "icon": "git-branch",
                "href": "/{slug}/workflows/designer",
                "required_permission": "workflow.manage"
            },
            {
                "id": "active-workflows",
                "label": "Active Workflows",
                "icon": "activity",
                "href": "/{slug}/workflows/active",
                "required_permission": "workflow.read"
            }
        ]
    },
    {
        "id": "templates",
        "name": "Templates",
        "description": "Smart templates and AI-powered document generation",
        "slug": "templates",
        "icon": "file-text",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "domain": "platform",
        "layer": PlatformLayer.PRODUCTIVITY,
        "features": [
            "Dynamic document templates",
            "AI content generation",
            "Form builders with validation",
            "Multi-format exports",
            "Version control for templates"
        ],
        "required_permissions": [
            "template.read",
            "template.manage"
        ],
        "quick_actions": [
            {
                "id": "template-library",
                "label": "Template Library",
                "icon": "layers",
                "href": "/{slug}/templates/library",
                "required_permission": "template.read"
            },
            {
                "id": "create-template",
                "label": "Create Template",
                "icon": "plus-square",
                "href": "/{slug}/templates/new",
                "required_permission": "template.manage"
            }
        ]
    },
    {
        "id": "rules",
        "name": "Rules",
        "description": "Business rules engine for policy enforcement and compliance",
        "slug": "rules",
        "icon": "sliders",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "layer": PlatformLayer.PRODUCTIVITY,
        "features": [
            "Rule builder interface",
            "Conditional logic execution",
            "Policy enforcement automation",
            "Compliance rule management",
            "Audit trail for rule execution"
        ],
        "required_permissions": [
            "rule.read",
            "rule.manage"
        ],
        "quick_actions": [
            {
                "id": "rule-builder",
                "label": "Rule Builder",
                "icon": "settings",
                "href": "/{slug}/rules/builder",
                "required_permission": "rule.manage"
            },
            {
                "id": "active-rules",
                "label": "Active Rules",
                "icon": "check-square",
                "href": "/{slug}/rules/active",
                "required_permission": "rule.read"
            }
        ]
    },
    # Platform Modules - Extend Layer
    {
        "id": "integrations",
        "name": "Integrations",
        "description": "Connect with external systems, APIs, and third-party services",
        "slug": "integrations",
        "icon": "link",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "layer": PlatformLayer.EXTEND,
        "features": [
            "API management and webhooks",
            "Third-party connectors (ERP, CRM, cloud)",
            "Real-time data synchronization",
            "OAuth and authentication management",
            "Event-driven integrations",
            "ETL/ELT pipelines",
            "API rate limiting and monitoring"
        ],
        "required_permissions": [
            "system.config",
            "integration.read"
        ],
        "quick_actions": [
            {
                "id": "manage-integrations",
                "label": "API Integrations",
                "icon": "link",
                "href": "/{slug}/account/integrations",
                "required_permission": "system.config"
            },
            {
                "id": "webhooks",
                "label": "Webhooks",
                "icon": "git-pull-request",
                "href": "/{slug}/integrations/webhooks",
                "required_permission": "integration.read"
            },
            {
                "id": "connectors",
                "label": "Connectors",
                "icon": "plug",
                "href": "/{slug}/integrations/connectors",
                "required_permission": "integration.read"
            }
        ]
    },
    {
        "id": "insights",
        "name": "Insights",
        "description": "Business intelligence, analytics, and data visualization",
        "slug": "insights",
        "icon": "trending-up",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "layer": PlatformLayer.EXTEND,
        "features": [
            "Custom dashboards and KPIs",
            "Real-time business metrics",
            "Predictive analytics and trends",
            "Report builder and scheduling",
            "Data visualization tools",
            "Cross-module analytics",
            "Export and API access"
        ],
        "required_permissions": [
            "telemetry.read",
            "analytics.read"
        ],
        "quick_actions": [
            {
                "id": "analytics-dashboard",
                "label": "Analytics Dashboard",
                "icon": "chart-bar",
                "href": "/{slug}/insights/dashboard",
                "required_permission": "telemetry.read"
            },
            {
                "id": "create-report",
                "label": "Create Report",
                "icon": "file-text",
                "href": "/{slug}/insights/reports/new",
                "required_permission": "analytics.read"
            },
            {
                "id": "kpi-metrics",
                "label": "KPI Metrics",
                "icon": "target",
                "href": "/{slug}/insights/kpis",
                "required_permission": "telemetry.read"
            }
        ]
    },
    {
        "id": "notifications",
        "name": "Notifications",
        "description": "Multi-channel communication and alert management",
        "slug": "notifications",
        "icon": "bell",
        "status": ModuleStatus.COMING_SOON,
        "category": ModuleCategory.PLATFORM,
        "layer": PlatformLayer.EXTEND,
        "features": [
            "Multi-channel delivery (email, SMS, push)",
            "Notification templates and personalization",
            "Event-triggered alerts",
            "Subscription management",
            "Delivery tracking and analytics",
            "Team collaboration (Slack, Teams)",
            "Scheduled notifications"
        ],
        "required_permissions": [
            "notification.read",
            "notification.send"
        ],
        "quick_actions": [
            {
                "id": "notification-center",
                "label": "Notification Center",
                "icon": "bell",
                "href": "/{slug}/notifications",
                "required_permission": "notification.read"
            },
            {
                "id": "manage-templates",
                "label": "Templates",
                "icon": "mail",
                "href": "/{slug}/notifications/templates",
                "required_permission": "notification.read"
            },
            {
                "id": "subscriptions",
                "label": "Subscriptions",
                "icon": "rss",
                "href": "/{slug}/notifications/subscriptions",
                "required_permission": "notification.read"
            }
        ]
    }
    # Product Modules - Domain-Specific AI Assistants

]


def get_iq_modules_catalog(
    user_permissions: Optional[List[str]] = None,
    workspace_settings: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Get the complete IQ modules catalog with metadata and access control fields.

    Args:
        user_permissions: List of permission keys the user has
        workspace_settings: Current workspace settings including enabled modules

    Returns:
        Dictionary containing modules array with access control fields and metadata
    """
    # Default values if not provided
    user_permissions = user_permissions or []
    workspace_settings = workspace_settings or {}
    enabled_modules = workspace_settings.get("iq_modules", [])

    # Check if user is an admin (has workspace management permissions)
    is_admin = any(perm in user_permissions for perm in [
        "workspace.create", "workspace.update", "account.admin"
    ])

    # Debug level logging
    from core_platform.utils.logging import get_logger
    logger = get_logger(__name__)
    logger.debug(f"[IQ MODULES CATALOG] Processing catalog for {len(user_permissions)} permissions")
    logger.debug(f"[IQ MODULES CATALOG] Is admin: {is_admin}")
    logger.debug(f"[IQ MODULES CATALOG] Workspace settings provided: {bool(workspace_settings)}")
    logger.debug(f"[IQ MODULES CATALOG] Enabled modules in workspace: {enabled_modules}")

    modules_with_access = []
    for module in IQ_MODULES_CATALOG:
        # Check if user can access this module (has ANY required permission)
        can_access = False
        if not module["required_permissions"]:
            # No permissions required - everyone can access
            can_access = True
        else:
            # User needs ANY ONE of the required permissions (OR logic)
            can_access = any(
                perm in user_permissions
                for perm in module["required_permissions"]
            )

        # Check if module is enabled in workspace
        is_enabled = module["id"] in enabled_modules

        # Get detailed setup status for enabled modules
        setup_status = None
        setup_required = False

        if is_enabled:
            setup_status_data = get_module_setup_status(workspace_settings, module["id"])
            setup_required = setup_status_data["setup_required"]

            # Build detailed setup status
            setup_status = {
                "is_complete": setup_status_data["is_complete"],
                "progress_percentage": setup_status_data["progress_percentage"],
                "total_steps": setup_status_data.get("total_steps", 0),
                "completed_steps_count": len(setup_status_data.get("completed_steps", [])),
                "pending_steps_count": len(setup_status_data.get("pending_steps", [])),
                "missing_required_steps": [
                    {"id": step["id"], "name": step["name"]}
                    for step in setup_status_data.get("missing_required_steps", [])
                ],
                "next_step": setup_status_data.get("next_step")  # Include next step with hint
            }

        # Build module response with access control fields
        module_response = {
            "id": module["id"],
            "name": module["name"],
            "description": module["description"],
            "slug": module["slug"],
            "icon": module["icon"],
            "status": module["status"],
            "enabled": is_enabled,
            "category": module["category"],
            "layer": module["layer"],
            "domain": module.get("domain"),
            "features": module["features"],
            "required_permissions": module["required_permissions"],
            "quick_actions": module["quick_actions"],

            # Access control fields
            "can_access": can_access,
            "can_setup": is_admin,  # Admins can configure modules
            "can_activate": is_admin,  # Admins can enable/disable modules
            "setup_required": setup_required,

            # Setup status (detailed info for enabled modules)
            "setup_status": setup_status
        }

        # Log module access control for each module
        logger.debug(f"[IQ MODULES CATALOG] Module: {module['name']} - enabled: {is_enabled}, can_access: {can_access}, can_setup: {is_admin}, can_activate: {is_admin}")

        modules_with_access.append(module_response)

    # Account Management tiles (backend-provided so UI doesn't hard-code)
    account_management_tiles = [
        {
            "id": "workspaces",
            "label": "Workspaces",
            "icon": "briefcase",
            "href": "/{slug}/account/workspaces",
            "required_permission": "workspace.read",
        },
        {
            "id": "departments",
            "label": "Departments",
            "icon": "grid3x3",
            "href": "/{slug}/account/departments",
            "required_permission": "department.read",
        },
        {
            "id": "users",
            "label": "Users",
            "icon": "users",
            "href": "/{slug}/account/users",
            "required_permission": "user.read",
        },
        {
            "id": "roles",
            "label": "Roles & Permissions",
            "icon": "shield-check",
            "href": "/{slug}/account/roles",
            "required_permission": "role.read",
        },
    ]

    return {
        "modules": modules_with_access,
        "platform_features": [],  # Can be extended for platform-specific features
        "account_management": account_management_tiles,
        "workspace_management": [
            {
                "id": "workspace-settings",
                "label": "Settings",
                "icon": "settings",
                "href": "/{slug}/account/workspaces/{workspace_slug}/settings",
                "required_permission": "workspace.update",
            },
            {
                "id": "workspace-members",
                "label": "Members",
                "icon": "users",
                "href": "/{slug}/account/workspaces/{workspace_slug}/members",
                "required_permission": "workspace.read",
            },
            {
                "id": "workspace-departments",
                "label": "Departments",
                "icon": "grid3x3",
                "href": "/{slug}/account/workspaces/{workspace_slug}/departments",
                "required_permission": "department.read",
            },
        ],
        "metadata": {
            "version": "1.0.0",
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "total_modules": len(IQ_MODULES_CATALOG),
            "active_modules": len([m for m in IQ_MODULES_CATALOG if m["status"] == ModuleStatus.ACTIVE]),
            "categories": {
                "product": len([m for m in IQ_MODULES_CATALOG if m["category"] == ModuleCategory.PRODUCT]),
                "platform": len([m for m in IQ_MODULES_CATALOG if m["category"] == ModuleCategory.PLATFORM])
            },
            "user_context": {
                "is_admin": is_admin,
                "permission_count": len(user_permissions)
            }
        }
    }


def get_module_by_id(module_id: str) -> Optional[Dict[str, Any]]:
    """
    Get a specific module by its ID.

    Args:
        module_id: The module identifier

    Returns:
        Module dictionary or None if not found
    """
    for module in IQ_MODULES_CATALOG:
        if module["id"] == module_id:
            return module
    return None


def get_modules_by_category(category: ModuleCategory) -> List[Dict[str, Any]]:
    """
    Get all modules in a specific category.

    Args:
        category: The module category (product or platform)

    Returns:
        List of modules in the specified category
    """
    return [
        module for module in IQ_MODULES_CATALOG
        if module["category"] == category
    ]


def get_modules_by_status(status: ModuleStatus) -> List[Dict[str, Any]]:
    """
    Get all modules with a specific status.

    Args:
        status: The module status

    Returns:
        List of modules with the specified status
    """
    return [
        module for module in IQ_MODULES_CATALOG
        if module["status"] == status
    ]


def get_available_quick_actions(user_permissions: List[str]) -> List[Dict[str, Any]]:
    """
    Get all quick actions available to a user based on their permissions.
    Note: This is for backend reference only. Frontend handles filtering.

    Args:
        user_permissions: List of permission keys the user has

    Returns:
        List of available quick actions
    """
    actions = []
    for module in IQ_MODULES_CATALOG:
        if not module["enabled"] or module["status"] != ModuleStatus.ACTIVE:
            continue

        for action in module["quick_actions"]:
            # If no permission required or user has the required permission
            if not action.get("required_permission") or action["required_permission"] in user_permissions:
                actions.append({
                    "module_id": module["id"],
                    "module_name": module["name"],
                    **action
                })

    return actions
