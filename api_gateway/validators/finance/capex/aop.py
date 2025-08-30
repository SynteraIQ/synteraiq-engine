"""
AOP Validator - Validates AOP-related requests using contracts

This layer validates plain dicts against Pydantic contracts
without exposing Pydantic models to the router.
"""

from typing import Dict, Any, Tuple, Optional, List
from uuid import UUID
from decimal import Decimal

from api_gateway.contracts.v1.finance.capex.aop import (
    CreateAOPProjectRequest,
    UpdateAOPProjectRequest,
    AOPProjectWithYearsCreate,
    AOPProjectWithYearsUpdate,
    AOPUploadRequest,
    AOPProjectYearRequest
)


class AOPValidator:
    """Validates AOP-related requests using contracts"""
    
    @staticmethod
    def validate_create_project(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate create AOP project request
        
        Args:
            data: Plain dictionary with project data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = CreateAOPProjectRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "name" in error_msg.lower():
                return False, {}, "Project name is required and must be 3-255 characters"
            elif "project_no" in error_msg.lower():
                return False, {}, "Project number format is invalid"
            elif "dept_code" in error_msg.lower():
                return False, {}, "Department code is required"
            elif "category" in error_msg.lower():
                return False, {}, "Invalid project category"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_update_project(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate update AOP project request
        
        Args:
            data: Plain dictionary with project update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = UpdateAOPProjectRequest(**data)
            
            # Return validated data as dict (exclude unset fields)
            return True, contract.dict(exclude_unset=True), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "name" in error_msg.lower():
                return False, {}, "Project name must be 3-255 characters"
            elif "category" in error_msg.lower():
                return False, {}, "Invalid project category"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_project_with_years_create(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate create project with years request
        
        Args:
            data: Plain dictionary with project and years data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = AOPProjectWithYearsCreate(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            error_msg = str(e)
            if "project" in error_msg.lower():
                return False, {}, "Project data is required"
            elif "years" in error_msg.lower():
                return False, {}, "Year allocation data format is invalid"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_project_with_years_update(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate update project with years request
        
        Args:
            data: Plain dictionary with project and years update data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = AOPProjectWithYearsUpdate(**data)
            
            # Return validated data as dict
            return True, contract.dict(exclude_unset=True), ""
            
        except Exception as e:
            error_msg = str(e)
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_project_year(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate project year allocation request
        
        Args:
            data: Plain dictionary with year allocation data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = AOPProjectYearRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "fiscal_year" in error_msg.lower():
                return False, {}, "Fiscal year must be between 2020 and 2050"
            elif "currency" in error_msg.lower():
                return False, {}, "Currency code must be 3 characters"
            elif "exchange_rate" in error_msg.lower():
                return False, {}, "Exchange rate must be positive"
            elif "planned" in error_msg.lower() or "actuals" in error_msg.lower():
                return False, {}, "Budget amounts must be non-negative"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_upload_request(data: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate AOP upload request
        
        Args:
            data: Plain dictionary with upload data
            
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        try:
            # Use Pydantic contract for validation
            contract = AOPUploadRequest(**data)
            
            # Return validated data as dict
            return True, contract.dict(), ""
            
        except Exception as e:
            # Extract field-specific errors
            error_msg = str(e)
            if "file_name" in error_msg.lower():
                return False, {}, "File name is required"
            elif "file_type" in error_msg.lower():
                return False, {}, "Invalid file type"
            elif "file_size" in error_msg.lower():
                return False, {}, "File size must be positive"
            return False, {}, f"Validation error: {error_msg}"
    
    @staticmethod
    def validate_list_filters(
        status: Optional[str] = None,
        category: Optional[str] = None,
        dept_code: Optional[str] = None,
        fiscal_year: Optional[int] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate list projects filters
        
        Returns:
            Tuple of (is_valid, validated_data, error_message)
        """
        # Validate page
        if page < 1:
            return False, {}, "Page must be greater than 0"
        
        # Validate page_size
        if page_size < 1 or page_size > 100:
            return False, {}, "Page size must be between 1 and 100"
        
        # Validate fiscal year
        if fiscal_year and (fiscal_year < 2020 or fiscal_year > 2050):
            return False, {}, "Fiscal year must be between 2020 and 2050"
        
        # Validate search length
        if search and len(search) > 200:
            return False, {}, "Search term too long (max 200 characters)"
        
        # Validate status
        if status:
            valid_statuses = ["active", "inactive", "completed", "cancelled", "on_hold"]
            if status not in valid_statuses:
                return False, {}, f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        
        # Validate category
        if category:
            valid_categories = ["infrastructure", "software", "hardware", "maintenance", "other"]
            if category not in valid_categories:
                return False, {}, f"Invalid category. Must be one of: {', '.join(valid_categories)}"
        
        return True, {
            "status": status,
            "category": category,
            "dept_code": dept_code,
            "fiscal_year": fiscal_year,
            "search": search,
            "page": page,
            "page_size": page_size
        }, ""
    
    @staticmethod
    def validate_project_id(project_id: str) -> Tuple[bool, UUID, str]:
        """
        Validate project ID format
        
        Args:
            project_id: Project ID to validate
            
        Returns:
            Tuple of (is_valid, uuid_value, error_message)
        """
        try:
            uuid_val = UUID(project_id)
            return True, uuid_val, ""
        except ValueError:
            return False, None, "Invalid project ID format"
    
    @staticmethod
    def validate_file_upload_metadata(
        filename: str,
        content_type: str,
        file_size: int
    ) -> Tuple[bool, str]:
        """
        Validate file upload metadata
        
        Args:
            filename: Name of uploaded file
            content_type: MIME type
            file_size: Size in bytes
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Validate file size (max 50MB)
        if file_size > 50 * 1024 * 1024:
            return False, "File size exceeds 50MB limit"
        
        # Validate filename
        if not filename or len(filename) > 255:
            return False, "Invalid filename (max 255 characters)"
        
        # Validate content type
        allowed_types = [
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # .xlsx
            "application/vnd.ms-excel",  # .xls
            "text/csv",  # .csv
            "application/json"  # .json
        ]
        
        if content_type not in allowed_types:
            return False, "Invalid file type. Only Excel, CSV, and JSON files are allowed"
        
        return True, ""