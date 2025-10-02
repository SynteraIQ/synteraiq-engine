"""
AOP Entity to Response Mapper

Clean architecture implementation:
- Converts AOP entities to plain dictionaries
- No Pydantic models exposed to routers
- Handles field formatting and transformations
"""

from typing import List, Dict, Any, Optional
from decimal import Decimal
from datetime import datetime
from uuid import UUID

# Import AOP contracts
from api_gateway.contracts.v1.finance.capex.aop import AOPUploadHistoryResponse

# Import AOP entities (with fallback)
try:
    from core_platform.entities.finance.aop import AOPProject, AOPProjectYear
except ImportError:
    AOPProject = None
    AOPProjectYear = None


class AOPMapper:
    """Mapper for AOP entities to response models."""
    
    @staticmethod
    def format_amount(amount: float, unit: str = "lacs", currency: str = "INR") -> str:
        """
        Format amount with currency and unit.
        
        Args:
            amount: The amount to format
            unit: The unit (actual, thousands, lacs, millions, crores)
            currency: The currency code
            
        Returns:
            Formatted string like "INR 50.5 Lacs"
        """
        if unit == "lacs":
            formatted = f"{amount / 100000:.2f} Lacs"
        elif unit == "crores":
            formatted = f"{amount / 10000000:.2f} Cr"
        elif unit == "millions":
            formatted = f"{amount / 1000000:.2f} M"
        elif unit == "thousands":
            formatted = f"{amount / 1000:.2f} K"
        else:  # actual
            formatted = f"{amount:,.2f}"
        
        return f"{currency} {formatted}"
    
    @staticmethod
    def to_project_dict(project: Any) -> Dict[str, Any]:
        """
        Transform AOP project to response dictionary.
        
        Args:
            project: AOPProject entity or dict
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(project, dict):
            return {
                "id": str(project.get("id")) if project.get("id") else None,
                "project_no": project.get("project_no"),
                "name": project.get("name"),
                "description": project.get("description"),
                "category": project.get("category"),
                "status": project.get("status"),
                "priority": project.get("priority"),
                "start_date": AOPMapper._format_date(project.get("start_date")),
                "end_date": AOPMapper._format_date(project.get("end_date")),
                "total_budget": float(project.get("total_budget", 0)),
                "total_spent": float(project.get("total_spent", 0)),
                "currency": project.get("currency", "INR"),
                "created_at": AOPMapper._format_datetime(project.get("created_at")),
                "updated_at": AOPMapper._format_datetime(project.get("updated_at")),
                "created_by": str(project.get("created_by")) if project.get("created_by") else None,
                "updated_by": str(project.get("updated_by")) if project.get("updated_by") else None,
                "workspace_id": str(project.get("workspace_id")) if project.get("workspace_id") else None,
                "account_id": str(project.get("account_id")) if project.get("account_id") else None,
                "year_allocations": project.get("year_allocations", []) or project.get("years", [])
            }
        else:
            return {
                # Base identifiers
                "id": str(project.id) if hasattr(project, 'id') else None,
                "account_id": str(project.account_id) if hasattr(project, 'account_id') and project.account_id else None,
                "workspace_id": str(project.workspace_id) if hasattr(project, 'workspace_id') and project.workspace_id else None,
                
                # Department Association
                "department_id": str(project.department_id) if hasattr(project, 'department_id') and project.department_id else None,
                "department_name": project.department_entity.name if hasattr(project, 'department_entity') and project.department_entity else None,
                
                # Project Identification
                "project_no": project.project_no if hasattr(project, 'project_no') else None,
                "name": project.name if hasattr(project, 'name') else None,
                "description": project.description if hasattr(project, 'description') else None,
                
                # Project Classification
                "type": project.type if hasattr(project, 'type') else None,
                "nature": project.nature if hasattr(project, 'nature') else None,
                "priority": project.priority if hasattr(project, 'priority') else None,
                "category": project.category if hasattr(project, 'category') else None,
                "location": project.location if hasattr(project, 'location') else None,
                "status": project.status if hasattr(project, 'status') else None,
                
                # WBS Information
                "io_wbs_issued": project.io_wbs_issued if hasattr(project, 'io_wbs_issued') else False,
                "wbs_number": project.wbs_number if hasattr(project, 'wbs_number') else None,
                
                # Planning Information
                "covered_in_mytp": project.covered_in_mytp if hasattr(project, 'covered_in_mytp') else False,
                "fiscal_year": project.fiscal_year if hasattr(project, 'fiscal_year') else None,
                
                # Computed properties
                "is_active": project.is_active if hasattr(project, 'is_active') else None,
                "has_wbs": project.has_wbs if hasattr(project, 'has_wbs') else None,
                
                # Legacy fields for backward compatibility (if they exist)
                "start_date": AOPMapper._format_date(project.start_date if hasattr(project, 'start_date') else None),
                "end_date": AOPMapper._format_date(project.end_date if hasattr(project, 'end_date') else None),
                "total_budget": float(project.total_budget) if hasattr(project, 'total_budget') and project.total_budget else 0,
                "total_spent": float(project.total_spent) if hasattr(project, 'total_spent') and project.total_spent else 0,
                "currency": project.currency if hasattr(project, 'currency') else "INR",
                
                # Audit fields
                "created_at": AOPMapper._format_datetime(project.created_at if hasattr(project, 'created_at') else None),
                "updated_at": AOPMapper._format_datetime(project.updated_at if hasattr(project, 'updated_at') else None),
                "created_by": str(project.created_by) if hasattr(project, 'created_by') and project.created_by else None,
                "updated_by": str(project.updated_by) if hasattr(project, 'updated_by') and project.updated_by else None,
                "deleted_at": AOPMapper._format_datetime(project.deleted_at if hasattr(project, 'deleted_at') else None),
                
                # Relationships
                "year_allocations": AOPMapper._get_year_allocations(project)
            }
    
    @staticmethod
    def to_project_year_dict(year: Any) -> Dict[str, Any]:
        """
        Transform AOP project year to response dictionary.
        
        Args:
            year: AOPProjectYear entity or dict
            
        Returns:
            Dictionary formatted for API response
        """
        if isinstance(year, dict):
            return {
                "id": str(year.get("id")) if year.get("id") else None,
                "project_id": str(year.get("project_id")) if year.get("project_id") else None,
                "fiscal_year": year.get("fiscal_year"),
                "currency": year.get("currency", "INR"),
                "exchange_rate": float(year.get("exchange_rate", 1.0)),
                "amount_in_currency": float(year.get("amount_in_currency", 0)),
                "planned": float(year.get("planned", 0)),
                "actuals_till_date": float(year.get("actuals_till_date", 0)),
                "estimate": float(year.get("estimate", 0)),
                "likely": float(year.get("likely", 0)),
                "approved": float(year.get("approved", 0)),
                "created_at": AOPMapper._format_datetime(year.get("created_at")),
                "updated_at": AOPMapper._format_datetime(year.get("updated_at"))
            }
        else:
            return {
                "id": str(year.id) if hasattr(year, 'id') else None,
                "project_id": str(year.project_id) if hasattr(year, 'project_id') and year.project_id else None,
                "fiscal_year": year.fiscal_year if hasattr(year, 'fiscal_year') else None,
                "currency": year.currency if hasattr(year, 'currency') else "INR",
                "exchange_rate": float(year.exchange_rate) if hasattr(year, 'exchange_rate') and year.exchange_rate else 1.0,
                "amount_in_currency": float(year.amount_in_currency) if hasattr(year, 'amount_in_currency') and year.amount_in_currency else 0,
                "planned": float(year.planned) if hasattr(year, 'planned') and year.planned else 0,
                "actuals_till_date": float(year.actuals_till_date) if hasattr(year, 'actuals_till_date') and year.actuals_till_date else 0,
                "estimate": float(year.estimate) if hasattr(year, 'estimate') and year.estimate else 0,
                "likely": float(year.likely) if hasattr(year, 'likely') and year.likely else 0,
                "approved": float(year.approved) if hasattr(year, 'approved') and year.approved else 0,
                "created_at": AOPMapper._format_datetime(year.created_at if hasattr(year, 'created_at') else None),
                "updated_at": AOPMapper._format_datetime(year.updated_at if hasattr(year, 'updated_at') else None)
            }
    
    @staticmethod
    def to_project_response_dict(project_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform project with years to complete response dictionary.
        
        Args:
            project_data: Dict[str, Any]ionary with project and optional year allocations
            
        Returns:
            Dictionary formatted for complete project response
        """
        project = project_data.get("project", project_data)
        years = project_data.get("year_allocations", project_data.get("years", []))
        
        # Get base project dict
        project_dict = AOPMapper.to_project_dict(project)
        
        # Add year allocations
        if years:
            project_dict["year_allocations"] = [AOPMapper.to_project_year_dict(year) for year in years]
        
        # Add computed fields if available
        if "computed_fields" in project_data:
            computed = project_data["computed_fields"]
            project_dict.update({
                "balance": float(computed.get("balance", 0)),
                "total_current_plan": float(computed.get("total_current_plan", 0)),
                "fy25_actual_likely": float(computed.get("fy25_actual_likely", 0)),
                "utilization_percentage": float(computed.get("utilization_percentage", 0))
            })
        
        return project_dict
    
    @staticmethod
    def to_upload_history_dict(upload: Any) -> Dict[str, Any]:
        """
        Transform upload history to response dictionary.
        
        Args:
            upload: AOPUploadHistory entity or dict
            
        Returns:
            Dictionary formatted for upload history response
        """
        if isinstance(upload, dict):
            return {
                "id": str(upload.get("id")) if upload.get("id") else None,
                "file_name": upload.get("file_name"),
                "file_type": upload.get("file_type"),
                "file_size": upload.get("file_size"),
                "upload_status": upload.get("upload_status"),
                "records_processed": upload.get("records_processed", 0),
                "records_successful": upload.get("records_successful", 0),
                "records_failed": upload.get("records_failed", 0),
                "error_details": upload.get("error_details", {}),
                "uploaded_by": str(upload.get("uploaded_by")) if upload.get("uploaded_by") else None,
                "uploaded_at": AOPMapper._format_datetime(upload.get("uploaded_at")),
                "processed_at": AOPMapper._format_datetime(upload.get("processed_at")),
                "account_id": str(upload.get("account_id")) if upload.get("account_id") else None,
                "workspace_id": str(upload.get("workspace_id")) if upload.get("workspace_id") else None
            }
        else:
            return {
                "id": str(upload.id) if hasattr(upload, 'id') else None,
                "file_name": upload.file_name if hasattr(upload, 'file_name') else None,
                "file_type": upload.file_type if hasattr(upload, 'file_type') else None,
                "file_size": upload.file_size if hasattr(upload, 'file_size') else None,
                "upload_status": upload.upload_status if hasattr(upload, 'upload_status') else None,
                "records_processed": upload.records_processed if hasattr(upload, 'records_processed') else 0,
                "records_successful": upload.records_successful if hasattr(upload, 'records_successful') else 0,
                "records_failed": upload.records_failed if hasattr(upload, 'records_failed') else 0,
                "error_details": upload.error_details if hasattr(upload, 'error_details') else {},
                "uploaded_by": str(upload.uploaded_by) if hasattr(upload, 'uploaded_by') and upload.uploaded_by else None,
                "uploaded_at": AOPMapper._format_datetime(upload.uploaded_at if hasattr(upload, 'uploaded_at') else None),
                "processed_at": AOPMapper._format_datetime(upload.processed_at if hasattr(upload, 'processed_at') else None),
                "account_id": str(upload.account_id) if hasattr(upload, 'account_id') and upload.account_id else None,
                "workspace_id": str(upload.workspace_id) if hasattr(upload, 'workspace_id') and upload.workspace_id else None
            }
    
    @staticmethod
    def to_project_list_response_dict(
        projects: List[Any], 
        total: int, 
        page: int = 1, 
        page_size: int = 20
    ) -> Dict[str, Any]:
        """
        Transform list of projects to list response dictionary.
        
        Args:
            projects: List of project entities
            total: Total count for pagination
            page: Current page number
            page_size: Items per page
            
        Returns:
            Dictionary with projects list and pagination metadata
        """
        items = [AOPMapper.to_project_dict(project) for project in projects]
        has_more = (page * page_size) < total
        
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": has_more
        }
    
    @staticmethod
    def to_upload_list_response_dict(
        uploads: List[Any], 
        total: int, 
        page: int = 1, 
        page_size: int = 20
    ) -> Dict[str, Any]:
        """
        Transform list of uploads to list response dictionary.
        
        Args:
            uploads: List of upload history entities
            total: Total count for pagination
            page: Current page number
            page_size: Items per page
            
        Returns:
            Dictionary with uploads list and pagination metadata
        """
        items = [AOPMapper.to_upload_history_dict(upload) for upload in uploads]
        has_more = (page * page_size) < total
        
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": has_more
        }
    
    @staticmethod
    def to_dashboard_metrics_dict(metrics: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform dashboard metrics to response dictionary.
        
        Args:
            metrics: Dict[str, Any]ionary with dashboard metrics
            
        Returns:
            Dictionary formatted for dashboard response
        """
        return {
            "total_projects": metrics.get("total_projects", 0),
            "active_projects": metrics.get("active_projects", 0),
            "completed_projects": metrics.get("completed_projects", 0),
            "total_budget_allocated": float(metrics.get("total_budget_allocated", 0)),
            "total_budget_spent": float(metrics.get("total_budget_spent", 0)),
            "budget_utilization_percentage": float(metrics.get("budget_utilization_percentage", 0)),
            "projects_by_category": metrics.get("projects_by_category", {}),
            "projects_by_status": metrics.get("projects_by_status", {}),
            "monthly_spend_trend": metrics.get("monthly_spend_trend", []),
            "top_spending_departments": metrics.get("top_spending_departments", []),
            "budget_variance_analysis": metrics.get("budget_variance_analysis", {}),
            "generated_at": AOPMapper._format_datetime(metrics.get("generated_at"))
        }
    
    @staticmethod
    def _format_date(dt: Any) -> Optional[str]:
        """Format date to ISO string (date only)"""
        if dt is None:
            return None
        if isinstance(dt, str):
            return dt
        if hasattr(dt, 'date'):
            return dt.date().isoformat()
        if hasattr(dt, 'isoformat'):
            return dt.isoformat()[:10]  # Extract date part only
        return str(dt)
    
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
    
    @staticmethod
    def determine_unit(amount: float) -> str:
        """
        Determine appropriate unit based on amount size.
        
        For Indian context:
        - Less than 1 Lac: actual
        - 1 Lac to 1 Crore: lacs
        - Above 1 Crore: crores
        """
        if amount < 100000:  # Less than 1 Lac
            return "actual"
        elif amount < 10000000:  # Less than 1 Crore
            return "lacs"
        else:
            return "crores"
    
    @staticmethod
    def to_year_response(year: Any) -> Dict[str, Any]:
        """
        Convert AOPProjectYear entity to response dictionary.
        
        Args:
            year: AOPProjectYear entity
            
        Returns:
            Dictionary suitable for AOPProjectYearResponse
        """
        return {
            'id': year.id,
            'project_id': year.project_id,
            'fiscal_year': year.fiscal_year,
            'currency': 'USD',  # Default currency
            'exchange_rate': Decimal('1.0'),
            'amount_in_currency': None,
            'amount_in_base': None,
            'planned': year.planned or Decimal('0'),
            'actuals_till_date': year.actuals_till_date or Decimal('0'),
            'estimate': year.estimate or Decimal('0'),
            'likely': year.likely or Decimal('0'),
            'approved': year.approved or Decimal('0'),
            'created_at': year.created_at,
            'updated_at': year.updated_at
        }
    
    @staticmethod
    def _get_year_allocations(project: Any) -> List[Dict[str, Any]]:
        """
        Get year allocations for a project from the years relationship.
        
        Args:
            project: AOPProject entity
            
        Returns:
            List of year allocation dictionaries
        """
        if not hasattr(project, 'years') or not project.years:
            return []
        
        year_allocations = []
        for year in project.years:
            year_dict = {
                "id": str(year.id) if hasattr(year, 'id') else None,
                "fiscal_year": year.fiscal_year if hasattr(year, 'fiscal_year') else None,
                "planned": float(year.planned) if hasattr(year, 'planned') and year.planned else 0.0,
                "actuals_till_date": float(year.actuals_till_date) if hasattr(year, 'actuals_till_date') and year.actuals_till_date else 0.0,
                "estimate": float(year.estimate) if hasattr(year, 'estimate') and year.estimate else 0.0,
                "likely": float(year.likely) if hasattr(year, 'likely') and year.likely else 0.0,
                "approved": float(year.approved) if hasattr(year, 'approved') and year.approved else 0.0,
                "balance": float(year.balance) if hasattr(year, 'balance') else 0.0,
                "variance": float(year.variance) if hasattr(year, 'variance') else 0.0,
                "created_at": AOPMapper._format_datetime(year.created_at if hasattr(year, 'created_at') else None),
                "updated_at": AOPMapper._format_datetime(year.updated_at if hasattr(year, 'updated_at') else None)
            }
            year_allocations.append(year_dict)
        
        # Sort by fiscal year for consistent ordering
        return sorted(year_allocations, key=lambda x: x['fiscal_year'] or 0)
        
    
    @staticmethod
    def to_project_response(project: Any) -> Dict[str, Any]:
        """
        Convert AOPProject entity to AOPProjectResponse.
        
        IMPORTANT: This mapper ensures ALL computed properties from the entity
        are included in the response. This includes:
        - total_budget (computed from year allocations)
        - total_planned (sum of planned amounts)
        - total_approved (sum of approved amounts)
        - total_actuals (sum of actuals)
        - utilization_percentage (actuals/budget ratio)
        
        Args:
            project: AOPProject entity with optional years relationship
            
        Returns:
            AOPProjectResponse instance with all computed properties
        """
        # Build the base project dictionary
        project_dict = {
            'id': project.id,
            'account_id': project.account_id,
            'dept_id': project.department_id,  # Map department_id to dept_id for backward compatibility
            'project_no': project.project_no,
            'name': project.name,
            'description': project.description,
            'department_id': project.department_id,
            'department_name': None,  # Will be populated if relationship is loaded
            'type': project.type or 'capex',
            'nature': project.nature or 'new',
            'priority': project.priority or 'medium',
            'category': project.category,
            'io_wbs_issued': project.io_wbs_issued or False,
            'wbs_number': project.wbs_number,
            'covered_in_mytp': project.covered_in_mytp or False,
            'status': project.status or 'draft',
            'created_at': project.created_at,
            'updated_at': project.updated_at,
            'deleted_at': project.deleted_at,
            'years': []
        }
        
        # Add department name if the relationship is loaded
        if hasattr(project, 'department_entity') and project.department_entity:
            project_dict['department_name'] = project.department_entity.name
        
        # Add year allocations if present
        if hasattr(project, 'years') and project.years:
            project_dict['years'] = [
                AOPMapper.to_year_response(year) 
                for year in project.years
            ]
        
        # IMPORTANT: Compute totals here in the mapper, not in the contract
        # Contracts should be simple DTOs without business logic
        # The mapper is responsible for computing these values from the entity
        
        # Compute raw totals from the entity's computed properties
        if hasattr(project, 'total_budget'):
            raw_total_budget = float(project.total_budget)
        else:
            # Fallback: compute from years if entity property not available
            raw_total_budget = float(sum(year.planned for year in project.years)) if project.years else 0.0
        
        if hasattr(project, 'total_planned'):
            raw_total_planned = float(project.total_planned)
        else:
            raw_total_planned = float(sum(year.planned for year in project.years)) if project.years else 0.0
            
        if hasattr(project, 'total_approved'):
            raw_total_approved = float(project.total_approved)
        else:
            raw_total_approved = float(sum(year.approved for year in project.years)) if project.years else 0.0
            
        if hasattr(project, 'total_actuals'):
            raw_total_actuals = float(project.total_actuals)
        else:
            raw_total_actuals = float(sum(year.actuals_till_date for year in project.years)) if project.years else 0.0
        
        # Calculate raw balance
        raw_balance = raw_total_planned - raw_total_actuals
        
        # Determine currency (default to INR for Indian context)
        currency = "INR"
        if hasattr(project, 'currency'):
            currency = project.currency or "INR"
        elif project.years and len(project.years) > 0:
            # Try to get from first year's currency if it has the attribute
            first_year = project.years[0]
            if hasattr(first_year, 'currency'):
                currency = first_year.currency or "INR"
        
        # Determine appropriate unit based on the largest amount
        max_amount = max(raw_total_budget, raw_total_planned, raw_total_approved, raw_total_actuals, 0)
        unit = AOPMapper.determine_unit(max_amount) if max_amount > 0 else "actual"
        
        # Set currency and unit
        project_dict['currency'] = currency
        project_dict['amount_unit'] = unit
        
        # Convert amounts to the specified unit
        divisor = 1.0
        if unit == "lacs":
            divisor = 100000.0
        elif unit == "crores":
            divisor = 10000000.0
        elif unit == "millions":
            divisor = 1000000.0
        elif unit == "thousands":
            divisor = 1000.0
        
        # Set converted amounts
        project_dict['total_budget'] = raw_total_budget / divisor
        project_dict['total_planned'] = raw_total_planned / divisor
        project_dict['total_approved'] = raw_total_approved / divisor
        project_dict['total_actuals'] = raw_total_actuals / divisor
        project_dict['balance'] = raw_balance / divisor
        
        # Create display strings
        project_dict['total_budget_display'] = AOPMapper.format_amount(raw_total_budget, unit, currency)
        project_dict['total_actuals_display'] = AOPMapper.format_amount(raw_total_actuals, unit, currency)
        
        return project_dict
    
    @staticmethod
    def to_project_list_response(projects: List[Any]) -> List[dict]:
        """
        Convert list of AOPProject entities to response models.
        
        Args:
            projects: List of AOPProject entities
            
        Returns:
            List of AOPProjectResponse instances
        """
        return [AOPMapper.to_project_response(project) for project in projects]
    
    @staticmethod
    def to_upload_response(data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform upload service result to response dictionary.
        
        Args:
            data: Upload result from service
            
        Returns:
            Dictionary formatted for upload response (without success field)
        """
        if not data:
            return {
                "projects_created": 0,
                "projects_updated": 0,
                "total_rows": 0,
                "processed_rows": 0,
                "errors": [],
                "warnings": []
            }
        
        # Don't include 'success' here - ServiceHandler adds it at the top level
        return {
            "projects_created": data.get("projects_created", 0),
            "projects_updated": data.get("projects_updated", 0),
            "total_rows": data.get("total_rows", 0),
            "processed_rows": data.get("processed_rows", 0),
            "upload_id": str(data.get("upload_id")) if data.get("upload_id") else None,
            "errors": data.get("errors", []),
            "warnings": data.get("warnings", []),
            "filename": data.get("filename", ""),
            "fiscal_year": data.get("fiscal_year"),
            "version_note": data.get("version_note")
        }
    
    @staticmethod
    def to_upload_history_response(entity: Any) -> AOPUploadHistoryResponse:
        """
        Convert AOPUploadHistory entity to response model.
        
        Args:
            entity: AOPUploadHistory entity instance
            
        Returns:
            AOPUploadHistoryResponse instance
        """
        # Map status to frontend expected values
        status_map = {
            'SUCCESS': 'success',
            'PROCESSING': 'processing',
            'FAILED': 'failed',
            'PARTIAL': 'partial'
        }
        
        # Calculate total projects
        total_projects = entity.projects_created + entity.projects_updated + entity.projects_skipped
        
        # Extract fiscal year from processing notes if available
        fiscal_year = "2025"  # Default
        if entity.processing_notes and "FY:" in entity.processing_notes:
            try:
                fy_start = entity.processing_notes.index("FY:") + 3
                fy_end = entity.processing_notes.index(".", fy_start) if "." in entity.processing_notes[fy_start:] else len(entity.processing_notes)
                fy_value = entity.processing_notes[fy_start:fy_end].strip()
                if fy_value and fy_value != "Not specified":
                    fiscal_year = fy_value
            except:
                pass
        
        # Calculate processing time
        processing_time_ms = 0
        if entity.processed_at and entity.uploaded_at:
            processing_time_ms = int((entity.processed_at - entity.uploaded_at).total_seconds() * 1000)
        
        # Format file size
        if entity.file_size:
            if entity.file_size > 1024 * 1024:
                size = f"{entity.file_size / (1024*1024):.2f} MB"
            else:
                size = f"{entity.file_size / 1024:.1f} KB"
        else:
            size = "Unknown"
        
        # Use uploader name if available, otherwise fall back to UUID
        uploader_display = str(entity.uploaded_by)
        if hasattr(entity, 'uploader_name') and entity.uploader_name:
            uploader_display = entity.uploader_name
        
        return AOPUploadHistoryResponse(
            id=str(entity.id),
            fileName=entity.filename,
            fiscalYear=fiscal_year,
            uploadDate=entity.uploaded_at.isoformat() if entity.uploaded_at else entity.created_at.isoformat(),
            uploadedBy=uploader_display,
            size=size,
            status=status_map.get(entity.status, entity.status.lower() if entity.status else 'unknown'),
            version=1,  # Version tracking will be added later
            versionNote=entity.processing_notes[:100] if entity.processing_notes else None,
            projectCount=total_projects,
            projectsCreated=entity.projects_created,
            projectsUpdated=entity.projects_updated,
            projectsSkipped=entity.projects_skipped,
            totalRows=total_projects,  # Using project count as total rows for now
            totalBudget="0",  # Would need to calculate from projects
            departments=[],  # Could extract from projects if needed
            errors=entity.error_details[:5] if entity.error_details else [],
            processingTime=processing_time_ms,
            uploadedAt=entity.uploaded_at.isoformat() if entity.uploaded_at else entity.created_at.isoformat()
        )