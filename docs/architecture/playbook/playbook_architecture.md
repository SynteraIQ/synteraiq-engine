# Playbook Builder Architecture

## Overview
The Playbook Builder is a workflow automation platform that enables configuration-driven automation of business processes. Each playbook consists of **Entities + Workflows + Triggers + Notifications + Integrations**.

---

## 1. Core Components

### 1.1 Playbook Builder (Configuration Layer)
- **Purpose**: Define and configure playbooks without code
- **Features**:
  - Visual workflow designer
  - Entity schema builder
  - Trigger configuration
  - Notification templates
  - Integration setup

### 1.2 Playbook Engine (Execution Layer)
- **Purpose**: Execute playbooks at runtime
- **Features**:
  - Workflow state machine
  - Trigger evaluation
  - Action execution
  - Notification dispatch
  - Integration orchestration

### 1.3 Component Library
- **Purpose**: Reusable building blocks
- **Categories**:
  - Entity Types
  - Action Types
  - Trigger Types
  - Notification Types
  - Integration Types

---

## 2. Database Schema

### 2.1 Playbook Configuration Tables

```sql
-- Master playbook definition
CREATE TABLE playbooks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    description TEXT,
    version VARCHAR(50) NOT NULL DEFAULT '1.0.0',
    category VARCHAR(100), -- 'finance', 'procurement', 'hr', etc.
    icon VARCHAR(100),
    status VARCHAR(50) DEFAULT 'draft', -- draft, active, inactive, archived

    -- RBAC integration
    workspace_id UUID REFERENCES workspaces(id),
    department_id UUID REFERENCES departments(id),
    created_by UUID REFERENCES users(id),

    -- Configuration
    config JSONB NOT NULL DEFAULT '{}',
    settings JSONB DEFAULT '{}',

    -- Metadata
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    activated_at TIMESTAMP,

    UNIQUE(name, version)
);

-- Entity definitions for each playbook
CREATE TABLE playbook_entities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL, -- 'purchase_order', 'alert', etc.
    display_name VARCHAR(255) NOT NULL,
    description TEXT,

    -- Schema definition
    schema JSONB NOT NULL, -- Field definitions
    ui_schema JSONB, -- UI rendering hints
    validation_rules JSONB, -- Validation config

    -- Behavior
    has_attachments BOOLEAN DEFAULT FALSE,
    has_audit_trail BOOLEAN DEFAULT TRUE,
    has_versioning BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(playbook_id, name)
);

-- Workflow definitions
CREATE TABLE playbook_workflows (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    description TEXT,

    -- Workflow configuration
    trigger_entity VARCHAR(255), -- Which entity triggers this workflow
    steps JSONB NOT NULL, -- Array of workflow steps
    state_machine JSONB, -- State transitions

    -- Execution settings
    is_async BOOLEAN DEFAULT TRUE,
    timeout_seconds INTEGER DEFAULT 300,
    retry_policy JSONB,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(playbook_id, name)
);

-- Trigger configurations
CREATE TABLE playbook_triggers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id) ON DELETE CASCADE,
    workflow_id UUID REFERENCES playbook_workflows(id) ON DELETE CASCADE,

    name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    trigger_type VARCHAR(50) NOT NULL, -- time_based, event_based, condition_based, manual

    -- Trigger configuration
    config JSONB NOT NULL,
    -- Examples:
    -- time_based: {"schedule": "0 9 * * *", "timezone": "UTC"}
    -- event_based: {"event": "entity.created", "entity_type": "purchase_order"}
    -- condition_based: {"conditions": [{"field": "days_to_expiry", "operator": "<=", "value": 30}]}

    -- Execution control
    is_active BOOLEAN DEFAULT TRUE,
    priority INTEGER DEFAULT 0,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(playbook_id, name)
);

-- Notification templates
CREATE TABLE playbook_notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id) ON DELETE CASCADE,

    name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    notification_type VARCHAR(50) NOT NULL, -- email, in_app, webhook, slack, teams

    -- Template configuration
    template JSONB NOT NULL,
    -- Example for email:
    -- {
    --   "subject": "PO Alert: {po_number} expires in {days_to_expiry} days",
    --   "body_template": "email_templates/po_alert.html",
    --   "variables": ["po_number", "expiry_date", "days_to_expiry"],
    --   "attachments": ["po_document"]
    -- }

    -- Recipient configuration
    recipient_config JSONB,
    -- {
    --   "to": ["{{alert.email_addresses}}"],
    --   "cc": ["department.manager@example.com"],
    --   "dynamic_recipients": true
    -- }

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(playbook_id, name)
);

-- Integration configurations
CREATE TABLE playbook_integrations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id) ON DELETE CASCADE,

    name VARCHAR(255) NOT NULL,
    integration_type VARCHAR(100) NOT NULL, -- llm, sso, email_provider, storage, api
    provider VARCHAR(100), -- openai, azure_ad, sendgrid, s3, custom

    -- Configuration
    config JSONB NOT NULL,
    credentials_ref VARCHAR(255), -- Reference to secure credential storage

    -- Rate limiting
    rate_limit_config JSONB,

    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(playbook_id, name)
);

-- Action library (reusable actions)
CREATE TABLE playbook_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id) ON DELETE CASCADE,

    name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    action_type VARCHAR(100) NOT NULL, -- extract, validate, calculate, transform, notify, integrate

    -- Action configuration
    config JSONB NOT NULL,
    input_schema JSONB, -- Expected input
    output_schema JSONB, -- Expected output

    -- Error handling
    on_error VARCHAR(50) DEFAULT 'fail', -- fail, retry, skip, fallback
    fallback_action_id UUID REFERENCES playbook_actions(id),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(playbook_id, name)
);
```

