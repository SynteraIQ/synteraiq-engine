"""
Approval Mapper - Transforms approval entities to response dictionaries

Clean architecture implementation:
- Converts approval rules and matrices to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
from decimal import Decimal
from uuid import UUID


class ApprovalMapper:
    """Maps approval entities to response dictionaries"""
    
    @staticmethod
    def to_approval_rule_dict(rule: Any) -> Dict[str, Any]:
        """
        Transform approval rule to response dictionary.
        
        Args:
            rule: CapexApprovalRule entity or dict
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(rule, dict):
            return {
                "id": str(rule.get("id")) if rule.get("id") else None,
                "name": rule.get("name"),
                "description": rule.get("description"),
                "category": rule.get("category"),
                "min_amount": ApprovalMapper._format_decimal(rule.get("min_amount")),
                "max_amount": ApprovalMapper._format_decimal(rule.get("max_amount")),
                "currency": rule.get("currency", "INR"),
                "approver_role": rule.get("approver_role"),
                "approver_level": rule.get("approver_level"),
                "approval_type": rule.get("approval_type", "sequential"),
                "is_active": rule.get("is_active", True),
                "priority": rule.get("priority", 0),
                "conditions": rule.get("conditions", {}),
                "workspace_id": str(rule.get("workspace_id")) if rule.get("workspace_id") else None,
                "account_id": str(rule.get("account_id")) if rule.get("account_id") else None,
                "created_at": ApprovalMapper._format_datetime(rule.get("created_at")),
                "updated_at": ApprovalMapper._format_datetime(rule.get("updated_at"))
            }
        else:
            return {
                "id": str(rule.id) if hasattr(rule, 'id') else None,
                "name": rule.name if hasattr(rule, 'name') else None,
                "description": rule.description if hasattr(rule, 'description') else None,
                "category": rule.category if hasattr(rule, 'category') else None,
                "min_amount": ApprovalMapper._format_decimal(rule.min_amount if hasattr(rule, 'min_amount') else None),
                "max_amount": ApprovalMapper._format_decimal(rule.max_amount if hasattr(rule, 'max_amount') else None),
                "currency": rule.currency if hasattr(rule, 'currency') else "INR",
                "approver_role": rule.approver_role if hasattr(rule, 'approver_role') else None,
                "approver_level": rule.approver_level if hasattr(rule, 'approver_level') else None,
                "approval_type": rule.approval_type if hasattr(rule, 'approval_type') else "sequential",
                "is_active": rule.is_active if hasattr(rule, 'is_active') else True,
                "priority": rule.priority if hasattr(rule, 'priority') else 0,
                "conditions": rule.conditions if hasattr(rule, 'conditions') else {},
                "workspace_id": str(rule.workspace_id) if hasattr(rule, 'workspace_id') and rule.workspace_id else None,
                "account_id": str(rule.account_id) if hasattr(rule, 'account_id') and rule.account_id else None,
                "created_at": ApprovalMapper._format_datetime(rule.created_at if hasattr(rule, 'created_at') else None),
                "updated_at": ApprovalMapper._format_datetime(rule.updated_at if hasattr(rule, 'updated_at') else None)
            }
    
    @staticmethod
    def to_approval_matrix_dict(matrix_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform approval matrix data to response dictionary.
        
        Args:
            matrix_data: Dictionary with approval matrix data
            
        Returns:
            Dictionary formatted for matrix response
        """
        return {
            "workspace_id": str(matrix_data.get("workspace_id")) if matrix_data.get("workspace_id") else None,
            "category": matrix_data.get("category"),
            "levels": matrix_data.get("levels", []),
            "rules": [ApprovalMapper.to_approval_rule_dict(rule) for rule in matrix_data.get("rules", [])],
            "effective_date": ApprovalMapper._format_datetime(matrix_data.get("effective_date")),
            "is_active": matrix_data.get("is_active", True),
            "metadata": matrix_data.get("metadata", {})
        }
    
    @staticmethod
    def to_approval_level_dict(level: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform approval level to response dictionary.
        
        Args:
            level: Dictionary with approval level data
            
        Returns:
            Dictionary formatted for level response
        """
        return {
            "level": level.get("level"),
            "name": level.get("name"),
            "role": level.get("role"),
            "min_amount": ApprovalMapper._format_decimal(level.get("min_amount")),
            "max_amount": ApprovalMapper._format_decimal(level.get("max_amount")),
            "approval_type": level.get("approval_type", "sequential"),
            "timeout_hours": level.get("timeout_hours", 48),
            "escalation_to": level.get("escalation_to"),
            "conditions": level.get("conditions", {}),
            "approvers": level.get("approvers", [])
        }
    
    @staticmethod
    def to_approval_request_dict(request_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform approval request to response dictionary.
        
        Args:
            request_data: Dictionary with approval request data
            
        Returns:
            Dictionary formatted for approval request response
        """
        return {
            "id": str(request_data.get("id")) if request_data.get("id") else None,
            "proposal_id": str(request_data.get("proposal_id")) if request_data.get("proposal_id") else None,
            "proposal_name": request_data.get("name", "Untitled Proposal"),
            "workflow_run_id": str(request_data.get("workflow_run_id")) if request_data.get("workflow_run_id") else None,
            "step_id": str(request_data.get("step_id")) if request_data.get("step_id") else None,
            "approver_id": str(request_data.get("approver_id")) if request_data.get("approver_id") else None,
            "approver_name": request_data.get("approver_name"),
            "approver_role": request_data.get("approver_role"),
            "status": request_data.get("status"),
            "decision": request_data.get("decision"),
            "comments": request_data.get("comments"),
            "amount": ApprovalMapper._format_decimal(request_data.get("amount")),
            "requested_at": ApprovalMapper._format_datetime(request_data.get("requested_at")),
            "decided_at": ApprovalMapper._format_datetime(request_data.get("decided_at")),
            "due_by": ApprovalMapper._format_datetime(request_data.get("due_by")),
            "metadata": request_data.get("metadata", {})
        }
    
    @staticmethod
    def to_approval_history_dict(history: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Transform approval history to response dictionary.
        
        Args:
            history: List of approval history entries
            
        Returns:
            Dictionary formatted for history response
        """
        return {
            "entries": [ApprovalMapper.to_approval_request_dict(entry) for entry in history],
            "total": len(history),
            "pending_count": sum(1 for h in history if h.get("status") == "pending"),
            "approved_count": sum(1 for h in history if h.get("decision") == "approved"),
            "rejected_count": sum(1 for h in history if h.get("decision") == "rejected")
        }
    
    @staticmethod
    def to_list_response_dict(rules: List[Any], total: int = 0) -> Dict[str, Any]:
        """
        Transform list of approval rules to list response dictionary.
        
        Args:
            rules: List of approval rule entities or dicts
            total: Total count for pagination
            
        Returns:
            Dictionary with rules list and metadata
        """
        return {
            "items": [ApprovalMapper.to_approval_rule_dict(rule) for rule in rules],
            "total": total,
            "count": len(rules)
        }
    
    @staticmethod
    def _format_decimal(value: Any) -> Optional[float]:
        """Format decimal value to float"""
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                return None
        return None
    
    @staticmethod
    def _format_datetime(dt: Any) -> Optional[str]:
        """Format datetime to ISO string"""
        if dt is None:
            return None
        if isinstance(dt, str):
            return dt
        if isinstance(dt, datetime):
            return dt.isoformat()
        return str(dt)