"""
Default CapEx Workflow Builder for MVP.

Provides a pre-configured CapEx approval workflow definition that can be used
when no custom workflow exists for an account. This serves as a bridge solution
for the MVP, allowing immediate deployment while user authoring is developed.

The default workflow follows the standard CapEx approval process:
1. HOD (Head of Department) Review
2. Finance Hygiene Validation
3. Initial Approvals (Finance + conditional CFO)
4. DoP (Delegation of Power) Approvals
5. Finance Processing (IO/WBS creation)
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
from decimal import Decimal


class CapExDefaultBuilder:
    """
    Builder for default CapEx approval workflow definitions.
    
    Generates a comprehensive workflow that covers:
    - HOD review and validation
    - Finance hygiene checks
    - Tiered approval based on amount thresholds
    - DoP-based approval routing
    - Final finance processing for IO/WBS creation
    """
    
    # Default thresholds (can be overridden)
    DEFAULT_AUTO_THRESHOLD = Decimal("10000")  # Auto-approve below this
    DEFAULT_L1_THRESHOLD = Decimal("50000")    # L1 manager approval
    DEFAULT_L2_THRESHOLD = Decimal("100000")   # L2 director approval
    DEFAULT_L3_THRESHOLD = Decimal("500000")   # L3 VP approval
    DEFAULT_CFO_THRESHOLD = Decimal("1000000") # CFO approval required
    DEFAULT_BOARD_THRESHOLD = Decimal("5000000") # Board approval required
    
    @classmethod
    def build_default_workflow(
        cls,
        account_id: Optional[UUID] = None,
        auto_threshold: Optional[Decimal] = None,
        enterprise_threshold: Optional[Decimal] = None,
        currency: str = "INR",
        sla_days: int = 7,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Build a default CapEx approval workflow definition.
        
        Args:
            account_id: Account ID for customization
            auto_threshold: Amount below which auto-approval occurs
            enterprise_threshold: Amount above which CFO approval is required
            currency: Default currency for thresholds
            sla_days: SLA for overall workflow completion
            metadata: Additional metadata to include
            
        Returns:
            Complete workflow schema_json that passes validation
        """
        auto_threshold = auto_threshold or cls.DEFAULT_AUTO_THRESHOLD
        enterprise_threshold = enterprise_threshold or cls.DEFAULT_CFO_THRESHOLD
        
        # Return clean GMR workflow schema instead of complex default
        workflow_schema = {
            "name": "GMR CapEx Approval Workflow",
            "description": "Clean GMR Capital Expenditure approval workflow with hierarchical approvals only",
            "version": "1.0.0", 
            "slug": "gmr-capex-approval",
            
            # Only GMR approval steps - no hygiene or WBS steps
            "steps": [
                cls._create_gm_step(),
                cls._create_vp_step(), 
                cls._create_evp_step(),
                cls._create_dceo_step(),
                cls._create_ceo_step()
            ],
            
            # Single clean step group
            "step_groups": [
                cls._create_gmr_approval_group()
            ],
            
            # Workflow triggers
            "triggers": [
                {
                    "type": "manual",
                    "name": "Manual Submit",
                    "description": "User manually submits CapEx proposal"
                },
                {
                    "type": "api",
                    "name": "API Submit",
                    "description": "Proposal submitted via API integration"
                }
            ],
            
            # Input schema for GMR workflow
            "inputs_schema": {
                "type": "object", 
                "required": ["proposal_id", "amount"],
                "properties": {
                    "proposal_id": {
                        "type": "string",
                        "format": "uuid", 
                        "description": "CapEx proposal ID"
                    },
                    "amount": {
                        "type": "number",
                        "minimum": 0,
                        "description": "Total CapEx amount in INR"
                    },
                    "currency": {
                        "type": "string",
                        "enum": ["INR"],
                        "default": "INR",
                        "description": "Currency (INR only for GMR)"
                    },
                    "department": {
                        "type": "string", 
                        "description": "Requesting department"
                    }
                }
            },
            
            # Output schema for GMR workflow  
            "outputs_schema": {
                "type": "object",
                "properties": {
                    "approval_status": {
                        "type": "string",
                        "enum": ["approved", "rejected", "pending"],
                        "description": "Final approval status"
                    },
                    "approved_amount": {
                        "type": "number",
                        "description": "Final approved amount in INR"
                    },
                    "approval_chain": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "approver": {"type": "string"},
                                "level": {"type": "string"}, 
                                "decision": {"type": "string"},
                                "timestamp": {"type": "string", "format": "date-time"},
                                "comments": {"type": "string"}
                            }
                        },
                        "description": "GMR approval chain with decisions"
                    }
                }
            },
            
            # Metadata  
            "metadata": {
                "category": "finance",
                "subcategory": "capex",
                "organization": "GMR",
                "currency": "INR",
                "clean_workflow": True,
                "created_by": "gmr_system",
                "created_at": datetime.utcnow().isoformat(),
                "is_default": True,
                "thresholds": {
                    "vp": 5,     # 5L
                    "evp": 10,   # 10L 
                    "dceo": 15,  # 15L
                    "ceo": 20    # 20L
                },
                **(metadata or {})
            },
            
            # Tags for searchability
            "tags": ["gmr", "capex", "approval", "inr", "clean"]
        }
        
        return workflow_schema
    
    @staticmethod
    def _create_gm_step() -> Dict[str, Any]:
        """GM approval step (always required)."""
        return {
            "id": "gm_approval",
            "name": "GM Approval",
            "type": "approval",
            "agent_type": "approval", 
            "description": "General Manager approval (always required)",
            "inputs": {
                "level": "GM",
                "role": "General Manager",
                "required": True
            },
            "timeout_seconds": 172800,  # 48 hours
            "retries": 0,
            "metadata": {
                "ui_display": "pending_gm",
                "email": "gm@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_vp_step() -> Dict[str, Any]:
        """VP approval step (> 5L)."""
        return {
            "id": "vp_approval", 
            "name": "VP Approval",
            "type": "approval",
            "agent_type": "approval",
            "description": "Vice President approval (amounts > 5L INR)",
            "inputs": {
                "level": "VP",
                "role": "Vice President"
            },
            "timeout_seconds": 259200,  # 72 hours
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "less_than_or_equal",
                            "value": 5
                        }
                    ],
                    "action": "skip",
                    "description": "Skip VP if amount ≤ 5L INR"
                }
            ],
            "metadata": {
                "ui_display": "pending_vp", 
                "threshold": 5,
                "email": "vp@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_evp_step() -> Dict[str, Any]:
        """EVP approval step (> 10L)."""
        return {
            "id": "evp_approval",
            "name": "EVP Approval", 
            "type": "approval",
            "agent_type": "approval",
            "description": "Executive Vice President approval (amounts > 10L INR)",
            "inputs": {
                "level": "EVP",
                "role": "Executive Vice President"
            },
            "timeout_seconds": 345600,  # 96 hours
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "less_than_or_equal", 
                            "value": 10
                        }
                    ],
                    "action": "skip",
                    "description": "Skip EVP if amount ≤ 10L INR"
                }
            ],
            "metadata": {
                "ui_display": "pending_evp",
                "threshold": 10,
                "email": "evp@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_dceo_step() -> Dict[str, Any]:
        """Dy. CEO approval step (> 15L)."""
        return {
            "id": "dceo_approval",
            "name": "Dy. CEO Approval",
            "type": "approval", 
            "agent_type": "approval",
            "description": "Deputy CEO approval (amounts > 15L INR)",
            "inputs": {
                "level": "Dy.CEO",
                "role": "Deputy CEO"
            },
            "timeout_seconds": 432000,  # 120 hours (5 days)
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "less_than_or_equal",
                            "value": 15
                        }
                    ],
                    "action": "skip",
                    "description": "Skip Dy. CEO if amount ≤ 15L INR"
                }
            ],
            "metadata": {
                "ui_display": "pending_dceo",
                "threshold": 15,
                "email": "dceo@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_ceo_step() -> Dict[str, Any]:
        """CEO approval step (> 20L)."""
        return {
            "id": "ceo_approval",
            "name": "CEO Approval",
            "type": "approval",
            "agent_type": "approval", 
            "description": "Chief Executive Officer approval (amounts > 20L INR)",
            "inputs": {
                "level": "CEO",
                "role": "Chief Executive Officer"
            },
            "timeout_seconds": 604800,  # 168 hours (7 days)
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "less_than_or_equal",
                            "value": 20
                        }
                    ],
                    "action": "skip", 
                    "description": "Skip CEO if amount ≤ 20L INR"
                }
            ],
            "metadata": {
                "ui_display": "pending_ceo",
                "threshold": 20,
                "email": "ceo@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_gmr_approval_group() -> Dict[str, Any]:
        """GMR approval group with hierarchical execution."""
        return {
            "id": "gmr_approvals",
            "name": "GMR Hierarchical Approvals",
            "description": "Sequential approval flow based on GMR hierarchy and INR thresholds",
            "execution_type": "sequential",
            "stop_on_failure": True,  # Stop if any approval is rejected
            "steps": [
                {"ref": "gm_approval"},
                {"ref": "vp_approval"}, 
                {"ref": "evp_approval"},
                {"ref": "dceo_approval"},
                {"ref": "ceo_approval"}
            ],
            "metadata": {
                "phase": "gmr_approval",
                "organization": "GMR",
                "clean_flow": True
            }
        }
    
    @staticmethod
    def _create_hod_review_step() -> Dict[str, Any]:
        """Create HOD (Head of Department) review step."""
        return {
            "id": "hod_review",
            "name": "HOD Review",
            "type": "approval",
            "agent_type": "approval",
            "description": "Head of Department reviews and validates the CapEx request",
            "inputs": {
                "level": "HOD",
                "required_fields": ["department", "justification", "category"],
                "validation_rules": {
                    "check_budget_availability": True,
                    "check_department_limits": True,
                    "require_supporting_docs": True
                }
            },
            "timeout_seconds": 86400,  # 24 hours
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "priority",
                            "operator": "equals",
                            "value": "critical"
                        }
                    ],
                    "action": "execute",
                    "description": "Expedite critical requests",
                    "metadata": {
                        "escalate": True,
                        "notify_stakeholders": True
                    }
                }
            ],
            "metadata": {
                "ui_display": "pending_hod",
                "notification_template": "hod_review_request",
                "escalation_after_hours": 12
            }
        }
    
    @staticmethod
    def _create_finance_hygiene_step() -> Dict[str, Any]:
        """Create Finance hygiene validation step."""
        return {
            "id": "finance_hygiene",
            "name": "Finance Hygiene Check",
            "type": "validation",
            "agent_type": "validation",
            "description": "Validate financial data completeness and accuracy",
            "inputs": {
                "validation_checks": [
                    "vendor_verification",
                    "cost_breakdown_analysis",
                    "roi_calculation",
                    "payback_period",
                    "compliance_check"
                ],
                "required_documents": [
                    "vendor_quotes",
                    "technical_specifications",
                    "business_case"
                ]
            },
            "timeout_seconds": 3600,  # 1 hour (automated)
            "retries": 2,
            "retry_delay_seconds": 300,
            "metadata": {
                "automated": True,
                "failure_mode": "request_clarification",
                "ui_display": "validating"
            }
        }
    
    @staticmethod
    def _create_wbs_creation_step() -> Dict[str, Any]:
        """Create WBS/IO creation step (placeholder for MVP)."""
        return {
            "id": "wbs_io_creation",
            "name": "Create WBS/IO",
            "type": "integration",
            "agent_type": "sap_integration",  # Placeholder agent
            "description": "Create Work Breakdown Structure and Internal Order in SAP",
            "inputs": {
                "system": "SAP",
                "action": "create_io_wbs",
                "required_data": [
                    "approved_amount",
                    "cost_center",
                    "project_code",
                    "gl_account"
                ]
            },
            "timeout_seconds": 600,  # 10 minutes
            "retries": 3,
            "retry_delay_seconds": 60,
            "metadata": {
                "integration_type": "sap",
                "stub_for_mvp": True,  # Indicates this is a placeholder
                "ui_display": "processing",
                "mock_response": {
                    "io_number": "IO-2024-XXXXX",
                    "wbs_code": "WBS-PROJ-XXXXX"
                }
            }
        }
    
    @staticmethod
    def _create_initial_validation_group() -> Dict[str, Any]:
        """Create initial validation group."""
        return {
            "id": "initial_validation",
            "name": "Initial Validation",
            "description": "HOD review and finance hygiene checks",
            "execution_type": "sequential",
            "stop_on_failure": True,
            "steps": [
                {
                    "id": "validate_submission",
                    "name": "Validate Submission",
                    "type": "validation",
                    "agent_type": "validation",
                    "inputs": {
                        "checks": ["completeness", "format", "attachments"]
                    },
                    "timeout_seconds": 300,
                    "metadata": {
                        "automated": True,
                        "ui_display": "validating"
                    }
                },
                {
                    "id": "department_budget_check",
                    "name": "Department Budget Check",
                    "type": "validation",
                    "agent_type": "budget_validation",
                    "inputs": {
                        "check_type": "department_budget",
                        "fiscal_year": "current"
                    },
                    "timeout_seconds": 600,
                    "rules": [
                        {
                            "conditions": [
                                {
                                    "field": "budget_available",
                                    "operator": "less_than",
                                    "value": 0
                                }
                            ],
                            "action": "fail",
                            "description": "Reject if department budget exceeded"
                        }
                    ],
                    "metadata": {
                        "automated": True
                    }
                }
            ],
            "metadata": {
                "phase": "validation",
                "can_skip": False
            }
        }
    
    @staticmethod
    def _create_initial_approvals_group(
        auto_threshold: float,
        enterprise_threshold: float
    ) -> Dict[str, Any]:
        """Create Initial Approvals group with conditional logic."""
        return {
            "id": "initial_approvals",
            "name": "Initial Approvals",
            "description": "Finance team and conditional CFO approval based on amount",
            "execution_type": "sequential",
            "stop_on_failure": False,  # Continue to capture all decisions
            "steps": [
                {
                    "id": "finance_approval",
                    "name": "Finance Team Approval",
                    "type": "approval",
                    "agent_type": "approval",
                    "inputs": {
                        "level": "L1",
                        "team": "Finance",
                        "approval_type": "financial_review"
                    },
                    "timeout_seconds": 43200,  # 12 hours
                    "rules": [
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "less_than_or_equal",
                                    "value": auto_threshold
                                }
                            ],
                            "action": "execute",
                            "description": f"Auto-approve if amount ≤ {auto_threshold}",
                            "metadata": {
                                "auto_approve": True,
                                "approval_reason": "Below auto-approval threshold"
                            }
                        },
                        {
                            "conditions": [
                                {
                                    "field": "category",
                                    "operator": "equals",
                                    "value": "IT"
                                },
                                {
                                    "field": "amount",
                                    "operator": "less_than",
                                    "value": auto_threshold * 2
                                }
                            ],
                            "action": "execute",
                            "description": "Fast-track IT requests below 2x threshold",
                            "metadata": {
                                "fast_track": True,
                                "timeout_override": 21600  # 6 hours
                            }
                        }
                    ],
                    "metadata": {
                        "ui_display": "pending_finance",
                        "escalation_enabled": True,
                        "delegate_to": ["finance_manager", "finance_director"]
                    }
                },
                {
                    "id": "cfo_approval",
                    "name": "CFO Approval",
                    "type": "approval",
                    "agent_type": "approval",
                    "inputs": {
                        "level": "C-Suite",
                        "role": "CFO",
                        "approval_type": "executive_review"
                    },
                    "timeout_seconds": 86400,  # 24 hours
                    "rules": [
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "less_than_or_equal",
                                    "value": enterprise_threshold
                                }
                            ],
                            "action": "skip",
                            "description": f"Skip CFO if amount ≤ {enterprise_threshold}"
                        },
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "greater_than",
                                    "value": enterprise_threshold
                                }
                            ],
                            "action": "execute",
                            "description": f"Require CFO approval for amounts > {enterprise_threshold}",
                            "metadata": {
                                "type": "dop",
                                "threshold": enterprise_threshold,
                                "level": "CFO",
                                "approver_role": "CFO",
                                "required": True
                            }
                        }
                    ],
                    "metadata": {
                        "ui_display": "pending_cfo",
                        "priority": "high",
                        "notification_channels": ["email", "sms", "app"]
                    }
                }
            ],
            "metadata": {
                "phase": "initial_approval",
                "parallel_allowed": False
            }
        }
    
    @staticmethod
    def _create_dop_approvals_group() -> Dict[str, Any]:
        """Create Delegation of Power approvals group."""
        return {
            "id": "dop_approvals",
            "name": "Delegation of Power Approvals",
            "description": "Hierarchical approvals based on amount thresholds",
            "execution_type": "sequential",
            "stop_on_failure": False,
            "steps": [
                {
                    "id": "l2_approval",
                    "name": "L2 Director Approval",
                    "type": "approval",
                    "agent_type": "approval",
                    "inputs": {
                        "level": "L2",
                        "role": "Director"
                    },
                    "timeout_seconds": 43200,  # 12 hours
                    "rules": [
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "less_than",
                                    "value": 100000
                                }
                            ],
                            "action": "skip",
                            "description": "Skip L2 if amount < 100000"
                        },
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "greater_than_or_equal",
                                    "value": 100000
                                }
                            ],
                            "action": "execute",
                            "metadata": {
                                "type": "dop",
                                "threshold": 100000,
                                "level": "L2",
                                "approver_role": "Director"
                            }
                        }
                    ]
                },
                {
                    "id": "l3_approval",
                    "name": "L3 VP Approval",
                    "type": "approval",
                    "agent_type": "approval",
                    "inputs": {
                        "level": "L3",
                        "role": "VP"
                    },
                    "timeout_seconds": 43200,
                    "rules": [
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "less_than",
                                    "value": 500000
                                }
                            ],
                            "action": "skip",
                            "description": "Skip L3 if amount < 500000"
                        },
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "greater_than_or_equal",
                                    "value": 500000
                                }
                            ],
                            "action": "execute",
                            "metadata": {
                                "type": "dop",
                                "threshold": 500000,
                                "level": "L3",
                                "approver_role": "VP",
                                "department": "Finance"
                            }
                        }
                    ]
                },
                {
                    "id": "board_approval",
                    "name": "Board Approval",
                    "type": "approval",
                    "agent_type": "approval",
                    "inputs": {
                        "level": "Board",
                        "role": "Board of Directors"
                    },
                    "timeout_seconds": 604800,  # 7 days
                    "rules": [
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "less_than",
                                    "value": 5000000
                                }
                            ],
                            "action": "skip",
                            "description": "Skip Board if amount < 5000000"
                        },
                        {
                            "conditions": [
                                {
                                    "field": "amount",
                                    "operator": "greater_than_or_equal",
                                    "value": 5000000
                                }
                            ],
                            "action": "execute",
                            "metadata": {
                                "type": "dop",
                                "threshold": 5000000,
                                "level": "Board",
                                "approver_role": "Board",
                                "requires_quorum": True,
                                "meeting_required": True
                            }
                        }
                    ],
                    "metadata": {
                        "ui_display": "pending_board",
                        "schedule_meeting": True
                    }
                }
            ],
            "metadata": {
                "phase": "dop_approval",
                "skip_if_rejected": True
            }
        }
    
    @staticmethod
    def _create_final_processing_group() -> Dict[str, Any]:
        """Create final processing group for IO/WBS creation."""
        return {
            "id": "final_processing",
            "name": "Final Processing",
            "description": "Create IO/WBS and finalize approval",
            "execution_type": "sequential",
            "stop_on_failure": True,
            "steps": [
                {
                    "id": "finance_processing",
                    "name": "Finance Processing",
                    "type": "integration",
                    "agent_type": "finance_processor",
                    "description": "Process approved CapEx in finance systems",
                    "inputs": {
                        "actions": [
                            "allocate_budget",
                            "create_cost_center_mapping",
                            "setup_tracking"
                        ]
                    },
                    "timeout_seconds": 1800,  # 30 minutes
                    "retries": 2,
                    "metadata": {
                        "system": "ERP",
                        "automated": True,
                        "ui_display": "processing"
                    }
                },
                {
                    "id": "notification",
                    "name": "Send Notifications",
                    "type": "notification",
                    "agent_type": "notification",
                    "description": "Notify all stakeholders of final decision",
                    "inputs": {
                        "recipients": ["requestor", "approvers", "finance_team"],
                        "template": "capex_decision",
                        "include_details": True
                    },
                    "timeout_seconds": 300,
                    "metadata": {
                        "channels": ["email", "app"],
                        "ui_display": "completing"
                    }
                }
            ],
            "metadata": {
                "phase": "completion",
                "only_if_approved": True
            }
        }


