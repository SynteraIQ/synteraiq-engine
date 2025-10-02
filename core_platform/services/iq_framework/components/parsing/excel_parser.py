"""
Excel Parser - Microsoft Excel document parsing.
"""

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import logging
import io

from .base_parser import BaseParser, ParseResult, ParsedContent

logger = logging.getLogger(__name__)

class ExcelParser(BaseParser):
    """Parser for Microsoft Excel documents (.xlsx, .xls)."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        
        # Excel processing settings
        self.extract_all_sheets = self.config.get("extract_all_sheets", True)
        self.include_sheet_names = self.config.get("include_sheet_names", True)
        self.include_cell_formulas = self.config.get("include_cell_formulas", False)
        self.include_cell_comments = self.config.get("include_cell_comments", False)
        self.preserve_formatting = self.config.get("preserve_formatting", False)
        self.skip_empty_rows = self.config.get("skip_empty_rows", True)
        self.skip_empty_columns = self.config.get("skip_empty_columns", True)
        
        # Data conversion settings
        self.convert_dates = self.config.get("convert_dates", True)
        self.convert_numbers = self.config.get("convert_numbers", True)
        self.na_values = self.config.get("na_values", ["", "N/A", "NA", "#N/A", "NULL"])
        
        # Text extraction settings
        self.extract_as_text = self.config.get("extract_as_text", True)
        self.table_format = self.config.get("table_format", "markdown")  # markdown, csv, json
        
        # Import dependencies
        self._pandas = None
        self._openpyxl = None
        self._xlrd = None
        
    def _import_dependencies(self):
        """Import required dependencies on demand."""
        if self._pandas is None:
            try:
                import pandas as pd
                self._pandas = pd
            except ImportError:
                raise ImportError("pandas is required for Excel parsing. Install with: pip install pandas")
        
        if self._openpyxl is None:
            try:
                import openpyxl
                self._openpyxl = openpyxl
            except ImportError:
                logger.warning("openpyxl not available. .xlsx files may not parse correctly.")
        
        if self._xlrd is None:
            try:
                import xlrd  # type: ignore
                self._xlrd = xlrd
            except ImportError:
                logger.warning("xlrd not available. .xls files may not parse correctly.")
    
    async def parse(
        self,
        content_blob,
        options: Optional[Dict[str, Any]] = None
    ) -> ParseResult:
        """
        Parse Excel document.
        
        Args:
            content_blob: Excel content blob
            options: Parsing options
            
        Returns:
            ParseResult with parsed Excel content
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # Import dependencies
            self._import_dependencies()
            
            # Validate input
            if not self.can_parse(content_blob):
                return ParseResult(
                    success=False,
                    error=f"Excel parser cannot handle this content blob"
                )
            
            # Validate options
            validated_options = self.validate_options(options)
            
            # Preprocess
            processed_blob = await self.preprocess(content_blob)
            
            # Parse Excel content
            parsed_content = await self._parse_excel_content(processed_blob, validated_options)
            
            # Postprocess
            parse_result = ParseResult(
                success=True,
                content=parsed_content,
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
            
            return await self.postprocess(parse_result)
            
        except Exception as e:
            logger.error(f"Excel parsing failed: {e}", exc_info=True)
            return ParseResult(
                success=False,
                error=f"Excel parsing failed: {str(e)}",
                processing_time_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
    
    async def _parse_excel_content(
        self,
        content_blob,
        options: Dict[str, Any]
    ) -> ParsedContent:
        """Parse Excel content."""
        # Create BytesIO from content data
        if hasattr(content_blob, 'content_data') and content_blob.content_data:
            excel_data = io.BytesIO(content_blob.content_data)
        else:
            raise ValueError("No content data found in blob")
        
        # Determine Excel format
        is_xlsx = self._is_xlsx_format(content_blob)
        
        # Parse Excel file
        if is_xlsx:
            return await self._parse_xlsx_content(excel_data, options)
        else:
            return await self._parse_xls_content(excel_data, options)
    
    async def _parse_xlsx_content(
        self,
        excel_data: io.BytesIO,
        options: Dict[str, Any]
    ) -> ParsedContent:
        """Parse .xlsx Excel content."""
        try:
            # Read Excel file with pandas
            if self._pandas is None:
                raise RuntimeError("pandas not available")
            excel_file = self._pandas.ExcelFile(excel_data, engine='openpyxl')
            
            # Get sheet names
            sheet_names = excel_file.sheet_names
            
            # Parse sheets
            sheets_data = []
            all_text = []
            tables = []
            metadata = {
                "sheet_count": len(sheet_names),
                "sheet_names": sheet_names,
                "format": "xlsx"
            }
            
            for sheet_name in sheet_names:
                sheet_data = await self._parse_sheet(excel_file, sheet_name, options)
                sheets_data.append(sheet_data)
                
                if sheet_data.get("text"):
                    all_text.append(f"Sheet: {sheet_name}\n{sheet_data['text']}")
                
                if sheet_data.get("table"):
                    tables.append({
                        "sheet": sheet_name,
                        "data": sheet_data["table"],
                        "rows": sheet_data.get("row_count", 0),
                        "columns": sheet_data.get("column_count", 0)
                    })
            
            # Combine all text
            combined_text = "\n\n".join(all_text)
            
            # Create structure
            structure = {
                "sheets": sheets_data,
                "workbook_metadata": metadata
            }
            
            return ParsedContent(
                text=combined_text,
                metadata=metadata,
                tables=tables,
                structure=structure
            )
            
        except Exception as e:
            logger.error(f"Failed to parse .xlsx content: {e}")
            raise
    
    async def _parse_xls_content(
        self,
        excel_data: io.BytesIO,
        options: Dict[str, Any]
    ) -> ParsedContent:
        """Parse .xls Excel content."""
        try:
            # Read Excel file with pandas
            if self._pandas is None:
                raise RuntimeError("pandas not available")
            excel_file = self._pandas.ExcelFile(excel_data, engine='xlrd')
            
            # Get sheet names
            sheet_names = excel_file.sheet_names
            
            # Parse sheets
            sheets_data = []
            all_text = []
            tables = []
            metadata = {
                "sheet_count": len(sheet_names),
                "sheet_names": sheet_names,
                "format": "xls"
            }
            
            for sheet_name in sheet_names:
                sheet_data = await self._parse_sheet(excel_file, sheet_name, options)
                sheets_data.append(sheet_data)
                
                if sheet_data.get("text"):
                    all_text.append(f"Sheet: {sheet_name}\n{sheet_data['text']}")
                
                if sheet_data.get("table"):
                    tables.append({
                        "sheet": sheet_name,
                        "data": sheet_data["table"],
                        "rows": sheet_data.get("row_count", 0),
                        "columns": sheet_data.get("column_count", 0)
                    })
            
            # Combine all text
            combined_text = "\n\n".join(all_text)
            
            # Create structure
            structure = {
                "sheets": sheets_data,
                "workbook_metadata": metadata
            }
            
            return ParsedContent(
                text=combined_text,
                metadata=metadata,
                tables=tables,
                structure=structure
            )
            
        except Exception as e:
            logger.error(f"Failed to parse .xls content: {e}")
            raise
    
    async def _parse_sheet(
        self,
        excel_file,
        sheet_name: str,
        options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Parse individual Excel sheet."""
        try:
            # Read sheet data
            df = excel_file.parse(
                sheet_name,
                na_values=self.na_values,
                keep_default_na=False
            )
            
            # Skip empty rows/columns if configured
            if self.skip_empty_rows:
                df = df.dropna(how='all')
            
            if self.skip_empty_columns:
                df = df.dropna(axis=1, how='all')
            
            # Get sheet dimensions
            row_count, column_count = df.shape
            
            # Convert to text representation
            text_content = ""
            if options.get("extract_as_text", self.extract_as_text):
                text_content = self._dataframe_to_text(df, options)
            
            # Convert to table format
            table_data = self._dataframe_to_table(df, options)
            
            # Extract metadata
            sheet_metadata = {
                "name": sheet_name,
                "rows": row_count,
                "columns": column_count,
                "column_names": df.columns.tolist() if not df.empty else [],
                "has_header": self._detect_header(df),
                "data_types": df.dtypes.to_dict() if not df.empty else {}
            }
            
            return {
                "name": sheet_name,
                "text": text_content,
                "table": table_data,
                "metadata": sheet_metadata,
                "row_count": row_count,
                "column_count": column_count
            }
            
        except Exception as e:
            logger.error(f"Failed to parse sheet '{sheet_name}': {e}")
            return {
                "name": sheet_name,
                "text": "",
                "table": [],
                "metadata": {"error": str(e)},
                "row_count": 0,
                "column_count": 0
            }
    
    def _dataframe_to_text(
        self,
        df,
        options: Dict[str, Any]
    ) -> str:
        """Convert DataFrame to text representation."""
        if df.empty:
            return ""
        
        table_format = options.get("table_format", self.table_format)
        
        if table_format == "markdown":
            return df.to_markdown(index=False)
        elif table_format == "csv":
            return df.to_csv(index=False)
        else:
            # Default to string representation
            return df.to_string(index=False)
    
    def _dataframe_to_table(
        self,
        df,
        options: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Convert DataFrame to table structure."""
        if df.empty:
            return []
        
        # Convert to list of dictionaries
        records = df.to_dict('records')
        
        # Clean up NaN values
        cleaned_records = []
        for record in records:
            cleaned_record = {}
            for key, value in record.items():
                if self._pandas is not None and self._pandas.isna(value):
                    cleaned_record[key] = None
                else:
                    cleaned_record[key] = value
            cleaned_records.append(cleaned_record)
        
        return cleaned_records
    
    def _detect_header(self, df) -> bool:
        """Detect if DataFrame has a header row."""
        if df.empty or len(df) < 2:
            return False
        
        # Check if first row contains mostly strings while others contain numbers
        first_row_types = [type(val).__name__ for val in df.iloc[0].values]
        second_row_types = [type(val).__name__ for val in df.iloc[1].values]
        
        first_row_strings = sum(1 for t in first_row_types if t == 'str')
        second_row_strings = sum(1 for t in second_row_types if t == 'str')
        
        # If first row has significantly more strings, it's likely a header
        return first_row_strings > second_row_strings
    
    def _is_xlsx_format(self, content_blob) -> bool:
        """Determine if content is .xlsx format."""
        # Check content type
        if hasattr(content_blob, 'content_type') and content_blob.content_type:
            content_type = content_blob.content_type.lower()
            if 'openxmlformats' in content_type or 'xlsx' in content_type:
                return True
            if 'ms-excel' in content_type and 'xlsx' not in content_type:
                return False
        
        # Check filename extension
        if hasattr(content_blob, 'filename') and content_blob.filename:
            filename = content_blob.filename.lower()
            if filename.endswith('.xlsx'):
                return True
            if filename.endswith('.xls'):
                return False
        
        # Check file signature
        if hasattr(content_blob, 'content_data') and content_blob.content_data:
            # .xlsx files start with ZIP signature (PK)
            if content_blob.content_data.startswith(b'PK'):
                return True
            # .xls files start with OLE signature
            if content_blob.content_data.startswith(b'\xd0\xcf\x11\xe0'):
                return False
        
        # Default to .xlsx
        return True
    
    def get_supported_formats(self) -> List[str]:
        """Get list of supported file formats."""
        return [
            "xlsx",
            "xls",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.ms-excel",
            "application/excel",
            "application/x-excel",
            "application/x-msexcel"
        ]
    
    def get_supported_features(self) -> List[str]:
        """Get list of supported parsing features."""
        return [
            "text_extraction",
            "table_extraction",
            "multiple_sheets",
            "metadata_extraction",
            "structure_preservation",
            "data_type_detection",
            "header_detection",
            "formula_extraction",
            "comment_extraction"
        ]
    
    def validate_options(self, options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Validate and normalize parsing options."""
        validated = super().validate_options(options)
        
        if not options:
            return validated
        
        # Excel-specific options
        if "extract_all_sheets" in options:
            validated["extract_all_sheets"] = bool(options["extract_all_sheets"])
        
        if "include_sheet_names" in options:
            validated["include_sheet_names"] = bool(options["include_sheet_names"])
        
        if "include_cell_formulas" in options:
            validated["include_cell_formulas"] = bool(options["include_cell_formulas"])
        
        if "include_cell_comments" in options:
            validated["include_cell_comments"] = bool(options["include_cell_comments"])
        
        if "skip_empty_rows" in options:
            validated["skip_empty_rows"] = bool(options["skip_empty_rows"])
        
        if "skip_empty_columns" in options:
            validated["skip_empty_columns"] = bool(options["skip_empty_columns"])
        
        if "table_format" in options:
            format_val = options["table_format"]
            if format_val in ["markdown", "csv", "json"]:
                validated["table_format"] = format_val
        
        if "convert_dates" in options:
            validated["convert_dates"] = bool(options["convert_dates"])
        
        if "convert_numbers" in options:
            validated["convert_numbers"] = bool(options["convert_numbers"])
        
        if "extract_as_text" in options:
            validated["extract_as_text"] = bool(options["extract_as_text"])
        
        return validated

