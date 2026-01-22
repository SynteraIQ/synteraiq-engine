"""
Approval Validator - Validates approval-related requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional, List
from uuid import UUID
from datetime import datetime

from api_gateway.contracts.v1.finance.capex.approval import (
    ApproveProposalRequest,
    RejectProposalRequest,
    ReturnProposalRequest,
    DelegateApprovalRequest,
    EscalateApprovalRequest,
    CreateApprovalRuleRequest,
    UpdateApprovalRuleRequest
)


class ApprovalValidator:
    """Validates approval-related requests using contracts"""
    
    @staticmethod
    def validate_approve_proposal(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate approve proposal request
        
        Args:
            data: Plain dictionary with approval data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = ApproveProposalRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors from Pydantic
            if hasattr(e, 'errors'):
                errors = e.errors()
                if errors:
                    first_error = errors[0]
                    return False, {}, first_error.get('msg', str(e))
            
            return False, {}, f"Validation error: {str(e)}"
    
    @staticmethod
    def validate_reject_proposal(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate reject proposal request
        
        Args:
            data: Plain dictionary with rejection data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = RejectProposalRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            
            # Check for Pydantic validation errors
            if hasattr(e, 'errors'):
                errors = e.errors()
                if errors:
                    first_error = errors[0]
                    field = first_error.get('loc', [''])[0] if first_error.get('loc') else ''
                    error_type = first_error.get('type', '')
                    
                    if field == 'reason':
                        if 'missing' in error_type or 'required' in error_msg.lower():
                            return False, {}, "Rejection reason is required"
                        elif 'too_long' in error_type or 'max_length' in error_msg.lower():
                            return False, {}, "Rejection reason too long (max 1000 characters)"
                        elif 'too_short' in error_type or 'min_length' in error_msg.lower() or 'empty' in error_msg.lower():
                            return False, {}, "Rejection reason cannot be empty"
                        else:
                            return False, {}, f"Invalid reason: {first_error.get('msg', error_msg)}"
                    else:
                        return False, {}, first_error.get('msg', error_msg)
            
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_return_proposal(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate return proposal request
        
        Args:
            data: Plain dictionary with return data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = ReturnProposalRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "reason" in error_msg.lower():
                if "empty" in error_msg.lower():
                    return False, {}, "Return reason is required"
                else:
                    return False, {}, "Return reason too long (max 1000 characters)"
            elif "return_to_user_id" in error_msg.lower():
                return False, {}, "Invalid user ID format"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_delegate_approval(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate delegate approval request
        
        Args:
            data: Plain dictionary with delegation data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = DelegateApprovalRequest(**data)
            
            # Validate expiry date if provided
            if contract.expires_at and contract.expires_at < datetime.now():
                return False, {}, "Expiry date must be in the future"
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "delegate_to_user_id" in error_msg.lower():
                return False, {}, "Invalid delegate user ID"
            elif "reason" in error_msg.lower():
                return False, {}, "Delegation reason too long (max 500 characters)"
            elif "expires_at" in error_msg.lower():
                return False, {}, "Invalid expiry date format"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_escalate_approval(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate escalate approval request
        
        Args:
            data: Plain dictionary with escalation data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = EscalateApprovalRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "escalate_to_role" in error_msg.lower():
                return False, {}, "Invalid escalation role. Must be one of: gm, vp, evp, deputy_ceo, ceo, cfo, board"
            elif "reason" in error_msg.lower():
                if "empty" in error_msg.lower():
                    return False, {}, "Escalation reason is required"
                else:
                    return False, {}, "Escalation reason too long (max 1000 characters)"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_create_rule(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate create approval rule request
        
        Args:
            data: Plain dictionary with rule data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = CreateApprovalRuleRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "name" in error_msg.lower():
                return False, {}, "Rule name is required (1-100 characters)"
            elif "category" in error_msg.lower():
                return False, {}, "Category must be 'budgeted' or 'unbudgeted'"
            elif "min_amount" in error_msg.lower():
                return False, {}, "Minimum amount must be non-negative"
            elif "max_amount" in error_msg.lower():
                return False, {}, "Maximum amount must be greater than minimum amount"
            elif "approver_role" in error_msg.lower():
                return False, {}, "Approver role is required"
            elif "approver_level" in error_msg.lower():
                return False, {}, "Approver level must be between 1 and 10"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_update_rule(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate update approval rule request
        
        Args:
            data: Plain dictionary with rule update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = UpdateApprovalRuleRequest(**data)
            
            # Return validated data as dict (exclude unset fields)
            return True, contract.dict(exclude_unset=True), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "name" in error_msg.lower():
                return False, {}, "Rule name must be 1-100 characters"
            elif "min_amount" in error_msg.lower():
                return False, {}, "Minimum amount must be non-negative"
            elif "max_amount" in error_msg.lower():
                return False, {}, "Invalid maximum amount"
            elif "approver_level" in error_msg.lower():
                return False, {}, "Approver level must be between 1 and 10"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_list_filters(
        status: Optional[str] = None,
        category: Optional[str] = None,
        amount_min: Optional[float] = None,
        amount_max: Optional[float] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate list approvals filters
        
        Args:
            status: Optional status filter
            category: Optional category filter
            amount_min: Optional minimum amount filter
            amount_max: Optional maximum amount filter
            page: Page number
            page_size: Items per page
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Validate page
        if page < 1:
            return False, {}, "Page must be greater than 0"
        
        # Validate page_size
        if page_size < 1 or page_size > 100:
            return False, {}, "Page size must be between 1 and 100"
        
        # Validate status if provided
        valid_statuses = ['pending', 'in_progress', 'completed', 'expired', 'cancelled']
        if status and status not in valid_statuses:
            return False, {}, f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        
        # Validate category if provided
        valid_categories = ['budgeted', 'unbudgeted']
        if category and category not in valid_categories:
            return False, {}, f"Invalid category. Must be one of: {', '.join(valid_categories)}"
        
        # Validate amounts
        if amount_min is not None and amount_min < 0:
            return False, {}, "Minimum amount cannot be negative"
        
        if amount_max is not None and amount_max < 0:
            return False, {}, "Maximum amount cannot be negative"
        
        if amount_min is not None and amount_max is not None and amount_min > amount_max:
            return False, {}, "Minimum amount cannot be greater than maximum amount"
        
        return True, {
            "status": status,
            "category": category,
            "amount_min": amount_min,
            "amount_max": amount_max,
            "page": page,
            "page_size": page_size
        }, ""