### 2.2 Runtime/Execution Tables

```sql
-- Entity instances (runtime data)
CREATE TABLE playbook_entity_instances (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id),
    entity_id UUID REFERENCES playbook_entities(id),

    -- Data
    data JSONB NOT NULL, -- Actual entity data conforming to schema
    metadata JSONB DEFAULT '{}',

    -- State
    status VARCHAR(50) DEFAULT 'active', -- active, archived, deleted
    version INTEGER DEFAULT 1,

    -- RBAC
    workspace_id UUID REFERENCES workspaces(id),
    department_id UUID REFERENCES departments(id),
    created_by UUID REFERENCES users(id),

    -- Timestamps
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    archived_at TIMESTAMP
);

-- Workflow executions (audit/tracking)
CREATE TABLE playbook_workflow_executions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id),
    workflow_id UUID REFERENCES playbook_workflows(id),
    trigger_id UUID REFERENCES playbook_triggers(id),

    -- Related entity instance
    entity_instance_id UUID REFERENCES playbook_entity_instances(id),

    -- Execution details
    status VARCHAR(50) DEFAULT 'pending', -- pending, running, completed, failed, cancelled
    current_step VARCHAR(255),
    step_history JSONB DEFAULT '[]',

    -- Results
    input_data JSONB,
    output_data JSONB,
    error_details JSONB,

    -- Timing
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    duration_ms INTEGER,

    -- Context
    triggered_by UUID REFERENCES users(id),
    workspace_id UUID REFERENCES workspaces(id),

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Notification log
CREATE TABLE playbook_notification_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id),
    notification_id UUID REFERENCES playbook_notifications(id),
    workflow_execution_id UUID REFERENCES playbook_workflow_executions(id),

    -- Notification details
    notification_type VARCHAR(50) NOT NULL,
    recipient VARCHAR(255) NOT NULL,
    subject VARCHAR(500),

    -- Status
    status VARCHAR(50) DEFAULT 'pending', -- pending, sent, failed, bounced
    sent_at TIMESTAMP,
    error_message TEXT,

    -- Tracking
    opened_at TIMESTAMP,
    clicked_at TIMESTAMP,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Scheduled jobs (for time-based triggers)
CREATE TABLE playbook_scheduled_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id),
    trigger_id UUID REFERENCES playbook_triggers(id),
    entity_instance_id UUID REFERENCES playbook_entity_instances(id),

    -- Schedule
    scheduled_for TIMESTAMP NOT NULL,
    schedule_config JSONB, -- Cron or specific date config

    -- Status
    status VARCHAR(50) DEFAULT 'scheduled', -- scheduled, executed, failed, cancelled
    executed_at TIMESTAMP,
    next_execution TIMESTAMP,

    -- Recurrence
    is_recurring BOOLEAN DEFAULT FALSE,
    recurrence_pattern VARCHAR(255), -- cron expression

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Attachments (for documents, files)
CREATE TABLE playbook_attachments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id),
    entity_instance_id UUID REFERENCES playbook_entity_instances(id),

    -- File details
    file_name VARCHAR(255) NOT NULL,
    file_type VARCHAR(100),
    file_size_bytes BIGINT,
    storage_path TEXT NOT NULL, -- S3 path or local path

    -- Metadata
    extracted_data JSONB, -- AI-extracted data from document
    extraction_status VARCHAR(50), -- pending, completed, failed

    -- Security
    uploaded_by UUID REFERENCES users(id),
    is_public BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 2.3 Analytics/Dashboard Tables

```sql
-- Metrics aggregation
CREATE TABLE playbook_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id),

    metric_name VARCHAR(255) NOT NULL, -- 'total_active_pos', 'expiring_in_60_days', etc.
    metric_type VARCHAR(50) NOT NULL, -- count, sum, avg, percentage

    -- Aggregation config
    entity_type VARCHAR(255),
    aggregation_config JSONB,
    -- Example: {"filter": {"status": "active"}, "groupBy": "department_id"}

    -- Caching
    cached_value DECIMAL,
    cache_expires_at TIMESTAMP,

    -- Display
    display_config JSONB, -- Chart type, colors, etc.

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(playbook_id, metric_name)
);

