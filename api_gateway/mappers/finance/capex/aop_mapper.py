"""
AOP Entity to Response Mapper

Handles conversion between SQLAlchemy entities and Pydantic response models.
"""

from typing import List
from decimal import Decimal

from core_platform.entities.finance import AOPProject, AOPProjectYear
from api_gateway.contracts.v1.finance.capex.aop import AOPProjectResponse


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
        
        Args:
            project: AOPProject entity with optional years relationship
            
        Returns:
            AOPProjectResponse instance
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
        
        # Add year allocations if present
        if hasattr(project, 'years') and project.years:
            project_dict['years'] = [
                AOPMapper.to_year_response(year) 
                for year in project.years
            ]
        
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