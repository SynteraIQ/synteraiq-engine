"""
CapEx approval level configuration and logic.
"""
from typing import Dict, Any, List, Optional
from decimal import Decimal
from enum import Enum


class ApprovalLevel(Enum):
    """Approval levels for CapEx proposals - mapped to permission levels."""
    LEVEL_1 = "level_1"  # Department level
    LEVEL_2 = "level_2"  # Division level
    LEVEL_3 = "level_3"  # GM level
    LEVEL_4 = "level_4"  # VP level
    LEVEL_5 = "level_5"  # EVP level
    LEVEL_6 = "level_6"  # Deputy CEO level
    LEVEL_7 = "level_7"  # CEO/Board level

# Legacy mapping for backward compatibility
LEGACY_ROLE_TO_LEVEL = {
    "department_head": ApprovalLevel.LEVEL_1,
    "finance_manager": ApprovalLevel.LEVEL_2,
    "finance_director": ApprovalLevel.LEVEL_3,
    "cfo": ApprovalLevel.LEVEL_6,
    "ceo": ApprovalLevel.LEVEL_7,
    "board": ApprovalLevel.LEVEL_7
}


# Approval thresholds by currency (converted to USD equivalent)
APPROVAL_THRESHOLDS = {
    "USD": {
        ApprovalLevel.LEVEL_1: 50000,      # Department level
        ApprovalLevel.LEVEL_2: 100000,     # Division level
        ApprovalLevel.LEVEL_3: 250000,     # GM level
        ApprovalLevel.LEVEL_4: 500000,     # VP level
        ApprovalLevel.LEVEL_5: 750000,     # EVP level
        ApprovalLevel.LEVEL_6: 1000000,    # Deputy CEO level
        ApprovalLevel.LEVEL_7: 5000000     # CEO/Board level
    },
    "INR": {
        ApprovalLevel.LEVEL_1: 4000000,    # ~50K USD
        ApprovalLevel.LEVEL_2: 8000000,    # ~100K USD
        ApprovalLevel.LEVEL_3: 20000000,   # ~250K USD
        ApprovalLevel.LEVEL_4: 40000000,   # ~500K USD
        ApprovalLevel.LEVEL_5: 60000000,   # ~750K USD
        ApprovalLevel.LEVEL_6: 80000000,   # ~1M USD
        ApprovalLevel.LEVEL_7: 400000000   # ~5M USD
    },
    "EUR": {
        ApprovalLevel.LEVEL_1: 45000,
        ApprovalLevel.LEVEL_2: 90000,
        ApprovalLevel.LEVEL_3: 225000,
        ApprovalLevel.LEVEL_4: 450000,
        ApprovalLevel.LEVEL_5: 675000,
        ApprovalLevel.LEVEL_6: 900000,
        ApprovalLevel.LEVEL_7: 4500000
    }
}

# Department-specific rules
DEPARTMENT_RULES = {
    "IT": {
        "pre_approved_budget": 100000,
        "skip_levels": [ApprovalLevel.LEVEL_2],  # Skip division level
        "fast_track_categories": ["software", "hardware", "cloud"]
    },
    "Operations": {
        "pre_approved_budget": 50000,
        "skip_levels": [],
        "fast_track_categories": ["maintenance", "safety"]
    },
    "R&D": {
        "pre_approved_budget": 200000,
        "skip_levels": [ApprovalLevel.LEVEL_1],  # Skip department level
        "fast_track_categories": ["research", "prototype"]
    }
}


def get_approval_levels(
    amount: Decimal,
    currency: str,
    department: Optional[str] = None,
    category: Optional[str] = None
) -> List[ApprovalLevel]:
    """
    Determine required approval levels based on amount and context.
    
    Args:
        amount: Proposal amount
        currency: Currency code
        department: Department name
        category: Proposal category
        
    Returns:
        List of required approval levels in order
    """
    # Get thresholds for currency
    thresholds = APPROVAL_THRESHOLDS.get(
        currency,
        APPROVAL_THRESHOLDS["USD"]  # Default to USD
    )
    
    required_levels = []
    
    # Check department rules
    dept_rules = DEPARTMENT_RULES.get(department, {})
    skip_levels = dept_rules.get("skip_levels", [])
    pre_approved = dept_rules.get("pre_approved_budget", 0)
    
    # If within pre-approved budget, minimal approvals
    if amount <= pre_approved:
        if amount > pre_approved / 2:
            required_levels.append(ApprovalLevel.LEVEL_1)  # Department level approval
        return required_levels
    
    # Determine levels based on amount
    for level, threshold in thresholds.items():
        if level in skip_levels:
            continue
            
        if amount <= threshold:
            required_levels.append(level)
            break
        else:
            # Add this level and continue checking higher levels
            if level not in required_levels:
                required_levels.append(level)
    
    # Special case: CEO/Board approval for very large amounts
    if amount > thresholds[ApprovalLevel.LEVEL_7]:
        if ApprovalLevel.LEVEL_7 not in required_levels:
            required_levels.append(ApprovalLevel.LEVEL_7)
    
    return required_levels


