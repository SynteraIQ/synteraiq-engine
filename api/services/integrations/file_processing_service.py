"""
File Processing Service for Auto-Fill System

Handles extraction and processing of content from various file types
including PDF, Word, Excel, and images for CapEx proposal auto-fill.
"""

import logging
import asyncio
import tempfile
import os
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path
import mimetypes

import pandas as pd
import PyPDF2
import docx
from PIL import Image
import pytesseract
import openpyxl
from pdfplumber import PDF
import magic
import aiofiles
from fastapi import UploadFile, HTTPException

logger = logging.getLogger(__name__)


@dataclass
class ProcessedFileContent:
    """Structured representation of processed file content"""
    filename: str
    file_type: str
    text_content: str
    structured_data: Dict[str, Any]
    financial_data: Dict[str, Any] 
    metadata: Dict[str, Any]
    processing_confidence: float
    extraction_errors: List[str]


class FileProcessingService:
    """
    Production-ready file processing service for auto-fill system
    """
    
    # Supported file types and their MIME types
    SUPPORTED_TYPES = {
        'application/pdf': 'pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
        'application/msword': 'doc',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx',
        'application/vnd.ms-excel': 'xls',
        'text/csv': 'csv',
        'image/jpeg': 'jpg',
        'image/png': 'png',
        'image/tiff': 'tiff',
        'text/plain': 'txt'
    }
    
    # Maximum file size (25MB)
    MAX_FILE_SIZE = 25 * 1024 * 1024
    
    def __init__(self):
        self.temp_dir = tempfile.mkdtemp()
        
        # Financial keywords for extraction
        self.financial_keywords = [
            'cost', 'price', 'budget', 'expense', 'investment',
            'capital', 'capex', 'opex', 'roi', 'revenue',
            'savings', 'benefit', 'payback', 'npv', 'irr'
        ]
        
        # Project type keywords
        self.project_type_keywords = {
            'equipment': ['equipment', 'machinery', 'hardware', 'tools', 'devices'],
            'software': ['software', 'application', 'system', 'platform', 'license'],
            'infrastructure': ['infrastructure', 'network', 'server', 'datacenter', 'cloud'],
            'building': ['building', 'construction', 'renovation', 'facility', 'office'],
            'technology': ['technology', 'tech', 'innovation', 'digital', 'automation'],
            'vehicle': ['vehicle', 'car', 'truck', 'fleet', 'transportation']
        }

    async def process_file(self, file_info: Dict[str, Any]) -> ProcessedFileContent:
        """
        Process a single file and extract relevant content
        
        Args:
            file_info: Dictionary containing file information including content/path
            
        Returns:
            ProcessedFileContent: Structured content from the file
        """
        try:
            # Validate file
            self._validate_file(file_info)
            
            # Determine file type
            file_type = self._detect_file_type(file_info)
            
            # Process based on file type
            if file_type == 'pdf':
                content = await self._process_pdf(file_info)
            elif file_type in ['docx', 'doc']:
                content = await self._process_word(file_info)
            elif file_type in ['xlsx', 'xls']:
                content = await self._process_excel(file_info)
            elif file_type == 'csv':
                content = await self._process_csv(file_info)
            elif file_type in ['jpg', 'png', 'tiff']:
                content = await self._process_image(file_info)
            elif file_type == 'txt':
                content = await self._process_text(file_info)
            else:
                raise ValueError(f"Unsupported file type: {file_type}")
            
            # Extract financial information
            financial_data = self._extract_financial_data(content.text_content)
            
            # Extract project type indicators
            project_indicators = self._extract_project_indicators(content.text_content)
            
            # Update content with extracted data
            content.financial_data.update(financial_data)
            content.metadata.update(project_indicators)
            
            return content
            
        except Exception as e:
            logger.error(f"File processing failed for {file_info.get('name', 'unknown')}: {e}")
            return ProcessedFileContent(
                filename=file_info.get('name', 'unknown'),
                file_type='unknown',
                text_content='',
                structured_data={},
                financial_data={},
                metadata={'error': str(e)},
                processing_confidence=0.0,
                extraction_errors=[str(e)]
            )

    def _validate_file(self, file_info: Dict[str, Any]) -> None:
        """Validate file size and type"""
        
        # Check file size
        file_size = file_info.get('size', 0)
        if file_size > self.MAX_FILE_SIZE:
            raise ValueError(f"File size ({file_size} bytes) exceeds maximum allowed size ({self.MAX_FILE_SIZE} bytes)")
        
        # Check file type
        mime_type = file_info.get('content_type') or file_info.get('mime_type')
        if mime_type not in self.SUPPORTED_TYPES:
            raise ValueError(f"Unsupported file type: {mime_type}")

    def _detect_file_type(self, file_info: Dict[str, Any]) -> str:
        """Detect file type from MIME type or extension"""
        
        # Try MIME type first
        mime_type = file_info.get('content_type') or file_info.get('mime_type')
        if mime_type in self.SUPPORTED_TYPES:
            return self.SUPPORTED_TYPES[mime_type]
        
        # Fall back to file extension
        filename = file_info.get('name', '')
        if filename:
            ext = Path(filename).suffix.lower()
            ext_to_type = {
                '.pdf': 'pdf',
                '.docx': 'docx',
                '.doc': 'doc',
                '.xlsx': 'xlsx',
                '.xls': 'xls',
                '.csv': 'csv',
                '.jpg': 'jpg',
                '.jpeg': 'jpg',
                '.png': 'png',
                '.tiff': 'tiff',
                '.txt': 'txt'
            }
            return ext_to_type.get(ext, 'unknown')
        
        return 'unknown'

    async def _process_pdf(self, file_info: Dict[str, Any]) -> ProcessedFileContent:
        """Process PDF files using both PyPDF2 and pdfplumber"""
        
        text_content = ""
        structured_data = {}
        errors = []
        confidence = 0.8
        
        try:
            # Get file content
            file_content = await self._get_file_content(file_info)
            
            # Save to temporary file
            temp_path = os.path.join(self.temp_dir, f"temp_{file_info.get('name', 'file')}.pdf")
            async with aiofiles.open(temp_path, 'wb') as f:
                await f.write(file_content)
            
            # Try pdfplumber first (better for tables)
            try:
                with PDF.open(temp_path) as pdf:
                    for page in pdf.pages:
                        # Extract text
                        page_text = page.extract_text()
                        if page_text:
                            text_content += page_text + "\n"
                        
                        # Extract tables
                        tables = page.extract_tables()
                        if tables:
                            structured_data[f'page_{page.page_number}_tables'] = tables
                            
            except Exception as e:
                errors.append(f"pdfplumber extraction failed: {e}")
                confidence *= 0.8
                
                # Fall back to PyPDF2
                try:
                    with open(temp_path, 'rb') as f:
                        pdf_reader = PyPDF2.PdfReader(f)
                        for page_num, page in enumerate(pdf_reader.pages):
                            text_content += page.extract_text() + "\n"
                except Exception as e2:
                    errors.append(f"PyPDF2 extraction failed: {e2}")
                    confidence *= 0.5
            
            # Clean up temp file
            os.unlink(temp_path)
            
        except Exception as e:
            errors.append(f"PDF processing error: {e}")
            confidence = 0.0
        
        return ProcessedFileContent(
            filename=file_info.get('name', 'unknown.pdf'),
            file_type='pdf',
            text_content=text_content.strip(),
            structured_data=structured_data,
            financial_data={},
            metadata={'pages': len(text_content.split('\n')) if text_content else 0},
            processing_confidence=confidence,
            extraction_errors=errors
        )

    async def _process_excel(self, file_info: Dict[str, Any]) -> ProcessedFileContent:
        """Process Excel files with comprehensive data extraction"""
        
        text_content = ""
        structured_data = {}
        errors = []
        confidence = 0.9
        
        try:
            # Get file content
            file_content = await self._get_file_content(file_info)
            
            # Save to temporary file
            temp_path = os.path.join(self.temp_dir, f"temp_{file_info.get('name', 'file')}.xlsx")
            async with aiofiles.open(temp_path, 'wb') as f:
                await f.write(file_content)
            
            # Read Excel file
            with pd.ExcelFile(temp_path) as xls:
                for sheet_name in xls.sheet_names:
                    try:
                        df = pd.read_excel(xls, sheet_name=sheet_name)
                        
                        # Convert to structured data
                        sheet_data = {
                            'columns': df.columns.tolist(),
                            'data': df.to_dict('records'),
                            'shape': df.shape,
                            'summary': df.describe().to_dict() if len(df) > 0 else {}
                        }
                        structured_data[sheet_name] = sheet_data
                        
                        # Extract text content
                        text_content += f"Sheet: {sheet_name}\n"
                        text_content += f"Columns: {', '.join(df.columns)}\n"
                        
                        # Add key financial data to text
                        financial_cols = [col for col in df.columns 
                                        if any(keyword in col.lower() 
                                              for keyword in self.financial_keywords)]
                        
                        for col in financial_cols:
                            if df[col].dtype in ['int64', 'float64']:
                                text_content += f"{col}: Total={df[col].sum()}, Avg={df[col].mean():.2f}\n"
                        
                        text_content += "\n"
                        
                    except Exception as e:
                        errors.append(f"Error processing sheet {sheet_name}: {e}")
                        confidence *= 0.9
            
            # Clean up temp file
            os.unlink(temp_path)
            
        except Exception as e:
            errors.append(f"Excel processing error: {e}")
            confidence = 0.0
        
        return ProcessedFileContent(
            filename=file_info.get('name', 'unknown.xlsx'),
            file_type='xlsx',
            text_content=text_content.strip(),
            structured_data=structured_data,
            financial_data={},
            metadata={'sheets': len(structured_data)},
            processing_confidence=confidence,
            extraction_errors=errors
        )

    async def _process_word(self, file_info: Dict[str, Any]) -> ProcessedFileContent:
        """Process Word documents (.docx)"""
        
        text_content = ""
        structured_data = {}
        errors = []
        confidence = 0.85
        
        try:
            # Get file content
            file_content = await self._get_file_content(file_info)
            
            # Save to temporary file
            temp_path = os.path.join(self.temp_dir, f"temp_{file_info.get('name', 'file')}.docx")
            async with aiofiles.open(temp_path, 'wb') as f:
                await f.write(file_content)
            
            # Read Word document
            doc = docx.Document(temp_path)
            
            # Extract paragraphs
            paragraphs = []
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    paragraphs.append(paragraph.text.strip())
                    text_content += paragraph.text.strip() + "\n"
            
            # Extract tables
            tables = []
            for table in doc.tables:
                table_data = []
                for row in table.rows:
                    row_data = [cell.text.strip() for cell in row.cells]
                    table_data.append(row_data)
                tables.append(table_data)
                
                # Add table content to text
                for row in table_data:
                    text_content += " | ".join(row) + "\n"
            
            structured_data = {
                'paragraphs': paragraphs,
                'tables': tables,
                'paragraph_count': len(paragraphs),
                'table_count': len(tables)
            }
            
            # Clean up temp file
            os.unlink(temp_path)
            
        except Exception as e:
            errors.append(f"Word processing error: {e}")
            confidence = 0.0
        
        return ProcessedFileContent(
            filename=file_info.get('name', 'unknown.docx'),
            file_type='docx',
            text_content=text_content.strip(),
            structured_data=structured_data,
            financial_data={},
            metadata={'paragraphs': len(structured_data.get('paragraphs', []))},
            processing_confidence=confidence,
            extraction_errors=errors
        )

    async def _process_image(self, file_info: Dict[str, Any]) -> ProcessedFileContent:
        """Process images using OCR"""
        
        text_content = ""
        errors = []
        confidence = 0.6  # OCR is less reliable
        
        try:
            # Get file content
            file_content = await self._get_file_content(file_info)
            
            # Save to temporary file
            temp_path = os.path.join(self.temp_dir, f"temp_{file_info.get('name', 'file')}")
            async with aiofiles.open(temp_path, 'wb') as f:
                await f.write(file_content)
            
            # Open image and perform OCR
            with Image.open(temp_path) as img:
                # Optimize image for OCR
                img = img.convert('RGB')
                
                # Perform OCR
                text_content = pytesseract.image_to_string(img)
                
                # Get OCR confidence if available
                try:
                    ocr_data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
                    confidences = [int(conf) for conf in ocr_data['conf'] if int(conf) > 0]
                    if confidences:
                        confidence = min(0.9, sum(confidences) / len(confidences) / 100)
                except:
                    pass
            
            # Clean up temp file
            os.unlink(temp_path)
            
        except Exception as e:
            errors.append(f"Image OCR processing error: {e}")
            confidence = 0.0
        
        return ProcessedFileContent(
            filename=file_info.get('name', 'unknown.jpg'),
            file_type='image',
            text_content=text_content.strip(),
            structured_data={},
            financial_data={},
            metadata={'ocr_confidence': confidence},
            processing_confidence=confidence,
            extraction_errors=errors
        )

    async def _get_file_content(self, file_info: Dict[str, Any]) -> bytes:
        """Get file content from file_info"""
        
        if 'content' in file_info:
            return file_info['content']
        elif 'path' in file_info:
            async with aiofiles.open(file_info['path'], 'rb') as f:
                return await f.read()
        elif isinstance(file_info.get('file'), UploadFile):
            return await file_info['file'].read()
        else:
            raise ValueError("No file content or path provided")

    def _extract_financial_data(self, text: str) -> Dict[str, Any]:
        """Extract financial information from text"""
        
        financial_data = {
            'currency_amounts': [],
            'percentages': [],
            'financial_terms': [],
            'cost_categories': {}
        }
        
        # Extract currency amounts
        currency_patterns = [
            r'\$\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)',  # $1,000.00
            r'(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)\s*(?:dollars?|USD)',  # 1000 dollars
            r'(\d+(?:\.\d+)?)\s*[kK]',  # 100k
            r'(\d+(?:\.\d+)?)\s*[mM](?:illion)?',  # 2M or 2 million
        ]
        
        for pattern in currency_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            financial_data['currency_amounts'].extend(matches)
        
        # Extract percentages
        percentage_pattern = r'(\d+(?:\.\d+)?)\s*%'
        percentages = re.findall(percentage_pattern, text)
        financial_data['percentages'] = [float(p) for p in percentages]
        
        # Find financial terms
        for keyword in self.financial_keywords:
            if keyword.lower() in text.lower():
                financial_data['financial_terms'].append(keyword)
        
        return financial_data

    def _extract_project_indicators(self, text: str) -> Dict[str, Any]:
        """Extract project type and other indicators from text"""
        
        indicators = {
            'project_type_indicators': {},
            'department_indicators': [],
            'priority_indicators': [],
            'timeline_indicators': []
        }
        
        text_lower = text.lower()
        
        # Project type indicators
        for proj_type, keywords in self.project_type_keywords.items():
            score = sum(1 for keyword in keywords if keyword in text_lower)
            if score > 0:
                indicators['project_type_indicators'][proj_type] = score
        
        # Department indicators
        dept_keywords = {
            'IT': ['it', 'information technology', 'tech', 'software', 'system'],
            'Finance': ['finance', 'accounting', 'budget', 'cost'],
            'Operations': ['operations', 'manufacturing', 'production', 'facility'],
            'HR': ['hr', 'human resources', 'people', 'staff'],
            'Marketing': ['marketing', 'sales', 'customer', 'commercial']
        }
        
        for dept, keywords in dept_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                indicators['department_indicators'].append(dept)
        
        # Timeline indicators
        timeline_patterns = [
            r'\d+\s*months?',
            r'\d+\s*weeks?',
            r'q[1-4]',
            r'quarter',
            r'asap',
            r'urgent'
        ]
        
        for pattern in timeline_patterns:
            matches = re.findall(pattern, text_lower)
            indicators['timeline_indicators'].extend(matches)
        
        return indicators

    async def _process_csv(self, file_info: Dict[str, Any]) -> ProcessedFileContent:
        """Process CSV files"""
        # Implementation similar to Excel processing
        pass

    async def _process_text(self, file_info: Dict[str, Any]) -> ProcessedFileContent:
        """Process plain text files"""
        # Implementation for text file processing
        pass


# Factory function for dependency injection
def get_file_processing_service() -> FileProcessingService:
    """Factory function to get FileProcessingService instance"""
    return FileProcessingService()