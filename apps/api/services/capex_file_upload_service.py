from typing import List, Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session
from uuid import UUID
import uuid
from datetime import datetime
import logging

from .file_upload_service import FileUploadService
from .schema_validator_service import SchemaValidatorService
from apps.api.models.capex import AOPPlan, AOPItem, ProjectCategory
from apps.api.models.file_upload import FileUpload, UploadStatus
from config.upload_schemas import get_schema

logger = logging.getLogger(__name__)


class CapExFileUploadService(FileUploadService):
    """CapEx-specific file upload service extending the generic file upload service"""
    
    def __init__(self, db: Session):
        super().__init__(db)
        self.schema_validator = SchemaValidatorService()
    
    def process_aop_plan_upload(self, file_content: bytes, filename: str, 
                               plan_name: str, fiscal_year: int, planning_period: str,
                               account_id: UUID, organization_id: UUID, 
                               assistant_id: Optional[UUID] = None,
                               **kwargs) -> Dict[str, Any]:
        """Process AOP plan upload and create AOP plan with items"""
        
        # Get schema for AOP plan
        schema = get_schema("capex.aop_plan")
        if not schema:
            return {
                'success': False,
                'error': 'AOP plan schema not found'
            }
        
        # Validate file type and size using schema
        file_extension = filename.split('.')[-1].lower()
        if f".{file_extension}" not in schema.allowed_file_types:
            return {
                'success': False,
                'error': f"Invalid file type. Allowed types: {', '.join(schema.allowed_file_types)}"
            }
        
        if not self.validate_file_size(file_content, schema.max_file_size_mb):
            return {
                'success': False,
                'error': f"File size too large. Maximum size is {schema.max_file_size_mb}MB."
            }
        
        # Parse file
        if file_extension in ['xlsx', 'xls']:
            data = self.parse_excel_file(file_content)
        elif file_extension == 'csv':
            data = self.parse_csv_file(file_content)
        else:
            return {
                'success': False,
                'error': "Unsupported file format"
            }
        
        # Validate data structure using schema
        is_valid, missing_columns = self.validate_data_structure(
            data, schema.required_fields, schema.optional_fields
        )
        if not is_valid:
            return {
                'success': False,
                'error': f"Missing required columns: {missing_columns}"
            }
        
        # Create AOP plan
        aop_plan = AOPPlan(
            plan_name=plan_name,
            fiscal_year=fiscal_year,
            planning_period=planning_period,
            total_budget=0,  # Will be calculated from items
            currency=kwargs.get('currency', 'USD'),
            status=kwargs.get('status', 'draft'),
            assistant_id=assistant_id,
            account_id=account_id,
            organization_id=organization_id
        )
        
        self.db.add(aop_plan)
        self.db.flush()  # Get the ID without committing
        
        # Create AOP items from parsed data using schema validation
        headers = data['headers']
        rows = data['rows']
        
        total_budget = 0
        created_items = []
        validation_errors = []
        
        for row_index, row in enumerate(rows, start=1):
            row_dict = dict(zip(headers, row))
            
            # Validate row data against schema
            is_valid, errors, transformed_data = self.schema_validator.validate_upload_data(
                "capex.aop_plan", row_dict
            )
            
            if not is_valid:
                validation_errors.append(f"Row {row_index}: {', '.join(errors)}")
                continue
            
            # Map transformed data to AOP item
            item_data = {
                'aop_plan_id': aop_plan.id,
                'status': 'planned',
                'assistant_id': assistant_id,
                'account_id': account_id,
                'organization_id': organization_id,
                **transformed_data,
                'metadata': {k: v for k, v in row_dict.items() if k not in transformed_data}
            }
            
            # Create AOP item
            try:
                aop_item = AOPItem(**item_data)
                self.db.add(aop_item)
                created_items.append(aop_item)
                
                # Accumulate total budget
                total_budget += aop_item.budgeted_amount or 0
            except Exception as e:
                validation_errors.append(f"Row {row_index}: Failed to create AOP item - {str(e)}")
        
        # Update AOP plan with total budget
        aop_plan.total_budget = total_budget
        
        # Save file upload metadata
        file_upload = self.save_file_metadata(
            filename=filename,
            file_size=len(file_content),
            file_type=file_extension,
            upload_purpose=schema.upload_purpose,
            module=schema.module,
            account_id=account_id,
            organization_id=organization_id,
            assistant_id=assistant_id,
            metadata={
                'total_rows': data['total_rows'],
                'total_columns': data['total_columns'],
                'headers': data['headers'],
                'missing_columns': missing_columns,
                'validation_errors': validation_errors
            }
        )
        
        # Update file upload with reference and processing results
        file_upload.reference_id = aop_plan.id
        file_upload.reference_type = 'aop_plan'
        file_upload.status = UploadStatus.COMPLETED
        file_upload.processing_completed_at = datetime.utcnow()
        file_upload.total_rows = data['total_rows']
        file_upload.total_columns = data['total_columns']
        file_upload.headers = data['headers']
        if validation_errors:
            file_upload.validation_errors = {'row_errors': validation_errors}
        
        self.db.commit()
        
        return {
            'success': True,
            'aop_plan': aop_plan,
            'created_items_count': len(created_items),
            'total_budget': total_budget,
            'file_upload': file_upload,
            'validation': {
                'is_valid': len(validation_errors) == 0,
                'missing_columns': missing_columns,
                'validation_errors': validation_errors,
                'total_rows': data['total_rows'],
                'total_columns': data['total_columns']
            }
        }
    
    def process_proposal_attachment_upload(self, file_content: bytes, filename: str,
                                         proposal_id: UUID, attachment_type: str,
                                         account_id: UUID, organization_id: UUID,
                                         assistant_id: Optional[UUID] = None) -> Dict[str, Any]:
        """Process proposal attachment upload"""
        
        # Define allowed types for proposal attachments
        allowed_types = ['.pdf', '.doc', '.docx', '.xlsx', '.xls', '.csv', '.jpg', '.png']
        
        result = self.process_generic_upload(
            file_content=file_content,
            filename=filename,
            upload_purpose='proposal_attachment',
            account_id=account_id,
            organization_id=organization_id,
            allowed_types=allowed_types,
            max_size_mb=25,  # Larger limit for attachments
            assistant_id=assistant_id,
            module='capex'
        )
        
        if not result['success']:
            return result
        
        # Update file upload with proposal reference
        file_upload = result['file_upload']
        file_upload.reference_id = proposal_id
        file_upload.reference_type = 'capex_proposal'
        file_upload.metadata.update({
            'attachment_type': attachment_type,
            'proposal_id': str(proposal_id)
        })
        
        self.db.commit()
        
        return result
    
    def process_budget_template_upload(self, file_content: bytes, filename: str,
                                     account_id: UUID, organization_id: UUID,
                                     assistant_id: Optional[UUID] = None) -> Dict[str, Any]:
        """Process budget template upload for CapEx planning"""
        
        # Define allowed types for budget templates
        allowed_types = ['.xlsx', '.xls', '.csv']
        
        result = self.process_generic_upload(
            file_content=file_content,
            filename=filename,
            upload_purpose='budget_template',
            account_id=account_id,
            organization_id=organization_id,
            allowed_types=allowed_types,
            max_size_mb=10,
            assistant_id=assistant_id,
            module='capex'
        )
        
        if not result['success']:
            return result
        
        # Update file upload metadata
        file_upload = result['file_upload']
        file_upload.metadata.update({
            'template_type': 'budget',
            'processed_at': datetime.utcnow().isoformat()
        })
        
        self.db.commit()
        
        return result
    
    def get_capex_upload_history(self, account_id: UUID, organization_id: UUID,
                                upload_purpose: Optional[str] = None,
                                limit: int = 50) -> List[FileUpload]:
        """Get CapEx-specific upload history"""
        return self.get_upload_history(
            account_id=account_id,
            organization_id=organization_id,
            upload_purpose=upload_purpose,
            module='capex',
            limit=limit
        )
    
    def get_aop_plan_uploads(self, account_id: UUID, organization_id: UUID,
                            limit: int = 50) -> List[FileUpload]:
        """Get AOP plan uploads specifically"""
        return self.db.query(FileUpload).filter(
            FileUpload.account_id == account_id,
            FileUpload.organization_id == organization_id,
            FileUpload.module == 'capex',
            FileUpload.upload_purpose == 'aop_planning'
        ).order_by(FileUpload.created_at.desc()).limit(limit).all()
    
    def get_proposal_attachments(self, proposal_id: UUID, account_id: UUID,
                                organization_id: UUID) -> List[FileUpload]:
        """Get attachments for a specific proposal"""
        return self.db.query(FileUpload).filter(
            FileUpload.account_id == account_id,
            FileUpload.organization_id == organization_id,
            FileUpload.module == 'capex',
            FileUpload.upload_purpose == 'proposal_attachment',
            FileUpload.reference_id == proposal_id
        ).order_by(FileUpload.created_at.desc()).all()
    
    # Helper methods for data parsing
    def _parse_priority_level(self, value) -> int:
        """Parse priority level from various formats"""
        if value is None:
            return 1
        
        if isinstance(value, (int, float)):
            return int(value)
        
        if isinstance(value, str):
            value = value.lower().strip()
            if value in ['high', '1', 'critical']:
                return 1
            elif value in ['medium', '2', 'normal']:
                return 2
            elif value in ['low', '3', 'minor']:
                return 3
        
        return 1
    
    def _parse_boolean(self, value) -> Optional[bool]:
        """Parse boolean from various formats"""
        if value is None:
            return None
        
        if isinstance(value, bool):
            return value
        
        if isinstance(value, str):
            value = value.lower().strip()
            if value in ['yes', 'true', '1', 'y']:
                return True
            elif value in ['no', 'false', '0', 'n']:
                return False
        
        return None
    
    def _parse_numeric(self, value) -> Optional[float]:
        """Parse numeric value from various formats"""
        if value is None or value == '':
            return None
        
        try:
            if isinstance(value, (int, float)):
                return float(value)
            
            if isinstance(value, str):
                # Remove common currency symbols and commas
                cleaned = value.replace('$', '').replace(',', '').replace('₹', '').strip()
                return float(cleaned)
        except (ValueError, TypeError):
            return None
        
        return None
    
    def _parse_project_category(self, value) -> ProjectCategory:
        """Parse project category from string"""
        if value is None:
            return ProjectCategory.OTHER
        
        if isinstance(value, ProjectCategory):
            return value
        
        if isinstance(value, str):
            value = value.lower().strip()
            try:
                return ProjectCategory(value)
            except ValueError:
                # Map common variations
                category_mapping = {
                    'equipment': ProjectCategory.EQUIPMENT,
                    'software': ProjectCategory.SOFTWARE,
                    'infrastructure': ProjectCategory.INFRASTRUCTURE,
                    'building': ProjectCategory.BUILDING,
                    'vehicle': ProjectCategory.VEHICLE,
                    'technology': ProjectCategory.TECHNOLOGY,
                    'tech': ProjectCategory.TECHNOLOGY,
                    'hardware': ProjectCategory.EQUIPMENT,
                    'system': ProjectCategory.SOFTWARE,
                    'construction': ProjectCategory.BUILDING,
                    'facility': ProjectCategory.BUILDING,
                    'machinery': ProjectCategory.EQUIPMENT,
                    'tool': ProjectCategory.EQUIPMENT,
                    'application': ProjectCategory.SOFTWARE,
                    'platform': ProjectCategory.SOFTWARE,
                    'network': ProjectCategory.INFRASTRUCTURE,
                    'server': ProjectCategory.INFRASTRUCTURE,
                    'car': ProjectCategory.VEHICLE,
                    'truck': ProjectCategory.VEHICLE,
                    'transport': ProjectCategory.VEHICLE
                }
                
                for key, category in category_mapping.items():
                    if key in value:
                        return category
        
        return ProjectCategory.OTHER
    
    def _parse_date(self, value) -> Optional[datetime]:
        """Parse date from various formats"""
        if value is None or value == '':
            return None
        
        if isinstance(value, datetime):
            return value
        
        if isinstance(value, str):
            try:
                # Try common date formats
                for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y', '%Y/%m/%d']:
                    try:
                        return datetime.strptime(value, fmt)
                    except ValueError:
                        continue
            except Exception:
                pass
        
        return None
    
    def _determine_budget_status(self, budgeted_amount) -> str:
        """Determine budget status based on budgeted amount"""
        if budgeted_amount is None or budgeted_amount == 0:
            return 'unbudgeted'
        elif budgeted_amount > 0:
            return 'budgeted'
        else:
            return 'partially_budgeted' 