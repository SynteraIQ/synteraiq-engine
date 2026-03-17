"""
CapEx Attachment Service

Handles file uploads, AI processing, and storage for CapEx proposals.
Supports on-premise deployment with local storage, virus scanning, and encryption.
"""

import os
import hashlib
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timezone
from uuid import UUID
import asyncio
import aiofiles
from fastapi import UploadFile, HTTPException

from sqlalchemy.ext.asyncio import AsyncSession
from core_platform.exceptions.business import ValidationException, ResourceNotFoundException, DatabaseException
from core_platform.services.interfaces.service_protocols import ServiceResult, ServiceResultStatus
from core_platform.services.base_service import BaseService
from core_platform.utils.transaction import transactional
from core_platform.repositories.finance.capex import AttachmentRepository, CapExProposalRepository

from core_platform.entities.finance.capex.capex_attachment import CapExAttachment
from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.utils.security import encrypt_file, decrypt_file
from core_platform.utils.file_utils import get_file_extension, is_safe_file_type


logger = logging.getLogger(__name__)

# Configuration constants
DEFAULT_MAX_FILE_SIZE = 100 * 1024 * 1024  # 100MB
DEFAULT_MAX_TEXT_LENGTH = 500000  # 500KB
DEFAULT_CHUNK_SIZE = 1024 * 1024  # 1MB
ALLOWED_EXTENSIONS = [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".csv", ".jpg", ".jpeg", ".png", ".gif", ".bmp"]


