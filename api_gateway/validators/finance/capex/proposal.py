"""
Proposal Validator - Validates proposal requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional
from uuid import UUID
from datetime import datetime

from api_gateway.contracts.v1.finance.capex.proposal import (
    CreateProposalRequest,
    UpdateProposalRequest
)


class ProposalValidator:
    """Validates proposal-related requests using contracts"""
    
    @staticmethod
    def validate_create_proposal(data: Dict[str, Any]) -> Tuple[ Dict[str, Any], str]:
        """
        Validate create proposal request
        
        Args:
            data: Plain dictionary with proposal data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = CreateProposalRequest(**data)
            
            # Return validated data as dict, excluding request metadata
            return True, contract.to_service_dict(), ""
            
        except Exception as e:
            # Return the actual error message from Pydantic validation
            # This preserves the specific error details from the contract
            error_msg = str(e)
            
            # Handle Pydantic ValidationError with multiple errors
            if hasattr(e, 'errors'):
                # Get the first error for simplicity
                first_error = e.errors()[0] if e.errors() else {}
                error_msg = first_error.get('msg', str(e))
                
            return False, {}, error_msg
    
    @staticmethod
    def validate_update_proposal(data: Dict[str, Any]) -> Tuple[ Dict[str, Any], str]:
        """
        Validate update proposal request
        
        Args:
            data: Plain dictionary with proposal update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = UpdateProposalRequest(**data)
            
            # Return validated data as dict, excluding request metadata
            return True, contract.to_service_dict(exclude_unset=True), ""
            
        except Exception as e:
            # Return the actual error message from Pydantic validation
            # This preserves the specific error details from the contract
            error_msg = str(e)
            
            # Handle Pydantic ValidationError with multiple errors
            if hasattr(e, 'errors'):
                # Get the first error for simplicity
                first_error = e.errors()[0] if e.errors() else {}
                error_msg = first_error.get('msg', str(e))
                
            return False, {}, error_msg
    
    @staticmethod
    def validate_list_filters(
        page: int,
        page_size: int,
        status: Optional[str] = None,
        category: Optional[str] = None,
        priority: Optional[str] = None
    ) -> Tuple[ Dict[str, Any], str]:
        """
        Validate list proposals filters
        
        Args:
            page: Page number
            page_size: Items per page
            status: Optional status filter
            category: Optional category filter
            priority: Optional priority filter
            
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
        valid_statuses = ['draft', 'pending_approval', 'approved', 'rejected', 'returned', 'deleted']
        if status and status not in valid_statuses:
            return False, {}, f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        
        # Validate category if provided
        valid_categories = ['budgeted', 'unbudgeted']
        if category and category not in valid_categories:
            return False, {}, f"Invalid category. Must be one of: {', '.join(valid_categories)}"
        
        # Validate priority if provided
        valid_priorities = ['low', 'medium', 'high', 'critical']
        if priority and priority not in valid_priorities:
            return False, {}, f"Invalid priority. Must be one of: {', '.join(valid_priorities)}"
        
        return True, {
            "page": page,
            "page_size": page_size,
            "status": status,
            "category": category,
            "priority": priority
        }, ""
    
    @staticmethod
    def validate_submit_proposal(notes: Optional[str] = None) -> Tuple[ Dict[str, Any], str]:
        """
        Validate submit proposal request
        
        Args:
            notes: Optional submission notes
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Validate notes length if provided
        if notes and len(notes) > 1000:
            return False, {}, "Submission notes too long (max 1000 characters)"
        
        return True, {"notes": notes}, ""
    
    @staticmethod
    def validate_approve_proposal(comments: Optional[str] = None) -> Tuple[ Dict[str, Any], str]:
        """
        Validate approve proposal request
        
        Args:
            comments: Optional approval comments
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Validate comments length if provided
        if comments and len(comments) > 1000:
            return False, {}, "Approval comments too long (max 1000 characters)"
        
        return True, {"comments": comments}, ""
    
    @staticmethod
    def validate_reject_proposal(reason: str) -> Tuple[ Dict[str, Any], str]:
        """
        Validate reject proposal request
        
        Args:
            reason: Rejection reason
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Reason is required
        if not reason:
            return False, {}, "Rejection reason is required"
        
        # Validate reason length
        if len(reason) > 1000:
            return False, {}, "Rejection reason too long (max 1000 characters)"
        
        return True, {"reason": reason}, ""
    
    @staticmethod
    def validate_creation(data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate create proposal request - simplified interface for router compatibility
        
        Args:
            data: Plain dictionary with proposal data
            
        Returns:
            Validated data as dict
            
        Raises:
            ValidationException: If validation fails
        """
        from core_platform.exceptions.business import ValidationException
        
        is_valid, validated_data, error_msg = ProposalValidator.validate_create_proposal(data)
        
        if not is_valid:
            raise ValidationException(error_msg)
            
        return validated_data