def determine_approval_path(
    proposal: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Determine the complete approval path for a proposal.
    
    Args:
        proposal: Proposal data including amount, currency, department, etc.
        
    Returns:
        Dictionary with approval path details
    """
    amount = Decimal(str(proposal.get("amount", 0)))
    currency = proposal.get("currency", "USD")
    department = proposal.get("department")
    category = proposal.get("category")
    urgency = proposal.get("urgency", "normal")
    
    # Get required levels
    levels = get_approval_levels(amount, currency, department, category)
    
    # Check for fast-track eligibility
    is_fast_track = False
    if department in DEPARTMENT_RULES:
        fast_track_categories = DEPARTMENT_RULES[department].get(
            "fast_track_categories", []
        )
        if category in fast_track_categories:
            is_fast_track = True
    
    # Build approval path
    approval_path = {
        "levels": [level.value for level in levels],
        "estimated_days": len(levels) * 2 if not is_fast_track else len(levels),
        "is_fast_track": is_fast_track,
        "parallel_approvals": [],
        "sequential_approvals": []
    }
    
    # Determine parallel vs sequential approvals
    if len(levels) <= 2:
        # All sequential for simple cases
        approval_path["sequential_approvals"] = [level.value for level in levels]
    else:
        # First two can be parallel, rest sequential
        approval_path["parallel_approvals"] = [levels[0].value, levels[1].value]
        approval_path["sequential_approvals"] = [
            level.value for level in levels[2:]
        ]
    
    # Add urgency modifiers
    if urgency == "high":
        approval_path["estimated_days"] = max(1, approval_path["estimated_days"] // 2)
        approval_path["sla_hours"] = 24
    elif urgency == "critical":
        approval_path["estimated_days"] = 1
        approval_path["sla_hours"] = 4
    else:
        approval_path["sla_hours"] = 48
    
    # Add escalation rules
    approval_path["escalation_rules"] = {
        "timeout_hours": approval_path["sla_hours"],
        "escalate_to": levels[-1].value if levels else None,
        "auto_approve_if_no_response": is_fast_track and amount < 50000
    }
    
    return approval_path


def can_auto_approve(
    level: ApprovalLevel,
    amount: Decimal,
    currency: str,
    department: Optional[str] = None
) -> bool:
    """
    Check if a level can auto-approve based on amount.
    
    Args:
        level: Approval level
        amount: Proposal amount
        currency: Currency code
        department: Department name
        
    Returns:
        True if auto-approval is allowed
    """
    # Get thresholds
    thresholds = APPROVAL_THRESHOLDS.get(
        currency,
        APPROVAL_THRESHOLDS["USD"]
    )
    
    # Check department rules
    if department in DEPARTMENT_RULES:
        pre_approved = DEPARTMENT_RULES[department].get("pre_approved_budget", 0)
        if amount <= pre_approved:
            return True
    
    # Auto-approve if amount is less than 10% of level's threshold
    level_threshold = thresholds.get(level, float('inf'))
    return amount <= level_threshold * 0.1


def get_approval_permission(level: ApprovalLevel) -> str:
    """
    Get the permission key for a given approval level.

    Args:
        level: Approval level

    Returns:
        Permission key string
    """
    permission_mapping = {
        ApprovalLevel.LEVEL_1: "capex.approval.level_1",
        ApprovalLevel.LEVEL_2: "capex.approval.level_2",
        ApprovalLevel.LEVEL_3: "capex.approval.level_3",
        ApprovalLevel.LEVEL_4: "capex.approval.level_4",
        ApprovalLevel.LEVEL_5: "capex.approval.level_5",
        ApprovalLevel.LEVEL_6: "capex.approval.level_6",
        ApprovalLevel.LEVEL_7: "capex.approval.level_7"
    }
    return permission_mapping.get(level, "capex.approval.view")


def get_approvers_with_permission(
    level: ApprovalLevel,
    account_id: str,
    workspace_id: Optional[str] = None
) -> List[Dict[str, str]]:
    """
    Get list of users with the required permission for a given level.

    NOTE: This is a helper function that returns the permission requirement.
    The actual user lookup should be done in the service layer with database access.

    Args:
        level: Approval level
        account_id: Account ID
        workspace_id: Optional workspace ID

    Returns:
        List containing permission requirement info for service layer to query
    """
    permission = get_approval_permission(level)

    # Return permission requirement for service layer to process
    # The service layer will query users with this permission
    return [{
        "required_permission": permission,
        "account_id": account_id,
        "workspace_id": workspace_id,
        "level": level.value
    }]