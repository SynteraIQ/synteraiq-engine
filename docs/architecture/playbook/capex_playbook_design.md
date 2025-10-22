# CapEx Playbook Design

## Overview
This document describes how the existing CapEx (Capital Expenditure) functionality will be reimagined as a **Playbook** in the new Playbook Builder architecture.

**Current CapEx Features:**
- Proposal creation and management
- Multi-level approval workflows
- AOP (Annual Operating Plan) integration
- Attachment handling
- Search and filtering
- Dashboard and analytics
- Approval history tracking

**Playbook Approach:**
All of these features will be configuration-driven, allowing easy customization of workflows, approval rules, and business logic without code changes.

---

## 1. Playbook Definition

```json
{
  "playbook_id": "capex_management",
  "name": "capex_management",
  "display_name": "Capital Expenditure Management",
  "description": "Comprehensive CapEx proposal lifecycle management with intelligent approval routing, budget tracking, and AOP integration",
  "category": "finance",
  "version": "2.0.0",
  "icon": "currency-dollar",
  "status": "active",

  "config": {
    "enable_aop_integration": true,
    "enable_multi_currency": true,
    "enable_ai_assistance": true,
    "default_fiscal_year": 2024,
    "approval_timeout_hours": 48,
    "auto_escalation_enabled": true
  },

  "rbac_integration": {
    "enforce_workspace_isolation": true,
    "enforce_department_scoping": true,
    "custom_permissions": [
      "capex.proposal.create",
      "capex.proposal.read",
      "capex.proposal.update",
      "capex.proposal.delete",
      "capex.proposal.submit",
      "capex.proposal.approve",
      "capex.proposal.reject",
      "capex.dashboard.view"
    ]
  }
}
```

---

## 2. Entity Definitions

### 2.1 Proposal Entity

```json
{
  "entity_id": "capex_proposal",
  "name": "capex_proposal",
  "display_name": "CapEx Proposal",
  "description": "Capital expenditure proposal with full lifecycle tracking",

  "schema": {
    "type": "object",
    "properties": {
      "proposal_no": {
        "type": "string",
        "description": "Auto-generated proposal number",
        "pattern": "^CAP-[0-9]{4}-[0-9]{5}$",
        "auto_generate": true,
        "generator": "capex_proposal_number"
      },
      "title": {
        "type": "string",
        "required": true,
        "min_length": 5,
        "max_length": 255,
        "description": "Brief title of the proposal"
      },
      "description": {
        "type": "string",
        "required": true,
        "min_length": 20,
        "description": "Detailed description and justification"
      },
      "amount": {
        "type": "decimal",
        "required": true,
        "minimum": 0.01,
        "precision": 15,
        "scale": 2,
        "description": "Requested amount"
      },
      "currency": {
        "type": "string",
        "required": true,
        "enum": ["USD", "EUR", "GBP", "INR", "AUD"],
        "default": "USD"
      },
      "amount_in_base_currency": {
        "type": "decimal",
        "description": "Amount converted to account base currency",
        "auto_calculate": true
      },
      "category": {
        "type": "string",
        "required": true,
        "enum": ["budgeted", "unbudgeted"],
        "description": "Whether linked to AOP budget"
      },
      "priority": {
        "type": "string",
        "required": true,
        "enum": ["low", "medium", "high", "critical"],
        "default": "medium"
      },
      "status": {
        "type": "string",
        "enum": ["draft", "submitted", "pending_approval", "approved", "rejected", "on_hold", "cancelled"],
        "default": "draft",
        "description": "Current status of the proposal"
      },
      "fiscal_year": {
        "type": "integer",
        "required": true,
        "minimum": 2020,
        "maximum": 2100
      },
      "department_id": {
        "type": "uuid",
        "required": true,
        "description": "Department requesting the CapEx"
      },
      "aop_project_id": {
        "type": "uuid",
        "nullable": true,
        "description": "Link to AOP project (for budgeted proposals)"
      },
      "expected_roi": {
        "type": "decimal",
        "nullable": true,
        "description": "Expected Return on Investment (%)"
      },
      "payback_period_months": {
        "type": "integer",
        "nullable": true,
        "description": "Expected payback period in months"
      },
      "business_case": {
        "type": "object",
        "properties": {
          "problem_statement": {"type": "string"},
          "proposed_solution": {"type": "string"},
          "expected_benefits": {"type": "array", "items": {"type": "string"}},
          "alternatives_considered": {"type": "array", "items": {"type": "string"}},
          "risks": {"type": "array", "items": {"type": "string"}},
          "mitigation_strategies": {"type": "array", "items": {"type": "string"}}
        }
      },
      "timeline": {
        "type": "object",
        "properties": {
          "start_date": {"type": "date"},
          "completion_date": {"type": "date"},
          "milestones": {
            "type": "array",
            "items": {
              "type": "object",
              "properties": {
                "name": {"type": "string"},
                "date": {"type": "date"},
                "deliverable": {"type": "string"}
              }
            }
          }
        }
      },
      "vendor_information": {
        "type": "object",
        "properties": {
          "vendor_name": {"type": "string"},
          "vendor_contact": {"type": "string"},
          "quote_number": {"type": "string"},
          "quote_date": {"type": "date"},
          "quote_validity": {"type": "date"}
        }
      },
      "submitted_by": {"type": "uuid", "description": "User who submitted"},
      "submitted_at": {"type": "datetime", "nullable": true},
      "approved_by": {"type": "uuid", "nullable": true},
      "approved_at": {"type": "datetime", "nullable": true},
      "approval_notes": {"type": "string", "nullable": true},
      "rejection_reason": {"type": "string", "nullable": true},
      "workflow_run_id": {"type": "uuid", "nullable": true},
      "workflow_state": {"type": "string", "nullable": true},
      "is_locked": {
        "type": "boolean",
        "default": false,
        "description": "Locked when submitted for approval"
      },
      "submission_count": {
        "type": "integer",
        "default": 0,
        "description": "Number of times submitted"
      }
    }
  },

  "ui_schema": {
    "sections": [
      {
        "title": "Basic Information",
        "fields": ["proposal_no", "title", "description", "fiscal_year", "department_id", "priority"]
      },
      {
        "title": "Financial Details",
        "fields": ["amount", "currency", "category", "aop_project_id", "expected_roi", "payback_period_months"]
      },
      {
        "title": "Business Case",
        "fields": ["business_case"],
        "expandable": true
      },
      {
        "title": "Timeline & Milestones",
        "fields": ["timeline"],
        "expandable": true
      },
      {
        "title": "Vendor Information",
        "fields": ["vendor_information"],
        "expandable": true
      }
    ],
    "readonly_when_locked": true,
    "hide_when_draft": ["submitted_by", "submitted_at", "approved_by", "approved_at"]
  },

  "validation_rules": {
    "custom_validations": [
      {
        "rule_name": "budgeted_must_have_aop",
        "condition": "category == 'budgeted'",
        "requires": ["aop_project_id"],
        "error_message": "Budgeted proposals must be linked to an AOP project"
      },
      {
        "rule_name": "high_value_requires_roi",
        "condition": "amount > 50000",
        "requires": ["expected_roi", "payback_period_months"],
        "error_message": "Proposals over $50,000 must include ROI and payback period"
      },
      {
        "rule_name": "completion_after_start",
        "condition": "timeline.completion_date",
        "validation": "timeline.completion_date > timeline.start_date",
        "error_message": "Completion date must be after start date"
      }
    ]
  },

  "has_attachments": true,
  "has_audit_trail": true,
  "has_versioning": true,
  "has_comments": true,
  "has_approval_history": true
}
```