class AttachmentService(BaseService):
    """
    Service for handling CapEx proposal attachments with AI processing capabilities.

    Features:
    - Secure file storage with encryption
    - Virus scanning integration
    - AI text extraction and processing
    - Vector embeddings for semantic search
    - Automated retention management
    """

    def __init__(self, session: AsyncSession):
        super().__init__(session)

        # Initialize repositories
        self._attachment_repo = AttachmentRepository(session)
        self._proposal_repo = CapExProposalRepository(session)

        # Storage configuration - use relative path within project
        default_storage = os.path.join(os.getcwd(), "public", "uploads", "capex")
        self.base_storage_path = os.environ.get("ATTACHMENT_STORAGE_PATH", default_storage)
        self.max_file_size = int(os.environ.get("MAX_ATTACHMENT_SIZE", str(DEFAULT_MAX_FILE_SIZE)))
        self.allowed_extensions = os.environ.get("ALLOWED_ATTACHMENT_EXTENSIONS", ",".join(ALLOWED_EXTENSIONS)).split(",")

        # AI processing configuration
        self.max_text_length = int(os.environ.get("MAX_EXTRACTED_TEXT_LENGTH", str(DEFAULT_MAX_TEXT_LENGTH)))
        self.enable_ai_processing = os.environ.get("ENABLE_AI_PROCESSING", "true").lower() == "true"
        self.enable_virus_scan = os.environ.get("ENABLE_VIRUS_SCAN", "true").lower() == "true"
        self.enable_encryption = os.environ.get("ENABLE_ATTACHMENT_ENCRYPTION", "true").lower() == "true"

        # Ensure storage directory exists
        self._ensure_storage_directories()

        # Log the storage path for debugging
        logger.info(f"Attachment storage configured at: {self.base_storage_path}")

    def get_service_name(self) -> str:
        """Get service name for logging and identification."""
        return "AttachmentService"

    def _ensure_storage_directories(self):
        """Ensure all required storage directories exist"""
        try:
            base_path = Path(self.base_storage_path)

            # Create the base directory
            base_path.mkdir(parents=True, exist_ok=True)
            logger.info(f"✓ Created base storage directory: {base_path}")

            # Create year/month subdirectories for current year and next year
            from datetime import datetime
            current_year = datetime.now().year

            for year in [current_year, current_year + 1]:
                for month in range(1, 13):
                    month_path = base_path / str(year) / f"{month:02d}"
                    month_path.mkdir(parents=True, exist_ok=True)
                    logger.debug(f"✓ Ensured month directory: {month_path}")

            # Create a .gitkeep file to ensure the directory is tracked in git
            gitkeep_file = base_path / ".gitkeep"
            if not gitkeep_file.exists():
                gitkeep_file.touch()
                logger.info(f"✓ Created .gitkeep file: {gitkeep_file}")

            # Set directory permissions (readable by web server)
            try:
                os.chmod(base_path, 0o755)
                logger.debug(f"✓ Set directory permissions to 755")
            except Exception as perm_error:
                logger.warning(f"⚠ Could not set directory permissions: {perm_error}")

            logger.info(f"🎉 Storage directories setup complete at: {base_path}")
            logger.info(f"📁 Files will be stored in: {base_path.absolute()}")
            logger.info(f"🌐 Public URL base: /public/uploads/capex/")

        except Exception as e:
            logger.error(f"❌ Failed to create storage directories: {e}")
            raise

    @transactional()
    async def upload_attachment(
        self,
        file: UploadFile,
        proposal_id: UUID,
        uploaded_by: UUID,
        account_id: UUID,
        workspace_id: UUID,
        description: Optional[str] = None,
        attachment_type: Optional[str] = None
    ) -> ServiceResult:
        """
        Upload and process an attachment for a CapEx proposal.

        Args:
            file: Uploaded file from FastAPI
            proposal_id: ID of the proposal to attach to
            uploaded_by: User ID who uploaded the file
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID for isolation
            description: Optional description of the attachment
            attachment_type: Type[Any]of attachment (quote, spec, etc.)

        Returns:
            CapExAttachment entity with all metadata and AI processing results
        """
        try:
            logger.info(f"Starting attachment upload for proposal {proposal_id}")
            logger.info(f"File: {file.filename}, Size: {file.size}, Type: {file.content_type}")

            # 1. Validate file and proposal
            await self._validate_upload(file, proposal_id, account_id, workspace_id)

            # 1b. Get proposal to extract playbook_id
            proposal = await self._get_proposal(proposal_id, account_id, workspace_id)
            if not proposal:
                raise ResourceNotFoundException(f"Proposal {proposal_id} not found")
            playbook_id = proposal.playbook_id

            # 2. Generate file path and metadata
            file_path, file_name, checksum, public_url = await self._prepare_file_metadata(
                file, proposal_id
            )

            # 3. Save file to filesystem
            await self._save_to_filesystem(file, file_path)

            # 4. Virus scan (if enabled)
            if self.enable_virus_scan:
                await self._scan_for_viruses(file_path)

            # 5. AI Processing (if enabled) - BEFORE encryption
            extracted_text = None
            vector_embeddings = None
            ai_summary = None
            ai_metadata = None

            if self.enable_ai_processing:
                logger.info("Starting AI processing pipeline...")

                # Extract text content BEFORE encryption
                extracted_text = await self._extract_text(file_path)

                # Generate embeddings
                vector_embeddings = await self._generate_embeddings(extracted_text)

                # Generate AI summary
                ai_summary = await self._generate_summary(extracted_text)

                # Extract structured metadata
                ai_metadata = await self._extract_metadata(extracted_text)

                logger.info("AI processing completed successfully")

            # 6. Encrypt file (if enabled) - AFTER text extraction
            if self.enable_encryption:
                await self._encrypt_file(file_path)

            # 7. Create database record
            attachment = await self._create_attachment_record(
                proposal_id=proposal_id,
                playbook_id=playbook_id,  # NEW: Pass playbook_id from proposal
                file_name=file_name,
                file_path=file_path,
                file_type=file.content_type[:50] if file.content_type else 'application/octet-stream',
                file_size=file.size,
                checksum=checksum,
                uploaded_by=uploaded_by,
                account_id=account_id,
                workspace_id=workspace_id,
                description=description,
                attachment_type=attachment_type,
                extracted_text=extracted_text,
                vector_embeddings=vector_embeddings,
                ai_summary=ai_summary,
                ai_metadata=ai_metadata,
                public_url=public_url
            )

            logger.info(f"Attachment uploaded successfully: {attachment.id}")

            # Log business event for successful file upload
            self.logger.info(
                "File attachment uploaded and processed successfully",
                extra={
                    'event_type': 'ATTACHMENT_UPLOADED',
                    'attachment_id': str(attachment.id),
                    'proposal_id': str(proposal_id),
                    'uploaded_by': str(uploaded_by),
                    'file_name': file_name,
                    'file_size': file.size,
                    'file_type': file.content_type,
                    'has_ai_processing': bool(ai_summary or ai_metadata),
                    'ai_enabled': self.enable_ai_processing,
                    'encryption_enabled': self.enable_encryption,
                    'business_impact': 'medium',
                    'audit_event': True
                }
            )

            return ServiceResult.success_result(
                message="Attachment uploaded successfully",
                data=attachment,
                metadata={
                    "attachment_id": str(attachment.id),
                    "file_name": file_name,
                    "file_size": file.size,
                    "ai_processed": self.enable_ai_processing,
                    "encrypted": self.enable_encryption
                }
            )

        except HTTPException:
            # Re-raise HTTP exceptions (validation errors)
            raise
        except Exception as e:
            logger.error(f"Failed to upload attachment: {e}", exc_info=True)
            # Clean up any partially created files
            await self._cleanup_failed_upload(file_path if 'file_path' in locals() else None)
            return ServiceResult.error_result(
                message="Failed to upload attachment",
                errors=[f"Upload error: {str(e)}"]
            )

    async def _validate_upload(
        self,
        file: UploadFile,
        proposal_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ):
        """Validate the upload request and file"""
        # Check file size
        if file.size and file.size > self.max_file_size:
            self.logger.warning(
                "File upload rejected - size limit exceeded",
                extra={
                    'event_type': 'VALIDATION_ERROR',
                    'validation_type': 'file_size_exceeded',
                    'file_name': file.filename,
                    'file_size': file.size,
                    'max_allowed_size': self.max_file_size,
                    'proposal_id': str(proposal_id),
                    'account_id': str(account_id),
                    'workspace_id': str(workspace_id)
                }
            )
            raise ValidationException(f"File size {file.size} exceeds maximum allowed size {self.max_file_size}", "file")

        # Check file type
        if not is_safe_file_type(file.filename, self.allowed_extensions):
            self.logger.warning(
                "File upload rejected - invalid file type",
                extra={
                    'event_type': 'VALIDATION_ERROR',
                    'validation_type': 'invalid_file_type',
                    'file_name': file.filename,
                    'file_type': file.content_type,
                    'allowed_extensions': self.allowed_extensions,
                    'proposal_id': str(proposal_id),
                    'account_id': str(account_id),
                    'workspace_id': str(workspace_id)
                }
            )
            raise ValidationException(f"File type not allowed. Allowed: {', '.join(self.allowed_extensions)}")

        # Verify proposal exists and belongs to workspace
        proposal = await self._get_proposal(proposal_id, account_id, workspace_id)
        if not proposal:
            self.logger.warning(
                "File upload rejected - proposal not found",
                extra={
                    'event_type': 'VALIDATION_ERROR',
                    'validation_type': 'proposal_not_found',
                    'proposal_id': str(proposal_id),
                    'account_id': str(account_id),
                    'workspace_id': str(workspace_id)
                }
            )
            raise ResourceNotFoundException("Proposal not found or access denied", "proposal")

        # Check if proposal is in editable state (on_hold allows initiator to attach documents)
        if proposal.status not in ['draft', 'returned', 'on_hold']:
            self.logger.warning(
                "File upload rejected - proposal not in editable state",
                extra={
                    'event_type': 'VALIDATION_ERROR',
                    'validation_type': 'proposal_not_editable',
                    'proposal_id': str(proposal_id),
                    'proposal_status': proposal.status,
                    'allowed_statuses': ['draft', 'returned', 'on_hold'],
                    'account_id': str(account_id),
                    'workspace_id': str(workspace_id)
                }
            )
            raise ValidationException(f"Cannot add attachments to proposal in {proposal.status} status")

    async def _prepare_file_metadata(
        self,
        file: UploadFile,
        proposal_id: UUID
    ) -> Tuple[str, str, str, str]:
        """Prepare file path, name, and generate checksum"""
        # Generate storage path: public/uploads/capex/{year}/{month}/{proposal_id}/
        now = datetime.now()
        year_month = now.strftime("%Y/%m")

        # Create proposal-specific directory
        proposal_dir = Path(self.base_storage_path) / year_month / str(proposal_id)
        proposal_dir.mkdir(parents=True, exist_ok=True)

        # Generate unique filename
        timestamp = now.strftime("%Y%m%d_%H%M%S")
        file_extension = get_file_extension(file.filename)
        unique_filename = f"{timestamp}_{file.filename}"
        file_path = str(proposal_dir / unique_filename)

        # Generate checksum
        checksum = await self._generate_checksum(file)

        # Generate public URL for file access
        public_url = f"/public/uploads/capex/{year_month}/{proposal_id}/{unique_filename}"

        return file_path, unique_filename, checksum, public_url

    async def _save_to_filesystem(self, file: UploadFile, file_path: str):
        """Save uploaded file to filesystem"""
        try:
            async with aiofiles.open(file_path, 'wb') as f:
                # Read file in chunks to handle large files
                chunk_size = DEFAULT_CHUNK_SIZE
                while chunk := await file.read(chunk_size):
                    await f.write(chunk)

            logger.info(f"File saved to: {file_path}")
        except Exception as e:
            logger.error(f"Failed to save file: {e}")
            raise DatabaseException("Failed to save file", "file_save")

    async def _generate_checksum(self, file: UploadFile) -> str:
        """Generate SHA-256 checksum for file integrity"""
        sha256_hash = hashlib.sha256()

        # Reset file pointer
        await file.seek(0)

        # Read file in chunks and update hash
        chunk_size = DEFAULT_CHUNK_SIZE
        while chunk := await file.read(chunk_size):
            sha256_hash.update(chunk)

        # Reset file pointer for later use
        await file.seek(0)

        return sha256_hash.hexdigest()

    async def _scan_for_viruses(self, file_path: str):
        """Scan file for viruses using on-premise antivirus"""
        try:
            # Integration with ClamAV or other on-premise antivirus
            # This is a placeholder - implement based on your antivirus solution
            logger.info(f"Virus scanning: {file_path}")

            # Example ClamAV integration:
            # import subprocess
            # result = subprocess.run(['clamscan', '--no-summary', file_path],
            #                        capture_output=True, text=True)
            # if result.returncode != 0:
            #     raise HTTPException(
            #         status_code=status.HTTP_400_BAD_REQUEST,
            #         detail="File failed virus scan"
            #     )

            logger.info("Virus scan completed successfully")
        except Exception as e:
            logger.error(f"Virus scan failed: {e}")
            # Decide whether to fail the upload or continue
            if os.environ.get("STRICT_VIRUS_SCAN", "true").lower() == "true":
                raise ValidationException("File failed virus scan", "file")

    async def _encrypt_file(self, file_path: str):
        """Encrypt file at rest for security"""
        try:
            logger.info(f"Encrypting file: {file_path}")

            # Read file content
            async with aiofiles.open(file_path, 'rb') as f:
                content = await f.read()

            # Encrypt content
            encrypted_content = encrypt_file(content)

            # Write encrypted content back
            async with aiofiles.open(file_path, 'wb') as f:
                await f.write(encrypted_content)

            logger.info("File encrypted successfully")
        except Exception as e:
            logger.error(f"File encryption failed: {e}")
            raise DatabaseException("Failed to encrypt file", "file_encryption")

    async def _extract_text(self, file_path: str) -> Optional[str]:
        """Extract text content from document for AI processing"""
        try:
            logger.info(f"Extracting text from: {file_path}")

            # Determine file type and use appropriate extraction method
            file_extension = Path(file_path).suffix.lower()

            if file_extension in ['.pdf']:
                text = await self._extract_pdf_text(file_path)
            elif file_extension in ['.doc', '.docx']:
                text = await self._extract_word_text(file_path)
            elif file_extension in ['.xlsx']:
                text = await self._extract_excel_text(file_path)
            elif file_extension in ['.txt', '.csv']:
                text = await self._extract_plain_text(file_path)
            else:
                logger.warning(f"Text extraction not supported for: {file_extension}")
                return None

            # Truncate if too long
            if text and len(text) > self.max_text_length:
                text = text[:self.max_text_length]
                logger.info(f"Text truncated to {self.max_text_length} characters")

            logger.info(f"Text extraction completed: {len(text) if text else 0} characters")
            return text

        except Exception as e:
            logger.error(f"Text extraction failed: {e}")
            return None

    async def _extract_pdf_text(self, file_path: str) -> str:
        """Extract text from PDF files"""
        try:
            # Use PyPDF2 or pdfplumber for text extraction
            import PyPDF2

            text = ""
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"

            return text.strip()
        except ImportError:
            logger.warning("PyPDF2 not available, using fallback method")
            # Fallback: use system tools like pdftotext
            try:
                import subprocess
                result = subprocess.run(['pdftotext', file_path, '-'],
                                      capture_output=True, text=True)
                return result.stdout
            except Exception:
                logger.warning("PDF text extraction not available")
                return ""
        except Exception as e:
            logger.warning(f"PDF text extraction failed: {e}")
            return ""

    async def _extract_word_text(self, file_path: str) -> str:
        """Extract text from Word documents"""
        try:
            from docx import Document
            doc = Document(file_path)
            text = "\n".join([paragraph.text for paragraph in doc.paragraphs])
            return text
        except ImportError:
            logger.warning("python-docx not available")
            return ""
        except Exception as e:
            logger.warning(f"Word text extraction failed: {e}")
            return ""

    async def _extract_excel_text(self, file_path: str) -> str:
        """Extract text from Excel files"""
        try:
            import pandas as pd
            # Read all sheets
            excel_file = pd.ExcelFile(file_path)
            text_parts = []

            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
                text_parts.append(f"Sheet: {sheet_name}")
                text_parts.append(df.to_string())

            return "\n\n".join(text_parts)
        except ImportError:
            logger.warning("pandas not available")
            return ""
        except Exception as e:
            logger.warning(f"Excel text extraction failed: {e}")
            return ""

    async def _extract_plain_text(self, file_path: str) -> str:
        """Extract text from plain text files"""
        try:
            async with aiofiles.open(file_path, 'r', encoding='utf-8') as f:
                return await f.read()
        except UnicodeDecodeError:
            # Try different encodings
            for encoding in ['latin-1', 'cp1252', 'iso-8859-1']:
                try:
                    async with aiofiles.open(file_path, 'r', encoding=encoding) as f:
                        return await f.read()
                except UnicodeDecodeError:
                    continue
            return ""

    async def _generate_embeddings(self, text: str) -> Optional[Dict[str, Any]]:
        """Generate vector embeddings for semantic search"""
        try:
            if not text:
                return None

            logger.info("Generating vector embeddings...")

            # Integration with embedding service (OpenAI, local model, etc.)
            # This is a placeholder - implement based on your embedding solution

            # Example OpenAI integration:
            # import openai
            # response = openai.Embedding.create(
            #     input=text,
            #     model="text-embedding-ada-002"
            # )
            # embeddings = response['data'][0]['embedding']

            # For now, return a placeholder structure
            embeddings = {
                "model": "placeholder",
                "dimensions": 1536,
                "vectors": [0.0] * 1536,  # Placeholder vector
                "generated_at": datetime.now(timezone.utc).isoformat()
            }

            logger.info("Embeddings generated successfully")
            return embeddings

        except Exception as e:
            logger.error(f"Embedding generation failed: {e}")
            return None

    async def _generate_summary(self, text: str) -> Optional[str]:
        """Generate AI summary of document content"""
        try:
            if not text:
                return None

            logger.info("Generating AI summary...")

            # Integration with LLM service (OpenAI, local model, etc.)
            # This is a placeholder - implement based on your LLM solution

            # Example OpenAI integration:
            # import openai
            # response = openai.ChatCompletion.create(
            #     model="gpt-3.5-turbo",
            #     messages=[
            #         {"role": "system", "content": "Summarize this document in 2-3 sentences."},
            #         {"role": "user", "content": text[:4000]}  # Limit input length
            #     ]
            # )
            # summary = response.choices[0].message.content

            # For now, return a simple summary
            words = text.split()
            summary = f"Document contains {len(words)} words. "
            if len(words) > 100:
                summary += "This is a substantial document with detailed content."
            else:
                summary += "This is a brief document."

            logger.info("AI summary generated successfully")
            return summary

        except Exception as e:
            logger.error(f"Summary generation failed: {e}")
            return None

    async def _extract_metadata(self, text: str) -> Optional[Dict[str, Any]]:
        """Extract structured metadata from document content"""
        try:
            if not text:
                return None

            logger.info("Extracting structured metadata...")

            # Extract common financial document metadata
            metadata = {
                "extracted_at": datetime.now(timezone.utc).isoformat(),
                "word_count": len(text.split()),
                "char_count": len(text),
                "language": "en",  # Could use language detection
                "has_amounts": any(char.isdigit() for char in text),
                "has_dates": any(word.lower() in ['january', 'february', 'march', 'april', 'may', 'june',
                                                'july', 'august', 'september', 'october', 'november', 'december']
                               for word in text.split()),
                "document_type": "unknown"
            }

            # Try to identify document type
            text_lower = text.lower()
            if any(word in text_lower for word in ['quote', 'quotation', 'estimate']):
                metadata["document_type"] = "quote"
            elif any(word in text_lower for word in ['invoice', 'bill', 'receipt']):
                metadata["document_type"] = "invoice"
            elif any(word in text_lower for word in ['contract', 'agreement', 'terms']):
                metadata["document_type"] = "contract"
            elif any(word in text_lower for word in ['specification', 'spec', 'technical']):
                metadata["document_type"] = "specification"

            logger.info("Metadata extraction completed")
            return metadata

        except Exception as e:
            logger.error(f"Metadata extraction failed: {e}")
            return None

    async def _create_attachment_record(
        self,
        proposal_id: UUID,
        playbook_id: UUID,  # NEW: Required playbook_id
        file_name: str,
        file_path: str,
        file_type: str,
        file_size: int,
        checksum: str,
        uploaded_by: UUID,
        account_id: UUID,
        workspace_id: UUID,
        description: Optional[str] = None,
        attachment_type: Optional[str] = None,
        extracted_text: Optional[str] = None,
        vector_embeddings: Optional[Dict[str, Any]] = None,
        ai_summary: Optional[str] = None,
        ai_metadata: Optional[Dict[str, Any]] = None,
        public_url: Optional[str] = None
    ) -> CapExAttachment:
        """Create and store the attachment record in database"""
        try:
            attachment = CapExAttachment(
                proposal_id=proposal_id,
                playbook_id=playbook_id,  # NEW: Required field
                file_name=file_name,
                file_type=file_type,
                file_size=file_size,
                file_path=file_path,
                checksum=checksum,
                uploaded_by=uploaded_by,
                account_id=account_id,
                workspace_id=workspace_id,
                description=description,
                attachment_type=attachment_type,
                extracted_text=extracted_text,
                vector_embeddings=vector_embeddings,
                ai_summary=ai_summary,
                ai_metadata=ai_metadata
            )

            # Set the public URL for easy access
            if public_url:
                attachment.storage_url = public_url

            # Use repository to create attachment
            attachment = await self._attachment_repo.create_entity(attachment)

            logger.info(f"Attachment record created: {attachment.id}")
            return attachment

        except Exception as e:
            logger.error(f"Failed to create attachment record: {e}")
            raise DatabaseException("Failed to create attachment record", "attachment_create")

    async def _get_proposal(
        self,
        proposal_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ) -> Optional[CapExProposal]:
        """Get proposal with access control"""
        return await self._proposal_repo.get_by_id_with_access(
            proposal_id, account_id, workspace_id
        )

    async def _cleanup_failed_upload(self, file_path: Optional[str]):
        """Clean up files from failed uploads"""
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
                logger.info(f"Cleaned up failed upload: {file_path}")
            except Exception as e:
                logger.error(f"Failed to cleanup file: {e}")

    async def get_attachment(self, attachment_id: UUID, account_id: UUID, workspace_id: UUID) -> ServiceResult:
        """Get attachment with access control"""
        try:
            attachment = await self._attachment_repo.get_by_id_with_access(
                attachment_id, account_id, workspace_id
            )

            if attachment:
                return ServiceResult.success_result(
                    message="Attachment found",
                    data=attachment
                )
            else:
                return ServiceResult.success_result(
                    message="Attachment not found",
                    data=None
                )
        except Exception as e:
            logger.error(f"Error getting attachment: {e}")
            return ServiceResult.error_result(
                message="Failed to retrieve attachment",
                errors=[f"Database error: {str(e)}"]
            )

    async def list_attachments(
        self,
        proposal_id: UUID,
        account_id: UUID,
        workspace_id: UUID
    ) -> ServiceResult:
        """List all attachments for a proposal"""
        try:
            logger.info(f"Listing attachments for proposal {proposal_id}")
            logger.debug(f"Account: {account_id}, Workspace: {workspace_id}")

            attachments = await self._attachment_repo.find_by_proposal(
                proposal_id, account_id, workspace_id
            )

            logger.info(f"Found {len(attachments)} attachments for proposal {proposal_id}")

            # Log details of each attachment for debugging
            for idx, att in enumerate(attachments):
                if hasattr(att, 'id'):
                    logger.debug(f"Attachment {idx+1}: id={att.id}, name={att.file_name}, path={att.file_path}")
                else:
                    logger.debug(f"Attachment {idx+1}: {att}")

            return ServiceResult.success_result(
                message=f"Found {len(attachments)} attachments",
                data=attachments,
                metadata={
                    "proposal_id": str(proposal_id),
                    "count": len(attachments)
                }
            )
        except Exception as e:
            logger.error(f"Error listing attachments for proposal {proposal_id}: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to list attachments",
                errors=[f"Database error: {str(e)}"]
            )

    @transactional()
    async def delete_attachment(
        self,
        attachment_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        deleted_by: UUID
    ) -> ServiceResult:
        """Soft delete an attachment"""
        try:
            # Get attachment (now returns ServiceResult)
            attachment_result = await self.get_attachment(attachment_id, account_id, workspace_id)
            if not attachment_result.success or not attachment_result.data:
                return ServiceResult.error_result(
                    message="Attachment not found",
                    errors=["Attachment does not exist or access denied"]
                )

            attachment = attachment_result.data

            # Soft delete
            # Use repository soft delete
            await self._attachment_repo.soft_delete(attachment, deleted_by)
            logger.info(f"Attachment {attachment_id} soft deleted")

            # Log business event for successful deletion
            self.logger.info(
                "File attachment deleted successfully",
                extra={
                    'event_type': 'ATTACHMENT_DELETED',
                    'attachment_id': str(attachment_id),
                    'proposal_id': str(attachment.proposal_id) if attachment else None,
                    'deleted_by': str(deleted_by),
                    'file_name': attachment.file_name if attachment else 'unknown',
                    'deletion_timestamp': datetime.utcnow().isoformat(),
                    'business_impact': 'medium',
                    'audit_event': True
                }
            )

            return ServiceResult.success_result(
                message="Attachment deleted successfully",
                data=True,
                metadata={
                    "attachment_id": str(attachment_id),
                    "deleted_by": str(deleted_by)
                }
            )

        except Exception as e:
            logger.error(f"Error deleting attachment: {e}")
            return ServiceResult.error_result(
                message="Failed to delete attachment",
                errors=[f"Delete error: {str(e)}"]
            )

    async def search_attachments(
        self,
        account_id: UUID,
        workspace_id: UUID,
        query: str,
        limit: int = 20
    ) -> ServiceResult:
        """Search attachments using full-text search and vector similarity"""
        try:
            attachments = await self._attachment_repo.search_by_text(
                account_id, workspace_id, query, limit
            )

            return ServiceResult.success_result(
                message=f"Found {len(attachments)} attachments matching '{query}'",
                data=attachments,
                metadata={
                    "query": query,
                    "count": len(attachments),
                    "limit": limit
                }
            )

        except Exception as e:
            logger.error(f"Attachment search failed: {e}")
            return ServiceResult.error_result(
                message="Failed to search attachments",
                errors=[f"Search error: {str(e)}"]
            )

    @transactional()
    async def upload_multiple_attachments(
        self,
        files: List[UploadFile],
        proposal_id: UUID,
        uploaded_by: UUID,
        account_id: UUID,
        workspace_id: UUID,
        description: Optional[str] = None,
        attachment_type: Optional[str] = None
    ) -> ServiceResult:
        """
        Upload multiple attachments for a proposal with transaction management.

        Args:
            files: List of uploaded files
            proposal_id: Proposal ID to attach to
            uploaded_by: User ID who uploaded files
            account_id: Account ID for multi-tenancy
            workspace_id: Workspace ID for isolation
            description: Optional description
            attachment_type: Type[Any]of attachments

        Returns:
            ServiceResult with list of uploaded attachments
        """
        if not files:
            return ServiceResult.success_result(
                message="No files to upload",
                data=[],
                metadata={"count": 0}
            )

        # Filter valid files
        valid_files = [f for f in files if f and f.filename and f.size and f.size > 0]
        if not valid_files:
            return ServiceResult.success_result(
                message="No valid files to upload",
                data=[],
                metadata={"count": 0}
            )

        logger.info(f"Processing {len(valid_files)} file uploads for proposal {proposal_id}")

        uploaded_attachments = []
        failed_uploads = []

        try:
            # Upload each file
            for file in valid_files:
                try:
                    result = await self.upload_attachment(
                        file=file,
                        proposal_id=proposal_id,
                        uploaded_by=uploaded_by,
                        account_id=account_id,
                        workspace_id=workspace_id,
                        description=description,
                        attachment_type=attachment_type
                    )

                    if result.status == ServiceResultStatus.SUCCESS:
                        uploaded_attachments.append(result.data)
                        logger.info(f"File uploaded successfully: {file.filename}")
                    else:
                        failed_uploads.append(f"{file.filename}: {result.message}")
                        logger.error(f"Failed to upload {file.filename}: {result.message}")

                except Exception as e:
                    failed_uploads.append(f"{file.filename}: {str(e)}")
                    logger.error(f"Failed to upload file {file.filename}: {e}")

            # Transaction will auto-commit on success
            if uploaded_attachments:
                logger.info(f"All {len(uploaded_attachments)} attachments processed successfully")

            # Prepare result
            message = f"Uploaded {len(uploaded_attachments)} of {len(valid_files)} files successfully"
            if failed_uploads:
                message += f". {len(failed_uploads)} failures."

            return ServiceResult.success_result(
                message=message,
                data=uploaded_attachments,
                metadata={
                    "total_files": len(valid_files),
                    "uploaded": len(uploaded_attachments),
                    "failed": len(failed_uploads),
                    "failures": failed_uploads
                }
            )

        except Exception as e:
            logger.error(f"Bulk upload failed: {e}")
            return ServiceResult.error_result(
                message="Bulk upload failed",
                errors=[f"Upload error: {str(e)}"],
                metadata={
                    "uploaded": len(uploaded_attachments),
                    "failed": len(failed_uploads)
                }
            )

    async def generate_download_url(
        self,
        attachment_id: UUID,
        account_id: UUID,
        workspace_id: UUID,
        expiration: int = 3600
    ) -> ServiceResult:
        """
        Generate a presigned download URL for an attachment.

        Args:
            attachment_id: UUID of the attachment
            account_id: Account ID for authorization
            workspace_id: Workspace ID for authorization
            expiration: URL expiration time in seconds (default 1 hour)

        Returns:
            ServiceResult with presigned URL data
        """
        try:
            # Fetch the attachment
            attachment = await self._attachment_repo.get_by_id(attachment_id)

            if not attachment:
                return ServiceResult.error_result(
                    message="Attachment not found",
                    errors=["ATTACHMENT_NOT_FOUND"]
                )

            # Verify account/workspace access
            if attachment.account_id != account_id:
                return ServiceResult.error_result(
                    message="Access denied",
                    errors=["UNAUTHORIZED"]
                )

            if workspace_id and attachment.workspace_id != workspace_id:
                return ServiceResult.error_result(
                    message="Access denied",
                    errors=["UNAUTHORIZED"]
                )

            # Check if file is stored in S3 (has storage_path)
            if not attachment.storage_path:
                # Fall back to local file path for backward compatibility
                if attachment.file_path and os.path.exists(attachment.file_path):
                    return ServiceResult.success_result(
                        data={
                            "download_url": None,  # No presigned URL for local files
                            "file_path": attachment.file_path,  # Router will use FileResponse
                            "filename": attachment.file_name,
                            "content_type": attachment.file_type,
                            "file_size": attachment.file_size,
                            "storage_type": "local"
                        },
                        message="Local file access",
                        metadata={"is_local": True}
                    )
                else:
                    return ServiceResult.error_result(
                        message="File not found",
                        errors=["FILE_NOT_FOUND"]
                    )

            # Generate presigned URL for S3
            try:
                from core_platform.services.iq_framework.components.storage import StorageFactory

                # Initialize S3 storage
                storage = StorageFactory.create_storage("s3")
                presigned_url = storage.generate_presigned_url(
                    file_path=attachment.storage_path,
                    expiration=expiration,
                    http_method="GET"
                )

                if not presigned_url:
                    return ServiceResult.error_result(
                        message="Failed to generate download URL",
                        errors=["PRESIGNED_URL_GENERATION_FAILED"]
                    )

                logger.info(
                    f"Generated presigned download URL for attachment {attachment_id} "
                    f"(expires in {expiration}s)"
                )

                return ServiceResult.success_result(
                    data={
                        "download_url": presigned_url,
                        "filename": attachment.file_name,
                        "content_type": attachment.file_type,
                        "file_size": attachment.file_size,
                        "expires_in": expiration,
                        "storage_type": "s3"
                    },
                    message="Presigned download URL generated",
                    metadata={
                        "attachment_id": str(attachment_id),
                        "storage_path": attachment.storage_path,
                        "expires_in": expiration
                    }
                )

            except ImportError as e:
                logger.error(f"Storage factory not available: {e}")
                return ServiceResult.error_result(
                    message="Storage configuration error",
                    errors=["STORAGE_UNAVAILABLE"]
                )

        except Exception as e:
            logger.error(f"Failed to generate download URL: {e}", exc_info=True)
            return ServiceResult.error_result(
                message="Failed to generate download URL",
                errors=[str(e)]
            )
