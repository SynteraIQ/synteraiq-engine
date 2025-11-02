# UCR (Utility Connection Request) Playbook Design

## Overview
The **UCR Playbook** digitizes and streamlines utility connection requests and management for airport tenants and contractors, covering power and water services with automated monthly billing and AI-powered anomaly detection.

**Use Case Scope:**
- Connection request management (new, modification, disconnection)
- Service types: Power (electricity) and Water
- User types: Airport tenants, contractors, temporary vendors
- Monthly automated billing
- Real-time/periodic meter reading
- AI-powered consumption anomaly detection
- Field operations management (installation, maintenance)
- Payment tracking and reconciliation

**Key Differentiators from CapEx:**
- ✅ **Recurring Operations** - Continuous billing cycles, not one-time
- ✅ **IoT Integration** - Real-time meter data, automated readings
- ✅ **Time-Series Analytics** - Consumption patterns, trends, forecasting
- ✅ **Field Operations** - Physical installation, maintenance scheduling
- ✅ **Multi-Stakeholder** - Airport authority, tenants, field technicians
- ✅ **Automated Billing** - Monthly cycles with tariff calculations
- ✅ **Anomaly Detection** - AI monitoring for unusual consumption

---

## 1. Playbook Definition

```json
{
  "playbook_id": "utility_connection_request",
  "name": "utility_connection_request",
  "display_name": "Utility Connection Request (UCR) Management",
  "description": "End-to-end utility connection lifecycle management for airport tenants and contractors with automated billing and anomaly detection",
  "category": "operations",
  "version": "1.0.0",
  "icon": "bolt",
  "status": "active",

  "config": {
    "supported_service_types": ["power", "water"],
    "supported_request_types": ["new_connection", "modification", "disconnection", "temporary_connection"],
    "enable_iot_integration": true,
    "enable_automated_billing": true,
    "enable_anomaly_detection": true,
    "billing_cycle": "monthly",
    "meter_reading_frequency": "daily",
    "anomaly_detection_frequency": "hourly",
    "default_currency": "INR",
    "sla_installation_days": 7,
    "payment_due_days": 15
  },

  "rbac_integration": {
    "enforce_workspace_isolation": true,
    "enforce_department_scoping": false,
    "custom_permissions": [
      "ucr.request.create",
      "ucr.request.read",
      "ucr.request.approve",
      "ucr.connection.manage",
      "ucr.billing.view",
      "ucr.billing.approve",
      "ucr.anomaly.view",
      "ucr.dashboard.view",
      "ucr.field_ops.manage"
    ]
  },

  "integrations": {
    "iot_platform": "enabled",
    "payment_gateway": "enabled",
    "sms_gateway": "enabled",
    "email_service": "enabled",
    "gis_mapping": "enabled"
  }
}
```

---

## 2. Entity Definitions

### 2.1 Connection Request Entity

```json
{
  "entity_id": "connection_request",
  "name": "connection_request",
  "display_name": "Utility Connection Request",
  "description": "Request for new connection, modification, or disconnection",

  "schema": {
    "type": "object",
    "properties": {
      "request_number": {
        "type": "string",
        "pattern": "^UCR-[0-9]{4}-[0-9]{6}$",
        "auto_generate": true,
        "generator": "ucr_request_number",
        "description": "Auto-generated request number"
      },
      "request_type": {
        "type": "string",
        "required": true,
        "enum": ["new_connection", "modification", "disconnection", "temporary_connection"],
        "description": "Type of request"
      },
      "service_type": {
        "type": "string",
        "required": true,
        "enum": ["power", "water", "both"],
        "description": "Type of utility service"
      },
      "requester_type": {
        "type": "string",
        "required": true,
        "enum": ["tenant", "contractor", "temporary_vendor"],
        "description": "Type of requester"
      },
      "requester_id": {
        "type": "uuid",
        "required": true,
        "description": "Reference to tenant/contractor profile"
      },
      "service_location": {
        "type": "object",
        "required": true,
        "properties": {
          "terminal": {"type": "string", "enum": ["T1", "T2", "T3", "Cargo", "Maintenance"]},
          "floor": {"type": "string"},
          "unit_number": {"type": "string"},
          "area_sqft": {"type": "number"},
          "coordinates": {
            "type": "object",
            "properties": {
              "latitude": {"type": "number"},
              "longitude": {"type": "number"}
            }
          }
        }
      },
      "connection_details": {
        "type": "object",
        "properties": {
          "power": {
            "type": "object",
            "properties": {
              "load_kw": {"type": "number", "description": "Requested load in KW"},
              "voltage": {"type": "string", "enum": ["110V", "220V", "440V", "11KV"]},
              "phase": {"type": "string", "enum": ["single", "three"]},
              "purpose": {"type": "string", "description": "e.g., retail, restaurant, office"}
            }
          },
          "water": {
            "type": "object",
            "properties": {
              "estimated_consumption_kl_per_month": {"type": "number"},
              "connection_size": {"type": "string", "enum": ["15mm", "20mm", "25mm", "50mm"]},
              "purpose": {"type": "string", "description": "e.g., drinking, sanitation, commercial"}
            }
          }
        }
      },
      "duration": {
        "type": "object",
        "properties": {
          "start_date": {"type": "date", "required": true},
          "end_date": {"type": "date", "description": "For temporary connections"},
          "is_permanent": {"type": "boolean", "default": true}
        }
      },
      "business_details": {
        "type": "object",
        "properties": {
          "business_name": {"type": "string"},
          "business_type": {"type": "string"},
          "operating_hours": {"type": "string"},
          "estimated_monthly_revenue": {"type": "number"}
        }
      },
      "status": {
        "type": "string",
        "enum": ["draft", "submitted", "under_review", "feasibility_check", "approved", "rejected", "installation_scheduled", "installation_in_progress", "active", "on_hold", "cancelled"],
        "default": "draft"
      },
      "priority": {
        "type": "string",
        "enum": ["low", "normal", "high", "urgent"],
        "default": "normal",
        "description": "Based on business impact and SLA"
      },
      "feasibility_assessment": {
        "type": "object",
        "properties": {
          "is_feasible": {"type": "boolean"},
          "capacity_available": {"type": "boolean"},
          "infrastructure_adequate": {"type": "boolean"},
          "estimated_cost": {"type": "number"},
          "estimated_installation_days": {"type": "integer"},
          "technical_notes": {"type": "string"},
          "assessed_by": {"type": "uuid"},
          "assessed_at": {"type": "datetime"}
        }
      },
      "approval_details": {
        "type": "object",
        "properties": {
          "approved_by": {"type": "uuid"},
          "approved_at": {"type": "datetime"},
          "approval_notes": {"type": "string"},
          "conditions": {"type": "array", "items": {"type": "string"}}
        }
      },
      "installation_details": {
        "type": "object",
        "properties": {
          "scheduled_date": {"type": "date"},
          "assigned_technician": {"type": "uuid"},
          "estimated_duration_hours": {"type": "integer"},
          "actual_start_time": {"type": "datetime"},
          "actual_end_time": {"type": "datetime"},
          "installation_notes": {"type": "string"},
          "photos": {"type": "array", "items": {"type": "string"}},
          "completion_status": {"type": "string", "enum": ["pending", "completed", "failed", "rescheduled"]}
        }
      },
      "connection_id": {
        "type": "uuid",
        "nullable": true,
        "description": "Link to active service connection once installed"
      },
      "submitted_by": {"type": "uuid"},
      "submitted_at": {"type": "datetime"},
      "rejection_reason": {"type": "string", "nullable": true}
    }
  },

  "ui_schema": {
    "sections": [
      {
        "title": "Request Information",
        "fields": ["request_number", "request_type", "service_type", "requester_type", "priority"]
      },
      {
        "title": "Service Location",
        "fields": ["service_location"],
        "show_map": true
      },
      {
        "title": "Connection Details",
        "fields": ["connection_details", "duration"],
        "conditional_display": {
          "power": "service_type IN ['power', 'both']",
          "water": "service_type IN ['water', 'both']"
        }
      },
      {
        "title": "Business Information",
        "fields": ["business_details"]
      }
    ]
  },

  "validation_rules": {
    "custom_validations": [
      {
        "rule_name": "temporary_requires_end_date",
        "condition": "request_type == 'temporary_connection'",
        "requires": ["duration.end_date"],
        "error_message": "Temporary connections must specify an end date"
      },
      {
        "rule_name": "modification_requires_existing_connection",
        "condition": "request_type == 'modification'",
        "requires": ["connection_id"],
        "error_message": "Modification requests must reference an existing connection"
      },
      {
        "rule_name": "power_requires_load",
        "condition": "service_type IN ['power', 'both']",
        "requires": ["connection_details.power.load_kw"],
        "error_message": "Power connections must specify load requirement"
      }
    ]
  },

  "has_attachments": true,
  "has_audit_trail": true,
  "has_comments": true,
  "has_workflow_history": true
}
```

### 2.2 Service Connection Entity