### 2.2 Approval Step Entity

```json
{
  "entity_id": "approval_step",
  "name": "approval_step",
  "display_name": "Approval Step",
  "description": "Individual approval step within workflow",

  "schema": {
    "type": "object",
    "properties": {
      "proposal_id": {"type": "uuid", "required": true},
      "step_sequence": {"type": "integer", "required": true},
      "step_name": {"type": "string", "required": true},
      "required_role": {"type": "string", "required": true},
      "assigned_to": {"type": "uuid", "nullable": true},
      "status": {
        "type": "string",
        "enum": ["pending", "in_progress", "approved", "rejected", "on_hold", "skipped"],
        "default": "pending"
      },
      "action": {
        "type": "string",
        "enum": ["approve", "reject", "hold", "skip", "auto_approve"],
        "nullable": true
      },
      "action_by": {"type": "uuid", "nullable": true},
      "action_at": {"type": "datetime", "nullable": true},
      "action_context": {
        "type": "object",
        "description": "Reason, details, questions for the action"
      },
      "notes": {
        "type": "object",
        "properties": {
          "approval_notes": {"type": "string"},
          "conditions": {"type": "array", "items": {"type": "string"}},
          "private_notes": {"type": "string"},
          "follow_up_actions": {"type": "array", "items": {"type": "string"}}
        }
      },
      "amount_reviewed": {"type": "decimal"},
      "amount_approved": {"type": "decimal", "nullable": true},
      "due_by": {"type": "datetime"},
      "escalated": {"type": "boolean", "default": false},
      "escalated_to": {"type": "uuid", "nullable": true},
      "escalated_at": {"type": "datetime", "nullable": true}
    }
  },

  "has_audit_trail": true
}
```

### 2.3 AOP Project Entity (Reference)

```json
{
  "entity_id": "aop_project",
  "name": "aop_project",
  "display_name": "AOP Project",
  "description": "Annual Operating Plan project for budget allocation",

  "schema": {
    "type": "object",
    "properties": {
      "project_code": {"type": "string", "required": true},
      "project_name": {"type": "string", "required": true},
      "fiscal_year": {"type": "integer", "required": true},
      "department_id": {"type": "uuid", "required": true},
      "total_budget": {"type": "decimal", "required": true},
      "allocated_budget": {"type": "decimal", "default": 0},
      "remaining_budget": {"type": "decimal", "computed": true},
      "status": {
        "type": "string",
        "enum": ["draft", "approved", "active", "closed"],
        "default": "draft"
      }
    }
  },

  "has_audit_trail": true
}
```

---

## 3. Workflow Definitions

### 3.1 Main Proposal Workflow