-- Analytics snapshots (historical data)
CREATE TABLE playbook_analytics_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    playbook_id UUID REFERENCES playbooks(id),
    metric_id UUID REFERENCES playbook_metrics(id),

    snapshot_date DATE NOT NULL,
    value DECIMAL NOT NULL,
    metadata JSONB,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(metric_id, snapshot_date)
);
```

---

## 3. API Structure

### 3.1 Playbook Management APIs

```
# Playbook CRUD
POST   /api/v1/playbooks                    # Create playbook
GET    /api/v1/playbooks                    # List playbooks
GET    /api/v1/playbooks/{id}               # Get playbook
PUT    /api/v1/playbooks/{id}               # Update playbook
DELETE /api/v1/playbooks/{id}               # Delete playbook
POST   /api/v1/playbooks/{id}/activate      # Activate playbook
POST   /api/v1/playbooks/{id}/deactivate    # Deactivate playbook

# Component Management (Entities, Workflows, Triggers, etc.)
POST   /api/v1/playbooks/{id}/entities      # Add entity
PUT    /api/v1/playbooks/{id}/entities/{entity_id}
DELETE /api/v1/playbooks/{id}/entities/{entity_id}

POST   /api/v1/playbooks/{id}/workflows     # Add workflow
PUT    /api/v1/playbooks/{id}/workflows/{workflow_id}
DELETE /api/v1/playbooks/{id}/workflows/{workflow_id}

POST   /api/v1/playbooks/{id}/triggers      # Add trigger
PUT    /api/v1/playbooks/{id}/triggers/{trigger_id}
DELETE /api/v1/playbooks/{id}/triggers/{trigger_id}

POST   /api/v1/playbooks/{id}/notifications # Add notification
PUT    /api/v1/playbooks/{id}/notifications/{notification_id}
DELETE /api/v1/playbooks/{id}/notifications/{notification_id}

POST   /api/v1/playbooks/{id}/integrations  # Add integration
PUT    /api/v1/playbooks/{id}/integrations/{integration_id}
DELETE /api/v1/playbooks/{id}/integrations/{integration_id}
```

### 3.2 Runtime/Execution APIs

```
# Entity Instance Operations
POST   /api/v1/playbooks/{id}/instances               # Create instance (e.g., upload PO)
GET    /api/v1/playbooks/{id}/instances               # List instances
GET    /api/v1/playbooks/{id}/instances/{instance_id} # Get instance
PUT    /api/v1/playbooks/{id}/instances/{instance_id} # Update instance
DELETE /api/v1/playbooks/{id}/instances/{instance_id} # Delete instance