```json
{
  "entity_id": "service_connection",
  "name": "service_connection",
  "display_name": "Active Service Connection",
  "description": "Active utility connection with meter and billing",

  "schema": {
    "type": "object",
    "properties": {
      "connection_number": {
        "type": "string",
        "pattern": "^CONN-[A-Z]{3}-[0-9]{8}$",
        "auto_generate": true,
        "description": "Unique connection identifier"
      },
      "request_id": {
        "type": "uuid",
        "required": true,
        "description": "Original request that created this connection"
      },
      "service_type": {
        "type": "string",
        "required": true,
        "enum": ["power", "water"]
      },
      "customer_id": {
        "type": "uuid",
        "required": true,
        "description": "Tenant/Contractor reference"
      },
      "service_location": {
        "type": "object",
        "description": "Same structure as in request"
      },
      "meter_id": {
        "type": "uuid",
        "nullable": true,
        "description": "Associated meter device"
      },
      "connection_status": {
        "type": "string",
        "enum": ["active", "suspended", "disconnected", "under_maintenance"],
        "default": "active"
      },
      "tariff_plan_id": {
        "type": "uuid",
        "required": true,
        "description": "Applicable tariff plan"
      },
      "activation_date": {
        "type": "date",
        "required": true
      },
      "deactivation_date": {
        "type": "date",
        "nullable": true
      },
      "security_deposit": {
        "type": "decimal",
        "description": "Security deposit amount"
      },
      "connection_charge": {
        "type": "decimal",
        "description": "One-time connection charge"
      },
      "billing_cycle_start_day": {
        "type": "integer",
        "min": 1,
        "max": 28,
        "default": 1,
        "description": "Day of month when billing cycle starts"
      },
      "auto_billing_enabled": {
        "type": "boolean",
        "default": true
      },
      "anomaly_detection_enabled": {
        "type": "boolean",
        "default": true
      },
      "baseline_consumption": {
        "type": "object",
        "description": "AI-calculated baseline for anomaly detection",
        "properties": {
          "daily_avg": {"type": "number"},
          "weekly_avg": {"type": "number"},
          "monthly_avg": {"type": "number"},
          "confidence_interval": {"type": "array", "items": {"type": "number"}},
          "last_calculated": {"type": "datetime"}
        }
      },
      "contact_details": {
        "type": "object",
        "properties": {
          "primary_contact_name": {"type": "string"},
          "primary_contact_phone": {"type": "string"},
          "primary_contact_email": {"type": "string"},
          "billing_email": {"type": "string"},
          "sms_alerts_enabled": {"type": "boolean", "default": true}
        }
      }
    }
  },

  "has_audit_trail": true,
  "has_versioning": true
}
```

### 2.3 Meter Entity

```json
{
  "entity_id": "meter",
  "name": "meter",
  "display_name": "Utility Meter",
  "description": "Physical or virtual meter device",

  "schema": {
    "type": "object",
    "properties": {
      "meter_number": {
        "type": "string",
        "required": true,
        "unique": true,
        "description": "Physical meter serial number"
      },
      "meter_type": {
        "type": "string",
        "required": true,
        "enum": ["electricity", "water"]
      },
      "meter_model": {
        "type": "string",
        "description": "Manufacturer and model"
      },
      "communication_type": {
        "type": "string",
        "enum": ["iot_automatic", "manual", "semi_automatic"],
        "default": "iot_automatic"
      },
      "iot_device_id": {
        "type": "string",
        "nullable": true,
        "description": "IoT platform device identifier"
      },
      "connection_id": {
        "type": "uuid",
        "nullable": true,
        "description": "Currently assigned connection"
      },
      "installation_date": {
        "type": "date",
        "required": true
      },
      "last_calibration_date": {
        "type": "date"
      },
      "next_calibration_due": {
        "type": "date"
      },
      "meter_status": {
        "type": "string",
        "enum": ["active", "faulty", "under_maintenance", "retired"],
        "default": "active"
      },
      "current_reading": {
        "type": "number",
        "description": "Latest meter reading"
      },
      "last_reading_timestamp": {
        "type": "datetime"
      },
      "multiplier": {
        "type": "number",
        "default": 1,
        "description": "Multiplier for actual consumption calculation"
      },
      "location": {
        "type": "object",
        "properties": {
          "latitude": {"type": "number"},
          "longitude": {"type": "number"},
          "description": {"type": "string"}
        }
      }
    }
  },

  "has_audit_trail": true
}
```

### 2.4 Meter Reading Entity

```json
{
  "entity_id": "meter_reading",
  "name": "meter_reading",
  "display_name": "Meter Reading",
  "description": "Individual meter reading record",

  "schema": {
    "type": "object",
    "properties": {
      "meter_id": {
        "type": "uuid",
        "required": true
      },
      "connection_id": {
        "type": "uuid",
        "required": true
      },
      "reading_timestamp": {
        "type": "datetime",
        "required": true,
        "default": "now()"
      },
      "reading_value": {
        "type": "number",
        "required": true,
        "description": "Meter reading value"
      },
      "reading_type": {
        "type": "string",
        "enum": ["automatic", "manual", "estimated"],
        "default": "automatic"
      },
      "reading_source": {
        "type": "string",
        "enum": ["iot_device", "field_technician", "customer_input", "system_estimation"],
        "description": "Source of the reading"
      },
      "recorded_by": {
        "type": "uuid",
        "nullable": true,
        "description": "User who recorded (for manual readings)"
      },
      "consumption_since_last": {
        "type": "number",
        "description": "Consumption since previous reading"
      },
      "is_anomaly": {
        "type": "boolean",
        "default": false,
        "description": "Flagged by anomaly detection"
      },
      "anomaly_details": {
        "type": "object",
        "nullable": true,
        "properties": {
          "anomaly_type": {"type": "string"},
          "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
          "deviation_percentage": {"type": "number"},
          "ai_confidence": {"type": "number"}
        }
      },
      "validation_status": {
        "type": "string",
        "enum": ["pending", "validated", "flagged", "corrected"],
        "default": "pending"
      },
      "validation_notes": {
        "type": "string",
        "nullable": true
      }
    }
  },

  "indexes": [
    {"fields": ["meter_id", "reading_timestamp"]},
    {"fields": ["connection_id", "reading_timestamp"]},
    {"fields": ["is_anomaly"]}
  ],

  "has_audit_trail": false
}
```

### 2.5 Billing Record Entity

```json
{
  "entity_id": "billing_record",
  "name": "billing_record",
  "display_name": "Billing Record / Invoice",
  "description": "Monthly utility bill",

  "schema": {
    "type": "object",
    "properties": {
      "bill_number": {
        "type": "string",
        "pattern": "^BILL-[0-9]{4}-[0-9]{8}$",
        "auto_generate": true,
        "unique": true
      },
      "connection_id": {
        "type": "uuid",
        "required": true
      },
      "customer_id": {
        "type": "uuid",
        "required": true
      },
      "billing_period": {
        "type": "object",
        "required": true,
        "properties": {
          "start_date": {"type": "date"},
          "end_date": {"type": "date"},
          "month": {"type": "integer"},
          "year": {"type": "integer"}
        }
      },
      "meter_readings": {
        "type": "object",
        "properties": {
          "opening_reading": {"type": "number"},
          "closing_reading": {"type": "number"},
          "opening_timestamp": {"type": "datetime"},
          "closing_timestamp": {"type": "datetime"}
        }
      },
      "consumption": {
        "type": "number",
        "required": true,
        "description": "Total consumption for the period (KWH or KL)"
      },
      "tariff_details": {
        "type": "object",
        "properties": {
          "tariff_plan_id": {"type": "uuid"},
          "tariff_rate": {"type": "number"},
          "tariff_structure": {"type": "string", "enum": ["flat", "slab", "time_of_day"]},
          "slabs_applied": {"type": "array"}
        }
      },
      "charges": {
        "type": "object",
        "required": true,
        "properties": {
          "consumption_charge": {"type": "decimal"},
          "fixed_charge": {"type": "decimal"},
          "demand_charge": {"type": "decimal", "nullable": true},
          "surcharge": {"type": "decimal", "default": 0},
          "tax_amount": {"type": "decimal"},
          "late_payment_penalty": {"type": "decimal", "default": 0},
          "adjustment": {"type": "decimal", "default": 0},
          "total_amount": {"type": "decimal"}
        }
      },
      "tax_details": {
        "type": "object",
        "properties": {
          "gst_percentage": {"type": "number"},
          "cgst": {"type": "decimal"},
          "sgst": {"type": "decimal"},
          "igst": {"type": "decimal"}
        }
      },
      "bill_status": {
        "type": "string",
        "enum": ["draft", "generated", "approved", "sent", "paid", "overdue", "disputed", "cancelled"],
        "default": "draft"
      },
      "generation_type": {
        "type": "string",
        "enum": ["automatic", "manual"],
        "default": "automatic"
      },
      "generated_at": {
        "type": "datetime"
      },
      "approved_by": {
        "type": "uuid",
        "nullable": true
      },
      "approved_at": {
        "type": "datetime",
        "nullable": true
      },
      "due_date": {
        "type": "date",
        "required": true
      },
      "payment_details": {
        "type": "object",
        "nullable": true,
        "properties": {
          "payment_id": {"type": "uuid"},
          "payment_date": {"type": "datetime"},
          "payment_method": {"type": "string"},
          "transaction_reference": {"type": "string"},
          "amount_paid": {"type": "decimal"}
        }
      },
      "has_anomalies": {
        "type": "boolean",
        "default": false,
        "description": "Whether consumption had anomalies"
      },
      "anomaly_impact": {
        "type": "object",
        "nullable": true,
        "properties": {
          "anomaly_count": {"type": "integer"},
          "estimated_normal_consumption": {"type": "number"},
          "excess_consumption": {"type": "number"},
          "potential_savings": {"type": "decimal"}
        }
      },
      "notes": {
        "type": "string",
        "nullable": true
      },
      "dispute_details": {
        "type": "object",
        "nullable": true,
        "properties": {
          "dispute_raised_at": {"type": "datetime"},
          "dispute_reason": {"type": "string"},
          "resolution_status": {"type": "string"},
          "resolution_notes": {"type": "string"}
        }
      }
    }
  },

  "has_audit_trail": true,
  "has_attachments": true
}
```