```json
{
  "workflow_id": "capex_proposal_lifecycle",
  "name": "capex_proposal_lifecycle",
  "display_name": "CapEx Proposal Lifecycle",
  "description": "Complete workflow from creation to approval/rejection",
  "trigger_entity": "capex_proposal",

  "steps": [
    {
      "step_id": "create_draft",
      "step_name": "Create Draft Proposal",
      "task_type": "human",
      "description": "User creates a new CapEx proposal",

      "human_task_config": {
        "task_type": "form",
        "form_entity": "capex_proposal",
        "assignee_rule": "creator",
        "actions": [
          {"id": "save_draft", "label": "Save as Draft", "next_state": "draft"},
          {"id": "submit", "label": "Submit for Approval", "next_state": "validate_submission"}
        ]
      },

      "transitions": {
        "save_draft": "draft_saved",
        "submit": "validate_submission"
      }
    },

    {
      "step_id": "validate_submission",
      "step_name": "Validate Proposal Data",
      "task_type": "system",
      "description": "System validates proposal completeness and business rules",

      "action": "validate",
      "config": {
        "validations": [
          "schema_validation",
          "business_rules_validation",
          "budget_availability_check"
        ]
      },

      "transitions": {
        "if": "validation_passed == true",
        "then": "ai_analysis",
        "else": "validation_failed"
      }
    },

    {
      "step_id": "ai_analysis",
      "step_name": "AI-Powered Proposal Analysis",
      "task_type": "ai",
      "description": "AI agent analyzes proposal for completeness, risks, and recommendations",

      "agent": "capex_analyzer_agent",
      "tools": [
        "document_reader",
        "financial_calculator",
        "vendor_lookup",
        "budget_checker",
        "historical_data_analyzer"
      ],
      "prompt_template": "capex_proposal_analysis",

      "input": {
        "proposal_data": "{{proposal}}",
        "attachments": "{{proposal.attachments}}",
        "aop_data": "{{aop_project}}",
        "department_budget": "{{department.budget}}",
        "historical_proposals": "{{fetch_similar_proposals}}"
      },

      "output_schema": {
        "completeness_score": "number",
        "risk_score": "number",
        "recommendation": "string",
        "missing_information": "array",
        "suggested_improvements": "array",
        "similar_past_proposals": "array",
        "estimated_approval_probability": "number",
        "red_flags": "array"
      },

      "transitions": {
        "if": "completeness_score >= 0.85 AND risk_score <= 0.4",
        "then": "determine_approval_path",
        "else_if": "completeness_score < 0.60",
        "then": "request_revision",
        "else": "manager_review"
      }
    },

    {
      "step_id": "request_revision",
      "step_name": "Request Proposal Revision",
      "task_type": "human",
      "description": "Notify submitter to revise proposal based on AI feedback",

      "human_task_config": {
        "task_type": "revision",
        "assignee": "{{proposal.submitted_by}}",
        "show_ai_feedback": true,
        "actions": [
          {"id": "revise", "label": "Revise & Resubmit", "next_state": "validate_submission"},
          {"id": "withdraw", "label": "Withdraw Proposal", "next_state": "withdrawn"}
        ]
      },

      "sla": {
        "due_in_hours": 72,
        "reminder_after_hours": 48
      }
    },

    {
      "step_id": "manager_review",
      "step_name": "Manager Review of Low-Scoring Proposal",
      "task_type": "human",
      "description": "Department manager reviews proposal flagged by AI",

      "human_task_config": {
        "task_type": "review",
        "assignee_rule": "role:Department_Manager",
        "show_data": [
          "proposal_summary",
          "ai_analysis",
          "risk_assessment",
          "missing_information"
        ],
        "actions": [
          {"id": "approve_proceed", "label": "Proceed Despite Issues", "next_state": "determine_approval_path"},
          {"id": "request_changes", "label": "Request Changes", "next_state": "request_revision"},
          {"id": "reject", "label": "Reject", "next_state": "rejected"}
        ]
      },

      "sla": {
        "due_in_hours": 24,
        "escalate_to": "role:VP"
      }
    },

    {
      "step_id": "determine_approval_path",
      "step_name": "Determine Approval Requirements",
      "task_type": "system",
      "description": "Apply approval threshold rules to determine approval chain",

      "action": "evaluate_rules",
      "rules_engine": "approval_routing_rules",
      "dynamic_routing": true,

      "config": {
        "rule_sets": ["amount_based_approval", "department_rules", "category_rules", "risk_based_routing"],
        "output": "approval_chain"
      },

      "transitions": {
        "next": "{{approval_chain.first_step}}"
      }
    },

    {
      "step_id": "level_1_approval",
      "step_name": "Level 1 Approval (Department Manager)",
      "task_type": "human",
      "description": "Department manager approval",

      "human_task_config": {
        "task_type": "approval",
        "assignee_rule": "role:Department_Manager",
        "fallback_assignee": "role:Assistant_Manager",
        "ui_config": {
          "form_template": "approval_form",
          "display_data": [
            "proposal_summary",
            "ai_analysis",
            "budget_impact",
            "timeline",
            "attachments"
          ],
          "actions": [
            {"id": "approve", "label": "Approve", "next_state": "level_1_approved"},
            {"id": "reject", "label": "Reject", "next_state": "rejected"},
            {"id": "hold", "label": "Put on Hold", "next_state": "on_hold"},
            {"id": "request_meeting", "label": "Request Meeting", "next_state": "meeting_scheduled"}
          ]
        },
        "approval_options": {
          "can_approve_partial_amount": false,
          "can_add_conditions": true,
          "require_notes": true
        }
      },

      "sla": {
        "due_in_hours": 48,
        "reminder_after_hours": 24,
        "escalate_to": "role:VP",
        "escalate_after_hours": 72
      },

      "transitions": {
        "approve": "check_if_more_approvals_needed",
        "reject": "rejected",
        "hold": "on_hold",
        "request_meeting": "meeting_scheduled"
      }
    },

    {
      "step_id": "check_if_more_approvals_needed",
      "step_name": "Check Approval Chain Progress",
      "task_type": "system",
      "description": "Check if more approval levels are required",

      "action": "evaluate_condition",
      "config": {
        "check": "approval_chain.has_more_steps"
      },

      "transitions": {
        "if": "approval_chain.has_more_steps == true",
        "then": "{{approval_chain.next_step}}",
        "else": "fully_approved"
      }
    },

    {
      "step_id": "level_2_approval",
      "step_name": "Level 2 Approval (Finance Manager)",
      "task_type": "human",
      "description": "Finance manager approval for medium-value proposals",

      "human_task_config": {
        "task_type": "approval",
        "assignee_rule": "role:Finance_Manager",
        "show_previous_approvals": true,
        "actions": [
          {"id": "approve", "label": "Approve", "next_state": "check_if_more_approvals_needed"},
          {"id": "reject", "label": "Reject", "next_state": "rejected"},
          {"id": "hold", "label": "Hold", "next_state": "on_hold"}
        ]
      },

      "sla": {
        "due_in_hours": 48,
        "escalate_to": "role:VP_Finance",
        "escalate_after_hours": 72
      }
    },

    {
      "step_id": "level_3_approval",
      "step_name": "Level 3 Approval (CFO)",
      "task_type": "human",
      "description": "CFO approval for high-value proposals",

      "human_task_config": {
        "task_type": "approval",
        "assignee_rule": "role:CFO",
        "show_previous_approvals": true,
        "show_full_history": true,
        "actions": [
          {"id": "approve", "label": "Approve", "next_state": "check_if_more_approvals_needed"},
          {"id": "approve_with_conditions", "label": "Approve with Conditions", "next_state": "conditionally_approved"},
          {"id": "reject", "label": "Reject", "next_state": "rejected"}
        ]
      },

      "sla": {
        "due_in_hours": 72,
        "escalate_to": "role:CEO",
        "escalate_after_hours": 120
      }
    },

    {
      "step_id": "level_4_approval",
      "step_name": "Level 4 Approval (CEO)",
      "task_type": "human",
      "description": "CEO approval for critical/very high-value proposals",

      "human_task_config": {
        "task_type": "approval",
        "assignee_rule": "role:CEO",
        "show_previous_approvals": true,
        "show_full_history": true,
        "require_executive_summary": true,
        "actions": [
          {"id": "approve", "label": "Approve", "next_state": "fully_approved"},
          {"id": "reject", "label": "Reject", "next_state": "rejected"},
          {"id": "defer_to_board", "label": "Escalate to Board", "next_state": "board_review"}
        ]
      },

      "sla": {
        "due_in_hours": 96
      }
    },

    {
      "step_id": "fully_approved",
      "step_name": "Proposal Fully Approved",
      "task_type": "system",
      "description": "All approvals obtained, update proposal status and notify",

      "action": "execute_workflow",
      "config": {
        "actions": [
          {
            "type": "update_entity",
            "entity": "capex_proposal",
            "updates": {
              "status": "approved",
              "approved_at": "{{current_timestamp}}",
              "is_locked": true
            }
          },
          {
            "type": "update_budget",
            "entity": "aop_project",
            "action": "allocate_budget",
            "amount": "{{proposal.amount}}"
          },
          {
            "type": "trigger_workflow",
            "workflow": "post_approval_workflow"
          }
        ]
      },

      "next": "send_approval_notification"
    },

    {
      "step_id": "send_approval_notification",
      "step_name": "Send Approval Notifications",
      "task_type": "system",
      "description": "Notify all stakeholders of approval",

      "action": "send_notifications",
      "config": {
        "notifications": [
          {
            "template": "proposal_approved_email",
            "recipients": ["{{proposal.submitted_by}}", "{{department.manager}}", "{{all_approvers}}"],
            "channels": ["email", "in_app"]
          }
        ]
      },

      "next": "end"
    },

    {
      "step_id": "rejected",
      "step_name": "Proposal Rejected",
      "task_type": "system",
      "description": "Update proposal status and notify submitter",

      "action": "execute_workflow",
      "config": {
        "actions": [
          {
            "type": "update_entity",
            "entity": "capex_proposal",
            "updates": {
              "status": "rejected",
              "is_locked": true
            }
          }
        ]
      },

      "next": "send_rejection_notification"
    },

    {
      "step_id": "on_hold",
      "step_name": "Proposal On Hold",
      "task_type": "system",
      "description": "Proposal put on hold pending additional information",

      "action": "execute_workflow",
      "config": {
        "actions": [
          {
            "type": "update_entity",
            "entity": "capex_proposal",
            "updates": {
              "status": "on_hold"
            }
          },
          {
            "type": "create_task",
            "assigned_to": "{{proposal.submitted_by}}",
            "task_type": "provide_information",
            "due_in_hours": 72
          }
        ]
      }
    }
  ],

  "state_machine": {
    "initial": "create_draft",
    "states": {
      "draft": {"on": {"submit": "validate_submission"}},
      "validating": {"on": {"success": "ai_analysis", "failure": "validation_failed"}},
      "analyzing": {"on": {"high_score": "determine_approval_path", "low_score": "manager_review"}},
      "in_approval": {"on": {"approved": "check_if_more_approvals_needed", "rejected": "rejected", "hold": "on_hold"}},
      "approved": {"terminal": true},
      "rejected": {"terminal": true},
      "withdrawn": {"terminal": true}
    }
  }
}
```

