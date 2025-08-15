# core_platform/services/finance/capex_autofill_service_simple.py
"""
CapEx Autofill Service - Production-Ready MVP Implementation

This service provides intelligent document extraction and form autofilling for CapEx proposals.
It uses OpenAI GPT-4 to extract structured information from uploaded documents.

Key Features:
- Multi-format document support (PDF, Word, Excel, Text)
- Multiple document processing with intelligent merging
- Confidence scoring for each extracted field
- Comprehensive error handling and recovery
- Optimized prompts for CapEx proposal extraction

Architecture:
- DocumentExtractor: Handles text extraction from various file formats
- OpenAIExtractor: Uses GPT-4 for intelligent field extraction
- CapExAutofillService: Orchestrates the extraction pipeline

Usage:
    service = CapExAutofillService(session)
    form = await service.autofill_from_documents(files, user_context)

Note: This is an LLM-only implementation optimized for MVP.
      RAG capabilities can be added post-MVP for handling larger documents.
"""

import os
import json
import logging
import time
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict
from pathlib import Path
import tempfile
from datetime import datetime
import hashlib
import asyncio

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
import openai
from openai import AsyncOpenAI
import PyPDF2
import docx
import openpyxl
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Configure module logger with detailed formatting
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@dataclass
class CapExForm:
    """Structured CapEx form data model for MVP
    
    Represents the extracted information from CapEx proposal documents.
    All fields are optional to handle partial extraction scenarios.
    """
    # Core fields
    proposal_number: Optional[str] = None
    project_name: Optional[str] = None
    description: Optional[str] = None
    justification: Optional[str] = None
    estimated_cost: Optional[float] = None
    currency: str = "USD"
    timeline: Optional[str] = None
    vendor: Optional[str] = None
    
    # ROI fields
    roi_percentage: Optional[float] = None
    payback_months: Optional[int] = None
    
    # Risk assessment
    risks: Optional[List[str]] = None
    
    # Confidence tracking
    confidence_scores: Dict[str, float] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API response"""
        return asdict(self)


class DocumentExtractor:
    """Extract text from various document formats
    
    Supports PDF, Word (docx/doc), Excel (xlsx/xls), and plain text files.
    Handles errors gracefully with fallback mechanisms.
    """
    
    @staticmethod
    async def extract_text(file_path: str) -> str:
        """Extract text from document
        
        Args:
            file_path: Path to the document file
            
        Returns:
            Extracted text content or empty string on failure
            
        Raises:
            ValueError: If file type is not supported
        """
        ext = Path(file_path).suffix.lower()
        
        logger.info(f"Extracting text from {ext} file: {Path(file_path).name}")
        start_time = time.time()
        
        try:
            if ext == '.pdf':
                text = DocumentExtractor._extract_pdf(file_path)
            elif ext in ['.docx', '.doc']:
                text = DocumentExtractor._extract_word(file_path)
            elif ext in ['.xlsx', '.xls']:
                text = DocumentExtractor._extract_excel(file_path)
            elif ext in ['.txt', '.text']:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    text = f.read()
            else:
                logger.error(f"Unsupported file type: {ext}")
                raise ValueError(f"Unsupported file type: {ext}. Supported: PDF, Word, Excel, Text")
            
            extraction_time = time.time() - start_time
            logger.info(f"Text extraction completed in {extraction_time:.2f}s, extracted {len(text)} characters")
            return text
            
        except Exception as e:
            logger.error(f"Failed to extract text from {file_path}: {str(e)}")
            raise
    
    @staticmethod
    def _extract_pdf(file_path: str) -> str:
        """Extract text from PDF with error recovery
        
        Args:
            file_path: Path to PDF file
            
        Returns:
            Extracted text or empty string on failure
        """
        text = []
        try:
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                total_pages = len(pdf_reader.pages)
                logger.debug(f"Processing PDF with {total_pages} pages")
                
                for page_num in range(total_pages):
                    try:
                        page = pdf_reader.pages[page_num]
                        page_text = page.extract_text()
                        if page_text:
                            text.append(page_text)
                            logger.debug(f"Extracted {len(page_text)} chars from page {page_num + 1}")
                    except Exception as page_error:
                        logger.warning(f"Failed to extract page {page_num + 1}: {page_error}")
                        continue
                        
            extracted = '\n'.join(text)
            logger.info(f"PDF extraction successful: {len(extracted)} total characters")
            return extracted
            
        except Exception as e:
            logger.error(f"Critical error extracting PDF {file_path}: {str(e)}", exc_info=True)
            return ""
    
    @staticmethod
    def _extract_word(file_path: str) -> str:
        """Extract text from Word document including tables
        
        Args:
            file_path: Path to Word document
            
        Returns:
            Extracted text or empty string on failure
        """
        try:
            doc = docx.Document(file_path)
            text = []
            
            # Extract paragraphs
            para_count = len(doc.paragraphs)
            logger.debug(f"Processing Word doc with {para_count} paragraphs")
            
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text.append(paragraph.text)
            
            # Extract from tables
            table_count = len(doc.tables)
            if table_count > 0:
                logger.debug(f"Processing {table_count} tables in Word doc")
                for table_idx, table in enumerate(doc.tables):
                    try:
                        for row in table.rows:
                            for cell in row.cells:
                                if cell.text.strip():
                                    text.append(cell.text)
                    except Exception as table_error:
                        logger.warning(f"Failed to extract table {table_idx + 1}: {table_error}")
            
            extracted = '\n'.join(text)
            logger.info(f"Word extraction successful: {len(extracted)} total characters")
            return extracted
            
        except Exception as e:
            logger.error(f"Critical error extracting Word doc {file_path}: {str(e)}", exc_info=True)
            return ""
    
    @staticmethod
    def _extract_excel(file_path: str) -> str:
        """Extract text from Excel"""
        try:
            wb = openpyxl.load_workbook(file_path, data_only=True)
            text = []
            
            for sheet_name in wb.sheetnames:
                sheet = wb[sheet_name]
                text.append(f"Sheet: {sheet_name}")
                
                for row in sheet.iter_rows(values_only=True):
                    row_text = ' | '.join(str(cell) if cell else '' for cell in row)
                    if row_text.strip():
                        text.append(row_text)
            
            return '\n'.join(text)
        except Exception as e:
            logger.error(f"Error extracting Excel: {e}")
            return ""


class OpenAIExtractor:
    """Extract CapEx information using OpenAI"""
    
    def __init__(self, api_key: Optional[str] = None):
        """Initialize with OpenAI API key"""
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OpenAI API key not found. Set OPENAI_API_KEY environment variable.")
        
        self.client = AsyncOpenAI(api_key=self.api_key)
    
    async def extract_capex_info(self, document_text: str, context: Dict[str, Any]) -> CapExForm:
        """
        Extract CapEx information from document text using OpenAI.
        
        Args:
            document_text: Extracted text from document
            context: Additional context (proposal_type, category, etc.)
            
        Returns:
            Populated CapExForm
        """
        # Prepare the extraction prompt
        prompt = self._build_extraction_prompt(document_text, context)
        
        try:
            # Call OpenAI
            response = await self.client.chat.completions.create(
                model="gpt-4-turbo-preview",  # Use GPT-4 for better extraction
                messages=[
                    {
                        "role": "system",
                        "content": """You are a CapEx proposal analyst. Extract key information from documents 
                        and return it in JSON format. Be precise and only extract what's explicitly stated.
                        For missing fields, use null. For confidence scores, use 0.0-1.0 scale."""
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.1,  # Low temperature for consistent extraction
                response_format={ "type": "json_object" }  # Force JSON response
            )
            
            # Parse response
            extracted_data = json.loads(response.choices[0].message.content)
            
            # Build CapExForm
            form = self._build_form_from_extraction(extracted_data)
            
            # Add confidence scores
            form = self._calculate_confidence_scores(form, extracted_data)
            
            return form
            
        except Exception as e:
            logger.error(f"OpenAI extraction error: {e}")
            # Return empty form with low confidence
            form = CapExForm()
            form.confidence_scores = {field: 0.0 for field in 
                                    ['proposal_number', 'project_name', 'estimated_cost']}
            return form
    
    def _build_extraction_prompt(self, document_text: str, context: Dict[str, Any]) -> str:
        """Build the extraction prompt"""
        # Truncate document if too long (OpenAI has token limits)
        max_chars = 10000
        if len(document_text) > max_chars:
            document_text = document_text[:max_chars] + "... [truncated]"
        
        prompt = f"""Extract CapEx proposal information from the following document.
        