### 2.6 Anomaly Alert Entity

```json
{
  "entity_id": "anomaly_alert",
  "name": "anomaly_alert",
  "display_name": "Consumption Anomaly Alert",
  "description": "AI-detected anomaly in consumption pattern",

  "schema": {
    "type": "object",
    "properties": {
      "alert_number": {
        "type": "string",
        "auto_generate": true,
        "pattern": "^ANOM-[0-9]{4}-[0-9]{6}$"
      },
      "connection_id": {
        "type": "uuid",
        "required": true
      },
      "meter_id": {
        "type": "uuid",
        "required": true
      },
      "detection_timestamp": {
        "type": "datetime",
        "required": true,
        "default": "now()"
      },
      "anomaly_type": {
        "type": "string",
        "enum": [
          "sudden_spike",
          "sudden_drop",
          "unusual_pattern",
          "zero_consumption",
          "continuous_consumption",
          "meter_reversal",
          "threshold_breach"
        ],
        "required": true
      },
      "severity": {
        "type": "string",
        "enum": ["low", "medium", "high", "critical"],
        "required": true
      },
      "detection_method": {
        "type": "string",
        "enum": ["statistical", "ml_model", "rule_based", "manual"],
        "default": "ml_model"
      },
      "metric_details": {
        "type": "object",
        "properties": {
          "current_value": {"type": "number"},
          "expected_value": {"type": "number"},
          "deviation_percentage": {"type": "number"},
          "baseline_avg": {"type": "number"},
          "confidence_score": {"type": "number", "description": "AI confidence 0-1"}
        }
      },
      "time_window": {
        "type": "object",
        "properties": {
          "start_timestamp": {"type": "datetime"},
          "end_timestamp": {"type": "datetime"},
          "duration_hours": {"type": "number"}
        }
      },
      "ai_analysis": {
        "type": "object",
        "properties": {
          "possible_causes": {"type": "array", "items": {"type": "string"}},
          "recommended_actions": {"type": "array", "items": {"type": "string"}},
          "similar_past_incidents": {"type": "array"},
          "predicted_impact": {"type": "string"}
        }
      },
      "alert_status": {
        "type": "string",
        "enum": ["open", "investigating", "resolved", "false_positive", "acknowledged"],
        "default": "open"
      },
      "resolution_details": {
        "type": "object",
        "nullable": true,
        "properties": {
          "resolved_by": {"type": "uuid"},
          "resolved_at": {"type": "datetime"},
          "root_cause": {"type": "string"},
          "resolution_action": {"type": "string"},
          "prevention_measures": {"type": "string"}
        }
      },
      "notification_sent": {
        "type": "boolean",
        "default": false
      },
      "notified_parties": {
        "type": "array",
        "items": {"type": "string"},
        "description": "List of emails/phones notified"
      }
    }
  },

  "has_audit_trail": true,
  "has_comments": true
}
```

### 2.7 Tariff Plan Entity

```json
{
  "entity_id": "tariff_plan",
  "name": "tariff_plan",
  "display_name": "Tariff Plan",
  "description": "Billing tariff configuration",

  "schema": {
    "type": "object",
    "properties": {
      "plan_code": {
        "type": "string",
        "required": true,
        "unique": true
      },
      "plan_name": {
        "type": "string",
        "required": true
      },
      "service_type": {
        "type": "string",
        "enum": ["power", "water"],
        "required": true
      },
      "customer_category": {
        "type": "string",
        "enum": ["commercial", "retail", "food_service", "industrial", "temporary"],
        "required": true
      },
      "tariff_structure": {
        "type": "string",
        "enum": ["flat", "slab", "time_of_day"],
        "required": true
      },
      "rates": {
        "type": "object",
        "description": "Rate structure based on tariff_structure type",
        "properties": {
          "flat_rate": {"type": "number", "nullable": true},
          "slabs": {
            "type": "array",
            "items": {
              "type": "object",
              "properties": {
                "from": {"type": "number"},
                "to": {"type": "number"},
                "rate": {"type": "number"}
              }
            }
          },
          "time_based": {
            "type": "array",
            "items": {
              "type": "object",
              "properties": {
                "time_period": {"type": "string"},
                "rate": {"type": "number"}
              }
            }
          }
        }
      },
      "fixed_charges": {
        "type": "object",
        "properties": {
          "monthly_fixed_charge": {"type": "decimal"},
          "connection_charge": {"type": "decimal"},
          "security_deposit": {"type": "decimal"}
        }
      },
      "tax_configuration": {
        "type": "object",
        "properties": {
          "is_taxable": {"type": "boolean"},
          "gst_percentage": {"type": "number"}
        }
      },
      "effective_from": {
        "type": "date",
        "required": true
      },
      "effective_to": {
        "type": "date",
        "nullable": true
      },
      "is_active": {
        "type": "boolean",
        "default": true
      }
    }
  },

  "has_audit_trail": true,
  "has_versioning": true
}
```

---

## 3. Workflow Definitions

### 3.1 Connection Request Workflow

```json
{
  "workflow_id": "ucr_connection_request_workflow",
  "name": "ucr_connection_request_workflow",
  "display_name": "UCR Connection Request Workflow",
  "description": "Complete workflow from request to active connection",
  "trigger_entity": "connection_request",

  "steps": [
    {
      "step_id": "submit_request",
      "step_name": "Submit Connection Request",
      "task_type": "human",
      "description": "Tenant/contractor submits utility connection request",

      "human_task_config": {
        "task_type": "form",
        "form_entity": "connection_request",
        "assignee_rule": "requester",
        "actions": [
          {"id": "save_draft", "label": "Save as Draft", "next_state": "draft"},
          {"id": "submit", "label": "Submit Request", "next_state": "validate_request"}
        ]
      }
    },

    {
      "step_id": "validate_request",
      "step_name": "Validate Request Data",
      "task_type": "system",
      "description": "System validates request completeness and business rules",

      "action": "validate",
      "config": {
        "validations": [
          "schema_validation",
          "business_rules_validation",
          "attachment_validation",
          "requester_eligibility_check"
        ]
      },

      "transitions": {
        "if": "validation_passed == true",
        "then": "ai_feasibility_analysis",
        "else": "validation_failed"
      }
    },

    {
      "step_id": "ai_feasibility_analysis",
      "step_name": "AI Feasibility Analysis",
      "task_type": "ai",
      "description": "AI assesses technical feasibility and capacity",

      "agent": "feasibility_analyzer_agent",
      "tools": [
        "capacity_checker",
        "infrastructure_mapper",
        "cost_estimator",
        "similar_requests_analyzer"
      ],
      "prompt_template": "ucr_feasibility_analysis",

      "input": {
        "request": "{{connection_request}}",
        "service_location": "{{connection_request.service_location}}",
        "existing_infrastructure": "{{fetch_infrastructure_data}}",
        "current_load": "{{fetch_current_load}}"
      },

      "output_schema": {
        "is_feasible": "boolean",
        "capacity_available": "boolean",
        "infrastructure_adequate": "boolean",
        "estimated_cost": "number",
        "estimated_installation_days": "integer",
        "technical_requirements": "array",
        "risk_factors": "array",
        "recommendation": "string"
      },

      "transitions": {
        "if": "is_feasible == true",
        "then": "technical_review",
        "else": "request_not_feasible"
      }
    },

    {
      "step_id": "technical_review",
      "step_name": "Technical Team Review",
      "task_type": "human",
      "description": "Technical team validates AI assessment and plans installation",

      "human_task_config": {
        "task_type": "review",
        "assignee_rule": "role:Technical_Engineer",
        "show_data": [
          "request_details",
          "ai_feasibility_analysis",
          "location_map",
          "infrastructure_status"
        ],
        "actions": [
          {"id": "approve_feasibility", "label": "Approve Feasibility", "next_state": "approval_routing"},
          {"id": "request_site_visit", "label": "Request Site Visit", "next_state": "schedule_site_visit"},
          {"id": "reject", "label": "Reject - Not Feasible", "next_state": "rejected"}
        ]
      },

      "sla": {
        "due_in_hours": 24
      }
    },

    {
      "step_id": "schedule_site_visit",
      "step_name": "Schedule Site Visit",
      "task_type": "system",
      "description": "Schedule site inspection if required",

      "action": "create_task",
      "config": {
        "task_type": "site_inspection",
        "assign_to": "role:Field_Technician",
        "auto_schedule": true
      },

      "next": "site_visit_pending"
    },

    {
      "step_id": "approval_routing",
      "step_name": "Determine Approval Requirements",
      "task_type": "system",
      "description": "Apply approval rules based on connection type and cost",

      "action": "evaluate_rules",
      "rules_engine": "ucr_approval_routing_rules",
      "dynamic_routing": true,

      "transitions": {
        "next": "{{approval_chain.first_step}}"
      }
    },

    {
      "step_id": "manager_approval",
      "step_name": "Operations Manager Approval",
      "task_type": "human",
      "description": "Operations manager approves connection request",

      "human_task_config": {
        "task_type": "approval",
        "assignee_rule": "role:Operations_Manager",
        "show_data": [
          "request_summary",
          "feasibility_analysis",
          "cost_estimate",
          "timeline"
        ],
        "actions": [
          {"id": "approve", "label": "Approve", "next_state": "approved"},
          {"id": "reject", "label": "Reject", "next_state": "rejected"},
          {"id": "request_revision", "label": "Request Revision", "next_state": "revision_needed"}
        ]
      },

      "sla": {
        "due_in_hours": 48
      }
    },

    {
      "step_id": "approved",
      "step_name": "Request Approved - Schedule Installation",
      "task_type": "system",
      "description": "Request approved, schedule installation",

      "action": "execute_workflow",
      "config": {
        "actions": [
          {
            "type": "update_entity",
            "entity": "connection_request",
            "updates": {
              "status": "approved"
            }
          },
          {
            "type": "trigger_workflow",
            "workflow": "installation_workflow"
          }
        ]
      },

      "next": "notify_approval"
    },

    {
      "step_id": "notify_approval",
      "step_name": "Send Approval Notification",
      "task_type": "system",
      "description": "Notify requester of approval and next steps",

      "action": "send_notifications",
      "config": {
        "notifications": [
          {
            "template": "ucr_approved_email",
            "recipients": ["{{request.submitted_by}}"],
            "channels": ["email", "sms"]
          }
        ]
      }
    }
  ]
}
```