---

## 4. Rules Engine Configuration

### 4.1 Approval Routing Rules

```json
{
  "rule_set_id": "approval_routing_rules",
  "name": "CapEx Approval Routing Rules",
  "description": "Determines approval chain based on amount, category, department, and risk",

  "rules": [
    {
      "rule_id": "auto_approve_small",
      "name": "Auto-Approve Small Amounts",
      "priority": 1,
      "conditions": [
        {"field": "amount_in_base_currency", "operator": "<=", "value": 5000},
        {"field": "category", "operator": "==", "value": "budgeted"},
        {"field": "ai_analysis.risk_score", "operator": "<=", "value": 0.2}
      ],
      "actions": [
        {
          "type": "set_approval_chain",
          "chain": []
        },
        {
          "type": "auto_approve",
          "approver": "system",
          "notes": "Auto-approved based on low amount and risk"
        }
      ]
    },

    {
      "rule_id": "single_level_approval",
      "name": "Single Level Approval (Dept Manager)",
      "priority": 2,
      "conditions": [
        {"field": "amount_in_base_currency", "operator": ">", "value": 5000},
        {"field": "amount_in_base_currency", "operator": "<=", "value": 25000},
        {"field": "ai_analysis.risk_score", "operator": "<=", "value": 0.5}
      ],
      "actions": [
        {
          "type": "set_approval_chain",
          "chain": [
            {
              "step": "level_1_approval",
              "role": "Department_Manager",
              "level": 1
            }
          ]
        }
      ]
    },

    {
      "rule_id": "two_level_approval",
      "name": "Two Level Approval (Dept + Finance)",
      "priority": 3,
      "conditions": [
        {"field": "amount_in_base_currency", "operator": ">", "value": 25000},
        {"field": "amount_in_base_currency", "operator": "<=", "value": 100000}
      ],
      "actions": [
        {
          "type": "set_approval_chain",
          "chain": [
            {
              "step": "level_1_approval",
              "role": "Department_Manager",
              "level": 1
            },
            {
              "step": "level_2_approval",
              "role": "Finance_Manager",
              "level": 2
            }
          ]
        }
      ]
    },

    {
      "rule_id": "three_level_approval",
      "name": "Three Level Approval (Dept + Finance + CFO)",
      "priority": 4,
      "conditions": [
        {"field": "amount_in_base_currency", "operator": ">", "value": 100000},
        {"field": "amount_in_base_currency", "operator": "<=", "value": 500000}
      ],
      "actions": [
        {
          "type": "set_approval_chain",
          "chain": [
            {
              "step": "level_1_approval",
              "role": "Department_Manager",
              "level": 1
            },
            {
              "step": "level_2_approval",
              "role": "Finance_Manager",
              "level": 2
            },
            {
              "step": "level_3_approval",
              "role": "CFO",
              "level": 3
            }
          ]
        }
      ]
    },

    {
      "rule_id": "four_level_approval",
      "name": "Four Level Approval (Dept + Finance + CFO + CEO)",
      "priority": 5,
      "conditions": [
        {"field": "amount_in_base_currency", "operator": ">", "value": 500000}
      ],
      "actions": [
        {
          "type": "set_approval_chain",
          "chain": [
            {
              "step": "level_1_approval",
              "role": "Department_Manager",
              "level": 1
            },
            {
              "step": "level_2_approval",
              "role": "Finance_Manager",
              "level": 2
            },
            {
              "step": "level_3_approval",
              "role": "CFO",
              "level": 3
            },
            {
              "step": "level_4_approval",
              "role": "CEO",
              "level": 4
            }
          ]
        }
      ]
    },

    {
      "rule_id": "high_risk_additional_approval",
      "name": "High Risk Requires Additional Approvals",
      "priority": 10,
      "conditions": [
        {"field": "ai_analysis.risk_score", "operator": ">", "value": 0.7}
      ],
      "actions": [
        {
          "type": "add_to_approval_chain",
          "chain": [
            {
              "step": "risk_committee_review",
              "role": "Risk_Committee",
              "level": 99,
              "insert_before_level": 3
            }
          ]
        }
      ]
    },

    {
      "rule_id": "unbudgeted_requires_cfo",
      "name": "Unbudgeted Always Requires CFO",
      "priority": 11,
      "conditions": [
        {"field": "category", "operator": "==", "value": "unbudgeted"},
        {"field": "amount_in_base_currency", "operator": ">", "value": 10000}
      ],
      "actions": [
        {
          "type": "ensure_approval_level",
          "min_level": 3,
          "required_role": "CFO"
        }
      ]
    },

    {
      "rule_id": "it_department_requires_cto",
      "name": "IT Department Requires CTO Approval",
      "priority": 12,
      "conditions": [
        {"field": "department.name", "operator": "==", "value": "IT"},
        {"field": "amount_in_base_currency", "operator": ">", "value": 20000}
      ],
      "actions": [
        {
          "type": "add_to_approval_chain",
          "chain": [
            {
              "step": "cto_technical_review",
              "role": "CTO",
              "level": 2.5,
              "insert_after_role": "Department_Manager"
            }
          ]
        }
      ]
    }
  ]
}
```

