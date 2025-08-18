"""
AOP Contract to Schema Mapper

Maps between API contracts and internal schemas for AOP projects.
"""

from typing import List, Dict, Any, Optional
from decimal import Decimal
from uuid import UUID

from api_gateway.contracts.finance.capex.aop import (
    CreateAOPProjectRequest,
    UpdateAOPProjectRequest,
    AOPProjectYearRequest,
    AOPProjectResponse,
    AOPProjectYearResponse,
    AOPProjectListResponse,
    AOPUploadRequest,
    AOPUploadResponse,
    AOPDashboardMetricsResponse
)
from core_platform.schemas.finance.capex import (
    AOPProjectCreate,
    AOPProjectUpdate,
    AOPProjectResponse as AOPProjectSchemaResponse,
    AOPProjectYearCreate,
    AOPProjectYearUpdate,
    AOPProjectWithYearsCreate,
    AOPProjectWithYearsUpdate,
    AOPUploadResponse as AOPUploadSchemaResponse,
    AOPDashboardMetrics
)


class AOPContractMapper:
    """Maps between contracts and schemas for AOP projects"""
    
    @staticmethod
    def create_request_to_schema(contract: CreateAOPProjectRequest) -> AOPProjectWithYearsCreate:
        """
        Map CreateAOPProjectRequest contract to AOPProjectWithYearsCreate schema.
        
        Args:
            contract: API contract from request
            
        Returns:
            Internal schema for service layer
        """
        # Map project data
        project_data = AOPProjectCreate(
            project_no=contract.project_no,
            name=contract.name,
            description=contract.description,
            department=contract.department,
            type=contract.type,
            nature=contract.nature,
            priority=contract.priority,
            category=contract.category,
            io_wbs_issued=contract.io_wbs_issued,
            wbs_number=contract.wbs_number,
            covered_in_mytp=contract.covered_in_mytp,
            status=contract.status
        )
        
        # Map year allocations
        years_data = []
        for year in contract.years:
            years_data.append(AOPProjectYearCreate(
                fiscal_year=year.fiscal_year,
                currency=year.currency or "USD",
                exchange_rate=year.exchange_rate or Decimal("1.0"),
                amount_in_currency=year.amount_in_currency,
                planned=year.planned,
                actuals_till_date=year.actuals_till_date,
                estimate=year.estimate,
                likely=year.likely,
                approved=year.approved
            ))
        
        return AOPProjectWithYearsCreate(
            project=project_data,
            years=years_data
        )
    
    @staticmethod
    def update_request_to_schema(contract: UpdateAOPProjectRequest) -> AOPProjectWithYearsUpdate:
        """
        Map UpdateAOPProjectRequest contract to AOPProjectWithYearsUpdate schema.
        
        Args:
            contract: API contract from request
            
        Returns:
            Internal schema for service layer
        """
        # Build update dict with only provided fields
        update_data = {}
        
        if contract.name is not None:
            update_data['name'] = contract.name
        if contract.description is not None:
            update_data['description'] = contract.description
        if contract.department is not None:
            update_data['department'] = contract.department
        if contract.type is not None:
            update_data['type'] = contract.type
        if contract.nature is not None:
            update_data['nature'] = contract.nature
        if contract.priority is not None:
            update_data['priority'] = contract.priority
        if contract.category is not None:
            update_data['category'] = contract.category
        if contract.io_wbs_issued is not None:
            update_data['io_wbs_issued'] = contract.io_wbs_issued
        if contract.wbs_number is not None:
            update_data['wbs_number'] = contract.wbs_number
        if contract.covered_in_mytp is not None:
            update_data['covered_in_mytp'] = contract.covered_in_mytp
        if contract.status is not None:
            update_data['status'] = contract.status
        
        project_update = AOPProjectUpdate(**update_data) if update_data else None
        
        # Map year updates
        years_update = None
        if contract.years is not None:
            years_update = []
            for year in contract.years:
                years_update.append(AOPProjectYearUpdate(
                    fiscal_year=year.fiscal_year,
                    currency=year.currency,
                    exchange_rate=year.exchange_rate,
                    amount_in_currency=year.amount_in_currency,
                    planned=year.planned,
                    actuals_till_date=year.actuals_till_date,
                    estimate=year.estimate,
                    likely=year.likely,
                    approved=year.approved
                ))
        
        return AOPProjectWithYearsUpdate(
            project=project_update,
            years=years_update
        )
    
    @staticmethod
    def year_schema_to_response(schema: Any) -> AOPProjectYearResponse:
        """
        Map year allocation schema to response contract.
        
        Args:
            schema: Year allocation from service
            
        Returns:
            Year response contract
        """
        return AOPProjectYearResponse(
            id=schema.id,
            project_id=schema.project_id,
            fiscal_year=schema.fiscal_year,
            currency=schema.currency,
            exchange_rate=schema.exchange_rate,
            amount_in_currency=schema.amount_in_currency,
            amount_in_base=schema.amount_in_base if hasattr(schema, 'amount_in_base') else None,
            planned=schema.planned,
            actuals_till_date=schema.actuals_till_date,
            estimate=schema.estimate,
            likely=schema.likely,
            approved=schema.approved,
            created_at=schema.created_at,
            updated_at=schema.updated_at
        )
    
    @staticmethod
    def schema_to_response(schema: AOPProjectSchemaResponse) -> AOPProjectResponse:
        """
        Map AOPProjectResponse schema to AOPProjectResponse contract.
        
        Args:
            schema: Internal schema from service
            
        Returns:
            API contract for response
        """
        # Map year allocations
        years = []
        if hasattr(schema, 'years') and schema.years:
            years = [AOPContractMapper.year_schema_to_response(year) for year in schema.years]
        
        return AOPProjectResponse(
            id=schema.id,
            account_id=schema.account_id,
            dept_id=schema.dept_id if hasattr(schema, 'dept_id') else schema.account_id,  # Fallback
            project_no=schema.project_no,
            name=schema.name,
            description=schema.description,
            department=schema.department if hasattr(schema, 'department') else "",
            type=schema.type,
            nature=schema.nature,
            priority=schema.priority,
            category=schema.category,
            io_wbs_issued=schema.io_wbs_issued,
            wbs_number=schema.wbs_number,
            covered_in_mytp=schema.covered_in_mytp,
            status=schema.status,
            version=schema.version,
            years=years,
            created_at=schema.created_at,
            updated_at=schema.updated_at,
            deleted_at=schema.deleted_at
        )
    
    @staticmethod
    def schema_list_to_response(
        items: List[AOPProjectSchemaResponse],
        total: int,
        page: int,
        page_size: int
    ) -> AOPProjectListResponse:
        """
        Map list of schemas to AOPProjectListResponse contract.
        
        Args:
            items: List of AOPProject schemas
            total: Total count
            page: Current page
            page_size: Items per page
            
        Returns:
            API contract for paginated list
        """
        total_pages = (total + page_size - 1) // page_size  # Ceiling division
        
        return AOPProjectListResponse(
            items=[AOPContractMapper.schema_to_response(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1
        )
    
    @staticmethod
    def upload_schema_to_response(schema: AOPUploadSchemaResponse) -> AOPUploadResponse:
        """
        Map AOPUploadResponse schema to contract.
        
        Args:
            schema: Upload response from service
            
        Returns:
            Upload response contract
        """
        return AOPUploadResponse(
            success=schema.success,
            version=schema.version,
            projects_created=schema.projects_created,
            projects_updated=schema.projects_updated,
            errors=schema.errors,
            warnings=schema.warnings,
            processing_time=schema.processing_time
        )
    
    @staticmethod
    def dashboard_schema_to_response(
        schema: AOPDashboardMetrics,
        base_currency: str
    ) -> AOPDashboardMetricsResponse:
        """
        Map AOPDashboardMetrics schema to response contract.
        
        Args:
            schema: Dashboard metrics from service
            base_currency: Account's base currency
            
        Returns:
            Dashboard response contract
        """
        return AOPDashboardMetricsResponse(
            base_currency=base_currency,
            total_projects=schema.total_projects,
            total_budget=schema.total_budget,
            projects_by_status=schema.projects_by_status,
            projects_by_type=schema.projects_by_type,
            projects_by_priority=schema.projects_by_priority,
            total_approved_budget=schema.total_approved_budget,
            total_pending_budget=schema.total_pending_budget,
            budget_by_year=schema.budget_by_year,
            recently_updated=schema.recently_updated,
            latest_version=schema.latest_version
        )