### 3.2 Installation Workflow

```json
{
  "workflow_id": "ucr_installation_workflow",
  "name": "ucr_installation_workflow",
  "display_name": "Installation & Activation Workflow",
  "description": "Schedules, executes, and tracks installation",

  "steps": [
    {
      "step_id": "schedule_installation",
      "step_name": "Schedule Installation",
      "task_type": "system",
      "description": "Auto-schedule installation based on availability",

      "action": "schedule_task",
      "config": {
        "task_type": "installation",
        "assign_to": "role:Field_Technician",
        "scheduling_rules": "technician_availability",
        "sla_days": 7
      },

      "next": "send_installation_notification"
    },

    {
      "step_id": "send_installation_notification",
      "step_name": "Notify Customer of Schedule",
      "task_type": "system",
      "description": "Send installation schedule to customer",

      "action": "send_notification",
      "notification_template": "installation_scheduled",

      "next": "installation_pending"
    },

    {
      "step_id": "installation_pending",
      "step_name": "Installation Pending",
      "task_type": "human",
      "description": "Technician performs field installation",

      "human_task_config": {
        "task_type": "field_work",
        "assignee": "{{installation_details.assigned_technician}}",
        "mobile_app_enabled": true,
        "require_photos": true,
        "actions": [
          {"id": "start_installation", "label": "Start Installation", "next_state": "installation_in_progress"},
          {"id": "cannot_complete", "label": "Cannot Complete", "next_state": "installation_failed"}
        ]
      }
    },

    {
      "step_id": "installation_in_progress",
      "step_name": "Installation In Progress",
      "task_type": "human",
      "description": "Technician completes installation and uploads details",

      "human_task_config": {
        "task_type": "field_work",
        "collect_data": {
          "meter_number": {"type": "string", "required": true},
          "meter_reading": {"type": "number", "required": true},
          "installation_photos": {"type": "array", "required": true},
          "notes": {"type": "string"}
        },
        "actions": [
          {"id": "complete_installation", "label": "Complete Installation", "next_state": "installation_completed"}
        ]
      }
    },

    {
      "step_id": "installation_completed",
      "step_name": "Installation Completed - Activate Connection",
      "task_type": "system",
      "description": "Create active connection and meter records",

      "action": "execute_workflow",
      "config": {
        "actions": [
          {
            "type": "create_entity",
            "entity": "service_connection",
            "data": "{{connection_data_from_request}}"
          },
          {
            "type": "create_entity",
            "entity": "meter",
            "data": "{{meter_data_from_installation}}"
          },
          {
            "type": "update_entity",
            "entity": "connection_request",
            "updates": {
              "status": "active"
            }
          },
          {
            "type": "trigger_workflow",
            "workflow": "billing_setup_workflow"
          }
        ]
      },

      "next": "send_activation_notification"
    },

    {
      "step_id": "send_activation_notification",
      "step_name": "Send Activation Notification",
      "task_type": "system",
      "description": "Notify customer that connection is active",

      "action": "send_notification",
      "notification_template": "connection_activated",

      "next": "end"
    }
  ]
}
```

### 3.3 Monthly Billing Workflow

```json
{
  "workflow_id": "ucr_monthly_billing_workflow",
  "name": "ucr_monthly_billing_workflow",
  "display_name": "Automated Monthly Billing",
  "description": "Automated monthly bill generation and dispatch",

  "steps": [
    {
      "step_id": "trigger_monthly_billing",
      "step_name": "Trigger Monthly Billing Cycle",
      "task_type": "system",
      "description": "Triggered on billing cycle start date",

      "action": "fetch_data",
      "config": {
        "fetch": "active_connections_for_billing",
        "criteria": {
          "billing_cycle_start_day": "{{current_day}}",
          "auto_billing_enabled": true,
          "connection_status": "active"
        }
      },

      "next": "collect_meter_readings"
    },

    {
      "step_id": "collect_meter_readings",
      "step_name": "Collect Meter Readings",
      "task_type": "system",
      "description": "Fetch latest meter readings from IoT or manual entry",

      "action": "aggregate_readings",
      "config": {
        "reading_type": "monthly_closing",
        "fallback_to_estimated": true
      },

      "next": "ai_validate_readings"
    },

    {
      "step_id": "ai_validate_readings",
      "step_name": "AI Validates Meter Readings",
      "task_type": "ai",
      "description": "AI validates readings for anomalies before billing",

      "agent": "meter_reading_validator_agent",
      "tools": [
        "historical_consumption_analyzer",
        "anomaly_detector",
        "consumption_trend_analyzer"
      ],

      "output_schema": {
        "validation_status": "string",
        "flagged_readings": "array",
        "anomalies_detected": "array",
        "proceed_with_billing": "boolean"
      },

      "transitions": {
        "if": "proceed_with_billing == true",
        "then": "calculate_bills",
        "else": "manual_validation_required"
      }
    },

    {
      "step_id": "calculate_bills",
      "step_name": "Calculate Bills",
      "task_type": "system",
      "description": "Calculate bill amounts based on consumption and tariff",

      "action": "batch_process",
      "config": {
        "processor": "billing_calculator",
        "parallel_execution": true,
        "batch_size": 100
      },

      "next": "ai_bill_review"
    },

    {
      "step_id": "ai_bill_review",
      "step_name": "AI Reviews Generated Bills",
      "task_type": "ai",
      "description": "AI reviews bills for accuracy and unusual charges",

      "agent": "bill_reviewer_agent",

      "output_schema": {
        "bills_reviewed": "integer",
        "high_value_bills": "array",
        "potential_errors": "array",
        "approval_recommendation": "string"
      },

      "transitions": {
        "if": "potential_errors.length == 0",
        "then": "auto_approve_bills",
        "else": "finance_review"
      }
    },

    {
      "step_id": "auto_approve_bills",
      "step_name": "Auto-Approve Bills",
      "task_type": "system",
      "description": "Auto-approve bills that passed AI review",

      "action": "batch_update",
      "config": {
        "entity": "billing_record",
        "updates": {
          "bill_status": "approved",
          "approved_by": "system_auto_approval"
        }
      },

      "next": "send_bills"
    },

    {
      "step_id": "finance_review",
      "step_name": "Finance Team Review",
      "task_type": "human",
      "description": "Finance team reviews flagged bills",

      "human_task_config": {
        "task_type": "batch_approval",
        "assignee_rule": "role:Finance_Manager",
        "show_data": ["bills_flagged", "ai_analysis", "anomalies"],
        "actions": [
          {"id": "approve_all", "label": "Approve All", "next_state": "send_bills"},
          {"id": "selective_approve", "label": "Approve Selected", "next_state": "partial_approval"},
          {"id": "request_correction", "label": "Request Corrections", "next_state": "bill_correction"}
        ]
      }
    },

    {
      "step_id": "send_bills",
      "step_name": "Send Bills to Customers",
      "task_type": "system",
      "description": "Dispatch bills via email with payment link",

      "action": "send_notifications",
      "config": {
        "notification_type": "billing",
        "template": "monthly_bill_email",
        "include_pdf": true,
        "include_payment_link": true,
        "batch_size": 50
      },

      "next": "schedule_payment_reminders"
    },

    {
      "step_id": "schedule_payment_reminders",
      "step_name": "Schedule Payment Reminders",
      "task_type": "system",
      "description": "Schedule automatic payment reminders",

      "action": "schedule_jobs",
      "config": {
        "jobs": [
          {"reminder_type": "7_days_before", "schedule": "{{due_date - 7 days}}"},
          {"reminder_type": "3_days_before", "schedule": "{{due_date - 3 days}}"},
          {"reminder_type": "1_day_before", "schedule": "{{due_date - 1 day}}"},
          {"reminder_type": "overdue", "schedule": "{{due_date + 1 day}}"}
        ]
      },

      "next": "end"
    }
  ]
}
```