### 4.2 Budget Validation Rules

```json
{
  "rule_set_id": "budget_validation_rules",
  "name": "Budget Validation Rules",

  "rules": [
    {
      "rule_id": "check_aop_budget",
      "name": "Check AOP Budget Availability",
      "conditions": [
        {"field": "category", "operator": "==", "value": "budgeted"}
      ],
      "validations": [
        {
          "check": "aop_project.remaining_budget >= proposal.amount",
          "error": "Insufficient budget in AOP project. Available: {{aop_project.remaining_budget}}, Required: {{proposal.amount}}"
        }
      ]
    },

    {
      "rule_id": "department_budget_limit",
      "name": "Department Budget Limit Check",
      "conditions": [
        {"field": "category", "operator": "==", "value": "unbudgeted"}
      ],
      "validations": [
        {
          "check": "department.unbudgeted_limit >= department.unbudgeted_used + proposal.amount",
          "error": "Department unbudgeted limit exceeded"
        }
      ]
    }
  ]
}
```

---

## 5. AI Agents & Tools

### 5.1 CapEx Analyzer Agent

```json
{
  "agent_id": "capex_analyzer_agent",
  "agent_name": "CapEx Proposal Analyzer",
  "agent_type": "analysis",
  "description": "Analyzes CapEx proposals for completeness, risk, and provides recommendations",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "temperature": 0.2,
    "max_tokens": 3000
  },

  "system_prompt": "You are an expert financial analyst specializing in capital expenditure proposals. You analyze proposals for completeness, business justification, financial viability, and risk. You provide actionable recommendations and identify missing information. Always be thorough but concise.",

  "available_tools": [
    "document_reader",
    "financial_calculator",
    "vendor_lookup",
    "budget_checker",
    "historical_data_analyzer",
    "roi_calculator",
    "risk_assessor"
  ],

  "reasoning_mode": "chain_of_thought",

  "output_schema": {
    "type": "object",
    "properties": {
      "completeness_score": {"type": "number", "min": 0, "max": 1},
      "risk_score": {"type": "number", "min": 0, "max": 1},
      "recommendation": {
        "type": "string",
        "enum": ["approve", "reject", "request_more_info", "request_revision"]
      },
      "summary": {"type": "string"},
      "strengths": {"type": "array", "items": {"type": "string"}},
      "weaknesses": {"type": "array", "items": {"type": "string"}},
      "missing_information": {"type": "array", "items": {"type": "string"}},
      "suggested_improvements": {"type": "array", "items": {"type": "string"}},
      "red_flags": {"type": "array", "items": {"type": "string"}},
      "risk_factors": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "factor": {"type": "string"},
            "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
            "mitigation": {"type": "string"}
          }
        }
      },
      "financial_analysis": {
        "type": "object",
        "properties": {
          "roi_validated": {"type": "boolean"},
          "payback_period_reasonable": {"type": "boolean"},
          "cost_benefit_ratio": {"type": "number"},
          "budget_impact": {"type": "string"}
        }
      },
      "similar_past_proposals": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "proposal_id": {"type": "string"},
            "similarity_score": {"type": "number"},
            "outcome": {"type": "string"},
            "lessons_learned": {"type": "string"}
          }
        }
      },
      "estimated_approval_probability": {"type": "number", "min": 0, "max": 1}
    }
  }
}
```

### 5.2 ROI Calculator Agent

```json
{
  "agent_id": "roi_calculator_agent",
  "agent_name": "ROI & Financial Impact Calculator",
  "agent_type": "calculation",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4",
    "temperature": 0
  },

  "system_prompt": "You are a financial calculator specialized in ROI, NPV, IRR, and payback period calculations. You analyze financial projections and validate business cases.",

  "available_tools": [
    "financial_calculator",
    "npv_calculator",
    "irr_calculator",
    "sensitivity_analyzer"
  ],

  "output_schema": {
    "type": "object",
    "properties": {
      "roi_percentage": {"type": "number"},
      "npv": {"type": "number"},
      "irr": {"type": "number"},
      "payback_period_months": {"type": "integer"},
      "break_even_point": {"type": "string"},
      "sensitivity_analysis": {"type": "object"},
      "financial_recommendation": {"type": "string"}
    }
  }
}
```

### 5.3 Document Extraction Agent

```json
{
  "agent_id": "capex_document_extractor",
  "agent_name": "CapEx Document Extractor",
  "agent_type": "extraction",

  "llm_config": {
    "provider": "openai",
    "model": "gpt-4-vision",
    "temperature": 0.1
  },

  "system_prompt": "You extract structured data from CapEx-related documents including vendor quotes, business cases, financial projections, and supporting documentation.",

  "available_tools": [
    "pdf_reader",
    "image_ocr",
    "table_extractor",
    "financial_data_parser"
  ],

  "output_schema": {
    "type": "object",
    "properties": {
      "vendor_quote": {
        "type": "object",
        "properties": {
          "vendor_name": {"type": "string"},
          "quote_number": {"type": "string"},
          "quote_date": {"type": "string"},
          "total_amount": {"type": "number"},
          "line_items": {"type": "array"}
        }
      },
      "confidence_scores": {"type": "object"},
      "extracted_text": {"type": "string"}
    }
  }
}
```

### 5.4 Tool Definitions

