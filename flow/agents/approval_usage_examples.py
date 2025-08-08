"""
Usage examples for the refactored approval agents.

This module demonstrates how to use the different approval strategies
in workflow configurations.
"""

# Example 1: Auto-Approval Configuration
AUTO_APPROVAL_CONFIG = {
    "id": "auto_approval_step",
    "name": "Automatic Approval",
    "uses": "approval_v2",
    "inputs": {
        "approval_type": "auto",
        "auto_approve": True,
        "auto_threshold": 10000,  # Auto-approve up to $10,000
        "auto_rules": {
            "allowed_departments": ["IT", "HR", "Marketing"],
            "allowed_categories": ["software", "office_supplies", "training"],
            "blocked_vendors": ["suspicious_vendor"],
            "require_budget_code": True
        },
        "risk_threshold": 0.5,  # Max risk score for auto-approval
        "time_rules": {
            "allowed_hours": [9, 17],  # 9 AM to 5 PM
            "allowed_days": [1, 2, 3, 4, 5],  # Monday to Friday
            "blocked_dates": ["2024-12-25", "2024-01-01"]
        }
    }
}

# Example 2: Manual Approval Configuration
MANUAL_APPROVAL_CONFIG = {
    "id": "manual_approval_step",
    "name": "Manager Approval Required",
    "uses": "approval_v2",
    "inputs": {
        "approval_type": "manual",
        "approver": "john.manager@company.com",
        "approvers": [  # Multiple approvers
            "john.manager@company.com",
            "jane.director@company.com",
            "cfo@company.com"
        ],
        "timeout_hours": 48,
        "escalation_path": [
            "john.manager@company.com",
            "jane.director@company.com",
            "cfo@company.com"
        ],
        "require_all_approvers": False,
        "min_approvals": 1
    }
}

# Example 3: Hybrid Approval Configuration
HYBRID_APPROVAL_CONFIG = {
    "id": "hybrid_approval_step",
    "name": "Smart Approval",
    "uses": "approval_v2",
    "inputs": {
        "approval_type": "hybrid",
        "auto_approve": True,
        "auto_threshold": 5000,  # Auto-approve up to $5,000
        "max_auto_amount": 25000,  # Never auto-approve above $25,000
        "fallback_to_manual": True,  # Fall back to manual if auto-approval fails
        "approver": "finance.manager@company.com",
        "timeout_hours": 24,
        "auto_rules": {
            "allowed_departments": ["IT", "HR"],
            "require_budget_code": True
        }
    }
}

# Example 4: Complex Multi-Level Approval
MULTI_LEVEL_APPROVAL_CONFIG = {
    "id": "multi_level_approval",
    "name": "Multi-Level Approval",
    "uses": "approval_v2",
    "inputs": {
        "approval_type": "manual",
        "approvers": [
            "team.lead@company.com",
            "dept.manager@company.com",
            "finance.controller@company.com"
        ],
        "require_all_approvers": True,  # All must approve
        "min_approvals": 3,
        "timeout_hours": 72,
        "escalation_path": [
            "dept.manager@company.com",
            "vp.operations@company.com",
            "cfo@company.com"
        ]
    }
}

# Example 5: Department-Specific Approval
def create_department_approval_config(department: str, amount: float):
    """
    Create department-specific approval configuration.
    
    Different departments have different approval rules.
    """
    if department == "IT":
        return {
            "id": f"it_approval_{amount}",
            "name": "IT Department Approval",
            "uses": "approval_v2",
            "inputs": {
                "approval_type": "hybrid",
                "auto_approve": True,
                "auto_threshold": 15000,  # IT has higher auto-approval limit
                "approver": "it.director@company.com",
                "auto_rules": {
                    "allowed_categories": ["software", "hardware", "cloud_services"],
                    "require_budget_code": True
                }
            }
        }
    elif department == "Marketing":
        return {
            "id": f"marketing_approval_{amount}",
            "name": "Marketing Department Approval",
            "uses": "approval_v2",
            "inputs": {
                "approval_type": "manual",  # Marketing requires manual approval
                "approver": "marketing.director@company.com",
                "approvers": [
                    "marketing.manager@company.com",
                    "marketing.director@company.com"
                ],
                "min_approvals": 1,
                "timeout_hours": 24
            }
        }
    else:
        # Default configuration
        return {
            "id": f"default_approval_{amount}",
            "name": "Standard Approval",
            "uses": "approval_v2",
            "inputs": {
                "approval_type": "hybrid",
                "auto_approve": True,
                "auto_threshold": 5000,
                "approver": "finance.manager@company.com",
                "fallback_to_manual": True
            }
        }