### 3.4 Anomaly Detection Workflow

```json
{
  "workflow_id": "ucr_anomaly_detection_workflow",
  "name": "ucr_anomaly_detection_workflow",
  "display_name": "Real-time Anomaly Detection",
  "description": "Continuous monitoring and anomaly alerting",

  "steps": [
    {
      "step_id": "monitor_meter_readings",
      "step_name": "Monitor Incoming Meter Readings",
      "task_type": "system",
      "description": "Continuous monitoring of IoT meter data",

      "action": "stream_processing",
      "config": {
        "data_source": "iot_meter_stream",
        "processing_interval": "hourly",
        "batch_processing": true
      },

      "next": "ai_anomaly_detection"
    },

    {
      "step_id": "ai_anomaly_detection",
      "step_name": "AI Anomaly Detection",
      "task_type": "ai",
      "description": "AI analyzes consumption patterns for anomalies",

      "agent": "anomaly_detector_agent",
      "tools": [
        "statistical_analyzer",
        "ml_anomaly_model",
        "pattern_matcher",
        "historical_comparator"
      ],
      "prompt_template": "consumption_anomaly_detection",

      "input": {
        "current_readings": "{{recent_meter_readings}}",
        "baseline_consumption": "{{connection.baseline_consumption}}",
        "historical_data": "{{fetch_historical_consumption}}",
        "connection_profile": "{{connection_details}}"
      },

      "output_schema": {
        "anomalies_detected": "array",
        "severity_scores": "array",
        "confidence_scores": "array",
        "root_cause_analysis": "array",
        "recommended_actions": "array"
      },

      "transitions": {
        "if": "anomalies_detected.length > 0",
        "then": "create_anomaly_alerts",
        "else": "end"
      }
    },

    {
      "step_id": "create_anomaly_alerts",
      "step_name": "Create Anomaly Alerts",
      "task_type": "system",
      "description": "Create alert records for detected anomalies",

      "action": "batch_create",
      "config": {
        "entity": "anomaly_alert",
        "data": "{{anomalies_detected}}"
      },

      "next": "classify_severity"
    },

    {
      "step_id": "classify_severity",
      "step_name": "Classify and Route Alerts",
      "task_type": "system",
      "description": "Route alerts based on severity",

      "action": "evaluate_rules",
      "rules_engine": "anomaly_routing_rules",

      "transitions": {
        "critical": "immediate_notification",
        "high": "urgent_notification",
        "medium": "standard_notification",
        "low": "log_for_review"
      }
    },

    {
      "step_id": "immediate_notification",
      "step_name": "Send Immediate Critical Alert",
      "task_type": "system",
      "description": "Immediate notification for critical anomalies",

      "action": "send_notifications",
      "config": {
        "notifications": [
          {
            "template": "critical_anomaly_alert",
            "recipients": ["{{connection.contact_details.primary_contact_email}}", "role:Operations_Manager"],
            "channels": ["email", "sms", "in_app"],
            "priority": "urgent"
          }
        ]
      },

      "next": "create_investigation_task"
    },

    {
      "step_id": "create_investigation_task",
      "step_name": "Create Investigation Task",
      "task_type": "system",
      "description": "Create task for technical team to investigate",

      "action": "create_task",
      "config": {
        "task_type": "anomaly_investigation",
        "assign_to": "role:Technical_Engineer",
        "priority": "high",
        "due_in_hours": 4
      },

      "next": "end"
    }
  ]
}
```

---

## 4. AI Agents & Tools

### 4.1 Feasibility Analyzer Agent

```json
{
  "agent_id": "feasibility_analyzer_agent",
  "agent_name": "UCR Feasibility Analyzer",
  "agent_type": "analysis",
  "description": "Analyzes connection requests for technical and financial feasibility",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "temperature": 0.2
  },

  "system_prompt": "You are a utility infrastructure expert. You analyze connection requests to determine technical feasibility, capacity availability, cost estimates, and installation timelines. You consider existing infrastructure, load capacity, geographical constraints, and historical data.",

  "available_tools": [
    "capacity_checker",
    "infrastructure_mapper",
    "cost_estimator",
    "similar_requests_analyzer",
    "load_calculator"
  ],

  "output_schema": {
    "is_feasible": "boolean",
    "capacity_available": "boolean",
    "infrastructure_adequate": "boolean",
    "estimated_cost": "number",
    "estimated_installation_days": "integer",
    "technical_requirements": "array",
    "risk_factors": "array",
    "recommendation": "string"
  }
}
```

### 4.2 Anomaly Detector Agent

```json
{
  "agent_id": "anomaly_detector_agent",
  "agent_name": "Consumption Anomaly Detector",
  "agent_type": "monitoring",
  "description": "Real-time consumption anomaly detection using statistical and ML methods",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4",
    "temperature": 0.1
  },

  "system_prompt": "You are an expert in utility consumption pattern analysis. You detect anomalies in consumption data, identify root causes, assess severity, and recommend actions. You use statistical methods, machine learning, and domain expertise.",

  "available_tools": [
    "statistical_analyzer",
    "ml_anomaly_model",
    "pattern_matcher",
    "historical_comparator",
    "weather_correlator",
    "similar_incidents_finder"
  ],

  "reasoning_mode": "chain_of_thought",

  "output_schema": {
    "anomalies_detected": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "anomaly_type": "string",
          "severity": "string",
          "confidence": "number",
          "deviation_percentage": "number",
          "time_window": "object",
          "possible_causes": "array",
          "recommended_actions": "array"
        }
      }
    }
  }
}
```

### 4.3 Billing Calculator Agent

```json
{
  "agent_id": "billing_calculator_agent",
  "agent_name": "Smart Billing Calculator",
  "agent_type": "calculation",
  "description": "Calculates bills with tariff application and validates charges",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4",
    "temperature": 0
  },

  "system_prompt": "You are a billing calculation expert. You apply complex tariff structures (flat, slab-based, time-of-day), calculate taxes, apply penalties, and validate bill accuracy.",

  "available_tools": [
    "tariff_calculator",
    "tax_calculator",
    "slab_calculator",
    "penalty_calculator",
    "bill_validator"
  ],

  "output_schema": {
    "consumption_charge": "number",
    "fixed_charge": "number",
    "tax_amount": "number",
    "total_amount": "number",
    "tariff_breakdown": "object",
    "validation_status": "string"
  }
}
```

### 4.4 Consumption Forecast Agent

```json
{
  "agent_id": "consumption_forecast_agent",
  "agent_name": "Consumption Forecaster",
  "agent_type": "forecasting",
  "description": "Predicts future consumption based on patterns and external factors",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "temperature": 0.3
  },

  "system_prompt": "You are a consumption forecasting expert. You predict future utility consumption based on historical patterns, seasonal trends, business operations, weather, and other factors.",

  "available_tools": [
    "time_series_forecaster",
    "seasonal_trend_analyzer",
    "weather_impact_analyzer",
    "business_activity_correlator"
  ],

  "output_schema": {
    "forecast_next_month": "number",
    "forecast_next_quarter": "number",
    "confidence_interval": "array",
    "key_influencing_factors": "array",
    "predicted_anomalies": "array"
  }
}
```

### 4.5 Tool Definitions