```json
{
  "tools": [
    {
      "tool_id": "budget_checker",
      "tool_name": "Budget Availability Checker",
      "description": "Checks if budget is available in AOP project or department",
      "input_schema": {
        "aop_project_id": "uuid",
        "department_id": "uuid",
        "amount": "number",
        "fiscal_year": "integer"
      },
      "output_schema": {
        "available": "boolean",
        "remaining_budget": "number",
        "allocated_budget": "number",
        "utilization_percentage": "number"
      },
      "implementation": "playbook_engine.tools.capex.budget_checker"
    },

    {
      "tool_id": "roi_calculator",
      "tool_name": "ROI Calculator",
      "description": "Calculates ROI, NPV, IRR from financial projections",
      "input_schema": {
        "initial_investment": "number",
        "annual_benefits": "array[number]",
        "annual_costs": "array[number]",
        "discount_rate": "number",
        "time_period_years": "integer"
      },
      "output_schema": {
        "roi_percentage": "number",
        "npv": "number",
        "irr": "number",
        "payback_period_months": "integer"
      },
      "implementation": "playbook_engine.tools.financial.roi_calculator"
    },

    {
      "tool_id": "historical_data_analyzer",
      "tool_name": "Historical Proposal Analyzer",
      "description": "Finds and analyzes similar past proposals",
      "input_schema": {
        "proposal_description": "string",
        "department_id": "uuid",
        "amount_range": "object",
        "limit": "integer"
      },
      "output_schema": {
        "similar_proposals": "array",
        "success_rate": "number",
        "average_approval_time_days": "number",
        "common_rejection_reasons": "array"
      },
      "implementation": "playbook_engine.tools.capex.historical_analyzer"
    },

    {
      "tool_id": "vendor_lookup",
      "tool_name": "Vendor Information Lookup",
      "description": "Retrieves vendor information and history",
      "input_schema": {
        "vendor_name": "string",
        "include_history": "boolean"
      },
      "output_schema": {
        "vendor_details": "object",
        "past_transactions": "array",
        "performance_rating": "number",
        "risk_level": "string"
      },
      "implementation": "playbook_engine.tools.vendor.lookup"
    }
  ]
}
```

---

## 6. Prompt Templates

```json
{
  "prompt_templates": [
    {
      "template_id": "capex_proposal_analysis",
      "template_name": "CapEx Proposal Analysis",
      "version": "1.0",
      "template": "Analyze the following CapEx proposal thoroughly:\n\n**Proposal Details:**\n- Title: {{proposal.title}}\n- Amount: {{proposal.amount}} {{proposal.currency}}\n- Category: {{proposal.category}}\n- Department: {{department.name}}\n- Fiscal Year: {{proposal.fiscal_year}}\n\n**Business Case:**\n{{proposal.business_case}}\n\n**Timeline:**\n{{proposal.timeline}}\n\n**Attachments:**\n{{#each attachments}}\n- {{this.file_name}} ({{this.file_type}})\n{{/each}}\n\n**Historical Context:**\nThis department has submitted {{department_stats.total_proposals}} proposals in the past {{fiscal_year}}.\nAverage approval rate: {{department_stats.approval_rate}}%\n\n**AOP Context:**\n{{#if aop_project}}\nLinked to AOP Project: {{aop_project.project_name}}\nRemaining Budget: {{aop_project.remaining_budget}}\n{{else}}\nThis is an unbudgeted request.\n{{/if}}\n\n**Your Task:**\n1. Assess the completeness of the proposal (score 0-1)\n2. Evaluate business justification and ROI claims\n3. Identify any red flags or risks (score 0-1 where 1 is highest risk)\n4. Check for missing critical information\n5. Suggest improvements\n6. Provide a recommendation (approve/reject/request_more_info/request_revision)\n7. Estimate approval probability based on similar past proposals\n\nUse the tools available to you:\n- `budget_checker` to verify budget availability\n- `roi_calculator` to validate financial projections\n- `historical_data_analyzer` to find similar past proposals\n- `vendor_lookup` to check vendor information\n\nReturn a structured JSON response matching the output schema.",

      "variables": [
        "proposal",
        "department",
        "aop_project",
        "attachments",
        "department_stats",
        "fiscal_year"
      ]
    }
  ]
}
```

---

## 7. Triggers & Notifications

### 7.1 Triggers

```json
{
  "triggers": [
    {
      "trigger_id": "approval_timeout_trigger",
      "trigger_name": "Approval Timeout & Escalation",
      "trigger_type": "time_based",
      "workflow_id": "escalation_workflow",

      "config": {
        "schedule": "0 */6 * * *",
        "check_condition": "approval_step.due_by < NOW() AND approval_step.status == 'pending'"
      }
    },

    {
      "trigger_id": "proposal_submitted_trigger",
      "trigger_name": "Proposal Submitted Event",
      "trigger_type": "event_based",
      "workflow_id": "capex_proposal_lifecycle",

      "config": {
        "event": "entity.updated",
        "entity_type": "capex_proposal",
        "condition": "status == 'submitted'"
      }
    },

    {
      "trigger_id": "high_value_proposal_alert",
      "trigger_name": "High Value Proposal Alert",
      "trigger_type": "condition_based",
      "workflow_id": "executive_notification_workflow",

      "config": {
        "entity": "capex_proposal",
        "conditions": [
          {"field": "amount_in_base_currency", "operator": ">", "value": 1000000},
          {"field": "status", "operator": "==", "value": "submitted"}
        ],
        "evaluation": "on_create"
      }
    },

    {
      "trigger_id": "budget_threshold_alert",
      "trigger_name": "Department Budget Threshold Alert",
      "trigger_type": "condition_based",
      "workflow_id": "budget_warning_workflow",

      "config": {
        "entity": "aop_project",
        "conditions": [
          {"field": "utilization_percentage", "operator": ">", "value": 80}
        ],
        "evaluation": "on_update"
      }
    }
  ]
}
```

### 7.2 Notification Templates

