"""
AOP Entity to Response Mapper

Handles conversion between SQLAlchemy entities and Pydantic response models.
Now extends BaseDisplayMapper for consistent UI formatting across the application.
"""

import logging
from typing import List, Dict, Optional, Any
from decimal import Decimal

logger = logging.getLogger(__name__)

from core_platform.entities.finance import AOPProject, AOPProjectYear, AOPUploadHistory
from api_gateway.contracts.v1.finance.capex.aop import AOPProjectResponse, AOPUploadHistoryResponse
from api_gateway.mappers.base_display_mapper import BaseDisplayMapper
from core_platform.utils.currency_utils import normalize_unit


class AOPMapper(BaseDisplayMapper):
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

    @classmethod
    def to_year_response(cls, year: AOPProjectYear, currency: str = 'INR') -> dict:
        """
        Convert AOPProjectYear entity to response dictionary with display fields.

        Args:
            year: AOPProjectYear entity
            currency: Currency code for formatting (default: INR)

        Returns:
            Dictionary with raw values and formatted _display fields
        """
        # Raw values
        planned = float(year.planned or 0)
        actuals = float(year.actuals_till_date or 0)
        estimate = float(year.estimate or 0)
        likely = float(year.likely or 0)

        # Use entity's available_amount property (correct calculation!)
        # available_amount = planned - allocated_amount - reserved_amount - actuals_till_date
        available = float(year.available_amount)

        # Also get reserved and allocated for display
        reserved = float(year.reserved_amount or 0)
        allocated = float(year.allocated_amount or 0)

        response = {
            'id': year.id,
            'project_id': year.project_id,
            'fiscal_year': year.fiscal_year,
            'currency': currency,
            'exchange_rate': Decimal('1.0'),
            'amount_in_currency': None,
            'amount_in_base': None,
            # Raw values
            'planned': planned,
            'actuals_till_date': actuals,
            'estimate': estimate,
            'likely': likely,
            'reserved': reserved,  # Draft proposals
            'allocated': allocated,  # Approved proposals
            'available_budget': available,  # Correct: planned - allocated - reserved - actuals
            'created_at': year.created_at,
            'updated_at': year.updated_at
        }
        display_unit = normalize_unit('Lacs')

        for field_name, value in [
            ('planned', planned),
            ('actuals_till_date', actuals),
            ('estimate', estimate),
            ('likely', likely),
            ('reserved', reserved),
            ('allocated', allocated),
            ('available_budget', available),
        ]:
            amount_fields = cls.build_amount_fields(
                field_name,
                amount_abs=Decimal(str(value)),
                currency_unit=display_unit,
            )
            response.update(amount_fields)
            display_value = amount_fields.get(f"{field_name}_display_value")
            response[f"{field_name}_display"] = (
                cls.format_currency(float(display_value), currency=currency, value_is_display_unit=True)
                if display_value is not None else cls.format_currency(0.0, currency=currency, value_is_display_unit=True)
            )

        return response

    @classmethod
    def get_status_semantic_for_project(cls, status: str) -> tuple:
        """Get semantic status and label for projects."""
        status_lower = status.lower()

        if status_lower in ['draft']:
            return 'info', 'Draft'
        elif status_lower in ['pending', 'review']:
            return 'warning', 'Pending Review'
        elif status_lower in ['approved', 'active']:
            return 'success', 'Approved'
        elif status_lower in ['work_in_progress', 'in_progress']:
            return 'processing', 'In Progress'
        elif status_lower in ['completed']:
            return 'success', 'Completed'
        elif status_lower in ['rejected', 'cancelled']:
            return 'error', 'Rejected'
        else:
            return 'info', status.title()

    @classmethod
    def to_project_response(
        cls,
        project: AOPProject,
        fiscal_year_filter: Optional[int] = None
    ) -> AOPProjectResponse:
        """
        Convert AOPProject entity to AOPProjectResponse.

        IMPORTANT: This mapper ensures ALL computed properties from the entity
        are included in the response. This includes:
        - total_budget (computed from year allocations)
        - total_planned (sum of planned amounts)
        - total_approved (sum of approved amounts)
        - total_actuals (sum of actuals)
        - utilization_percentage (actuals/budget ratio)

        When fiscal_year_filter is provided, also populates year-specific fields:
        - fiscal_year_planned, fiscal_year_available, fiscal_year_allocated, fiscal_year_reserved
        These show budget from the matched AOPProjectYear (source of truth) instead of project totals.

        Args:
            project: AOPProject entity with optional years relationship
            fiscal_year_filter: Optional fiscal year to extract year-specific budget from

        Returns:
            AOPProjectResponse instance with all computed properties
        """
        # Build the base project dictionary
        project_dict = {
            'id': str(project.id),  # Convert UUID to string
            'account_id': str(project.account_id),  # Convert UUID to string
            'dept_id': str(project.department_id) if project.department_id else None,
            'project_no': project.project_no,
            'name': project.name,
            'description': project.description,
            'department_id': str(project.department_id) if project.department_id else None,
            'department_name': None,  # Will be populated if relationship is loaded
            'type': project.type or 'capex',
            'nature': project.nature or 'new',
            'priority': project.priority or 'medium',
            'project_cost': float(project.project_cost) if project.project_cost is not None else None,
            'io_wbs_issued': project.io_wbs_issued or False,
            'wbs_number': project.wbs_number,
            'covered_in_mytp': project.covered_in_mytp or False,
            'status': project.status or 'draft',
            'status_semantic': 'info',  # Default semantic
            'status_label': (project.status or 'draft').replace('_', ' ').title(),
            'budget_type': getattr(project, 'budget_type', None) or 'budgeted',
            'fiscal_year': project.fiscal_year,
            'created_at': project.created_at,
            'updated_at': project.updated_at,
            'deleted_at': project.deleted_at,
            'created_at_display': cls.format_display_date(project.created_at) if project.created_at else '',
            'updated_at_display': cls.format_display_date(project.updated_at) if project.updated_at else '',
            'created_at_relative': cls.format_relative_time(project.created_at) if project.created_at else '',
            'years': []
        }

        # Add department name and code if the relationship is loaded
        try:
            if hasattr(project, 'department_entity') and project.department_entity:
                project_dict['department_name'] = project.department_entity.name
                project_dict['department_code'] = project.department_entity.code
            else:
                project_dict['department_name'] = None
                project_dict['department_code'] = None
        except Exception as e:
            logger.warning(f"Failed to access department entity: {e}")
            project_dict['department_name'] = None
            project_dict['department_code'] = None

        # Add year allocations if present (uses default INR currency for formatting)
        try:
            if hasattr(project, 'years') and project.years:
                project_dict['years'] = [
                    AOPMapper.to_year_response(year)
                    for year in project.years
                ]
                # Extract fiscal years list for quick reference
                project_dict['fiscal_years'] = [str(year.fiscal_year) for year in project.years]
            else:
                project_dict['years'] = []
                project_dict['fiscal_years'] = []
        except Exception as e:
            logger.warning(f"Failed to access project years: {e}")
            project_dict['years'] = []
            project_dict['fiscal_years'] = []

        # Ensure years is always a list
        if 'years' not in project_dict:
            project_dict['years'] = []
        if 'fiscal_years' not in project_dict:
            project_dict['fiscal_years'] = []

        # IMPORTANT: Compute totals here in the mapper, not in the contract
        # Contracts should be simple DTOs without business logic
        # The mapper is responsible for computing these values from the entity

        # Compute raw totals directly from years (avoid computed properties to prevent greenlet errors)
        raw_total_budget = 0.0
        raw_total_planned = 0.0
        raw_total_actuals = 0.0
        raw_total_allocated = 0.0  # Budget allocated to approved proposals
        raw_total_reserved = 0.0   # Budget reserved by draft proposals
        raw_total_available = 0.0  # Available budget for new proposals
        raw_total_likely = 0.0     # Total likely amount (sum of FY likely values for board approval)

        # Debug: Check if years are loaded
        has_years_attr = hasattr(project, 'years')
        years_value = getattr(project, 'years', None) if has_years_attr else None
        years_count = len(years_value) if years_value else 0

        logger.info(
            f"📊 Project '{project.name}' budget mapping:\n"
            f"  has_years_attr: {has_years_attr}\n"
            f"  years_value: {years_value is not None}\n"
            f"  years_count: {years_count}"
        )

        if hasattr(project, 'years') and project.years:
            for year in project.years:
                year_planned = float(year.planned or 0)
                year_allocated = float(year.allocated_amount or 0)
                year_reserved = float(year.reserved_amount or 0)
                year_actuals = float(year.actuals_till_date or 0)
                year_available = float(year.available_amount)
                year_likely = float(year.likely or 0)

                # Verify available calculation: available = planned - allocated - reserved
                # Note: actuals are NOT subtracted from available (tracked separately for reporting)
                calculated_available = year_planned - year_allocated - year_reserved

                logger.info(
                    f"  FY{year.fiscal_year}: planned={year_planned:,.0f}, "
                    f"likely={year_likely:,.0f}, "
                    f"allocated={year_allocated:,.0f}, reserved={year_reserved:,.0f}, "
                    f"available={year_available:,.0f}, actuals={year_actuals:,.0f}"
                )
                logger.info(
                    f"  FY{year.fiscal_year} VERIFICATION: "
                    f"calculated={calculated_available:,.0f}, "
                    f"from_property={year_available:,.0f}, "
                    f"match={abs(calculated_available - year_available) < 0.01}"
                )

                raw_total_planned += year_planned
                raw_total_actuals += year_actuals
                raw_total_allocated += year_allocated
                raw_total_reserved += year_reserved
                raw_total_available += year_available
                raw_total_likely += year_likely
            raw_total_budget = raw_total_planned  # Total budget = planned

        # Unbudgeted projects: total_available is 0 until the project is approved
        budget_type = getattr(project, 'budget_type', None) or 'budgeted'
        project_status = (project.status or 'draft').lower()
        is_unbudgeted_not_approved = (
            budget_type == 'unbudgeted' and project_status != 'approved'
        )
        if is_unbudgeted_not_approved:
            raw_total_available = 0.0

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

        # Set currency (no unit conversion - send absolute values)
        project_dict['currency'] = currency
        project_dict['amount_unit'] = "actual"  # Always absolute values

        # Send absolute values (no conversion)
        project_dict['total_budget'] = raw_total_budget
        project_dict['total_planned'] = raw_total_planned
        project_dict['total_actuals'] = raw_total_actuals
        project_dict['balance'] = raw_balance
        project_dict['total_allocated'] = raw_total_allocated
        project_dict['total_reserved'] = raw_total_reserved
        project_dict['total_available'] = raw_total_available
        project_dict['total_likely'] = raw_total_likely

        utilization_pct = 0.0
        if raw_total_budget > 0:
            utilization_pct = round(raw_total_actuals / raw_total_budget * 100, 2)
        project_dict['utilization_percentage'] = utilization_pct

        display_unit = normalize_unit('Lacs')
        for field_name, value in [
            ('total_budget', raw_total_budget),
            ('total_planned', raw_total_planned),
            ('total_likely', raw_total_likely),
            ('total_actuals', raw_total_actuals),
            ('balance', raw_balance),
            ('total_allocated', raw_total_allocated),
            ('total_reserved', raw_total_reserved),
            ('total_available', raw_total_available),
        ]:
            amount_fields = cls.build_amount_fields(
                field_name,
                amount_abs=Decimal(str(value)),
                currency_unit=display_unit,
            )
            project_dict.update(amount_fields)
            display_value = amount_fields.get(f"{field_name}_display_value")
            project_dict[f"{field_name}_display"] = (
                cls.format_currency(float(display_value), currency=currency, value_is_display_unit=True)
                if display_value is not None else cls.format_currency(0.0, currency=currency, value_is_display_unit=True)
            )

        if project_dict.get('project_cost') is not None:
            cost_fields = cls.build_amount_fields(
                'project_cost',
                amount_abs=Decimal(str(project_dict['project_cost'])),
                currency_unit=display_unit,
            )
            project_dict.update(cost_fields)
            display_value = cost_fields.get('project_cost_display_value')
            project_dict['project_cost_display'] = (
                cls.format_currency(float(display_value), currency=currency, value_is_display_unit=True)
                if display_value is not None else cls.format_currency(0.0, currency=currency, value_is_display_unit=True)
            )
        else:
            project_dict['project_cost_display'] = None

        logger.info(
            f"  RAW VALUES: total_available={raw_total_available:,.0f}, "
            f"total_allocated={raw_total_allocated:,.0f}, "
            f"total_reserved={raw_total_reserved:,.0f}, "
            f"total_likely={raw_total_likely:,.0f}"
        )
        logger.info(
            f"  DISPLAY VALUES: allocated={project_dict['total_allocated_display']}, "
            f"reserved={project_dict['total_reserved_display']}, "
            f"available={project_dict['total_available_display']}, "
            f"budget={project_dict['total_budget_display']}, "
            f"likely={project_dict['total_likely_display']}"
        )

        # Populate year-specific budget fields when fiscal_year_filter is provided
        # These fields show budget from the matched AOPProjectYear (source of truth)
        if fiscal_year_filter:
            year_record = None
            if hasattr(project, 'years') and project.years:
                year_record = next(
                    (y for y in project.years if y.fiscal_year == fiscal_year_filter),
                    None
                )
            if year_record:
                # Use AOPProjectYear.available_amount property (planned - allocated - reserved)
                fy_planned = float(year_record.planned or 0)
                fy_available = float(year_record.available_amount)  # Property on entity
                fy_allocated = float(year_record.allocated_amount or 0)
                fy_reserved = float(year_record.reserved_amount or 0)

                if is_unbudgeted_not_approved:
                    fy_available = 0.0

                project_dict['fiscal_year_filter'] = fiscal_year_filter
                project_dict['fiscal_year_planned'] = fy_planned
                project_dict['fiscal_year_available'] = fy_available
                project_dict['fiscal_year_allocated'] = fy_allocated
                project_dict['fiscal_year_reserved'] = fy_reserved

                # Add display fields
                fy_planned_fields = cls.build_amount_fields(
                    'fiscal_year_planned',
                    amount_abs=Decimal(str(fy_planned)),
                    currency_unit=display_unit,
                )
                fy_available_fields = cls.build_amount_fields(
                    'fiscal_year_available',
                    amount_abs=Decimal(str(fy_available)),
                    currency_unit=display_unit,
                )

                project_dict['fiscal_year_planned_display'] = cls.format_currency(
                    float(fy_planned_fields.get('fiscal_year_planned_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                )
                project_dict['fiscal_year_available_display'] = cls.format_currency(
                    float(fy_available_fields.get('fiscal_year_available_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                )

                logger.info(
                    f"  FY{fiscal_year_filter} SPECIFIC: planned={fy_planned:,.0f}, "
                    f"available={fy_available:,.0f}, allocated={fy_allocated:,.0f}, "
                    f"reserved={fy_reserved:,.0f}"
                )
            else:
                # No AOPProjectYear row for this FY: set zero values so proposal dropdown can show these projects
                project_dict['fiscal_year_filter'] = fiscal_year_filter
                project_dict['fiscal_year_planned'] = 0.0
                project_dict['fiscal_year_available'] = 0.0
                project_dict['fiscal_year_allocated'] = 0.0
                project_dict['fiscal_year_reserved'] = 0.0
                zero_display = cls.format_currency(0.0, currency=currency, value_is_display_unit=True)
                project_dict['fiscal_year_planned_display'] = zero_display
                project_dict['fiscal_year_available_display'] = zero_display

        return AOPProjectResponse.model_validate(project_dict)

    @staticmethod
    def to_project_list_response(
        projects: List[AOPProject],
        fiscal_year_filter: Optional[int] = None
    ) -> List[AOPProjectResponse]:
        """
        Convert list of AOPProject entities to response models.

        Args:
            projects: List of AOPProject entities
            fiscal_year_filter: Optional fiscal year to extract year-specific budget from

        Returns:
            List of AOPProjectResponse instances
        """
        return [AOPMapper.to_project_response(project, fiscal_year_filter) for project in projects]

    @staticmethod
    def format_file_size(size_bytes: int) -> str:
        """Format file size in human-readable format."""
        if size_bytes == 0:
            return "0B"

        import math
        size_names = ["B", "KB", "MB", "GB", "TB"]
        i = int(math.floor(math.log(size_bytes, 1024)))
        p = math.pow(1024, i)
        s = round(size_bytes / p, 2)

        if s == int(s):
            s = int(s)

        return f"{s}{size_names[i]}"

    @staticmethod
    def format_relative_time(dt) -> str:
        """Format datetime as relative time."""
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        diff = now - dt
        total_seconds = diff.total_seconds()

        if total_seconds < 60:
            return "Just now"
        elif total_seconds < 3600:
            minutes = int(total_seconds // 60)
            return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
        elif total_seconds < 86400:
            hours = int(total_seconds // 3600)
            return f"{hours} hour{'s' if hours != 1 else ''} ago"
        elif total_seconds < 2592000:  # 30 days
            days = int(total_seconds // 86400)
            return f"{days} day{'s' if days != 1 else ''} ago"
        else:
            months = int(total_seconds // 2592000)
            return f"{months} month{'s' if months != 1 else ''} ago"

    @staticmethod
    def format_display_date(dt) -> str:
        """Format datetime for display."""
        from datetime import timezone
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        return dt.strftime("%b %d, %Y at %I:%M %p")

    @staticmethod
    def get_fiscal_year_display(fiscal_year: str) -> str:
        """Convert fiscal year to display format."""
        try:
            year = int(fiscal_year)
            return f"FY {year-1}-{str(year)[2:]}"
        except (ValueError, TypeError):
            return f"FY {fiscal_year}"

    @staticmethod
    def format_currency(
        amount: float,
        currency: str = "INR",
        *,
        value_is_display_unit: bool = True,
    ) -> str:
        """
        Delegate to BaseDisplayMapper.format_currency so callers can pass
        display-unit flags without breaking this subclass.
        """
        return BaseDisplayMapper.format_currency(
            amount,
            currency,
            value_is_display_unit=value_is_display_unit,
        )

    @staticmethod
    def format_processing_time(milliseconds: int) -> str:
        """Format processing time in human-readable format."""
        if milliseconds < 1000:
            return f"{milliseconds}ms"

        seconds = milliseconds / 1000.0
        if seconds < 60:
            return f"{seconds:.1f}s"

        minutes = int(seconds // 60)
        remaining_seconds = seconds % 60
        if remaining_seconds < 1:
            return f"{minutes}m"
        else:
            return f"{minutes}m {remaining_seconds:.0f}s"

    @staticmethod
    def get_aop_status_semantic(status: str, has_errors: bool, success_rate: float) -> tuple:
        """Get semantic status information for UI styling."""
        status_lower = status.lower()

        if status_lower in ['processing']:
            return 'info', 'Processing'
        elif status_lower in ['failed']:
            return 'error', 'Failed'
        elif status_lower in ['success', 'completed'] and not has_errors and success_rate >= 100:
            return 'success', 'Success'
        elif status_lower in ['partial', 'success'] and (has_errors or success_rate < 100):
            return 'warning', 'Partial Success'
        else:
            return 'success', 'Complete'

    @classmethod
    def to_upload_history_response(cls, entity: AOPUploadHistory,
                                  user_lookup: Optional[Dict[str, str]] = None) -> AOPUploadHistoryResponse:
        """
        📋 Convert AOPUploadHistory entity to streamlined response model.

        Only includes essential fields for a clean, focused response.

        Args:
            entity: AOPUploadHistory entity instance
            user_lookup: Dict mapping user IDs to display names

        Returns:
            AOPUploadHistoryResponse instance with only essential fields
        """
        # Calculate totals
        total_projects = entity.projects_created + entity.projects_updated + entity.projects_skipped

        # Calculate success rate
        success_rate = 0.0
        if total_projects > 0:
            successful = entity.projects_created + entity.projects_updated
            success_rate = (successful / total_projects) * 100

        # Get fiscal year from database columns (stored at upload time)
        # Format: fiscal_year = 2026, fiscal_year_display = "FY2026"
        fiscal_year = str(entity.fiscal_year) if entity.fiscal_year else None
        fiscal_year_display = entity.fiscal_year_display if entity.fiscal_year_display else None

        # Fallback for old records without fiscal year columns (backward compatibility)
        if not fiscal_year:
            from core_platform.utils.fiscal_year import get_current_fiscal_year
            fiscal_year = str(get_current_fiscal_year())
            fiscal_year_display = f"FY{fiscal_year}"

        # Get status semantic
        has_errors = getattr(entity, 'error_count', 0) > 0
        status_semantic, _ = cls.get_aop_status_semantic(entity.status, has_errors, success_rate)

        # Generate appropriate summary
        if entity.status.upper() == 'PROCESSING':
            summary = f'Processing {total_projects} projects...'
        elif entity.status.upper() == 'FAILED':
            error_count = getattr(entity, 'error_count', 0)
            summary = f'Upload failed with {error_count} errors'
        else:
            summary = f"{total_projects} projects processed"
            if has_errors:
                summary += f" with {getattr(entity, 'error_count', 0)} errors"
            else:
                summary += " successfully"

        # Format timestamps
        uploaded_at = getattr(entity, 'uploaded_at', entity.created_at)

        # Get user display name
        uploaded_by_id = str(entity.uploaded_by) if hasattr(entity, 'uploaded_by') and entity.uploaded_by else str(entity.created_by)
        uploaded_by_name = "Unknown User"
        if user_lookup and uploaded_by_id in user_lookup:
            uploaded_by_name = user_lookup[uploaded_by_id]

        # Create streamlined response
        return AOPUploadHistoryResponse(
            # Core identification
            id=str(entity.id),

            # File information
            filename=entity.filename,
            file_size=entity.file_size,
            file_size_display=cls.format_file_size(entity.file_size),

            # Upload metadata (from database columns)
            fiscal_year=fiscal_year,
            fiscal_year_display=fiscal_year_display,

            # Processing statistics
            projects_created=entity.projects_created,
            projects_updated=entity.projects_updated,
            projects_skipped=entity.projects_skipped,
            project_count=total_projects,

            # Status information
            status=entity.status,
            status_semantic=status_semantic,
            success_rate=success_rate,
            success_rate_display=f"{success_rate:.0f}%",


            # Budget summary (optional)
            total_budget=None,  # TODO: Calculate if needed
            total_budget_display=None,

            # Error information
            error_count=getattr(entity, 'error_count', 0),
            error_details=entity.error_details[:5] if entity.error_details else [],

            # Timing information
            processing_time=getattr(entity, 'processing_time', 0),
            processing_time_display=cls.format_processing_time(getattr(entity, 'processing_time', 0)),

            # Timestamps
            uploaded_at=uploaded_at,
            uploaded_at_display=cls.format_display_date(uploaded_at),
            uploaded_at_relative=cls.format_relative_time(uploaded_at),

            # User information
            uploaded_by_name=uploaded_by_name,

            # Processing notes and summary
            processing_notes=entity.processing_notes,
            summary=summary
        )

    @classmethod
    def to_insights_response(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform insights data to response with display fields.

        FORMATTING ONLY - no business logic!
        Service provides raw aggregated data, mapper adds _display fields.

        Args:
            data: Raw insights data from service with currency

        Returns:
            Dict with formatted insights including _display fields
        """
        currency = data.get('currency', 'INR')
        display_unit = normalize_unit('Lacs')  # Default display unit for AOP

        # Format top-level metrics using build_amount_fields to convert absolute to display units
        total_budget_abs = Decimal(str(data.get('total_budget', 0.0)))
        total_actuals_abs = Decimal(str(data.get('total_actuals', 0.0)))
        total_balance_abs = Decimal(str(data.get('total_balance', 0.0)))
        total_allocated_abs = Decimal(str(data.get('total_allocated', 0.0)))
        total_reserved_abs = Decimal(str(data.get('total_reserved', 0.0)))
        total_available_abs = Decimal(str(data.get('total_available', 0.0)))

        total_budget_fields = cls.build_amount_fields('total_budget', amount_abs=total_budget_abs, currency_unit=display_unit)
        total_actuals_fields = cls.build_amount_fields('total_actuals', amount_abs=total_actuals_abs, currency_unit=display_unit)
        total_balance_fields = cls.build_amount_fields('total_balance', amount_abs=total_balance_abs, currency_unit=display_unit)
        total_allocated_fields = cls.build_amount_fields('total_allocated', amount_abs=total_allocated_abs, currency_unit=display_unit)
        total_reserved_fields = cls.build_amount_fields('total_reserved', amount_abs=total_reserved_abs, currency_unit=display_unit)
        total_available_fields = cls.build_amount_fields('total_available', amount_abs=total_available_abs, currency_unit=display_unit)

        response = {
            # Raw values (absolute rupees)
            'total_projects': data.get('total_projects', 0),
            'total_budget': data.get('total_budget', 0.0),
            'total_actuals': data.get('total_actuals', 0.0),
            'total_balance': data.get('total_balance', 0.0),
            'total_allocated': data.get('total_allocated', 0.0),
            'total_reserved': data.get('total_reserved', 0.0),
            'total_available': data.get('total_available', 0.0),
            'currency': currency,

            # Display values (formatted from display units)
            'total_budget_display': cls.format_currency(
                float(total_budget_fields.get('total_budget_display_value', 0.0)),
                currency=currency,
                value_is_display_unit=True
            ),
            'total_actuals_display': cls.format_currency(
                float(total_actuals_fields.get('total_actuals_display_value', 0.0)),
                currency=currency,
                value_is_display_unit=True
            ),
            'total_balance_display': cls.format_currency(
                float(total_balance_fields.get('total_balance_display_value', 0.0)),
                currency=currency,
                value_is_display_unit=True
            ),
            'total_allocated_display': cls.format_currency(
                float(total_allocated_fields.get('total_allocated_display_value', 0.0)),
                currency=currency,
                value_is_display_unit=True
            ),
            'total_reserved_display': cls.format_currency(
                float(total_reserved_fields.get('total_reserved_display_value', 0.0)),
                currency=currency,
                value_is_display_unit=True
            ),
            'total_available_display': cls.format_currency(
                float(total_available_fields.get('total_available_display_value', 0.0)),
                currency=currency,
                value_is_display_unit=True
            ),
        }

        # Format status breakdown (convert absolute to display units)
        status_breakdown = []
        for status, info in data.get('status_breakdown', {}).items():
            budget_abs = Decimal(str(info['budget']))
            budget_fields = cls.build_amount_fields('budget', amount_abs=budget_abs, currency_unit=display_unit)
            status_breakdown.append({
                'status': status,
                'status_label': cls.get_status_label(status) if hasattr(cls, 'get_status_label') else status.title(),
                'count': info['count'],
                'budget': info['budget'],
                'budget_display': cls.format_currency(
                    float(budget_fields.get('budget_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                )
            })
        response['status_breakdown'] = sorted(status_breakdown, key=lambda x: x['budget'], reverse=True)

        # Format department budgets (convert absolute to display units)
        department_budgets = []
        for dept_name, info in data.get('department_budgets', {}).items():
            budget_abs = Decimal(str(info['budget']))
            actuals_abs = Decimal(str(info['actuals']))
            balance_abs = Decimal(str(info['balance']))
            alloc_abs = Decimal(str(info.get('allocated', 0.0)))
            res_abs = Decimal(str(info.get('reserved', 0.0)))
            avail_abs = Decimal(str(info.get('available', 0.0)))

            budget_fields = cls.build_amount_fields('budget', amount_abs=budget_abs, currency_unit=display_unit)
            actuals_fields = cls.build_amount_fields('actuals', amount_abs=actuals_abs, currency_unit=display_unit)
            balance_fields = cls.build_amount_fields('balance', amount_abs=balance_abs, currency_unit=display_unit)
            alloc_fields = cls.build_amount_fields('allocated', amount_abs=alloc_abs, currency_unit=display_unit)
            res_fields = cls.build_amount_fields('reserved', amount_abs=res_abs, currency_unit=display_unit)
            avail_fields = cls.build_amount_fields('available', amount_abs=avail_abs, currency_unit=display_unit)

            department_budgets.append({
                'department_name': dept_name,
                'budget': info['budget'],
                'budget_display': cls.format_currency(
                    float(budget_fields.get('budget_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                ),
                'actuals': info['actuals'],
                'actuals_display': cls.format_currency(
                    float(actuals_fields.get('actuals_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                ),
                'balance': info['balance'],
                'balance_display': cls.format_currency(
                    float(balance_fields.get('balance_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                ),
                'allocated': float(alloc_abs),
                'allocated_display': cls.format_currency(
                    float(alloc_fields.get('allocated_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                ),
                'reserved': float(res_abs),
                'reserved_display': cls.format_currency(
                    float(res_fields.get('reserved_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                ),
                'available': float(avail_abs),
                'available_display': cls.format_currency(
                    float(avail_fields.get('available_display_value', 0.0)),
                    currency=currency,
                    value_is_display_unit=True
                ),
                'project_count': info['count']
            })
        response['department_budgets'] = sorted(department_budgets, key=lambda x: x['budget'], reverse=True)

        return response

    @classmethod
    def to_projects_with_budget_response(cls, projects: List[Dict[str, Any]], currency: str = 'INR') -> List[Dict[str, Any]]:
        """
        Transform projects with budget data to include display fields.

        FORMATTING ONLY - no business logic!
        Service provides raw project data, mapper adds _display fields.

        Args:
            projects: List of project dicts from service with raw budget values
            currency: Currency code for formatting (default: INR)

        Returns:
            List of project dicts with formatted _display fields added
        """
        formatted_projects = []
        for project in projects:
            formatted_project = project.copy()

            # Add display fields for budget values
            formatted_project['available_budget_display'] = cls.format_currency(
                project.get('available_budget', 0.0), currency
            )
            formatted_project['allocated_budget_display'] = cls.format_currency(
                project.get('allocated_budget', 0.0), currency
            )
            formatted_project['reserved_budget_display'] = cls.format_currency(
                project.get('reserved_budget', 0.0), currency
            )

            formatted_projects.append(formatted_project)

        return formatted_projects