```json
{
  "tools": [
    {
      "tool_id": "capacity_checker",
      "tool_name": "Infrastructure Capacity Checker",
      "description": "Checks available capacity at requested location",
      "input_schema": {
        "service_type": "string",
        "location": "object",
        "requested_load": "number"
      },
      "output_schema": {
        "capacity_available": "boolean",
        "current_load": "number",
        "total_capacity": "number",
        "available_capacity": "number",
        "utilization_percentage": "number"
      },
      "implementation": "playbook_engine.tools.ucr.capacity_checker"
    },

    {
      "tool_id": "ml_anomaly_model",
      "tool_name": "Machine Learning Anomaly Detector",
      "description": "ML model trained on consumption patterns to detect anomalies",
      "input_schema": {
        "current_reading": "number",
        "historical_readings": "array",
        "baseline_stats": "object",
        "context": "object"
      },
      "output_schema": {
        "is_anomaly": "boolean",
        "anomaly_score": "number",
        "confidence": "number",
        "anomaly_type": "string"
      },
      "implementation": "playbook_engine.tools.ucr.ml_anomaly_detector",
      "model_path": "models/consumption_anomaly_v1.pkl"
    },

    {
      "tool_id": "tariff_calculator",
      "tool_name": "Tariff Calculator",
      "description": "Calculates charges based on tariff structure",
      "input_schema": {
        "consumption": "number",
        "tariff_plan": "object",
        "billing_period": "object"
      },
      "output_schema": {
        "consumption_charge": "number",
        "slab_breakdown": "array",
        "effective_rate": "number"
      },
      "implementation": "playbook_engine.tools.ucr.tariff_calculator"
    },

    {
      "tool_id": "weather_correlator",
      "tool_name": "Weather Correlation Analyzer",
      "description": "Correlates consumption with weather data",
      "input_schema": {
        "location": "object",
        "time_period": "object",
        "consumption_data": "array"
      },
      "output_schema": {
        "correlation_score": "number",
        "weather_impact_percentage": "number",
        "temperature_correlation": "number"
      },
      "implementation": "playbook_engine.tools.ucr.weather_correlator",
      "external_api": "weather_api"
    },

    {
      "tool_id": "cost_estimator",
      "tool_name": "Installation Cost Estimator",
      "description": "Estimates installation cost based on requirements",
      "input_schema": {
        "service_type": "string",
        "load_requirement": "number",
        "location": "object",
        "distance_from_source": "number"
      },
      "output_schema": {
        "material_cost": "number",
        "labor_cost": "number",
        "total_cost": "number",
        "cost_breakdown": "array"
      },
      "implementation": "playbook_engine.tools.ucr.cost_estimator"
    }
  ]
}
```

---

## 5. Rules Engine Configuration

### 5.1 Approval Routing Rules

```json
{
  "rule_set_id": "ucr_approval_routing_rules",
  "name": "UCR Approval Routing Rules",

  "rules": [
    {
      "rule_id": "auto_approve_standard",
      "name": "Auto-Approve Standard Requests",
      "priority": 1,
      "conditions": [
        {"field": "request_type", "operator": "==", "value": "new_connection"},
        {"field": "connection_details.power.load_kw", "operator": "<=", "value": 10},
        {"field": "feasibility_assessment.is_feasible", "operator": "==", "value": true},
        {"field": "feasibility_assessment.estimated_cost", "operator": "<=", "value": 50000}
      ],
      "actions": [
        {"type": "auto_approve"},
        {"type": "skip_approval_chain"}
      ]
    },

    {
      "rule_id": "manager_approval_medium",
      "name": "Manager Approval for Medium Requests",
      "priority": 2,
      "conditions": [
        {"field": "connection_details.power.load_kw", "operator": ">", "value": 10},
        {"field": "connection_details.power.load_kw", "operator": "<=", "value": 50}
      ],
      "actions": [
        {
          "type": "set_approval_chain",
          "chain": [
            {"step": "manager_approval", "role": "Operations_Manager"}
          ]
        }
      ]
    },

    {
      "rule_id": "gm_approval_high",
      "name": "GM Approval for High Load",
      "priority": 3,
      "conditions": [
        {"field": "connection_details.power.load_kw", "operator": ">", "value": 50}
      ],
      "actions": [
        {
          "type": "set_approval_chain",
          "chain": [
            {"step": "manager_approval", "role": "Operations_Manager"},
            {"step": "gm_approval", "role": "General_Manager"}
          ]
        }
      ]
    },

    {
      "rule_id": "temporary_requires_security",
      "name": "Temporary Connections Require Security Deposit",
      "priority": 5,
      "conditions": [
        {"field": "request_type", "operator": "==", "value": "temporary_connection"}
      ],
      "actions": [
        {"type": "require_security_deposit"},
        {"type": "add_approval_condition", "condition": "Security deposit paid"}
      ]
    }
  ]
}
```

### 5.2 Anomaly Detection Rules

```json
{
  "rule_set_id": "anomaly_detection_rules",
  "name": "Anomaly Detection & Alert Rules",

  "rules": [
    {
      "rule_id": "sudden_spike_threshold",
      "name": "Sudden Consumption Spike",
      "rule_type": "threshold",
      "conditions": [
        {
          "metric": "consumption_vs_baseline",
          "operator": ">",
          "value": 150,
          "unit": "percentage"
        }
      ],
      "actions": [
        {"type": "create_anomaly", "severity": "high"},
        {"type": "notify_immediate"}
      ]
    },

    {
      "rule_id": "zero_consumption_alert",
      "name": "Zero Consumption Alert",
      "rule_type": "pattern",
      "conditions": [
        {
          "pattern": "consecutive_zero_readings",
          "duration_hours": 24
        }
      ],
      "actions": [
        {"type": "create_anomaly", "severity": "medium", "type": "zero_consumption"},
        {"type": "create_task", "task_type": "meter_check"}
      ]
    },

    {
      "rule_id": "continuous_consumption",
      "name": "Continuous High Consumption",
      "rule_type": "pattern",
      "conditions": [
        {
          "pattern": "flat_high_consumption",
          "duration_hours": 48,
          "threshold_percentile": 90
        }
      ],
      "actions": [
        {"type": "create_anomaly", "severity": "medium", "type": "continuous_consumption"},
        {"type": "notify_customer"}
      ]
    },

    {
      "rule_id": "weekend_anomaly",
      "name": "Unusual Weekend Consumption",
      "rule_type": "contextual",
      "conditions": [
        {"field": "day_of_week", "operator": "IN", "value": ["Saturday", "Sunday"]},
        {"metric": "consumption_vs_weekday_avg", "operator": ">", "value": 120, "unit": "percentage"}
      ],
      "actions": [
        {"type": "create_anomaly", "severity": "low", "type": "unusual_pattern"}
      ]
    }
  ]
}
```

### 5.3 Billing Validation Rules