```json
{
  "notifications": [
    {
      "notification_id": "proposal_submitted_notification",
      "notification_name": "Proposal Submitted Notification",
      "notification_type": "email",

      "template": {
        "subject": "CapEx Proposal {{proposal.proposal_no}} Submitted for Approval",
        "body_template": "proposal_submitted_email.html",
        "variables": [
          "proposal",
          "department",
          "submitted_by",
          "approval_chain"
        ],
        "attachments": []
      },

      "recipient_config": {
        "to": ["{{approval_chain.first_approver.email}}"],
        "cc": ["{{proposal.submitted_by.email}}", "{{department.manager.email}}"],
        "from": "noreply@synteraiq.com"
      }
    },

    {
      "notification_id": "approval_request_notification",
      "notification_name": "Approval Request",
      "notification_type": "email",

      "template": {
        "subject": "Action Required: Approve CapEx Proposal {{proposal.proposal_no}}",
        "body_template": "approval_request_email.html",
        "variables": [
          "proposal",
          "approval_step",
          "ai_analysis",
          "due_by"
        ]
      },

      "recipient_config": {
        "to": ["{{approval_step.assigned_to.email}}"],
        "cc": ["{{proposal.submitted_by.email}}"]
      },

      "channels": ["email", "in_app", "slack"]
    },

    {
      "notification_id": "proposal_approved_notification",
      "notification_name": "Proposal Approved Notification",
      "notification_type": "email",

      "template": {
        "subject": "CapEx Proposal {{proposal.proposal_no}} Approved",
        "body_template": "proposal_approved_email.html",
        "variables": [
          "proposal",
          "all_approvers",
          "approval_conditions"
        ]
      },

      "recipient_config": {
        "to": ["{{proposal.submitted_by.email}}"],
        "cc": ["{{department.manager.email}}", "{{all_approvers}}"]
      }
    },

    {
      "notification_id": "approval_reminder",
      "notification_name": "Approval Reminder",
      "notification_type": "email",

      "template": {
        "subject": "Reminder: CapEx Proposal {{proposal.proposal_no}} Awaiting Your Approval",
        "body_template": "approval_reminder_email.html",
        "variables": [
          "proposal",
          "approval_step",
          "hours_remaining"
        ]
      },

      "recipient_config": {
        "to": ["{{approval_step.assigned_to.email}}"]
      },

      "channels": ["email", "slack"]
    },

    {
      "notification_id": "escalation_notification",
      "notification_name": "Approval Escalation",
      "notification_type": "email",

      "template": {
        "subject": "Escalated: CapEx Proposal {{proposal.proposal_no}} Requires Your Attention",
        "body_template": "escalation_email.html",
        "variables": [
          "proposal",
          "original_approver",
          "days_overdue"
        ]
      },

      "recipient_config": {
        "to": ["{{escalated_to.email}}"],
        "cc": ["{{original_approver.email}}", "{{department.manager.email}}"]
      },

      "priority": "high"
    }
  ]
}
```

---

## 8. Dashboard & Analytics

### 8.1 Dashboard Metrics

```json
{
  "metrics": [
    {
      "metric_id": "total_active_proposals",
      "metric_name": "Total Active Proposals",
      "metric_type": "count",
      "entity_type": "capex_proposal",

      "aggregation_config": {
        "filter": {
          "status": {"$in": ["draft", "submitted", "pending_approval", "on_hold"]}
        }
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
      "metric_id": "total_value_pending",
      "metric_name": "Total Value Pending Approval",
      "metric_type": "sum",
      "entity_type": "capex_proposal",

      "aggregation_config": {
        "field": "amount_in_base_currency",
        "filter": {
          "status": "pending_approval"
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "color": "orange",
        "icon": "currency-dollar",
        "format": "currency"
      }
    },

    {
      "metric_id": "approval_rate",
      "metric_name": "Approval Rate",
      "metric_type": "percentage",
      "entity_type": "capex_proposal",

      "aggregation_config": {
        "numerator_filter": {"status": "approved"},
        "denominator_filter": {"status": {"$in": ["approved", "rejected"]}}
      },

      "display_config": {
        "chart_type": "gauge",
        "color_ranges": [
          {"min": 0, "max": 50, "color": "red"},
          {"min": 50, "max": 75, "color": "yellow"},
          {"min": 75, "max": 100, "color": "green"}
        ]
      }
    },

    {
      "metric_id": "average_approval_time",
      "metric_name": "Average Approval Time",
      "metric_type": "avg",
      "entity_type": "capex_proposal",

      "aggregation_config": {
        "field": "EXTRACT(EPOCH FROM (approved_at - submitted_at))/86400",
        "filter": {
          "status": "approved",
          "approved_at": {"$ne": null}
        }
      },

      "display_config": {
        "chart_type": "number_card",
        "color": "purple",
        "icon": "clock",
        "format": "days",
        "suffix": "days"
      }
    },

    {
      "metric_id": "proposals_by_status",
      "metric_name": "Proposals by Status",
      "metric_type": "count",
      "entity_type": "capex_proposal",

      "aggregation_config": {
        "groupBy": "status"
      },

      "display_config": {
        "chart_type": "donut_chart",
        "colors": {
          "draft": "#gray",
          "pending_approval": "#yellow",
          "approved": "#green",
          "rejected": "#red",
          "on_hold": "#orange"
        }
      }
    },

    {
      "metric_id": "proposals_by_department",
      "metric_name": "Proposals by Department",
      "metric_type": "count",
      "entity_type": "capex_proposal",

      "aggregation_config": {
        "groupBy": "department_id",
        "filter": {
          "fiscal_year": "{{current_fiscal_year}}"
        }
      },

      "display_config": {
        "chart_type": "bar_chart",
        "x_axis": "department_name",
        "y_axis": "count",
        "orientation": "horizontal"
      }
    },

    {
      "metric_id": "budget_utilization_by_department",
      "metric_name": "Budget Utilization by Department",
      "metric_type": "custom",
      "entity_type": "aop_project",

      "aggregation_config": {
        "groupBy": "department_id",
        "calculations": [
          {"field": "total_budget", "aggregation": "sum", "alias": "total"},
          {"field": "allocated_budget", "aggregation": "sum", "alias": "allocated"},
          {"formula": "(allocated / total) * 100", "alias": "utilization_pct"}
        ]
      },

      "display_config": {
        "chart_type": "stacked_bar_chart",
        "x_axis": "department_name",
        "y_axis": "amount",
        "series": ["allocated", "remaining"]
      }
    },

    {
      "metric_id": "approval_funnel",
      "metric_name": "Approval Funnel",
      "metric_type": "custom",
      "entity_type": "capex_proposal",

      "aggregation_config": {
        "stages": [
          {"name": "Submitted", "filter": {"status": {"$ne": "draft"}}},
          {"name": "In Approval", "filter": {"status": "pending_approval"}},
          {"name": "Approved", "filter": {"status": "approved"}},
          {"name": "Rejected", "filter": {"status": "rejected"}}
        ]
      },

      "display_config": {
        "chart_type": "funnel",
        "show_conversion_rates": true
      }
    },

    {
      "metric_id": "high_value_proposals",
      "metric_name": "High Value Proposals (>$500K)",
      "metric_type": "count",
      "entity_type": "capex_proposal",

      "aggregation_config": {
        "filter": {
          "amount_in_base_currency": {"$gt": 500000},
          "fiscal_year": "{{current_fiscal_year}}"
        },
        "groupBy": "status"
      },

      "display_config": {
        "chart_type": "pie_chart"
      }
    },

    {
      "metric_id": "rejection_reasons",
      "metric_name": "Top Rejection Reasons",
      "metric_type": "count",
      "entity_type": "approval_step",

      "aggregation_config": {
        "filter": {
          "action": "reject"
        },
        "groupBy": "action_context.reason",
        "limit": 5
      },

      "display_config": {
        "chart_type": "horizontal_bar",
        "show_percentages": true
      }
    }
  ]
}
```

