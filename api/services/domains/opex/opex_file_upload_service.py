import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from api.entities.integrations.file_upload import FileUpload, UploadStatus

from .file_upload_service import FileUploadService

logger = logging.getLogger(__name__)


class OpExFileUploadService(FileUploadService):
    """OpEx-specific file upload service extending the generic file upload service"""

    def __init__(self, db: Session):
        super().__init__(db)

    def process_expense_upload(
        self,
        file_content: bytes,
        filename: str,
        account_id: UUID,
        organization_id: UUID,
        assistant_id: Optional[UUID] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Process OpEx expense file upload"""  # Validate file
        allowed_types = [
            ".xlsx",
            ".xls",
            ".csv",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "application/vnd.ms-excel",
            "text/csv",
        ]

        if not self.validate_file_type(file_content, filename, allowed_types):
            raise ValueError("Invalid file type. Only Excel and CSV files are allowed.")

        if not self.validate_file_size(file_content, max_size_mb=15):
            raise ValueError("File size too large. Maximum size is 15MB.")  # Parse file
        file_extension = filename.split(".")[-1].lower()
        if file_extension in ["xlsx", "xls"]:
            data = self.parse_excel_file(file_content)
        elif file_extension == "csv":
            data = self.parse_csv_file(file_content)
        else:
            raise ValueError(
                "Unsupported file format"
            )  # Define OpEx expense required and optional columns
        required_columns = ["expense_description", "amount", "category"]
        optional_columns = [
            "expense_date",
            "department",
            "vendor",
            "invoice_number",
            "payment_method",
            "approval_status",
            "notes",
        ]  # Validate data structure
        is_valid, missing_columns = self.validate_data_structure(
            data, required_columns, optional_columns
        )
        if not is_valid:
            raise ValueError(
                f"Missing required columns: {missing_columns}"
            )  # Save file metadata
        file_upload = self.save_file_metadata(
            filename=filename,
            file_size=len(file_content),
            file_type=file_extension,
            upload_purpose="opex_expense",
            module="opex",
            account_id=account_id,
            organization_id=organization_id,
            assistant_id=assistant_id,
            metadata={
                "total_rows": data["total_rows"],
                "total_columns": data["total_columns"],
                "headers": data["headers"],
                "missing_columns": missing_columns,
            },
        )  # Update file upload with processing results
        file_upload.status = UploadStatus.COMPLETED
        file_upload.processing_completed_at = datetime.utcnow()
        file_upload.total_rows = data["total_rows"]
        file_upload.total_columns = data["total_columns"]
        file_upload.headers = data["headers"]
        if missing_columns:
            file_upload.validation_errors = {"missing_columns": missing_columns}

        self.db.commit()

        return {
            "success": True,
            "data": data,
            "file_upload": file_upload,
            "validation": {
                "is_valid": is_valid,
                "missing_columns": missing_columns,
                "total_rows": data["total_rows"],
                "total_columns": data["total_columns"],
            },
        }

    def process_budget_upload(
        self,
        file_content: bytes,
        filename: str,
        budget_period: str,
        budget_year: int,
        account_id: UUID,
        organization_id: UUID,
        assistant_id: Optional[UUID] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Process OpEx budget file upload"""  # Validate file
        allowed_types = [".xlsx", ".xls", ".csv"]

        if not self.validate_file_type(file_content, filename, allowed_types):
            raise ValueError("Invalid file type. Only Excel and CSV files are allowed.")

        if not self.validate_file_size(file_content, max_size_mb=10):
            raise ValueError("File size too large. Maximum size is 10MB.")  # Parse file
        file_extension = filename.split(".")[-1].lower()
        if file_extension in ["xlsx", "xls"]:
            data = self.parse_excel_file(file_content)
        elif file_extension == "csv":
            data = self.parse_csv_file(file_content)
        else:
            raise ValueError(
                "Unsupported file format"
            )  # Define OpEx budget required and optional columns
        required_columns = ["department", "category", "budget_amount"]
        optional_columns = [
            "subcategory",
            "monthly_allocation",
            "quarterly_allocation",
            "notes",
            "approver",
            "budget_code",
        ]  # Validate data structure
        is_valid, missing_columns = self.validate_data_structure(
            data, required_columns, optional_columns
        )
        if not is_valid:
            raise ValueError(
                f"Missing required columns: {missing_columns}"
            )  # Save file metadata
        file_upload = self.save_file_metadata(
            filename=filename,
            file_size=len(file_content),
            file_type=file_extension,
            upload_purpose="opex_budget",
            module="opex",
            account_id=account_id,
            organization_id=organization_id,
            assistant_id=assistant_id,
            metadata={
                "budget_period": budget_period,
                "budget_year": budget_year,
                "total_rows": data["total_rows"],
                "total_columns": data["total_columns"],
                "headers": data["headers"],
                "missing_columns": missing_columns,
            },
        )  # Update file upload with processing results
        file_upload.status = UploadStatus.COMPLETED
        file_upload.processing_completed_at = datetime.utcnow()
        file_upload.total_rows = data["total_rows"]
        file_upload.total_columns = data["total_columns"]
        file_upload.headers = data["headers"]
        if missing_columns:
            file_upload.validation_errors = {"missing_columns": missing_columns}

        self.db.commit()

        return {
            "success": True,
            "data": data,
            "file_upload": file_upload,
            "validation": {
                "is_valid": is_valid,
                "missing_columns": missing_columns,
                "total_rows": data["total_rows"],
                "total_columns": data["total_columns"],
            },
        }

    def process_vendor_upload(
        self,
        file_content: bytes,
        filename: str,
        account_id: UUID,
        organization_id: UUID,
        assistant_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """Process vendor master data upload"""  # Define allowed types for vendor data
        allowed_types = [".xlsx", ".xls", ".csv"]

        result = self.process_generic_upload(
            file_content=file_content,
            filename=filename,
            upload_purpose="vendor_master",
            account_id=account_id,
            organization_id=organization_id,
            allowed_types=allowed_types,
            max_size_mb=5,
            assistant_id=assistant_id,
            module="opex",
        )

        if not result["success"]:
            return result  # Update file upload metadata
        file_upload = result["file_upload"]
        file_upload.metadata.update(
            {
                "data_type": "vendor_master",
                "processed_at": datetime.utcnow().isoformat(),
            }
        )

        self.db.commit()

        return result

    def process_receipt_upload(
        self,
        file_content: bytes,
        filename: str,
        expense_id: UUID,
        receipt_type: str,
        account_id: UUID,
        organization_id: UUID,
        assistant_id: Optional[UUID] = None,
    ) -> Dict[str, Any]:
        """Process receipt/expense proof upload"""  # Define allowed types for receipts
        allowed_types = [".pdf", ".jpg", ".jpeg", ".png", ".tiff", ".bmp"]

        result = self.process_generic_upload(
            file_content=file_content,
            filename=filename,
            upload_purpose="expense_receipt",
            account_id=account_id,
            organization_id=organization_id,
            allowed_types=allowed_types,
            max_size_mb=10,
            assistant_id=assistant_id,
            module="opex",
        )

        if not result["success"]:
            return result  # Update file upload with expense reference
        file_upload = result["file_upload"]
        file_upload.reference_id = expense_id
        file_upload.reference_type = "opex_expense"
        file_upload.metadata.update(
            {"receipt_type": receipt_type, "expense_id": str(expense_id)}
        )

        self.db.commit()

        return result

    def get_opex_upload_history(
        self,
        account_id: UUID,
        organization_id: UUID,
        upload_purpose: Optional[str] = None,
        limit: int = 50,
    ) -> List[FileUpload]:
        """Get OpEx-specific upload history"""
        return self.get_upload_history(
            account_id=account_id,
            organization_id=organization_id,
            upload_purpose=upload_purpose,
            module="opex",
            limit=limit,
        )

    def get_expense_uploads(
        self, account_id: UUID, organization_id: UUID, limit: int = 50
    ) -> List[FileUpload]:
        """Get expense uploads specifically"""
        return (
            self.db.query(FileUpload)
            .filter(
                FileUpload.account_id == account_id,
                FileUpload.organization_id == organization_id,
                FileUpload.module == "opex",
                FileUpload.upload_purpose == "opex_expense",
            )
            .order_by(FileUpload.created_at.desc())
            .limit(limit)
            .all()
        )

    def get_budget_uploads(
        self, account_id: UUID, organization_id: UUID, limit: int = 50
    ) -> List[FileUpload]:
        """Get budget uploads specifically"""
        return (
            self.db.query(FileUpload)
            .filter(
                FileUpload.account_id == account_id,
                FileUpload.organization_id == organization_id,
                FileUpload.module == "opex",
                FileUpload.upload_purpose == "opex_budget",
            )
            .order_by(FileUpload.created_at.desc())
            .limit(limit)
            .all()
        )

    def get_expense_receipts(
        self, expense_id: UUID, account_id: UUID, organization_id: UUID
    ) -> List[FileUpload]:
        """Get receipts for a specific expense"""
        return (
            self.db.query(FileUpload)
            .filter(
                FileUpload.account_id == account_id,
                FileUpload.organization_id == organization_id,
                FileUpload.module == "opex",
                FileUpload.upload_purpose == "expense_receipt",
                FileUpload.reference_id == expense_id,
            )
            .order_by(FileUpload.created_at.desc())
            .all()
        )