```json
{
  "rule_set_id": "billing_validation_rules",
  "name": "Billing Validation Rules",

  "rules": [
    {
      "rule_id": "high_bill_threshold",
      "name": "High Bill Amount Review",
      "conditions": [
        {"field": "charges.total_amount", "operator": ">", "value": 100000}
      ],
      "actions": [
        {"type": "flag_for_review"},
        {"type": "require_manager_approval"}
      ]
    },

    {
      "rule_id": "consumption_variance",
      "name": "High Consumption Variance",
      "conditions": [
        {
          "metric": "consumption_vs_last_month",
          "operator": ">",
          "value": 50,
          "unit": "percentage"
        }
      ],
      "actions": [
        {"type": "flag_for_review"},
        {"type": "add_note", "note": "Consumption increased by {{variance}}% from last month"}
      ]
    },

    {
      "rule_id": "estimated_reading_flag",
      "name": "Flag Estimated Readings",
      "conditions": [
        {"field": "meter_readings.reading_type", "operator": "==", "value": "estimated"}
      ],
      "actions": [
        {"type": "add_note", "note": "Bill based on estimated reading"}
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
      "trigger_id": "monthly_billing_trigger",
      "trigger_name": "Monthly Billing Cycle Trigger",
      "trigger_type": "time_based",
      "workflow_id": "ucr_monthly_billing_workflow",

      "config": {
        "schedule": "0 0 * * *",
        "timezone": "Asia/Kolkata",
        "description": "Runs daily, checks for connections due for billing"
      }
    },

    {
      "trigger_id": "hourly_anomaly_detection",
      "trigger_name": "Hourly Anomaly Detection",
      "trigger_type": "time_based",
      "workflow_id": "ucr_anomaly_detection_workflow",

      "config": {
        "schedule": "0 * * * *",
        "description": "Runs every hour to detect anomalies"
      }
    },

    {
      "trigger_id": "meter_reading_received",
      "trigger_name": "New Meter Reading Received",
      "trigger_type": "event_based",
      "workflow_id": "ucr_anomaly_detection_workflow",

      "config": {
        "event": "entity.created",
        "entity_type": "meter_reading",
        "condition": "reading_source == 'iot_device'"
      }
    },

    {
      "trigger_id": "payment_due_reminder",
      "trigger_name": "Payment Due Reminder",
      "trigger_type": "time_based",
      "workflow_id": "payment_reminder_workflow",

      "config": {
        "schedule": "0 9 * * *",
        "check_condition": "billing_record.due_date - CURRENT_DATE <= 3 AND billing_record.bill_status != 'paid'"
      }
    },

    {
      "trigger_id": "critical_anomaly_detected",
      "trigger_name": "Critical Anomaly Detected",
      "trigger_type": "event_based",
      "workflow_id": "ucr_anomaly_detection_workflow",

      "config": {
        "event": "entity.created",
        "entity_type": "anomaly_alert",
        "condition": "severity == 'critical'"
      }
    },

    {
      "trigger_id": "installation_overdue",
      "trigger_name": "Installation SLA Overdue",
      "trigger_type": "time_based",
      "workflow_id": "escalation_workflow",

      "config": {
        "schedule": "0 */6 * * *",
        "check_condition": "installation_details.scheduled_date < CURRENT_DATE AND installation_details.completion_status != 'completed'"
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
      "notification_id": "ucr_approved_email",
      "notification_name": "Connection Request Approved",
      "notification_type": "email",

      "template": {
        "subject": "Connection Request {{request.request_number}} Approved",
        "body_template": "ucr_approved_email.html",
        "variables": [
          "request",
          "approval_details",
          "installation_timeline",
          "cost_estimate"
        ]
      },

      "recipient_config": {
        "to": ["{{request.submitted_by.email}}"],
        "cc": ["{{request.requester.business_email}}"],
        "from": "utilities@airport.com"
      }
    },

    {
      "notification_id": "installation_scheduled",
      "notification_name": "Installation Scheduled Notification",
      "notification_type": "multi_channel",

      "template": {
        "subject": "Utility Connection Installation Scheduled for {{installation_details.scheduled_date}}",
        "body_template": "installation_scheduled.html",
        "sms_template": "Your utility installation is scheduled for {{installation_details.scheduled_date}}. Our technician will arrive between {{time_window}}. Contact: {{technician_phone}}",
        "variables": [
          "request",
          "installation_details",
          "technician_details",
          "preparation_checklist"
        ]
      },

      "recipient_config": {
        "to": ["{{request.submitted_by.email}}"],
        "sms_to": ["{{request.requester.primary_contact_phone}}"],
        "channels": ["email", "sms"]
      }
    },

    {
      "notification_id": "connection_activated",
      "notification_name": "Connection Activated",
      "notification_type": "email",

      "template": {
        "subject": "Your Utility Connection {{connection.connection_number}} is Now Active",
        "body_template": "connection_activated.html",
        "variables": [
          "connection",
          "meter_details",
          "tariff_plan",
          "billing_info",
          "customer_portal_link"
        ]
      },

      "recipient_config": {
        "to": ["{{connection.contact_details.primary_contact_email}}"],
        "cc": ["{{connection.contact_details.billing_email}}"]
      }
    },

    {
      "notification_id": "monthly_bill_email",
      "notification_name": "Monthly Utility Bill",
      "notification_type": "email",

      "template": {
        "subject": "Your {{billing_period.month}}/{{billing_period.year}} Utility Bill - {{charges.total_amount}} {{currency}}",
        "body_template": "monthly_bill.html",
        "variables": [
          "billing_record",
          "connection",
          "consumption_chart",
          "payment_link",
          "due_date"
        ],
        "attachments": [
          {
            "type": "generated_pdf",
            "template": "bill_pdf_template",
            "filename": "Bill_{{bill_number}}.pdf"
          }
        ]
      },

      "recipient_config": {
        "to": ["{{connection.contact_details.billing_email}}"],
        "from": "billing@airport.com"
      }
    },

    {
      "notification_id": "critical_anomaly_alert",
      "notification_name": "Critical Consumption Anomaly Alert",
      "notification_type": "multi_channel",

      "template": {
        "subject": "URGENT: Critical Consumption Anomaly Detected - {{connection.connection_number}}",
        "body_template": "critical_anomaly_alert.html",
        "sms_template": "ALERT: Unusual consumption detected on {{connection.connection_number}}. Current: {{anomaly.metric_details.current_value}}, Expected: {{anomaly.metric_details.expected_value}}. Please check immediately.",
        "variables": [
          "anomaly",
          "connection",
          "meter",
          "ai_analysis",
          "recommended_actions"
        ]
      },

      "recipient_config": {
        "to": ["{{connection.contact_details.primary_contact_email}}", "operations@airport.com"],
        "sms_to": ["{{connection.contact_details.primary_contact_phone}}"],
        "channels": ["email", "sms", "in_app"],
        "priority": "urgent"
      }
    },

    {
      "notification_id": "payment_reminder",
      "notification_name": "Payment Due Reminder",
      "notification_type": "multi_channel",

      "template": {
        "subject": "Reminder: Payment Due in {{days_remaining}} Days - Bill {{bill_number}}",
        "body_template": "payment_reminder.html",
        "sms_template": "Bill {{bill_number}} of Rs.{{total_amount}} is due on {{due_date}}. Pay now: {{payment_link}}",
        "variables": [
          "billing_record",
          "days_remaining",
          "payment_link"
        ]
      },

      "recipient_config": {
        "to": ["{{connection.contact_details.billing_email}}"],
        "sms_to": ["{{connection.contact_details.primary_contact_phone}}"],
        "channels": ["email", "sms"]
      }
    },

    {
      "notification_id": "payment_overdue",
      "notification_name": "Payment Overdue Notice",
      "notification_type": "multi_channel",

      "template": {
        "subject": "OVERDUE: Bill {{bill_number}} Payment Required - Late Fees Applied",
        "body_template": "payment_overdue.html",
        "variables": [
          "billing_record",
          "overdue_days",
          "late_payment_penalty",
          "disconnection_warning"
        ]
      },

      "recipient_config": {
        "to": ["{{connection.contact_details.billing_email}}"],
        "sms_to": ["{{connection.contact_details.primary_contact_phone}}"],
        "channels": ["email", "sms"],
        "priority": "high"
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
      "metric_id": "total_active_connections",
      "metric_name": "Total Active Connections",
      "metric_type": "count",
      "entity_type": "service_connection",

      "aggregation_config": {
        "filter": {"connection_status": "active"},
        "groupBy": "service_type"
      },

      "display_config": {
        "chart_type": "number_cards",
        "breakdown": ["power", "water"],
        "colors": {"power": "#FFB800", "water": "#0099FF"},
        "icons": {"power": "bolt", "water": "droplet"}
      }
    },

    {
      "metric_id": "pending_requests",
      "metric_name": "Pending Connection Requests",
      "metric_type": "count",
      "entity_type": "connection_request",

      "aggregation_config": {
        "filter": {
          "status": {"$in": ["submitted", "under_review", "feasibility_check", "approved", "installation_scheduled"]}
        },
        "groupBy": "status"
      },

      "display_config": {
        "chart_type": "bar_chart",
        "orientation": "horizontal",
        "color": "orange"
      }
    },

    {
      "metric_id": "total_consumption_month",
      "metric_name": "Total Consumption (Current Month)",
      "metric_type": "sum",
      "entity_type": "meter_reading",

      "aggregation_config": {
        "field": "consumption_since_last",
        "filter": {
          "reading_timestamp": {"$gte": "FIRST_DAY_OF_MONTH"}
        },
        "groupBy": "service_type"
      },

      "display_config": {
        "chart_type": "number_card",
        "format": "number",
        "suffix": "units",
        "comparison_period": "last_month",
        "show_trend": true
      }
    },

    {
      "metric_id": "revenue_current_month",
      "metric_name": "Revenue (Current Month)",
      "metric_type": "sum",
      "entity_type": "billing_record",

      "aggregation_config": {
        "field": "charges.total_amount",
        "filter": {
          "billing_period.month": "{{current_month}}",
          "billing_period.year": "{{current_year}}",
          "bill_status": {"$in": ["generated", "sent", "paid"]}
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "format": "currency",
        "color": "green",
        "comparison_period": "last_month"
      }
    },

    {
      "metric_id": "payment_collection_rate",
      "metric_name": "Payment Collection Rate",
      "metric_type": "percentage",
      "entity_type": "billing_record",

      "aggregation_config": {
        "numerator_filter": {"bill_status": "paid"},
        "denominator_filter": {"bill_status": {"$in": ["sent", "paid", "overdue"]}},
        "time_window": "last_90_days"
      },

      "display_config": {
        "chart_type": "gauge",
        "target": 95,
        "color_ranges": [
          {"min": 0, "max": 70, "color": "red"},
          {"min": 70, "max": 90, "color": "yellow"},
          {"min": 90, "max": 100, "color": "green"}
        ]
      }
    },

    {
      "metric_id": "active_anomalies",
      "metric_name": "Active Anomaly Alerts",
      "metric_type": "count",
      "entity_type": "anomaly_alert",

      "aggregation_config": {
        "filter": {
          "alert_status": {"$in": ["open", "investigating"]}
        },
        "groupBy": "severity"
      },

      "display_config": {
        "chart_type": "stacked_bar",
        "colors": {
          "critical": "red",
          "high": "orange",
          "medium": "yellow",
          "low": "blue"
        }
      }
    },

    {
      "metric_id": "consumption_trend",
      "metric_name": "Consumption Trend (Last 12 Months)",
      "metric_type": "time_series",
      "entity_type": "billing_record",

      "aggregation_config": {
        "field": "consumption",
        "time_window": "last_12_months",
        "groupBy": ["month", "service_type"],
        "aggregation": "sum"
      },

      "display_config": {
        "chart_type": "line_chart",
        "x_axis": "month",
        "y_axis": "consumption",
        "series": ["power", "water"],
        "show_moving_average": true
      }
    },

    {
      "metric_id": "top_consumers",
      "metric_name": "Top 10 Consumers",
      "metric_type": "ranked",
      "entity_type": "billing_record",

      "aggregation_config": {
        "field": "consumption",
        "aggregation": "sum",
        "groupBy": "customer_id",
        "time_window": "current_month",
        "limit": 10,
        "order": "desc"
      },

      "display_config": {
        "chart_type": "bar_chart",
        "orientation": "horizontal",
        "show_values": true
      }
    },

    {
      "metric_id": "installation_sla_compliance",
      "metric_name": "Installation SLA Compliance",
      "metric_type": "percentage",
      "entity_type": "connection_request",

      "aggregation_config": {
        "numerator_filter": {
          "status": "active",
          "installation_details.actual_end_time": {"$lte": "installation_details.scheduled_date + 7 days"}
        },
        "denominator_filter": {
          "status": "active"
        },
        "time_window": "last_90_days"
      },

      "display_config": {
        "chart_type": "gauge",
        "target": 90,
        "suffix": "%"
      }
    },

    {
      "metric_id": "anomaly_resolution_time",
      "metric_name": "Average Anomaly Resolution Time",
      "metric_type": "avg",
      "entity_type": "anomaly_alert",

      "aggregation_config": {
        "field": "EXTRACT(EPOCH FROM (resolution_details.resolved_at - detection_timestamp))/3600",
        "filter": {
          "alert_status": "resolved"
        },
        "time_window": "last_30_days"
      },

      "display_config": {
        "chart_type": "number_card",
        "format": "decimal",
        "suffix": "hours",
        "color": "purple"
      }
    },

    {
      "metric_id": "meter_health",
      "metric_name": "Meter Health Status",
      "metric_type": "count",
      "entity_type": "meter",

      "aggregation_config": {
        "groupBy": "meter_status"
      },

      "display_config": {
        "chart_type": "donut_chart",
        "colors": {
          "active": "green",
          "faulty": "red",
          "under_maintenance": "orange",
          "retired": "gray"
        }
      }
    },

    {
      "metric_id": "bills_pending_approval",
      "metric_name": "Bills Pending Approval",
      "metric_type": "count",
      "entity_type": "billing_record",

      "aggregation_config": {
        "filter": {
          "bill_status": "generated",
          "generation_type": "automatic"
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "color": "orange",
        "icon": "document-check"
      }
    }
  ]
}
```