# Workflow Execution
POST   /api/v1/playbooks/{id}/execute                 # Execute workflow manually
GET    /api/v1/playbooks/{id}/executions              # List executions
GET    /api/v1/playbooks/{id}/executions/{exec_id}    # Get execution details
POST   /api/v1/playbooks/{id}/executions/{exec_id}/cancel # Cancel execution

# Scheduled Jobs
GET    /api/v1/playbooks/{id}/schedules               # List scheduled jobs
POST   /api/v1/playbooks/{id}/schedules/{job_id}/cancel # Cancel scheduled job

# Notifications
GET    /api/v1/playbooks/{id}/notifications/log       # Notification history

# Analytics/Dashboard
GET    /api/v1/playbooks/{id}/dashboard               # Get dashboard data
GET    /api/v1/playbooks/{id}/metrics                 # Get metrics
GET    /api/v1/playbooks/{id}/metrics/{metric_name}/history # Historical data
```

### 3.3 Component Library APIs

```
# Reusable components across playbooks
GET    /api/v1/component-library/entity-types        # Available entity types
GET    /api/v1/component-library/action-types        # Available actions
GET    /api/v1/component-library/trigger-types       # Available triggers
GET    /api/v1/component-library/notification-types  # Available notification channels
GET    /api/v1/component-library/integration-types   # Available integrations
```

---

## 4. Example: PO Alerting Playbook Configuration

### 4.1 Playbook Definition

```json
{
  "name": "po_alerting",
  "display_name": "Purchase Order Alerting System",
  "description": "Automated PO expiry tracking and email alerts",
  "category": "procurement",
  "version": "1.0.0",
  "icon": "document-alert",
  "config": {
    "default_alert_days": 30,
    "supported_formats": ["pdf", "xlsx", "csv"],
    "enable_variance_calculation": true
  }
}
```

### 4.2 Entity Definitions

#### Purchase Order Entity
```json
{
  "name": "purchase_order",
  "display_name": "Purchase Order",
  "schema": {
    "type": "object",
    "properties": {
      "po_number": {"type": "string", "required": true},
      "vendor_name": {"type": "string", "required": true},
      "po_value": {"type": "number", "required": true},
      "po_value_extracted": {"type": "number", "description": "AI extracted value"},
      "variance": {"type": "number", "description": "Difference between original and extracted"},
      "issue_date": {"type": "string", "format": "date", "required": true},
      "expiry_date": {"type": "string", "format": "date", "required": true},
      "department_id": {"type": "string", "format": "uuid"},
      "status": {"type": "string", "enum": ["active", "expiring", "expired", "renewed"]},
      "metadata": {"type": "object"}
    }
  },
  "has_attachments": true,
  "has_audit_trail": true
}
```

#### Alert Configuration Entity
```json
{
  "name": "alert_configuration",
  "display_name": "Alert Configuration",
  "schema": {
    "type": "object",
    "properties": {
      "po_id": {"type": "string", "format": "uuid", "required": true},
      "alert_schedules": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "days_before_expiry": {"type": "integer", "required": true},
            "email_addresses": {"type": "array", "items": {"type": "string", "format": "email"}},
            "is_active": {"type": "boolean", "default": true}
          }
        }
      }
    }
  }
}
```

### 4.3 Workflow Definition

```json
{
  "name": "po_upload_workflow",
  "display_name": "PO Upload & Alert Configuration",
  "trigger_entity": "purchase_order",
  "steps": [
    {
      "id": "upload",
      "name": "Upload PO Document",
      "action_type": "file_upload",
      "config": {
        "allowed_types": ["application/pdf", "application/vnd.ms-excel"],
        "max_size_mb": 10
      }
    },
    {
      "id": "extract",
      "name": "Extract PO Data",
      "action_type": "llm_extract",
      "config": {
        "integration": "openai_gpt4",
        "prompt_template": "extract_po_data",
        "extract_fields": ["po_number", "vendor_name", "po_value", "issue_date", "expiry_date"]
      },
      "depends_on": ["upload"]
    },
    {
      "id": "calculate_variance",
      "name": "Calculate Variance",
      "action_type": "calculate",
      "config": {
        "formula": "abs(po_value - po_value_extracted) / po_value * 100"
      },
      "depends_on": ["extract"]
    },
    {
      "id": "display_summary",
      "name": "Display PO Summary",
      "action_type": "ui_display",
      "config": {
        "template": "po_summary_card",
        "fields": ["po_number", "vendor_name", "po_value", "po_value_extracted", "variance", "expiry_date"]
      },
      "depends_on": ["calculate_variance"]
    },
    {
      "id": "configure_alerts",
      "name": "Configure Email Alerts",
      "action_type": "user_input",
      "config": {
        "form_template": "alert_configuration_form",
        "default_values": {
          "alert_schedules": [
            {"days_before_expiry": 30, "email_addresses": []}
          ]
        }
      },
      "depends_on": ["display_summary"]
    },
    {
      "id": "create_scheduled_jobs",
      "name": "Schedule Alert Jobs",
      "action_type": "schedule",
      "config": {
        "schedule_type": "date_based",
        "date_calculation": "expiry_date - days_before_expiry"
      },
      "depends_on": ["configure_alerts"]
    }
  ],
  "state_machine": {
    "initial": "pending",
    "states": {
      "pending": {"on": {"upload": "extracting"}},
      "extracting": {"on": {"success": "configuring", "failure": "failed"}},
      "configuring": {"on": {"submit": "active"}},
      "active": {"on": {"deactivate": "inactive"}},
      "inactive": {},
      "failed": {}
    }
  }
}
```

### 4.4 Trigger Definitions

#### Time-Based Trigger (Send alerts)
```json
{
  "name": "po_expiry_alert_trigger",
  "display_name": "PO Expiry Alert Trigger",
  "trigger_type": "time_based",
  "workflow_id": "send_alert_workflow",
  "config": {
    "source": "scheduled_jobs",
    "check_interval": "0 */6 * * *",
    "description": "Check every 6 hours for scheduled alerts"
  }
}
```

#### Department Bulk Report Trigger
```json
{
  "name": "department_bulk_report",
  "display_name": "Department Bulk Report (Every 15 Days)",
  "trigger_type": "time_based",
  "workflow_id": "bulk_report_workflow",
  "config": {
    "schedule": "0 9 1,15 * *",
    "timezone": "Asia/Kolkata",
    "description": "Send bulk report on 1st and 15th of every month at 9 AM"
  }
}
```

#### Condition-Based Trigger (High Variance)
```json
{
  "name": "high_variance_alert",
  "display_name": "High Variance Alert",
  "trigger_type": "condition_based",
  "workflow_id": "variance_notification_workflow",
  "config": {
    "entity": "purchase_order",
    "conditions": [
      {"field": "variance", "operator": ">", "value": 10}
    ],
    "evaluation": "on_create_or_update"
  }
}
```

### 4.5 Notification Templates

#### Individual Alert Email
```json
{
  "name": "po_expiry_alert_email",
  "display_name": "PO Expiry Alert Email",
  "notification_type": "email",
  "template": {
    "subject": "Alert: PO {{po_number}} expires in {{days_to_expiry}} days",
    "body_template": "po_expiry_email.html",
    "variables": [
      "po_number",
      "vendor_name",
      "po_value",
      "expiry_date",
      "days_to_expiry"
    ],
    "attachments": [
      {
        "type": "entity_attachment",
        "source": "purchase_order.document"
      }
    ]
  },
  "recipient_config": {
    "to": "{{alert_configuration.email_addresses}}",
    "from": "noreply@synteraiq.com",
    "reply_to": "support@synteraiq.com"
  }
}
```

#### Department Bulk Report
```json
{
  "name": "department_bulk_report_email",
  "display_name": "Department Bulk Report",
  "notification_type": "email",
  "template": {
    "subject": "{{department_name}} - POs Expiring in Next {{alert_days}} Days",
    "body_template": "department_bulk_report.html",
    "variables": [
      "department_name",
      "alert_days",
      "total_pos",
      "po_list"
    ],
    "attachments": [
      {
        "type": "generated",
        "format": "xlsx",
        "source": "po_list_data"
      }
    ]
  },
  "recipient_config": {
    "to": "{{department.manager_email}}",
    "cc": ["procurement@synteraiq.com"],
    "group_by": "department_id"
  }
}
```

### 4.6 Integration Configurations

#### OpenAI LLM Integration
```json
{
  "name": "openai_gpt4",
  "integration_type": "llm",
  "provider": "openai",
  "config": {
    "model": "gpt-4",
    "api_endpoint": "https://api.openai.com/v1/chat/completions",
    "prompts": {
      "extract_po_data": "Extract the following fields from this Purchase Order document: PO Number, Vendor Name, Total Value, Issue Date, Expiry Date. Return as JSON."
    }
  },
  "credentials_ref": "vault://openai_api_key"
}
```

#### Outlook Integration
```json
{
  "name": "outlook_email",
  "integration_type": "email_provider",
  "provider": "microsoft_outlook",
  "config": {
    "api_endpoint": "https://graph.microsoft.com/v1.0/me/sendMail",
    "enable_grouping": true,
    "grouping_rules": {
      "by": "subject_prefix",
      "thread_similar": true
    }
  },
  "credentials_ref": "vault://outlook_credentials"
}
```

#### SSO Integration
```json
{
  "name": "azure_ad_sso",
  "integration_type": "sso",
  "provider": "azure_ad",
  "config": {
    "tenant_id": "{{tenant_id}}",
    "client_id": "{{client_id}}",
    "redirect_uri": "https://app.synteraiq.com/auth/callback"
  },
  "credentials_ref": "vault://azure_ad_credentials"
}
```

### 4.7 Dashboard Metrics

```json
[
  {
    "metric_name": "total_active_pos",
    "metric_type": "count",
    "entity_type": "purchase_order",
    "aggregation_config": {
      "filter": {"status": "active"}
    },
    "display_config": {
      "chart_type": "number_card",
      "color": "blue",
      "icon": "document-text"
    }
  },
  {
    "metric_name": "expiring_in_60_days",
    "metric_type": "count",
    "entity_type": "purchase_order",
    "aggregation_config": {
      "filter": {
        "status": "active",
        "expiry_date": {"$lte": "DATE_ADD(CURRENT_DATE, INTERVAL 60 DAY)"}
      }
    },
    "display_config": {
      "chart_type": "number_card",
      "color": "orange",
      "icon": "exclamation-triangle"
    }
  },
  {
    "metric_name": "pos_by_department",
    "metric_type": "count",
    "entity_type": "purchase_order",
    "aggregation_config": {
      "groupBy": "department_id"
    },
    "display_config": {
      "chart_type": "bar_chart",
      "x_axis": "department_name",
      "y_axis": "count"
    }
  },
  {
    "metric_name": "variance_distribution",
    "metric_type": "avg",
    "entity_type": "purchase_order",
    "aggregation_config": {
      "groupBy": {"range": "variance", "buckets": [0, 5, 10, 20, 100]}
    },
    "display_config": {
      "chart_type": "pie_chart"
    }
  }
]
```

---

## 5. Code Structure

```
synteraiq-engine/
├── playbook_engine/              # Core playbook system
│   ├── __init__.py
│   ├── models/                   # Database models
│   │   ├── playbook.py
│   │   ├── entity.py
│   │   ├── workflow.py
│   │   ├── trigger.py
│   │   ├── notification.py
│   │   ├── integration.py
│   │   └── runtime.py           # Execution models
│   │
│   ├── services/                 # Business logic
│   │   ├── playbook_service.py
│   │   ├── entity_service.py
│   │   ├── workflow_engine.py   # Workflow execution
│   │   ├── trigger_service.py   # Trigger evaluation
│   │   ├── notification_service.py
│   │   ├── integration_service.py
│   │   └── scheduler_service.py # Job scheduling
│   │
│   ├── components/               # Reusable components
│   │   ├── actions/
│   │   │   ├── base.py
│   │   │   ├── file_upload.py
│   │   │   ├── llm_extract.py
│   │   │   ├── calculate.py
│   │   │   ├── validate.py
│   │   │   └── notify.py
│   │   │
│   │   ├── triggers/
│   │   │   ├── base.py
│   │   │   ├── time_based.py
│   │   │   ├── event_based.py
│   │   │   └── condition_based.py
│   │   │
│   │   └── integrations/
│   │       ├── base.py
│   │       ├── llm_provider.py
│   │       ├── email_provider.py
│   │       └── sso_provider.py
│   │
│   ├── validators/               # Schema/data validation
│   │   ├── schema_validator.py
│   │   └── workflow_validator.py
│   │
│   └── utils/
│       ├── template_engine.py   # Jinja2 for templates
│       └── expression_eval.py   # JSONPath/expression evaluation
│
├── playbooks/                    # Individual playbook implementations
│   ├── po_alerting/
│   │   ├── __init__.py
│   │   ├── config.json          # Playbook configuration
│   │   ├── workflows/
│   │   ├── templates/           # Email templates
│   │   └── custom_actions.py    # Playbook-specific actions
│   │
│   └── [other_playbooks]/
│
├── api_gateway/
│   └── routers/
│       └── playbooks/
│           ├── playbook_management.py
│           ├── entity_instances.py
│           ├── workflow_execution.py
│           └── analytics.py
│
└── alembic/
    └── versions/
        └── xxx_create_playbook_tables.py