def get_default_capex_workflow(
    account_id: Optional[UUID] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Return clean GMR workflow instead of complex default workflow.
    
    Args:
        account_id: Account ID for customization
        **kwargs: Additional parameters (ignored for GMR)
        
    Returns:
        Clean GMR workflow schema with only approval steps
    """
    # Return clean GMR workflow using the updated builder
    return CapExDefaultBuilder.build_default_workflow(
        account_id=account_id
    )


# Example usage
if __name__ == "__main__":
    import json
    from flow.core.validator import validate_and_normalize
    
    # Generate default workflow
    workflow_schema = get_default_capex_workflow(
        auto_threshold=Decimal("25000"),
        enterprise_threshold=Decimal("1000000"),
        sla_days=10
    )
    
    # Validate the schema
    try:
        validated_workflow = validate_and_normalize(workflow_schema)
        print("✅ Default CapEx workflow validated successfully!")
        print(f"Workflow: {validated_workflow.name}")
        print(f"Version: {validated_workflow.version}")
        print(f"Steps: {len(validated_workflow.steps)}")
        print(f"Step Groups: {len(validated_workflow.step_groups)}")
        
        # Pretty print the schema
        print("\nGenerated Schema:")
        print(json.dumps(workflow_schema, indent=2, default=str))
        
    except Exception as e:
        print(f"❌ Validation failed: {e}")