### 7.2 Dashboard Layout

```json
{
  "dashboard_id": "ucr_main_dashboard",
  "dashboard_name": "UCR Management Dashboard",

  "layout": {
    "sections": [
      {
        "title": "Overview",
        "widgets": [
          {
            "metric": "total_active_connections",
            "size": "medium",
            "position": {"row": 1, "col": 1, "span": 2}
          },
          {
            "metric": "pending_requests",
            "size": "small",
            "position": {"row": 1, "col": 3}
          },
          {
            "metric": "active_anomalies",
            "size": "small",
            "position": {"row": 1, "col": 4}
          }
        ]
      },
      {
        "title": "Consumption & Revenue",
        "widgets": [
          {
            "metric": "total_consumption_month",
            "size": "small",
            "position": {"row": 2, "col": 1}
          },
          {
            "metric": "revenue_current_month",
            "size": "small",
            "position": {"row": 2, "col": 2}
          },
          {
            "metric": "consumption_trend",
            "size": "large",
            "position": {"row": 2, "col": 3, "span": 2}
          }
        ]
      },
      {
        "title": "Performance Metrics",
        "widgets": [
          {
            "metric": "payment_collection_rate",
            "size": "small",
            "position": {"row": 3, "col": 1}
          },
          {
            "metric": "installation_sla_compliance",
            "size": "small",
            "position": {"row": 3, "col": 2}
          },
          {
            "metric": "anomaly_resolution_time",
            "size": "small",
            "position": {"row": 3, "col": 3}
          },
          {
            "metric": "meter_health",
            "size": "small",
            "position": {"row": 3, "col": 4}
          }
        ]
      },
      {
        "title": "Top Consumers",
        "widgets": [
          {
            "metric": "top_consumers",
            "size": "large",
            "position": {"row": 4, "col": 1, "span": 2}
          }
        ]
      }
    ],

    "filters": [
      {
        "field": "service_type",
        "type": "dropdown",
        "options": ["all", "power", "water"],
        "default": "all"
      },
      {
        "field": "terminal",
        "type": "multiselect",
        "options": ["T1", "T2", "T3", "Cargo", "Maintenance"],
        "default": "all"
      },
      {
        "field": "date_range",
        "type": "date_range",
        "default": "last_30_days"
      }
    ],

    "refresh_interval": 300
  }
}
```

---

## 8. Integration Points

### 8.1 IoT Platform Integration

```json
{
  "integration_id": "iot_meter_integration",
  "integration_type": "iot_platform",
  "provider": "custom_iot",
  "description": "Integration with IoT platform for real-time meter readings",

  "config": {
    "mqtt_broker": "mqtt://iot.airport.com:1883",
    "topics": {
      "meter_readings": "meters/+/readings",
      "meter_status": "meters/+/status",
      "commands": "meters/+/commands"
    },
    "data_format": "json",
    "authentication": {
      "type": "token",
      "credentials_ref": "vault://iot_platform_token"
    }
  },

  "data_mapping": {
    "incoming": {
      "meter_id": "device_id",
      "reading_value": "current_reading",
      "reading_timestamp": "timestamp",
      "battery_level": "metadata.battery",
      "signal_strength": "metadata.rssi"
    }
  },

  "workflow_hooks": [
    {
      "event": "meter_reading_received",
      "action": "create_meter_reading",
      "trigger_workflow": "ucr_anomaly_detection_workflow"
    },
    {
      "event": "meter_offline",
      "action": "create_alert",
      "severity": "medium"
    }
  ]
}
```

### 8.2 Payment Gateway Integration

```json
{
  "integration_id": "payment_gateway",
  "integration_type": "payment",
  "provider": "razorpay",
  "description": "Integration for online bill payments",

  "config": {
    "api_endpoint": "https://api.razorpay.com/v1",
    "webhook_url": "https://api.airport.com/webhooks/payment",
    "supported_methods": ["credit_card", "debit_card", "upi", "net_banking"],
    "authentication": {
      "type": "api_key",
      "credentials_ref": "vault://razorpay_api_key"
    }
  },

  "workflow_hooks": [
    {
      "event": "payment_success",
      "action": "update_bill_status",
      "trigger_workflow": "payment_confirmation_workflow"
    },
    {
      "event": "payment_failed",
      "action": "notify_customer"
    }
  ]
}
```

### 8.3 GIS/Mapping Integration

```json
{
  "integration_id": "gis_mapping",
  "integration_type": "gis",
  "provider": "mapbox",
  "description": "GIS integration for infrastructure mapping and visualization",

  "config": {
    "api_endpoint": "https://api.mapbox.com/v4",
    "layers": {
      "infrastructure": "airport-infrastructure",
      "meters": "meter-locations",
      "service_areas": "service-coverage"
    },
    "features": ["geocoding", "routing", "heatmaps"]
  }
}
```

---

## 9. Summary: UCR Playbook Benefits

### **Key Features**

✅ **End-to-End Digitization**
- Digital request submission
- Automated approvals
- Field operations management
- Automated billing

✅ **AI-Powered Intelligence**
- Feasibility analysis
- Anomaly detection
- Consumption forecasting
- Smart billing validation

✅ **Real-Time Operations**
- IoT meter integration
- Live consumption monitoring
- Instant anomaly alerts
- Real-time dashboards

✅ **Automated Billing**
- Monthly auto-billing
- Tariff calculations
- Tax computation
- Payment tracking

✅ **Anomaly Detection**
- Hourly monitoring
- ML-based detection
- Multi-severity alerts
- Root cause analysis

✅ **Field Operations**
- Installation scheduling
- Mobile app for technicians
- Photo documentation
- SLA tracking

✅ **Multi-Channel Notifications**
- Email, SMS, In-app
- Critical alerts
- Payment reminders
- Billing notifications

---

## 10. Comparison: CapEx vs UCR Playbooks

| Aspect | CapEx Playbook | UCR Playbook |
|--------|----------------|--------------|
| **Nature** | One-time approvals | Recurring operations |
| **Data Type** | Transactional | Time-series + Transactional |
| **AI Usage** | Proposal analysis | Anomaly detection, forecasting |
| **Workflows** | Linear approval chain | Cyclical (billing, monitoring) |
| **External Integration** | AOP budget system | IoT, Payment gateway, GIS |
| **Automation** | Approval routing | Billing, monitoring, alerts |
| **Field Operations** | No | Yes (installation, maintenance) |
| **Monitoring** | Status tracking | Real-time consumption |
| **Notifications** | Approval-based | Event-based + scheduled |
| **SLA Tracking** | Approval timelines | Installation, resolution times |

### **What This Validates**

✅ **Playbook architecture handles diverse use cases** (one-time vs recurring)

✅ **AI agents are versatile** (analysis vs detection vs forecasting)

✅ **Workflow engine supports** linear + cyclical patterns

✅ **IoT integration** is seamless

✅ **Time-series data** is well-supported

✅ **Real-time vs batch processing** both work

---

## Next Steps

1. Review UCR playbook design
2. Compare with CapEx to validate architecture flexibility
3. Identify common components for reuse
4. Discuss other use cases (8 more remaining)
5. Start implementation planning

---

**Ready for the next use case or deep dive into implementation?** 🚀