### 8.2 Dashboard Layout

```json
{
  "dashboard_id": "capex_main_dashboard",
  "dashboard_name": "CapEx Management Dashboard",

  "layout": {
    "sections": [
      {
        "title": "Overview",
        "widgets": [
          {
            "metric": "total_active_proposals",
            "size": "small",
            "position": {"row": 1, "col": 1}
          },
          {
            "metric": "total_value_pending",
            "size": "small",
            "position": {"row": 1, "col": 2}
          },
          {
            "metric": "approval_rate",
            "size": "small",
            "position": {"row": 1, "col": 3}
          },
          {
            "metric": "average_approval_time",
            "size": "small",
            "position": {"row": 1, "col": 4}
          }
        ]
      },
      {
        "title": "Proposal Distribution",
        "widgets": [
          {
            "metric": "proposals_by_status",
            "size": "medium",
            "position": {"row": 2, "col": 1}
          },
          {
            "metric": "proposals_by_department",
            "size": "large",
            "position": {"row": 2, "col": 2}
          }
        ]
      },
      {
        "title": "Budget Analysis",
        "widgets": [
          {
            "metric": "budget_utilization_by_department",
            "size": "large",
            "position": {"row": 3, "col": 1}
          }
        ]
      },
      {
        "title": "Approval Analytics",
        "widgets": [
          {
            "metric": "approval_funnel",
            "size": "medium",
            "position": {"row": 4, "col": 1}
          },
          {
            "metric": "rejection_reasons",
            "size": "medium",
            "position": {"row": 4, "col": 2}
          }
        ]
      }
    ],

    "filters": [
      {
        "field": "fiscal_year",
        "type": "dropdown",
        "default": "{{current_fiscal_year}}"
      },
      {
        "field": "department_id",
        "type": "multiselect",
        "default": "all"
      },
      {
        "field": "date_range",
        "type": "date_range",
        "default": "last_90_days"
      }
    ]
  }
}
```

---

## 9. Integration Points

### 9.1 Existing CapEx System Migration

**Migration Strategy:**
1. **Phase 1**: Run both systems in parallel
   - Existing API routes remain functional
   - New playbook routes created under `/api/v1/playbooks/capex_management/*`
   - Data sync between old and new schema

2. **Phase 2**: Gradual migration
   - New proposals use playbook system
   - Existing proposals migrated on-demand or bulk migration
   - Old workflows continue for in-flight approvals

3. **Phase 3**: Complete cutover
   - All traffic routed to playbook APIs
   - Old routes deprecated
   - Old tables archived

### 9.2 AOP Integration

```json
{
  "integration_id": "aop_integration",
  "integration_type": "internal_api",
  "description": "Integration with AOP (Annual Operating Plan) system",

  "config": {
    "apis": [
      {
        "name": "get_aop_project",
        "endpoint": "/api/v1/finance/capex/aop-projects/{project_id}",
        "method": "GET"
      },
      {
        "name": "allocate_budget",
        "endpoint": "/api/v1/finance/capex/aop-projects/{project_id}/allocate",
        "method": "POST"
      },
      {
        "name": "release_budget",
        "endpoint": "/api/v1/finance/capex/aop-projects/{project_id}/release",
        "method": "POST"
      }
    ]
  },

  "workflow_hooks": [
    {
      "event": "proposal_approved",
      "action": "allocate_budget",
      "params": {
        "project_id": "{{proposal.aop_project_id}}",
        "amount": "{{proposal.amount_in_base_currency}}"
      }
    },
    {
      "event": "proposal_rejected",
      "action": "release_budget",
      "params": {
        "project_id": "{{proposal.aop_project_id}}",
        "amount": "{{proposal.amount_in_base_currency}}"
      }
    }
  ]
}
```

---

## 10. Summary: Benefits of Playbook Approach

### **Current CapEx System**
- ✅ Functional but code-heavy
- ❌ Hard to customize approval workflows
- ❌ Business logic scattered across services
- ❌ Difficult to add new approval rules
- ❌ Limited AI integration

### **CapEx Playbook**
- ✅ **Configuration-Driven**: Change workflows without code
- ✅ **AI-Powered**: Intelligent analysis and routing
- ✅ **Flexible Rules**: Easy-to-configure approval thresholds
- ✅ **Reusable Components**: Agents, tools, templates shared across playbooks
- ✅ **Multi-Tenant Ready**: Built-in workspace/department isolation
- ✅ **Audit-First**: Complete tracking of all actions
- ✅ **Scalable**: Add 12 more playbooks using same architecture

### **Configuration Changes** (No Code Needed)
- Approval thresholds (amount-based routing)
- Department-specific rules
- AI analysis criteria
- Notification templates
- Dashboard metrics
- SLA timers and escalations

### **What Still Requires Code**
- Complex business logic in agents
- Custom integrations
- Advanced calculations
- Specialized tools

---

## Next Steps

1. **Review & Approve Design**
2. **Create Database Migration** for playbook schema
3. **Implement Core Playbook Engine**
4. **Build CapEx Playbook Configuration**
5. **Develop AI Agents**
6. **Build Playbook Builder UI**
7. **Migrate Existing Data**
8. **Deploy & Test**

---

**Questions for Discussion:**

1. Should we run both systems in parallel during migration?
2. What's the timeline for migration?
3. Do we want to migrate existing in-flight proposals to the new system?
4. Should the AI analysis be mandatory or optional?
5. Can users customize approval thresholds per workspace/department?
6. Do we need a "Playbook Admin" role to manage configurations?