Context:
- Proposal Type: {context.get('proposal_type', 'unknown')}
- Category: {context.get('category', 'unknown')}
- Priority: {context.get('priority', 'medium')}
- Additional Context: {context.get('additional_context', 'none')}

Document Text:
{document_text}

Extract the following information and return as JSON:
{{
    "proposal_number": "string or null",
    "project_name": "string or null",
    "description": "string (max 500 chars) or null",
    "justification": "string (max 1000 chars) or null",
    "estimated_cost": "number or null",
    "currency": "string (default USD)",
    "timeline": "string or null",
    "vendor": "string or null",
    "roi_percentage": "number (0-100) or null",
    "payback_months": "integer or null",
    "risks": ["list of risk strings"] or null,
    "confidence": {{
        "proposal_number": 0.0-1.0,
        "project_name": 0.0-1.0,
        "description": 0.0-1.0,
        "justification": 0.0-1.0,
        "estimated_cost": 0.0-1.0,
        "timeline": 0.0-1.0,
        "vendor": 0.0-1.0,
        "roi_percentage": 0.0-1.0
    }}
}}

Important:
- Only extract information that is explicitly stated
- For confidence scores: 1.0 = explicitly stated, 0.7 = strongly implied, 0.4 = weakly implied, 0.0 = not found
- If proposal_number is not found, generate one in format "CAPEX-2025-XXX"
- Convert all costs to numbers (remove currency symbols, commas)
- Timeline should be in format like "Q2 2025 - Q4 2025" if possible
"""
        return prompt
    
    def _build_form_from_extraction(self, extracted_data: Dict[str, Any]) -> CapExForm:
        """Build CapExForm from extracted data"""
        form = CapExForm()
        
        # Map extracted fields to form
        form.proposal_number = extracted_data.get('proposal_number') or f"CAPEX-2025-{int(time.time()) % 1000:03d}"
        form.project_name = extracted_data.get('project_name')
        form.description = extracted_data.get('description')
        form.justification = extracted_data.get('justification')
        form.estimated_cost = extracted_data.get('estimated_cost')
        form.currency = extracted_data.get('currency', 'USD')
        form.timeline = extracted_data.get('timeline')
        form.vendor = extracted_data.get('vendor')
        form.roi_percentage = extracted_data.get('roi_percentage')
        form.payback_months = extracted_data.get('payback_months')
        form.risks = extracted_data.get('risks', [])
        
        return form
    
    def _calculate_confidence_scores(self, form: CapExForm, extracted_data: Dict[str, Any]) -> CapExForm:
        """Add confidence scores to form"""
        confidence = extracted_data.get('confidence', {})
        
        # Set confidence scores from extraction
        form.confidence_scores = {
            'proposal_number': confidence.get('proposal_number', 1.0),  # Always high for generated
            'project_name': confidence.get('project_name', 0.0),
            'description': confidence.get('description', 0.0),
            'justification': confidence.get('justification', 0.0),
            'estimated_cost': confidence.get('estimated_cost', 0.0),
            'timeline': confidence.get('timeline', 0.0),
            'vendor': confidence.get('vendor', 0.0),
            'roi_percentage': confidence.get('roi_percentage', 0.0),
        }
        
        return form


class CapExAutofillService:
    """
    Simplified CapEx Autofill Service for MVP.
    
    This service:
    1. Accepts document uploads
    2. Extracts text from documents
    3. Uses OpenAI to extract CapEx information
    4. Returns structured form data
    """
    
    def __init__(self, session: Optional[AsyncSession] = None):
        """Initialize service"""
        self.session = session
        self.document_extractor = DocumentExtractor()
        self.openai_extractor = OpenAIExtractor()
        
        logger.info("Initialized CapEx Autofill Service (Simple)")
    
    async def autofill_from_document(self,
                                    file: UploadFile,
                                    user_context: Dict[str, Any]) -> CapExForm:
        """
        Main entry point for CapEx form autofilling.
        
        Args:
            file: Uploaded document
            user_context: User and request context
            
        Returns:
            Populated CapExForm with confidence scores
        """
        start_time = time.time()
        
        # Save uploaded file temporarily
        temp_path = await self._save_temp_file(file)
        
        try:
            # 1. Extract text from document
            logger.info(f"Extracting text from: {file.filename}")
            document_text = await self.document_extractor.extract_text(temp_path)
            
            if not document_text:
                logger.warning("No text extracted from document")
                return self._create_empty_form()
            
            # 2. Extract CapEx information using OpenAI
            logger.info("Extracting CapEx information with OpenAI")
            form = await self.openai_extractor.extract_capex_info(
                document_text,
                user_context
            )
            
            # 3. Post-process and validate
            form = self._post_process_form(form, user_context)
            
            # Log performance
            processing_time = time.time() - start_time
            logger.info(f"Autofill completed in {processing_time:.2f}s")
            
            return form
            
        except Exception as e:
            logger.error(f"Autofill error: {e}")
            return self._create_empty_form()
            
        finally:
            # Cleanup temp file
            Path(temp_path).unlink(missing_ok=True)
    
    async def _save_temp_file(self, file: UploadFile) -> str:
        """Save uploaded file temporarily with error handling
        
        Args:
            file: Uploaded file from FastAPI
            
        Returns:
            Path to saved temporary file
            
        Raises:
            IOError: If file cannot be saved
        """
        try:
            # Create temp directory if it doesn't exist
            temp_dir = Path(tempfile.gettempdir()) / "capex_uploads"
            temp_dir.mkdir(exist_ok=True, parents=True)
            
            # Generate unique filename
            timestamp = int(time.time() * 1000)
            safe_filename = "".join(c for c in file.filename if c.isalnum() or c in '._-')
            if not safe_filename:
                safe_filename = "unknown"
            
            # Add file extension if missing
            if '.' not in safe_filename:
                safe_filename += '.tmp'
                
            temp_path = temp_dir / f"{timestamp}_{safe_filename}"
            
            # Save file with size check
            content = await file.read()
            file_size_mb = len(content) / (1024 * 1024)
            logger.info(f"Saving temp file: {safe_filename} ({file_size_mb:.2f} MB)")
            
            if file_size_mb > 50:
                logger.warning(f"Large file detected: {file_size_mb:.2f} MB")
            
            temp_path.write_bytes(content)
            logger.debug(f"File saved to: {temp_path}")
            
            return str(temp_path)
            
        except Exception as e:
            logger.error(f"Failed to save temp file {file.filename}: {str(e)}")
            raise IOError(f"Could not save uploaded file: {str(e)}")
    
    def _post_process_form(self, form: CapExForm, context: Dict[str, Any]) -> CapExForm:
        """Post-process the form with validation and defaults
        
        Args:
            form: Extracted form data
            context: User context and metadata
            
        Returns:
            Validated and enriched form
        """
        try:
            # Ensure proposal number exists
            if not form.proposal_number:
                form.proposal_number = f"CAPEX-{datetime.now().year}-{int(time.time()) % 1000:03d}"
                form.confidence_scores['proposal_number'] = 1.0
                logger.debug(f"Generated proposal number: {form.proposal_number}")
            
            # Validate and set default currency
            if not form.currency:
                form.currency = "USD"
            elif form.currency not in ['USD', 'EUR', 'GBP', 'JPY', 'CNY', 'INR']:
                logger.warning(f"Unusual currency detected: {form.currency}")
            
            # Validate estimated cost
            if form.estimated_cost:
                if form.estimated_cost < 0:
                    logger.warning(f"Negative cost detected: {form.estimated_cost}, setting to 0")
                    form.estimated_cost = 0
                elif form.estimated_cost > 1_000_000_000:  # $1B
                    logger.warning(f"Very large cost detected: ${form.estimated_cost:,.0f}")
            
            # Validate ROI percentage
            if form.roi_percentage:
                if form.roi_percentage < -100 or form.roi_percentage > 1000:
                    logger.warning(f"Unusual ROI percentage: {form.roi_percentage}%")
                    form.roi_percentage = None
            
            # Validate payback months
            if form.payback_months:
                if form.payback_months < 0 or form.payback_months > 600:  # 50 years
                    logger.warning(f"Unusual payback period: {form.payback_months} months")
                    form.payback_months = None
            
            # Add metadata from context
            if 'proposal_type' in context:
                # Could add to form if needed
                logger.debug(f"Proposal type: {context['proposal_type']}")
            
            # Calculate overall confidence
            if form.confidence_scores:
                valid_scores = [s for s in form.confidence_scores.values() 
                               if isinstance(s, (int, float)) and 0 <= s <= 1]
                overall_confidence = sum(valid_scores) / len(valid_scores) if valid_scores else 0.0
            else:
                overall_confidence = 0.0
                form.confidence_scores = {}
            
            # Add overall confidence to scores
            form.confidence_scores['overall'] = overall_confidence
            
            logger.info(f"Form post-processing complete, overall confidence: {overall_confidence:.2%}")
            return form
            
        except Exception as e:
            logger.error(f"Error in form post-processing: {str(e)}", exc_info=True)
            return form  # Return form as-is if post-processing fails
    
    def _create_empty_form(self) -> CapExForm:
        """Create an empty form with low confidence"""
        form = CapExForm()
        form.proposal_number = f"CAPEX-2025-{int(time.time()) % 1000:03d}"
        form.confidence_scores = {
            'proposal_number': 1.0,
            'project_name': 0.0,
            'description': 0.0,
            'justification': 0.0,
            'estimated_cost': 0.0,
            'overall': 0.0
        }
        return form
    
    async def autofill_from_documents(self,
                                     files: List[UploadFile],
                                     user_context: Dict[str, Any]) -> CapExForm:
        """
        Process multiple documents and intelligently merge the extracted information.
        
        Args:
            files: List of uploaded documents
            user_context: User and request context
            
        Returns:
            Merged CapExForm with highest confidence information
        """
        start_time = time.time()
        
        if not files:
            return self._create_empty_form()
        
        # If single file, use existing method
        if len(files) == 1:
            return await self.autofill_from_document(files[0], user_context)
        
        logger.info(f"Processing {len(files)} documents for CapEx autofill")
        
        # Extract text from all documents
        all_texts = []
        file_names = []
        
        for file in files:
            temp_path = await self._save_temp_file(file)
            try:
                logger.info(f"Extracting text from: {file.filename}")
                text = await self.document_extractor.extract_text(temp_path)
                if text:
                    all_texts.append(text)
                    file_names.append(file.filename)
            finally:
                if Path(temp_path).exists():
                    Path(temp_path).unlink(missing_ok=True)
        
        if not all_texts:
            logger.warning("No text extracted from any document")
            return self._create_empty_form()
        
        # Combine texts with document markers
        combined_text = "\n\n--- DOCUMENT BOUNDARY ---\n\n".join([
            f"Document: {name}\n{text}" 
            for name, text in zip(file_names, all_texts)
        ])
        
        # If combined text is too long, process documents separately and merge
        if len(combined_text) > 15000:  # Increased limit for multiple docs
            logger.info("Combined text too long, processing documents separately")
            forms = []
            
            for text, name in zip(all_texts, file_names):
                logger.info(f"Processing document: {name}")
                form = await self.openai_extractor.extract_capex_info(
                    text,
                    {**user_context, "document_name": name}
                )
                forms.append(form)
            
            # Merge forms intelligently
            merged_form = self._merge_forms(forms)
        else:
            # Process combined text as one
            logger.info("Processing combined documents with OpenAI")
            merged_form = await self.openai_extractor.extract_capex_info(
                combined_text,
                {**user_context, "multiple_documents": True, "document_count": len(files)}
            )
        
        # Post-process the merged form
        merged_form = self._post_process_form(merged_form, user_context)
        
        # Log performance
        processing_time = time.time() - start_time
        logger.info(f"Multi-document autofill completed in {processing_time:.2f}s")
        
        return merged_form
    
    def _merge_forms(self, forms: List[CapExForm]) -> CapExForm:
        """
        Intelligently merge multiple CapEx forms by selecting highest confidence values.
        
        Args:
            forms: List of extracted forms from different documents
            
        Returns:
            Merged form with best information
        """
        if not forms:
            return self._create_empty_form()
        
        if len(forms) == 1:
            return forms[0]
        
        merged = CapExForm()
        confidence_scores = {}
        
        # Fields to merge with confidence-based selection
        fields = [
            'proposal_number', 'project_name', 'description', 'justification',
            'estimated_cost', 'currency', 'timeline', 'vendor', 
            'roi_percentage', 'payback_months'
        ]
        
        for field in fields:
            best_value = None
            best_confidence = 0.0
            
            for form in forms:
                value = getattr(form, field, None)
                if value is not None:
                    # Get confidence for this field
                    field_confidence = form.confidence_scores.get(field, 0.5)
                    
                    if field_confidence > best_confidence:
                        best_value = value
                        best_confidence = field_confidence
            
            if best_value is not None:
                setattr(merged, field, best_value)
                confidence_scores[field] = best_confidence
        
        # Merge risks (combine unique risks from all forms)
        all_risks = []
        for form in forms:
            if form.risks:
                all_risks.extend(form.risks)
        merged.risks = list(set(all_risks))[:10]  # Limit to 10 unique risks
        
        # Set confidence scores
        merged.confidence_scores = confidence_scores
        
        # Calculate overall confidence
        if confidence_scores:
            overall = sum(confidence_scores.values()) / len(confidence_scores)
            merged.confidence_scores['overall'] = overall
        
        return merged


# For dependency injection in FastAPI
async def get_autofill_service(session: AsyncSession) -> CapExAutofillService:
    """FastAPI dependency for autofill service"""
    return CapExAutofillService(session)