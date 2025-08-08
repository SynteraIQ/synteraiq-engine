"""
Usage examples for the approval agent.

Simple, clean examples showing the three approval modes.
"""

# Example 1: Auto-Approval
AUTO_APPROVAL_CONFIG = {
    "id": "auto_approval",
    "name": "Automatic Approval",
    "uses": "approval",
    "inputs": {
        "approval_type": "auto",
        "auto_approve": True,
        "auto_threshold": 10000,
        "auto_rules": {
            "allowed_departments": ["IT", "HR"],
            "require_budget_code": True
        },
        "risk_threshold": 0.5
    }
}

# Example 2: Manual Approval
MANUAL_APPROVAL_CONFIG = {
    "id": "manual_approval",
    "name": "Manager Approval",
    "uses": "approval",
    "inputs": {
        "approval_type": "manual",
        "approver": "manager@company.com",
        "timeout_hours": 48,
        "escalation_path": ["manager@company.com", "director@company.com"]
    }
}

# Example 3: Hybrid Approval
HYBRID_APPROVAL_CONFIG = {
    "id": "hybrid_approval",
    "name": "Smart Approval",
    "uses": "approval",
    "inputs": {
        "approval_type": "hybrid",
        "auto_approve": True,
        "auto_threshold": 5000,
        "fallback_to_manual": True,
        "approver": "finance@company.com",
        "timeout_hours": 24
    }
}

# Example 4: Complete Workflow
PURCHASE_WORKFLOW = {
    "name": "Purchase Request",
    "steps": [
        {
            "id": "validate",
            "uses": "validation",
            "inputs": {
                "required_fields": ["amount", "vendor", "budget_code"]
            }
        },
        {
            "id": "approve",
            "uses": "approval",
            "inputs": {
                # Will auto-detect as hybrid since both auto and manual are configured
                "auto_approve": True,
                "auto_threshold": 10000,
                "approver": "manager@company.com",
                "fallback_to_manual": True
            }
        },
        {
            "id": "notify",
            "uses": "notification",
            "inputs": {
                "template": "approval_result"
            }
        }
    ]
}