"""
CapEx approval level configuration and logic.
"""
from typing import Dict, Any, List, Optional
from decimal import Decimal
from enum import Enum


class ApprovalLevel(Enum):
    """Approval levels for CapEx proposals."""
    DEPARTMENT_HEAD = "department_head"
    FINANCE_MANAGER = "finance_manager"
    FINANCE_DIRECTOR = "finance_director"
    CFO = "cfo"
    CEO = "ceo"
    BOARD = "board"


# Approval thresholds by currency (converted to USD equivalent)
APPROVAL_THRESHOLDS = {
    "USD": {
        ApprovalLevel.DEPARTMENT_HEAD: 50000,
        ApprovalLevel.FINANCE_MANAGER: 100000,
        ApprovalLevel.FINANCE_DIRECTOR: 250000,
        ApprovalLevel.CFO: 500000,
        ApprovalLevel.CEO: 1000000,
        ApprovalLevel.BOARD: 5000000
    },
    "INR": {
        ApprovalLevel.DEPARTMENT_HEAD: 4000000,    # ~50K USD
        ApprovalLevel.FINANCE_MANAGER: 8000000,    # ~100K USD
        ApprovalLevel.FINANCE_DIRECTOR: 20000000,  # ~250K USD
        ApprovalLevel.CFO: 40000000,               # ~500K USD
        ApprovalLevel.CEO: 80000000,               # ~1M USD
        ApprovalLevel.BOARD: 400000000             # ~5M USD
    },
    "EUR": {
        ApprovalLevel.DEPARTMENT_HEAD: 45000,
        ApprovalLevel.FINANCE_MANAGER: 90000,
        ApprovalLevel.FINANCE_DIRECTOR: 225000,
        ApprovalLevel.CFO: 450000,
        ApprovalLevel.CEO: 900000,
        ApprovalLevel.BOARD: 4500000
    }
}

# Department-specific rules
DEPARTMENT_RULES = {
    "IT": {
        "pre_approved_budget": 100000,
        "skip_levels": [ApprovalLevel.FINANCE_MANAGER],
        "fast_track_categories": ["software", "hardware", "cloud"]
    },
    "Operations": {
        "pre_approved_budget": 50000,
        "skip_levels": [],
        "fast_track_categories": ["maintenance", "safety"]
    },
    "R&D": {
        "pre_approved_budget": 200000,
        "skip_levels": [ApprovalLevel.DEPARTMENT_HEAD],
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
            required_levels.append(ApprovalLevel.DEPARTMENT_HEAD)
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
    
    # Special case: Board approval for very large amounts
    if amount > thresholds[ApprovalLevel.BOARD]:
        if ApprovalLevel.BOARD not in required_levels:
            required_levels.append(ApprovalLevel.BOARD)
    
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


def get_approver_list(
    level: ApprovalLevel,
    department: Optional[str] = None
) -> List[str]:
    """
    Get list of approvers for a given level.
    
    In production, this would query the organization structure.
    
    Args:
        level: Approval level
        department: Department name
        
    Returns:
        List of approver IDs/emails
    """
    # Mock implementation - in production, query org structure
    approvers = {
        ApprovalLevel.DEPARTMENT_HEAD: [
            f"{department.lower()}_head@example.com" if department else "dept_head@example.com"
        ],
        ApprovalLevel.FINANCE_MANAGER: ["finance_manager@example.com"],
        ApprovalLevel.FINANCE_DIRECTOR: ["finance_director@example.com"],
        ApprovalLevel.CFO: ["cfo@example.com"],
        ApprovalLevel.CEO: ["ceo@example.com"],
        ApprovalLevel.BOARD: [
            "board_member1@example.com",
            "board_member2@example.com",
            "board_member3@example.com"
        ]
    }
    
    return approvers.get(level, [])