```

---

## 6. Implementation Phases

### Phase 1: Core Playbook Engine (Foundation)
- [ ] Database schema creation
- [ ] Playbook CRUD APIs
- [ ] Entity definition system
- [ ] Basic workflow engine (state machine)
- [ ] RBAC integration

### Phase 2: Component Library
- [ ] Action components (file upload, LLM extract, calculate)
- [ ] Trigger types (time-based, event-based, condition-based)
- [ ] Notification system (email)
- [ ] Integration framework (LLM, SSO)

### Phase 3: PO Alerting Playbook (First Use Case)
- [ ] PO entity configuration
- [ ] Upload & extract workflow
- [ ] Alert scheduling system
- [ ] Email notifications
- [ ] Dashboard metrics

### Phase 4: Advanced Features
- [ ] Playbook Builder UI
- [ ] Visual workflow designer
- [ ] Department bulk reports
- [ ] Outlook integration
- [ ] Variance alerts

### Phase 5: Additional Playbooks
- [ ] Template system for quick playbook creation
- [ ] Deploy remaining 11 playbooks
- [ ] Cross-playbook analytics

---

## 7. Key Design Decisions

### 7.1 Configuration-Driven vs Code-Based
- **Configuration-driven** (JSONB) for: entities, workflows, triggers, notifications
- **Code-based** for: complex business logic, integrations, custom actions
- **Hybrid approach**: Allow custom Python code for complex scenarios

### 7.2 Multi-Tenancy
- All entities are workspace/department scoped
- RBAC enforced at playbook, entity, and execution levels
- Audit trail for all operations

### 7.3 Extensibility
- Plugin system for custom actions
- Integration adapters for external systems
- Template inheritance for playbooks

### 7.4 Performance Considerations
- Async workflow execution
- Metric caching
- Batch notifications
- Job queue for scheduled tasks (Celery/APScheduler)

---

## 8. Security Considerations

1. **RBAC Integration**: All playbook operations check permissions
2. **Data Isolation**: Workspace/department level isolation
3. **Credential Management**: Vault integration for sensitive data
4. **Audit Trail**: All executions, notifications logged
5. **Input Validation**: Schema validation for all entity data
6. **Rate Limiting**: API and integration rate limits

---

## 9. Next Steps

1. Review and approve architecture
2. Create Alembic migrations for database schema
3. Implement core playbook engine models and services
4. Build PO Alerting playbook as first implementation
5. Develop Playbook Builder UI

---

## Questions to Address

1. **Job Scheduling**: Use Celery, APScheduler, or cloud-based scheduler?
2. **File Storage**: S3, local filesystem, or database BLOBs?
3. **Email Provider**: SendGrid, SES, Outlook API, or SMTP?
4. **LLM Provider**: OpenAI only or support multiple (Azure OpenAI, Anthropic)?
5. **UI Framework**: React, Vue, or existing UI framework?
6. **Playbook Versioning**: How to handle playbook updates without breaking existing instances?
