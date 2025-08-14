# rag/ingestion/parsers/spreadsheet_parser.py
"""
Spreadsheet Parser for Excel (XLS/XLSX) and CSV files

Handles multiple sheets, formulas, cell formatting, and structured data extraction.
"""

from __future__ import annotations
import logging
import json
import csv
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union, Tuple
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import hashlib

# Import base components
from .pdf_parser import ParsedBlock, BlockType

logger = logging.getLogger(__name__)


@dataclass
class SpreadsheetMetadata:
    """Metadata for spreadsheet files"""
    filename: str
    sheet_count: int
    total_rows: int
    total_cols: int
    has_formulas: bool
    has_pivot_tables: bool
    created_date: Optional[datetime] = None
    modified_date: Optional[datetime] = None
    author: Optional[str] = None
    sheets_info: List[Dict[str, Any]] = field(default_factory=list)


class SpreadsheetParser:
    """
    Enhanced spreadsheet parser for Excel and CSV files with error recovery.

    Features:
    - Multi-sheet support with error recovery
    - Formula extraction and evaluation
    - Cell formatting awareness
    - Named range support
    - Pivot table detection
    - Financial data recognition
    - Data type inference
    - Confidence scoring
    - Partial extraction on errors
    """

    def __init__(self,
                 extract_formulas: bool = True,
                 extract_formatting: bool = True,
                 extract_named_ranges: bool = True,
                 infer_headers: bool = True,
                 detect_financial_data: bool = True,
                 max_empty_rows: int = 10,
                 partial_extraction_on_error: bool = True,
                 min_confidence: float = 0.7,
                 max_rows_per_sheet: int = 100000):
        """
        Initialize spreadsheet parser with enhanced configuration.

        Args:
            extract_formulas: Extract and preserve formulas
            extract_formatting: Extract cell formatting information
            extract_named_ranges: Extract named ranges
            infer_headers: Automatically detect header rows
            detect_financial_data: Detect and tag financial data
            max_empty_rows: Stop processing after N empty rows
            partial_extraction_on_error: Continue extraction on sheet failures
            min_confidence: Minimum confidence threshold
            max_rows_per_sheet: Maximum rows to process per sheet (memory protection)
        """
        self.extract_formulas = extract_formulas
        self.extract_formatting = extract_formatting
        self.extract_named_ranges = extract_named_ranges
        self.infer_headers = infer_headers
        self.detect_financial_data = detect_financial_data
        self.max_empty_rows = max_empty_rows
        self.partial_extraction_on_error = partial_extraction_on_error
        self.min_confidence = min_confidence
        self.max_rows_per_sheet = max_rows_per_sheet
        
        # Track extraction errors and statistics
        self.extraction_errors = []
        self.extraction_stats = {
            'total_sheets': 0,
            'successful_sheets': 0,
            'failed_sheets': 0,
            'total_rows': 0,
            'total_cells': 0,
            'formulas_extracted': 0,
            'financial_tables': 0
        }

        # Initialize openpyxl for Excel
        try:
            import openpyxl
            from openpyxl.utils import get_column_letter
            self.openpyxl = openpyxl
            self.get_column_letter = get_column_letter
            self.excel_support = True
            logger.info("openpyxl initialized for Excel support")
        except ImportError:
            self.excel_support = False
            logger.warning("openpyxl not available, Excel support disabled")

        # Initialize xlrd for legacy Excel
        try:
            import xlrd
            self.xlrd = xlrd
            self.legacy_excel_support = True
        except ImportError:
            self.legacy_excel_support = False

        # pandas for advanced operations
        try:
            import pandas as pd
            self.pd = pd
            self.pandas_available = True
        except ImportError:
            self.pandas_available = False
            logger.warning("pandas not available, some features disabled")

    def parse(self,
              file_path: Union[str, Path],
              doc_id: Optional[str] = None,
              sheet_name: Optional[Union[str, int, List]] = None) -> List[ParsedBlock]:
        """
        Parse spreadsheet and extract structured content with error recovery.

        Args:
            file_path: Path to spreadsheet file
            doc_id: Optional document identifier
            sheet_name: Specific sheet(s) to parse (None = all sheets)

        Returns:
            List of ParsedBlock objects
        """
        file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        # Reset statistics
        self.extraction_errors = []
        self.extraction_stats = {
            'total_sheets': 0,
            'successful_sheets': 0,
            'failed_sheets': 0,
            'total_rows': 0,
            'total_cells': 0,
            'formulas_extracted': 0,
            'financial_tables': 0
        }

        # Generate doc ID if not provided
        if doc_id is None:
            doc_id = self._generate_doc_id(file_path)

        blocks = []

        try:
            # Route to appropriate parser based on file extension
            if file_path.suffix.lower() == '.csv':
                blocks = self._parse_csv_safe(file_path, doc_id)
            elif file_path.suffix.lower() in ['.xlsx', '.xlsm', '.xltx', '.xltm']:
                if not self.excel_support:
                    if self.pandas_available:
                        logger.warning("openpyxl not available, falling back to pandas")
                        blocks = self._parse_with_pandas(file_path, doc_id, sheet_name)
                    else:
                        raise RuntimeError("Excel support not available. Install openpyxl or pandas")
                else:
                    blocks = self._parse_excel_safe(file_path, doc_id, sheet_name)
            elif file_path.suffix.lower() == '.xls':
                if self.legacy_excel_support:
                    blocks = self._parse_legacy_excel_safe(file_path, doc_id, sheet_name)
                elif self.pandas_available:
                    blocks = self._parse_with_pandas(file_path, doc_id, sheet_name)
                else:
                    raise RuntimeError("Legacy Excel support not available. Install xlrd or pandas")
            else:
                raise ValueError(f"Unsupported file format: {file_path.suffix}")
                
        except Exception as e:
            logger.error(f"Failed to parse spreadsheet: {e}")
            self.extraction_errors.append(f"Parse error: {str(e)}")
            if not self.partial_extraction_on_error:
                raise

        # Add extraction statistics to metadata
        if blocks and self.extraction_stats['total_sheets'] > 0:
            stats_block = ParsedBlock(
                type=BlockType.METADATA,
                content=json.dumps(self.extraction_stats, indent=2),
                confidence=self._calculate_overall_confidence(),
                metadata={
                    "doc_id": doc_id,
                    "extraction_stats": self.extraction_stats,
                    "extraction_errors": self.extraction_errors[:10],
                    "success_rate": self.extraction_stats['successful_sheets'] / 
                                  self.extraction_stats['total_sheets'] if 
                                  self.extraction_stats['total_sheets'] > 0 else 0
                }
            )
            blocks.insert(0, stats_block)

        return blocks
    
    def _parse_csv_safe(self, file_path: Path, doc_id: str) -> List[ParsedBlock]:
        """Parse CSV with error recovery"""
        try:
            return self._parse_csv(file_path, doc_id)
        except Exception as e:
            logger.error(f"CSV parsing failed: {e}")
            self.extraction_errors.append(f"CSV error: {str(e)}")
            if self.partial_extraction_on_error:
                return []
            raise
    
    def _parse_excel_safe(self, file_path: Path, doc_id: str, 
                         sheet_name: Optional[Union[str, int, List]] = None) -> List[ParsedBlock]:
        """Parse Excel with error recovery"""
        try:
            return self._parse_excel(file_path, doc_id, sheet_name)
        except Exception as e:
            logger.error(f"Excel parsing failed: {e}")
            self.extraction_errors.append(f"Excel error: {str(e)}")
            if self.partial_extraction_on_error and self.pandas_available:
                logger.info("Falling back to pandas")
                return self._parse_with_pandas(file_path, doc_id, sheet_name)
            raise
    
    def _parse_legacy_excel_safe(self, file_path: Path, doc_id: str,
                                 sheet_name: Optional[Union[str, int, List]] = None) -> List[ParsedBlock]:
        """Parse legacy Excel with error recovery"""
        try:
            return self._parse_legacy_excel(file_path, doc_id, sheet_name)
        except Exception as e:
            logger.error(f"Legacy Excel parsing failed: {e}")
            self.extraction_errors.append(f"Legacy Excel error: {str(e)}")
            if self.partial_extraction_on_error and self.pandas_available:
                logger.info("Falling back to pandas")
                return self._parse_with_pandas(file_path, doc_id, sheet_name)
            raise
    
    def _calculate_overall_confidence(self) -> float:
        """Calculate overall extraction confidence"""
        if self.extraction_stats['total_sheets'] == 0:
            return 0.0
        
        success_rate = self.extraction_stats['successful_sheets'] / self.extraction_stats['total_sheets']
        
        # Boost confidence for financial tables
        if self.extraction_stats['financial_tables'] > 0:
            success_rate = min(1.0, success_rate * 1.1)
        
        # Reduce confidence if there were errors
        if self.extraction_errors:
            success_rate *= 0.9
        
        return success_rate

    def _parse_excel(self, file_path: Path, doc_id: str,
                    sheet_name: Optional[Union[str, int, List]] = None) -> List[ParsedBlock]:
        """Parse modern Excel files (.xlsx)"""
        blocks = []
        workbook = self.openpyxl.load_workbook(
            str(file_path),
            data_only=not self.extract_formulas
        )

        # Extract metadata
        metadata = self._extract_excel_metadata(workbook, file_path)
        blocks.append(ParsedBlock(
            type=BlockType.METADATA,
            content=json.dumps(metadata.__dict__, default=str),
            metadata={
                "doc_id": doc_id,
                "source": str(file_path),
                "spreadsheet_metadata": metadata.__dict__
            }
        ))

        # Determine sheets to process
        if sheet_name is None:
            sheets_to_process = workbook.sheetnames
        elif isinstance(sheet_name, str):
            sheets_to_process = [sheet_name]
        elif isinstance(sheet_name, int):
            sheets_to_process = [workbook.sheetnames[sheet_name]]
        else:
            sheets_to_process = sheet_name

        # Process each sheet
        for sheet_name in sheets_to_process:
            if sheet_name not in workbook.sheetnames:
                logger.warning(f"Sheet '{sheet_name}' not found")
                continue

            sheet = workbook[sheet_name]
            sheet_blocks = self._process_excel_sheet(sheet, doc_id, file_path)
            blocks.extend(sheet_blocks)

        # Extract named ranges
        if self.extract_named_ranges:
            named_ranges = self._extract_named_ranges(workbook)
            if named_ranges:
                blocks.append(ParsedBlock(
                    type=BlockType.METADATA,
                    content=json.dumps(named_ranges),
                    metadata={
                        "doc_id": doc_id,
                        "source": str(file_path),
                        "named_ranges": named_ranges
                    }
                ))

        workbook.close()
        return blocks

    def _process_excel_sheet(self, sheet, doc_id: str, file_path: Path) -> List[ParsedBlock]:
        """Process a single Excel sheet with error recovery"""
        blocks = []
        self.extraction_stats['total_sheets'] += 1
        
        try:
            # Get sheet dimensions with limits
            max_row = min(sheet.max_row, self.max_rows_per_sheet)
            max_col = sheet.max_column
            
            if max_row == self.max_rows_per_sheet:
                logger.warning(f"Sheet '{sheet.title}' truncated at {self.max_rows_per_sheet} rows")
                self.extraction_errors.append(f"Sheet '{sheet.title}' truncated for memory protection")

            # Detect header row
            header_row = 1
            headers = []

            if self.infer_headers:
                header_row, headers = self._detect_headers(sheet)

            # Extract data as table
            table_data = []
            empty_row_count = 0

            for row_idx in range(header_row, max_row + 1):
                row_data = []
                row_empty = True

                for col_idx in range(1, max_col + 1):
                    try:
                        cell = sheet.cell(row=row_idx, column=col_idx)
                        cell_value = self._extract_cell_value(cell)

                        if cell_value is not None and str(cell_value).strip():
                            row_empty = False
                            self.extraction_stats['total_cells'] += 1

                        # Extract formula if available
                        if self.extract_formulas and cell.data_type == 'f':
                            cell_info = {
                                "value": cell_value,
                                "formula": cell.value
                            }
                            row_data.append(cell_info)
                            self.extraction_stats['formulas_extracted'] += 1
                        else:
                            row_data.append(cell_value)
                    except Exception as e:
                        logger.warning(f"Cell extraction error at ({row_idx},{col_idx}): {e}")
                        row_data.append(None)

                if row_empty:
                    empty_row_count += 1
                    if empty_row_count >= self.max_empty_rows:
                        break
                else:
                    empty_row_count = 0
                    table_data.append(row_data)
                    self.extraction_stats['total_rows'] += 1

            if table_data:
                # Detect if it's financial data
                is_financial = False
                if self.detect_financial_data:
                    is_financial = self._is_financial_data(table_data, headers)
                    if is_financial:
                        self.extraction_stats['financial_tables'] += 1

                # Calculate confidence for this table
                confidence = self._calculate_table_confidence(table_data, headers, is_financial)

                # Create table block
                block = ParsedBlock(
                    type=BlockType.FINANCIAL_TABLE if is_financial else BlockType.TABLE,
                    content=self._table_to_csv(table_data),
                    confidence=confidence,
                    metadata={
                        "doc_id": doc_id,
                        "source": str(file_path),
                        "sheet_name": sheet.title,
                        "format": "csv",
                        "json": self._table_to_json(headers, table_data),
                        "rows": len(table_data),
                        "cols": max_col,
                        "is_financial": is_financial,
                        "has_formulas": any(
                            isinstance(cell, dict) and 'formula' in cell
                            for row in table_data for cell in row
                        ),
                        "quality": "high" if confidence > 0.9 else "medium" if confidence > 0.7 else "low"
                    }
                )
                blocks.append(block)
                
            self.extraction_stats['successful_sheets'] += 1
            
        except Exception as e:
            logger.error(f"Failed to process sheet '{sheet.title}': {e}")
            self.extraction_errors.append(f"Sheet '{sheet.title}': {str(e)[:100]}")
            self.extraction_stats['failed_sheets'] += 1
            if not self.partial_extraction_on_error:
                raise

        # Extract charts if present
        if hasattr(sheet, '_charts') and sheet._charts:
            for chart in sheet._charts:
                blocks.append(ParsedBlock(
                    type=BlockType.IMAGE,
                    content=f"Chart: {chart.title or 'Unnamed'}",
                    metadata={
                        "doc_id": doc_id,
                        "source": str(file_path),
                        "sheet_name": sheet.title,
                        "chart_type": str(type(chart).__name__)
                    }
                ))

        # Extract pivot tables if present
        if hasattr(sheet, 'pivot_tables') and sheet.pivot_tables:
            for pivot in sheet.pivot_tables:
                blocks.append(ParsedBlock(
                    type=BlockType.TABLE,
                    content=f"Pivot Table: {pivot.name}",
                    metadata={
                        "doc_id": doc_id,
                        "source": str(file_path),
                        "sheet_name": sheet.title,
                        "pivot_table": True
                    }
                ))

        return blocks

    def _parse_csv(self, file_path: Path, doc_id: str) -> List[ParsedBlock]:
        """Parse CSV files"""
        blocks = []

        # Read CSV
        with open(file_path, 'r', encoding='utf-8-sig') as f:
            # Detect delimiter
            sample = f.read(1024)
            f.seek(0)
            sniffer = csv.Sniffer()
            delimiter = sniffer.sniff(sample).delimiter

            reader = csv.reader(f, delimiter=delimiter)
            data = list(reader)

        if not data:
            return blocks

        # Detect headers
        headers = []
        data_start = 0

        if self.infer_headers and len(data) > 1:
            # Check if first row looks like headers
            first_row = data[0]
            second_row = data[1] if len(data) > 1 else []

            if self._looks_like_headers(first_row, second_row):
                headers = first_row
                data_start = 1

        # Extract data
        table_data = data[data_start:]

        if table_data:
            # Detect financial data
            is_financial = False
            if self.detect_financial_data:
                is_financial = self._is_financial_data(table_data, headers)

            # Create table block
            block = ParsedBlock(
                type=BlockType.TABLE,
                content=self._table_to_csv(table_data),
                metadata={
                    "doc_id": doc_id,
                    "source": str(file_path),
                    "format": "csv",
                    "json": self._table_to_json(headers, table_data),
                    "rows": len(table_data),
                    "cols": len(table_data[0]) if table_data else 0,
                    "is_financial": is_financial,
                    "headers": headers
                }
            )
            blocks.append(block)

        return blocks

    def _detect_headers(self, sheet) -> Tuple[int, List[str]]:
        """Detect header row in Excel sheet"""
        # Simple heuristic: look for row with mostly text that's different from next row
        for row_idx in range(1, min(10, sheet.max_row + 1)):
            row_values = []
            next_row_values = []

            for col_idx in range(1, sheet.max_column + 1):
                cell = sheet.cell(row=row_idx, column=col_idx)
                next_cell = sheet.cell(row=row_idx + 1, column=col_idx)

                row_values.append(self._extract_cell_value(cell))
                next_row_values.append(self._extract_cell_value(next_cell))

            if self._looks_like_headers(row_values, next_row_values):
                headers = [str(v) if v else f"Column_{i}"
                          for i, v in enumerate(row_values)]
                return row_idx + 1, headers

        return 1, []

    def _looks_like_headers(self, first_row: List, second_row: List) -> bool:
        """Check if first row looks like headers"""
        if not first_row:
            return False

        # Count text vs numeric in each row
        first_text_count = sum(1 for v in first_row
                              if v and isinstance(v, str) and not v.isdigit())
        second_text_count = sum(1 for v in second_row
                               if v and isinstance(v, str) and not v.isdigit())

        first_numeric_count = sum(1 for v in first_row
                                  if v and (isinstance(v, (int, float)) or
                                           (isinstance(v, str) and v.isdigit())))
        second_numeric_count = sum(1 for v in second_row
                                   if v and (isinstance(v, (int, float)) or
                                            (isinstance(v, str) and v.isdigit())))

        # Headers typically have more text, data rows have more numbers
        return first_text_count > first_numeric_count and \
               second_numeric_count >= second_text_count

    def _extract_cell_value(self, cell):
        """Extract value from Excel cell"""
        if cell.value is None:
            return None

        # Handle dates
        if cell.data_type == 'd' or isinstance(cell.value, datetime):
            return cell.value.isoformat() if isinstance(cell.value, datetime) else str(cell.value)

        # Handle formulas
        if cell.data_type == 'f':
            # Return calculated value if available
            if hasattr(cell, '_value'):
                return cell._value
            return cell.value

        # Handle errors
        if cell.data_type == 'e':
            return f"ERROR: {cell.value}"

        return cell.value

    def _is_financial_data(self, table_data: List[List], headers: List[str]) -> bool:
        """Detect if table contains financial data"""
        financial_keywords = [
            'amount', 'cost', 'price', 'total', 'budget', 'revenue',
            'expense', 'profit', 'loss', 'balance', 'debit', 'credit',
            'tax', 'discount', 'margin', 'roi', 'npv'
        ]

        # Check headers
        header_text = ' '.join(headers).lower()
        header_match_count = sum(1 for kw in financial_keywords if kw in header_text)

        if header_match_count >= 2:
            return True

        # Check for currency symbols and patterns
        currency_pattern = re.compile(r'[\$€£¥₹]|^\d+[,.]?\d*$')
        currency_count = 0

        for row in table_data[:10]:  # Check first 10 rows
            for cell in row:
                if cell and currency_pattern.search(str(cell)):
                    currency_count += 1

        return currency_count >= 5

    def _extract_excel_metadata(self, workbook, file_path: Path) -> SpreadsheetMetadata:
        """Extract Excel file metadata"""
        metadata = SpreadsheetMetadata(
            filename=file_path.name,
            sheet_count=len(workbook.sheetnames),
            total_rows=sum(ws.max_row for ws in workbook.worksheets),
            total_cols=max(ws.max_column for ws in workbook.worksheets),
            has_formulas=any(
                cell.data_type == 'f'
                for ws in workbook.worksheets
                for row in ws.iter_rows(max_row=min(100, ws.max_row))
                for cell in row
            ),
            has_pivot_tables=any(
                hasattr(ws, 'pivot_tables') and ws.pivot_tables
                for ws in workbook.worksheets
            )
        )

        # Extract document properties
        if hasattr(workbook, 'properties'):
            props = workbook.properties
            metadata.author = props.creator
            metadata.created_date = props.created
            metadata.modified_date = props.modified

        # Sheet information
        for sheet in workbook.worksheets:
            sheet_info = {
                "name": sheet.title,
                "rows": sheet.max_row,
                "cols": sheet.max_column,
                "hidden": sheet.sheet_state == 'hidden',
                "protected": sheet.protection.sheet
            }
            metadata.sheets_info.append(sheet_info)

        return metadata

    def _extract_named_ranges(self, workbook) -> Dict[str, Any]:
        """Extract named ranges from Excel"""
        named_ranges = {}

        for name, coord in workbook.defined_names.defined_name:
            named_ranges[name] = {
                "range": str(coord),
                "scope": coord.scope
            }

        return named_ranges

    def _table_to_csv(self, table_data: List[List]) -> str:
        """Convert table to CSV format"""
        import io

        output = io.StringIO()
        writer = csv.writer(output)

        for row in table_data:
            # Handle cells that might be dictionaries (with formulas)
            clean_row = []
            for cell in row:
                if isinstance(cell, dict):
                    clean_row.append(cell.get('value', ''))
                else:
                    clean_row.append(str(cell) if cell is not None else '')
            writer.writerow(clean_row)

        return output.getvalue()

    def _table_to_json(self, headers: List[str], table_data: List[List]) -> str:
        """Convert table to JSON with headers"""
        if not headers:
            return json.dumps(table_data, default=str)

        rows = []
        for row in table_data:
            row_dict = {}
            for i, cell in enumerate(row):
                if i < len(headers):
                    # Handle formula cells
                    if isinstance(cell, dict):
                        row_dict[headers[i]] = cell
                    else:
                        row_dict[headers[i]] = cell
            rows.append(row_dict)

        return json.dumps(rows, default=str)

    def _parse_with_pandas(self, file_path: Path, doc_id: str,
                          sheet_name: Optional[Union[str, int, List]] = None) -> List[ParsedBlock]:
        """Parse using pandas as fallback"""
        blocks = []

        # Read file based on extension
        if file_path.suffix.lower() == '.csv':
            df = self.pd.read_csv(file_path)
            dataframes = {'Sheet1': df}
        else:
            # Excel file
            excel_file = self.pd.ExcelFile(file_path)

            if sheet_name is None:
                dataframes = {sheet: excel_file.parse(sheet)
                            for sheet in excel_file.sheet_names}
            elif isinstance(sheet_name, (str, int)):
                dataframes = {str(sheet_name): excel_file.parse(sheet_name)}
            else:
                dataframes = {str(s): excel_file.parse(s) for s in sheet_name}

        # Process each dataframe
        for sheet_name, df in dataframes.items():
            if df.empty:
                continue

            # Convert to list format
            headers = df.columns.tolist()
            table_data = df.values.tolist()

            # Detect financial data
            is_financial = self._is_financial_data(table_data, headers) if self.detect_financial_data else False

            block = ParsedBlock(
                type=BlockType.TABLE,
                content=df.to_csv(index=False),
                metadata={
                    "doc_id": doc_id,
                    "source": str(file_path),
                    "sheet_name": sheet_name,
                    "format": "csv",
                    "json": df.to_json(orient='records'),
                    "rows": len(df),
                    "cols": len(df.columns),
                    "is_financial": is_financial,
                    "headers": headers,
                    "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()}
                }
            )
            blocks.append(block)

        return blocks

    def _calculate_table_confidence(self, table_data: List[List], headers: List[str], is_financial: bool) -> float:
        """Calculate confidence score for extracted table"""
        confidence = 0.8  # Base confidence
        
        # Well-structured tables with headers get higher confidence
        if headers and len(headers) > 1:
            confidence = 0.9
        
        # Financial tables with proper structure get even higher confidence
        if is_financial:
            confidence = min(1.0, confidence * 1.1)
        
        # Tables with many rows are typically more reliable
        if len(table_data) > 10:
            confidence = min(1.0, confidence * 1.05)
        
        # Very small tables might be less reliable
        if len(table_data) < 3:
            confidence *= 0.9
        
        # Tables with formulas are typically well-structured
        has_formulas = any(
            isinstance(cell, dict) and 'formula' in cell
            for row in table_data for cell in row
        )
        if has_formulas:
            confidence = min(1.0, confidence * 1.05)
        
        return confidence
    
    def _parse_legacy_excel(self, file_path: Path, doc_id: str,
                           sheet_name: Optional[Union[str, int, List]] = None) -> List[ParsedBlock]:
        """Parse legacy Excel files (.xls) using xlrd"""
        blocks = []
        
        try:
            workbook = self.xlrd.open_workbook(str(file_path))
            
            # Determine sheets to process
            if sheet_name is None:
                sheets_to_process = workbook.sheet_names()
            elif isinstance(sheet_name, str):
                sheets_to_process = [sheet_name]
            elif isinstance(sheet_name, int):
                sheets_to_process = [workbook.sheet_names()[sheet_name]]
            else:
                sheets_to_process = sheet_name
            
            # Process each sheet
            for sheet_name in sheets_to_process:
                if sheet_name not in workbook.sheet_names():
                    logger.warning(f"Sheet '{sheet_name}' not found")
                    continue
                
                sheet = workbook.sheet_by_name(sheet_name)
                self.extraction_stats['total_sheets'] += 1
                
                try:
                    # Extract data
                    table_data = []
                    for row_idx in range(min(sheet.nrows, self.max_rows_per_sheet)):
                        row_data = []
                        for col_idx in range(sheet.ncols):
                            cell = sheet.cell(row_idx, col_idx)
                            cell_value = cell.value
                            row_data.append(cell_value)
                        table_data.append(row_data)
                        self.extraction_stats['total_rows'] += 1
                    
                    if table_data:
                        # Detect headers
                        headers = []
                        data_start = 0
                        if self.infer_headers and len(table_data) > 1:
                            if self._looks_like_headers(table_data[0], table_data[1]):
                                headers = table_data[0]
                                data_start = 1
                        
                        # Extract data rows
                        data_rows = table_data[data_start:]
                        
                        # Detect financial data
                        is_financial = self._is_financial_data(data_rows, headers) if self.detect_financial_data else False
                        if is_financial:
                            self.extraction_stats['financial_tables'] += 1
                        
                        # Calculate confidence
                        confidence = self._calculate_table_confidence(data_rows, headers, is_financial)
                        
                        # Create block
                        block = ParsedBlock(
                            type=BlockType.FINANCIAL_TABLE if is_financial else BlockType.TABLE,
                            content=self._table_to_csv(data_rows),
                            confidence=confidence,
                            metadata={
                                "doc_id": doc_id,
                                "source": str(file_path),
                                "sheet_name": sheet_name,
                                "format": "csv",
                                "json": self._table_to_json(headers, data_rows),
                                "rows": len(data_rows),
                                "cols": sheet.ncols,
                                "is_financial": is_financial,
                                "headers": headers,
                                "parser": "xlrd"
                            }
                        )
                        blocks.append(block)
                    
                    self.extraction_stats['successful_sheets'] += 1
                    
                except Exception as e:
                    logger.error(f"Failed to process legacy sheet '{sheet_name}': {e}")
                    self.extraction_errors.append(f"Legacy sheet '{sheet_name}': {str(e)[:100]}")
                    self.extraction_stats['failed_sheets'] += 1
                    if not self.partial_extraction_on_error:
                        raise
            
        except Exception as e:
            logger.error(f"Failed to open legacy Excel file: {e}")
            self.extraction_errors.append(f"Legacy Excel open error: {str(e)}")
            raise
        
        return blocks
    
    def _generate_doc_id(self, file_path: Path) -> str:
        """Generate unique document ID"""
        import uuid
        return f"spreadsheet_{file_path.stem}_{uuid.uuid4().hex[:8]}"