# Example 6: Complete Workflow with Approval Steps
PURCHASE_REQUEST_WORKFLOW = {
    "name": "Purchase Request Workflow",
    "version": "2.0",
    "steps": [
        {
            "id": "validate_request",
            "name": "Validate Purchase Request",
            "uses": "validation",
            "inputs": {
                "required_fields": ["amount", "vendor", "description", "budget_code"]
            }
        },
        {
            "id": "check_budget",
            "name": "Check Budget Availability",
            "uses": "http_request",
            "inputs": {
                "url": "${env.BUDGET_API_URL}/check",
                "method": "POST",
                "body": {
                    "budget_code": "${context.budget_code}",
                    "amount": "${context.amount}"
                }
            }
        },
        {
            "id": "approval_decision",
            "name": "Approval Decision",
            "uses": "approval_v2",
            "inputs": {
                "approval_type": "hybrid",
                "auto_approve": True,
                "auto_threshold": 10000,
                "approver": "${context.department}_manager@company.com",
                "fallback_to_manual": True,
                "auto_rules": {
                    "allowed_departments": ["IT", "HR", "Finance"],
                    "require_budget_code": True
                },
                "timeout_hours": 48,
                "escalation_path": [
                    "manager@company.com",
                    "director@company.com",
                    "vp@company.com"
                ]
            }
        },
        {
            "id": "create_po",
            "name": "Create Purchase Order",
            "uses": "http_request",
            "condition": "${steps.approval_decision.outputs.approved == true}",
            "inputs": {
                "url": "${env.ERP_API_URL}/purchase-orders",
                "method": "POST",
                "body": {
                    "vendor": "${context.vendor}",
                    "amount": "${context.amount}",
                    "approved_by": "${steps.approval_decision.outputs.approver}"
                }
            }
        },
        {
            "id": "notify_requester",
            "name": "Notify Requester",
            "uses": "notification",
            "inputs": {
                "to": "${context.requester_email}",
                "subject": "Purchase Request ${steps.approval_decision.outputs.approved ? 'Approved' : 'Rejected'}",
                "template": "purchase_decision",
                "data": {
                    "approved": "${steps.approval_decision.outputs.approved}",
                    "approver": "${steps.approval_decision.outputs.approver}",
                    "po_number": "${steps.create_po.outputs.po_number}"
                }
            }
        }
    ],
    "flow": [
        {
            "type": "sequential",
            "steps": ["validate_request", "check_budget", "approval_decision"]
        },
        {
            "type": "parallel",
            "steps": ["create_po", "notify_requester"]
        }
    ]
}


# Example 7: Using the Approval Strategy Factory
async def create_custom_approval_agent():
    """
    Example of creating custom approval agents using the factory.
    """
    from flow.agents.approval_refactored import ApprovalStrategyFactory
    from flow.agents.approval_strategy import ApprovalType
    from flow.agents.base import StepConfig, ExecutionContext
    
    # Create auto-approval strategy
    auto_strategy = ApprovalStrategyFactory.create_strategy(
        ApprovalType.AUTO,
        config={"threshold": 10000}
    )
    
    # Create manual approval strategy
    manual_strategy = ApprovalStrategyFactory.create_strategy(
        ApprovalType.MANUAL,
        config={"approver": "manager@company.com"}
    )
    
    # Create hybrid strategy
    hybrid_strategy = ApprovalStrategyFactory.create_strategy(
        ApprovalType.HYBRID,
        config={
            "auto_threshold": 5000,
            "approver": "finance@company.com"
        }
    )
    
    # Use the strategy
    config = StepConfig(
        id="test_approval",
        name="Test Approval",
        type="approval",
        inputs={
            "auto_approve": True,
            "auto_threshold": 10000
        }
    )
    
    context = ExecutionContext(
        workflow_run_id="test_run_123",
        account_id="account_123",
        user_id="user_456",
        inputs={"amount": 7500, "currency": "USD"}
    )
    
    # Execute the strategy
    result = await auto_strategy.execute(config, context, 7500, "USD")
    return result


# Example 8: Testing Different Scenarios
def get_test_scenarios():
    """
    Get test scenarios for different approval situations.
    """
    return [
        {
            "name": "Small IT Purchase - Auto Approved",
            "context": {
                "amount": 500,
                "currency": "USD",
                "department": "IT",
                "category": "software",
                "budget_code": "IT-2024-001"
            },
            "expected": "auto_approved"
        },
        {
            "name": "Large Purchase - Manual Required",
            "context": {
                "amount": 50000,
                "currency": "USD",
                "department": "Operations",
                "category": "equipment"
            },
            "expected": "manual_approval_required"
        },
        {
            "name": "High Risk Vendor - Manual Required",
            "context": {
                "amount": 3000,
                "currency": "USD",
                "department": "IT",
                "is_new_vendor": True,
                "vendor": "unknown_vendor"
            },
            "expected": "manual_approval_due_to_risk"
        },
        {
            "name": "After Hours Request - Manual Required",
            "context": {
                "amount": 2000,
                "currency": "USD",
                "department": "HR",
                "request_time": "2024-01-15T22:30:00Z"  # 10:30 PM
            },
            "expected": "manual_approval_outside_hours"
        }
    ]


if __name__ == "__main__":
    import json
    
    print("Approval Agent Configuration Examples")
    print("=" * 50)
    
    print("\n1. Auto-Approval Configuration:")
    print(json.dumps(AUTO_APPROVAL_CONFIG, indent=2))
    
    print("\n2. Manual Approval Configuration:")
    print(json.dumps(MANUAL_APPROVAL_CONFIG, indent=2))
    
    print("\n3. Hybrid Approval Configuration:")
    print(json.dumps(HYBRID_APPROVAL_CONFIG, indent=2))
    
    print("\n4. Complete Workflow Example:")
    print(json.dumps(PURCHASE_REQUEST_WORKFLOW, indent=2))