"""
AOP Export Service - Handles Excel export generation for AOP projects.

This service is responsible for:
- Generating Excel exports with proper formatting
- Dynamic fiscal year column handling
- Amount conversion to Lakhs for display
"""

from typing import List, Dict, Any, Optional
from io import BytesIO
from datetime import datetime

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class AOPExportService:
    """Service for generating AOP project exports."""

    # Excel styling constants
    HEADER_FONT = Font(bold=True, color="FFFFFF")
    HEADER_FILL = PatternFill(start_color="2E86AB", end_color="2E86AB", fill_type="solid")
    HEADER_ALIGNMENT = Alignment(horizontal="center", vertical="center", wrap_text=True)
    THIN_BORDER = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # Static columns definition: (name, width)
    STATIC_COLUMNS = [
        ("Project No", 15),
        ("Project Name", 35),
        ("Department", 20),
        ("Type", 12),
        ("Nature", 12),
        ("Priority", 12),
        ("Status", 15),
        ("Project Cost (L)", 18),
    ]

    # Total columns definition
    TOTAL_COLUMNS = [
        ("Total Budget (L)", 18),
        ("Total Actuals (L)", 18),
        ("Total Available (L)", 18),
    ]

    @classmethod
    def generate_excel(cls, projects: List[Dict[str, Any]]) -> BytesIO:
        """
        Generate Excel export for AOP projects.

        Args:
            projects: List of project dictionaries (already transformed by mapper)

        Returns:
            BytesIO buffer containing the Excel file
        """
        # Collect all fiscal years across all projects
        all_fiscal_years = set()
        for project in projects:
            if project.get('years'):
                for year in project['years']:
                    if year.get('fiscal_year'):
                        all_fiscal_years.add(year['fiscal_year'])

        sorted_fiscal_years = sorted(all_fiscal_years)

        # Create workbook
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "AOP Projects"

        # Build dynamic FY columns
        fy_columns = []
        for fy in sorted_fiscal_years:
            fy_columns.append((f"FY{fy} Planned (L)", 15))
            fy_columns.append((f"FY{fy} Actuals (L)", 15))
            fy_columns.append((f"FY{fy} Available (L)", 15))

        all_columns = cls.STATIC_COLUMNS + fy_columns + cls.TOTAL_COLUMNS

        # Write headers
        cls._write_headers(ws, all_columns)

        # Write data rows
        cls._write_data_rows(ws, projects, sorted_fiscal_years)

        # Freeze header row
        ws.freeze_panes = "A2"

        # Save to BytesIO
        output = BytesIO()
        wb.save(output)
        output.seek(0)

        logger.info(f"Generated Excel export with {len(projects)} projects")

        return output

    @classmethod
    def _write_headers(cls, ws, columns: List[tuple]):
        """Write header row with styling."""
        for col_idx, (col_name, col_width) in enumerate(columns, 1):
            cell = ws.cell(row=1, column=col_idx, value=col_name)
            cell.font = cls.HEADER_FONT
            cell.fill = cls.HEADER_FILL
            cell.alignment = cls.HEADER_ALIGNMENT
            cell.border = cls.THIN_BORDER
            ws.column_dimensions[get_column_letter(col_idx)].width = col_width

    @classmethod
    def _write_data_rows(cls, ws, projects: List[Dict], fiscal_years: List[int]):
        """Write project data rows."""
        for row_idx, project in enumerate(projects, 2):
            # Build fiscal year data lookup
            fy_data = {}
            if project.get('years'):
                for year in project['years']:
                    fy = year.get('fiscal_year')
                    if fy:
                        fy_data[fy] = {
                            'planned': year.get('planned', 0),
                            'actuals': year.get('actuals_till_date', 0),
                            'available': year.get('available_budget', 0),
                        }

            col_idx = 1

            # Static columns
            col_idx = cls._write_cell(ws, row_idx, col_idx, project.get('project_no', ''))
            col_idx = cls._write_cell(ws, row_idx, col_idx, project.get('name', ''))
            col_idx = cls._write_cell(ws, row_idx, col_idx, project.get('department_name', ''))
            col_idx = cls._write_cell(ws, row_idx, col_idx, project.get('type', ''))
            col_idx = cls._write_cell(ws, row_idx, col_idx, project.get('nature', ''))
            col_idx = cls._write_cell(ws, row_idx, col_idx, project.get('priority', ''))
            col_idx = cls._write_cell(ws, row_idx, col_idx, project.get('status', ''))

            # Project cost in Lakhs
            project_cost = project.get('project_cost')
            col_idx = cls._write_amount_cell(ws, row_idx, col_idx, project_cost)

            # Dynamic FY columns
            for fy in fiscal_years:
                fy_info = fy_data.get(fy, {})
                col_idx = cls._write_amount_cell(ws, row_idx, col_idx, fy_info.get('planned', 0))
                col_idx = cls._write_amount_cell(ws, row_idx, col_idx, fy_info.get('actuals', 0))
                col_idx = cls._write_amount_cell(ws, row_idx, col_idx, fy_info.get('available', 0))

            # Total columns
            col_idx = cls._write_amount_cell(ws, row_idx, col_idx, project.get('total_budget', 0))
            col_idx = cls._write_amount_cell(ws, row_idx, col_idx, project.get('total_actuals', 0))
            cls._write_amount_cell(ws, row_idx, col_idx, project.get('total_available', 0))

    @classmethod
    def _write_cell(cls, ws, row: int, col: int, value: Any) -> int:
        """Write a cell with border and return next column index."""
        cell = ws.cell(row=row, column=col, value=value)
        cell.border = cls.THIN_BORDER
        return col + 1

    @classmethod
    def _write_amount_cell(cls, ws, row: int, col: int, value: Optional[float]) -> int:
        """Write an amount cell in Lakhs with number formatting."""
        cell = ws.cell(row=row, column=col)
        if value:
            cell.value = value / 100000  # Convert to Lakhs
            cell.number_format = '#,##0.00'
        else:
            cell.value = 0
        cell.border = cls.THIN_BORDER
        return col + 1

    @staticmethod
    def get_export_filename() -> str:
        """Generate export filename with timestamp."""
        timestamp = datetime.now().strftime("%Y-%m-%d")
        return f"aop-projects-{timestamp}.xlsx"
