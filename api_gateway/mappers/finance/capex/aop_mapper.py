"""
AOP Entity to Response Mapper

Handles conversion between SQLAlchemy entities and Pydantic response models.
"""

from typing import List
from decimal import Decimal

from core_platform.entities.finance import AOPProject, AOPProjectYear, AOPUploadHistory
from api_gateway.contracts.v1.finance.capex.aop import AOPProjectResponse, AOPUploadHistoryResponse


class AOPMapper:
    """Mapper for AOP entities to response models."""
    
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
        if hasattr(project, 'department_entity') and project.department_entity:
            project_dict['department_name'] = project.department_entity.name
        
        # Add year allocations if present
        if hasattr(project, 'years') and project.years:
            project_dict['years'] = [
                AOPMapper.to_year_response(year) 
                for year in project.years
            ]
        
        # IMPORTANT: Include ALL computed properties from entity
        # These are @property methods on the AOPProject entity that calculate values
        
        # Add computed total fields - these MUST be included for frontend
        # The entity has these as @property methods, we need to call them
        if hasattr(project, 'total_budget'):
            project_dict['total_budget'] = float(project.total_budget)
        
        if hasattr(project, 'total_planned'):
            project_dict['total_planned'] = float(project.total_planned)
            
        if hasattr(project, 'total_approved'):
            project_dict['total_approved'] = float(project.total_approved)
            
        if hasattr(project, 'total_actuals'):
            project_dict['total_actuals'] = float(project.total_actuals)
            
        if hasattr(project, 'utilization_percentage'):
            project_dict['utilization_percentage'] = round(project.utilization_percentage, 2)
        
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