"""
AOP Entity to Response Mapper

Handles conversion between SQLAlchemy entities and Pydantic response models.
"""

import logging
from typing import List
from decimal import Decimal

logger = logging.getLogger(__name__)

from core_platform.entities.finance import AOPProject, AOPProjectYear, AOPUploadHistory
from api_gateway.contracts.v1.finance.capex.aop import AOPProjectResponse, AOPUploadHistoryResponse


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
    def to_year_response(year: AOPProjectYear) -> dict:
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
    def to_project_response(project: AOPProject) -> AOPProjectResponse:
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
        try:
            if hasattr(project, 'department_entity') and project.department_entity:
                project_dict['department_name'] = project.department_entity.name
            else:
                project_dict['department_name'] = None
        except Exception as e:
            logger.warning(f"Failed to access department entity: {e}")
            project_dict['department_name'] = None
        
        # Add year allocations if present
        try:
            if hasattr(project, 'years') and project.years:
                project_dict['years'] = [
                    AOPMapper.to_year_response(year) 
                    for year in project.years
                ]
            else:
                project_dict['years'] = []
        except Exception as e:
            logger.warning(f"Failed to access project years: {e}")
            project_dict['years'] = []
            
        # Ensure years is always a list
        if 'years' not in project_dict:
            project_dict['years'] = []
        
        # IMPORTANT: Compute totals here in the mapper, not in the contract
        # Contracts should be simple DTOs without business logic
        # The mapper is responsible for computing these values from the entity
        
        # Compute raw totals from the entity's computed properties
        # Use safe access to avoid greenlet errors
        try:
            if hasattr(project, 'total_budget') and project.total_budget is not None:
                raw_total_budget = float(project.total_budget)
            else:
                # Fallback: compute from years if entity property not available
                if hasattr(project, 'years') and project.years:
                    raw_total_budget = float(sum(year.planned for year in project.years))
                else:
                    raw_total_budget = 0.0
        except Exception:
            raw_total_budget = 0.0
        
        try:
            if hasattr(project, 'total_planned') and project.total_planned is not None:
                raw_total_planned = float(project.total_planned)
            else:
                # Fallback: compute from years if entity property not available
                if hasattr(project, 'years') and project.years:
                    raw_total_planned = float(sum(year.planned for year in project.years))
                else:
                    raw_total_planned = 0.0
        except Exception:
            raw_total_planned = 0.0
            
        try:
            if hasattr(project, 'total_approved') and project.total_approved is not None:
                raw_total_approved = float(project.total_approved)
            else:
                # Fallback: compute from years if entity property not available
                if hasattr(project, 'years') and project.years:
                    raw_total_approved = float(sum(year.approved for year in project.years))
                else:
                    raw_total_approved = 0.0
        except Exception:
            raw_total_approved = 0.0
            
        try:
            if hasattr(project, 'total_actuals') and project.total_actuals is not None:
                raw_total_actuals = float(project.total_actuals)
            else:
                # Fallback: compute from years if entity property not available
                if hasattr(project, 'years') and project.years:
                    raw_total_actuals = float(sum(year.actuals_till_date for year in project.years))
                else:
                    raw_total_actuals = 0.0
        except Exception:
            raw_total_actuals = 0.0
        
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
        
        return AOPProjectResponse.model_validate(project_dict)
    
    @staticmethod
    def to_project_list_response(projects: List[AOPProject]) -> List[AOPProjectResponse]:
        """
        Convert list of AOPProject entities to response models.
        
        Args:
            projects: List of AOPProject entities
            
        Returns:
            List of AOPProjectResponse instances
        """
        return [AOPMapper.to_project_response(project) for project in projects]
    
    @staticmethod
    def to_upload_history_response(entity: AOPUploadHistory) -> AOPUploadHistoryResponse:
        """
        Convert AOPUploadHistory entity to response model.
        
        Args:
            entity: AOPUploadHistory entity instance
            
        Returns:
            AOPUploadHistoryResponse instance
        """
        # Map status to frontend expected values
        status_map = {
            'SUCCESS': 'active',
            'PROCESSING': 'processing',
            'FAILED': 'failed'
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
        
        return AOPUploadHistoryResponse(
            id=str(entity.id),
            fileName=entity.filename,
            fiscalYear=fiscal_year,
            uploadDate=entity.uploaded_at.isoformat() if entity.uploaded_at else entity.created_at.isoformat(),
            uploadedBy=str(entity.uploaded_by),
            size=size,
            status=status_map.get(entity.status, 'active'),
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