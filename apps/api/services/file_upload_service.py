from typing import List, Optional, Dict, Any, Union, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from uuid import UUID
import uuid
from datetime import datetime
import os
import mimetypes
import pandas as pd
import json
from pathlib import Path
import logging

from apps.api.models.base import TenantScopedWithMetadata
from apps.api.models.file_upload import FileUpload, UploadStatus

logger = logging.getLogger(__name__)


class FileUploadService:
    """Generic file upload service for handling various file types across modules"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def validate_file_type(self, file_content: bytes, filename: str, allowed_types: List[str]) -> bool:
        """Validate if file type is allowed"""
        # Get MIME type
        mime_type, _ = mimetypes.guess_type(filename)
        
        # Check file extension
        file_extension = Path(filename).suffix.lower()
        
        # Check if file type is allowed
        if mime_type and mime_type in allowed_types:
            return True
        
        if file_extension in allowed_types:
            return True
            
        return False
    
    def validate_file_size(self, file_content: bytes, max_size_mb: int = 10) -> bool:
        """Validate file size"""
        file_size_mb = len(file_content) / (1024 * 1024)
        return file_size_mb <= max_size_mb
    
    def parse_excel_file(self, file_content: bytes, sheet_name: Optional[str] = None) -> Dict[str, Any]:
        """Parse Excel file and return structured data"""
        try:
            # Read Excel file
            if sheet_name:
                df = pd.read_excel(file_content, sheet_name=sheet_name)
            else:
                df = pd.read_excel(file_content)
            
            # Convert to dictionary format
            data = {
                'headers': df.columns.tolist(),
                'rows': df.values.tolist(),
                'total_rows': len(df),
                'total_columns': len(df.columns),
                'sheet_names': pd.ExcelFile(file_content).sheet_names if not sheet_name else [sheet_name]
            }
            
            return data
            
        except Exception as e:
            logger.error(f"Error parsing Excel file: {str(e)}")
            raise ValueError(f"Failed to parse Excel file: {str(e)}")
    
    def parse_csv_file(self, file_content: bytes, encoding: str = 'utf-8', delimiter: str = ',') -> Dict[str, Any]:
        """Parse CSV file and return structured data"""
        try:
            # Read CSV file
            df = pd.read_csv(file_content, encoding=encoding, delimiter=delimiter)
            
            # Convert to dictionary format
            data = {
                'headers': df.columns.tolist(),
                'rows': df.values.tolist(),
                'total_rows': len(df),
                'total_columns': len(df.columns)
            }
            
            return data
            
        except Exception as e:
            logger.error(f"Error parsing CSV file: {str(e)}")
            raise ValueError(f"Failed to parse CSV file: {str(e)}")
    
    def validate_data_structure(self, data: Dict[str, Any], required_columns: List[str], optional_columns: List[str] = None) -> Tuple[bool, List[str]]:
        """Validate data structure against required and optional columns"""
        headers = data.get('headers', [])
        missing_required = []
        missing_optional = []
        
        # Check required columns
        for col in required_columns:
            if col not in headers:
                missing_required.append(col)
        
        # Check optional columns
        if optional_columns:
            for col in optional_columns:
                if col not in headers:
                    missing_optional.append(col)
        
        return len(missing_required) == 0, missing_required + missing_optional
    
    def transform_data_for_model(self, data: Dict[str, Any], field_mapping: Dict[str, str], 
                                model_class: type, account_id: UUID, organization_id: UUID,
                                **kwargs) -> List[Any]:
        """Transform parsed data into model instances"""
        headers = data.get('headers', [])
        rows = data.get('rows', [])
        model_instances = []
        
        for row in rows:
            # Create row dictionary
            row_dict = dict(zip(headers, row))
            
            # Map fields according to field_mapping
            model_data = {}
            for model_field, data_field in field_mapping.items():
                if data_field in row_dict:
                    model_data[model_field] = row_dict[data_field]
            
            # Add required fields
            model_data.update({
                'account_id': account_id,
                'organization_id': organization_id,
                **kwargs
            })
            
            # Create model instance
            try:
                instance = model_class(**model_data)
                model_instances.append(instance)
            except Exception as e:
                logger.warning(f"Failed to create model instance for row: {row_dict}, error: {str(e)}")
                continue
        
        return model_instances
    
    def save_file_metadata(self, filename: str, file_size: int, file_type: str, 
                          upload_purpose: str, module: str, account_id: UUID, organization_id: UUID,
                          assistant_id: Optional[UUID] = None, metadata: Optional[Dict] = None,
                          reference_id: Optional[UUID] = None, reference_type: Optional[str] = None) -> FileUpload:
        """Save file upload metadata to database"""
        
        # Generate unique filename
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        
        # Create file upload record
        file_upload = FileUpload(
            filename=unique_filename,
            original_filename=filename,
            file_size=file_size,
            file_type=file_type,
            upload_purpose=upload_purpose,
            module=module,
            reference_id=reference_id,
            reference_type=reference_type,
            status=UploadStatus.PENDING,
            assistant_id=assistant_id,
            metadata=metadata or {},
            account_id=account_id,
            organization_id=organization_id
        )
        
        self.db.add(file_upload)
        self.db.commit()
        self.db.refresh(file_upload)
        
        return file_upload
    
    def process_aop_upload(self, file_content: bytes, filename: str, account_id: UUID, 
                          organization_id: UUID, assistant_id: Optional[UUID] = None,
                          **kwargs) -> Dict[str, Any]:
        """Process AOP file upload specifically"""
        
        # Validate file
        allowed_types = ['.xlsx', '.xls', '.csv', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 
                        'application/vnd.ms-excel', 'text/csv']
        
        if not self.validate_file_type(file_content, filename, allowed_types):
            raise ValueError("Invalid file type. Only Excel and CSV files are allowed.")
        
        if not self.validate_file_size(file_content, max_size_mb=20):
            raise ValueError("File size too large. Maximum size is 20MB.")
        
        # Parse file
        file_extension = Path(filename).suffix.lower()
        if file_extension in ['.xlsx', '.xls']:
            data = self.parse_excel_file(file_content)
        elif file_extension == '.csv':
            data = self.parse_csv_file(file_content)
        else:
            raise ValueError("Unsupported file format")
        
        # Define AOP required and optional columns
        required_columns = ['item_name', 'budgeted_amount', 'category']
        optional_columns = ['project_no', 'department', 'item_description', 'project_type', 
                           'nature_of_project', 'priority_level', 'wbs_number', 'project_cost',
                           'planned_start_date', 'planned_end_date']
        
        # Validate data structure
        is_valid, missing_columns = self.validate_data_structure(data, required_columns, optional_columns)
        if not is_valid:
            raise ValueError(f"Missing required columns: {missing_columns}")
        
        # Save file metadata
        file_upload = self.save_file_metadata(
            filename=filename,
            file_size=len(file_content),
            file_type=file_extension,
            upload_purpose='aop_planning',
            module='capex',
            account_id=account_id,
            organization_id=organization_id,
            assistant_id=assistant_id,
            metadata={
                'total_rows': data['total_rows'],
                'total_columns': data['total_columns'],
                'headers': data['headers'],
                'missing_columns': missing_columns
            }
        )
        
        # Update file upload with processing results
        file_upload.status = UploadStatus.COMPLETED
        file_upload.processing_completed_at = datetime.utcnow()
        file_upload.total_rows = data['total_rows']
        file_upload.total_columns = data['total_columns']
        file_upload.headers = data['headers']
        if missing_columns:
            file_upload.validation_errors = {'missing_columns': missing_columns}
        
        self.db.commit()
        
        return {
            'success': True,
            'data': data,
            'file_upload': file_upload,
            'validation': {
                'is_valid': is_valid,
                'missing_columns': missing_columns,
                'total_rows': data['total_rows'],
                'total_columns': data['total_columns']
            }
        }
    
    def process_generic_upload(self, file_content: bytes, filename: str, upload_purpose: str,
                              account_id: UUID, organization_id: UUID, 
                              allowed_types: List[str], max_size_mb: int = 10,
                              assistant_id: Optional[UUID] = None,
                              **kwargs) -> Dict[str, Any]:
        """Process generic file upload"""
        
        # Validate file
        if not self.validate_file_type(file_content, filename, allowed_types):
            raise ValueError(f"Invalid file type. Allowed types: {allowed_types}")
        
        if not self.validate_file_size(file_content, max_size_mb):
            raise ValueError(f"File size too large. Maximum size is {max_size_mb}MB.")
        
        # Parse file based on type
        file_extension = Path(filename).suffix.lower()
        data = None
        
        if file_extension in ['.xlsx', '.xls']:
            data = self.parse_excel_file(file_content)
        elif file_extension == '.csv':
            data = self.parse_csv_file(file_content)
        elif file_extension in ['.json']:
            # Handle JSON files
            try:
                data = json.loads(file_content.decode('utf-8'))
            except Exception as e:
                raise ValueError(f"Failed to parse JSON file: {str(e)}")
        
        # Save file metadata
        file_upload = self.save_file_metadata(
            filename=filename,
            file_size=len(file_content),
            file_type=file_extension,
            upload_purpose=upload_purpose,
            module=kwargs.get('module', 'general'),
            account_id=account_id,
            organization_id=organization_id,
            assistant_id=assistant_id,
            metadata={
                'data_type': 'structured' if data else 'binary',
                'total_rows': data.get('total_rows') if data else None,
                'total_columns': data.get('total_columns') if data else None,
            }
        )
        
        # Update file upload with processing results
        file_upload.status = UploadStatus.COMPLETED
        file_upload.processing_completed_at = datetime.utcnow()
        if data:
            file_upload.total_rows = data.get('total_rows')
            file_upload.total_columns = data.get('total_columns')
        
        self.db.commit()
        
        return {
            'success': True,
            'data': data,
            'file_upload': file_upload,
            'file_info': {
                'filename': filename,
                'file_size': len(file_content),
                'file_type': file_extension,
                'upload_purpose': upload_purpose
            }
        }
    
    def get_upload_history(self, account_id: UUID, organization_id: UUID, 
                          upload_purpose: Optional[str] = None, 
                          module: Optional[str] = None,
                          limit: int = 50) -> List[FileUpload]:
        """Get upload history for an organization"""
        query = self.db.query(FileUpload).filter(
            and_(
                FileUpload.account_id == account_id,
                FileUpload.organization_id == organization_id
            )
        )
        
        if upload_purpose:
            query = query.filter(FileUpload.upload_purpose == upload_purpose)
        
        if module:
            query = query.filter(FileUpload.module == module)
        
        return query.order_by(FileUpload.created_at.desc()).limit(limit).all()
    
    def delete_upload(self, upload_id: UUID, account_id: UUID, organization_id: UUID) -> bool:
        """Delete an upload and its associated data"""
        file_upload = self.db.query(FileUpload).filter(
            and_(
                FileUpload.id == upload_id,
                FileUpload.account_id == account_id,
                FileUpload.organization_id == organization_id
            )
        ).first()
        
        if not file_upload:
            return False
        
        # In a real implementation, you would also delete the actual file
        # from storage (local filesystem, S3, etc.)
        
        self.db.delete(file_upload)
        self.db.commit()
        
        return True 