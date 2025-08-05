"""
Smart Upload Service with Multi-Agent Integration

This service provides intelligent AOP file upload processing using the multi-agent system
for data processing, validation, enrichment, and analysis.
"""

import asyncio
import io
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from api.entities.assistants.capex import AOPProject, ProjectPriority, ProjectType
from api.entities.core.account import Account
from api.entities.core.organization import Organization
from api.entities.integrations.file_upload import FileUpload, UploadStatus
from api.services.integrations.agent_system import AgentContext, MultiAgentSystem
from api.services.integrations.upload_metadata_service import UploadMetadataService

logger = logging.getLogger(__name__)


class SmartUploadService:
    """Service for intelligent AOP file upload processing"""

    def __init__(self, db: Session):
        self.db = db
        self.agent_system = MultiAgentSystem()
        self.metadata_service = UploadMetadataService(db)

    async def process_aop_upload(
        self,
        file_content: bytes,
        filename: str,
        user_id: str,
        account_id: str,
        organization_id: str,
        **kwargs,
    ) -> Dict[str, Any]:
        """
        Process AOP upload with intelligent multi-agent processing

        Args:
            file_content: Raw file content
            filename: Original filename
            user_id: ID of the uploading user
            account_id: Account ID
            organization_id: Organization ID
            **kwargs: Additional parameters

        Returns:
            Processing results with insights and data
        """
        session_id = str(uuid.uuid4())
        upload_timestamp = datetime.utcnow()

        try:
            logger.info(
                f"Starting smart AOP upload processing for session {session_id}"
            )

            # Step 1: Parse Excel file
            excel_data = await self._parse_excel_file(file_content, filename)

            # Step 2: Create agent context
            context = AgentContext(
                session_id=session_id,
                user_id=user_id,
                account_id=account_id,
                organization_id=organization_id,
                upload_timestamp=upload_timestamp,
                original_data=excel_data,
                processed_data=None,
                metadata={"filename": filename, "file_size": len(file_content)},
            )

            # Step 3: Process with multi-agent system
            agent_results = await self.agent_system.process_upload(excel_data, context)

            # Step 4: Save processing results
            try:
                file_upload = await self._save_upload_metadata(
                    filename, file_content, agent_results, context
                )
                if file_upload:
                    logger.info(f"Successfully saved upload metadata: {file_upload.id}")
                else:
                    logger.warning(
                        "File upload not created due to missing account/organization"
                    )
            except Exception as e:
                logger.error(f"Failed to save upload metadata: {str(e)}")
                file_upload = None

            # Step 5: Create AOP projects if processing was successful and not in preview mode
            projects_created = []
            preview_mode = kwargs.get("preview_mode", False)

            if (
                agent_results["success"]
                and agent_results["final_data"] is not None
                and not preview_mode
            ):
                projects_created = await self._create_aop_projects(
                    agent_results["final_data"], context
                )

            # Step 6: Prepare response
            response = {
                "success": agent_results.get("success", False),
                "session_id": session_id,
                "file_upload_id": str(file_upload.id) if file_upload else None,
                "processing_results": agent_results,
                "projects_created": len(projects_created),
                "insights": self._generate_insights(agent_results),
                "recommendations": self._generate_recommendations(agent_results),
                "quality_score": agent_results.get("overall_quality_score", 0.0),
                "processing_time": agent_results.get("total_processing_time", 0.0),
            }

            # Add warnings for missing account/org
            warnings = []
            if not file_upload:
                warnings.append(
                    "File upload not saved because account/organization not found in database (mock token mode)"
                )
            if len(projects_created) == 0 and agent_results.get("success", False):
                warnings.append(
                    "Projects were not created because account/organization not found in database (mock token mode)"
                )

            if warnings:
                response["warning"] = "; ".join(warnings)
                response["recommendations"].append(
                    "Create real account and organization in database to enable full functionality"
                )

            logger.info(
                f"Smart AOP upload completed successfully for session {session_id}"
            )
            return response

        except Exception as e:
            logger.error(f"Smart AOP upload failed for session {session_id}: {str(e)}")
            return {
                "success": False,
                "session_id": session_id,
                "error": str(e),
                "processing_results": None,
                "projects_created": 0,
                "insights": {},
                "recommendations": ["Please check your file format and try again"],
                "quality_score": 0.0,
                "processing_time": 0.0,
            }

    async def _parse_excel_file(
        self, file_content: bytes, filename: str
    ) -> pd.DataFrame:
        """Parse Excel file content into pandas DataFrame"""
        try:
            # Try to read Excel file
            excel_data = pd.read_excel(
                io.BytesIO(file_content),
                engine="openpyxl",
                sheet_name=0,  # Read first sheet
            )

            logger.info(
                f"Successfully parsed Excel file: {filename} with {len(excel_data)} rows"
            )
            return excel_data

        except Exception as e:
            logger.error(f"Failed to parse Excel file {filename}: {str(e)}")
            raise Exception(f"Invalid Excel file format: {str(e)}")

    async def _save_upload_metadata(
        self,
        filename: str,
        file_content: bytes,
        agent_results: Dict[str, Any],
        context: AgentContext,
    ) -> Optional[FileUpload]:
        """Save upload metadata and processing results using hybrid approach"""
        try:
            # Check if account and organization exist before creating file upload
            account = (
                self.db.query(Account).filter(Account.id == context.account_id).first()
            )
            organization = (
                self.db.query(Organization)
                .filter(Organization.id == context.organization_id)
                .first()
            )

            if not account or not organization:
                logger.warning(
                    f"Account or organization not found for user {context.user_id} (Account: {context.account_id}, Org: {context.organization_id}). Skipping file upload creation for mock token."
                )
                return None

            # Step 1: Save to file_uploads table with JSON metadata (existing approach)
            file_upload = FileUpload(
                filename=filename,
                original_filename=filename or "unknown.xlsx",
                file_size=len(file_content),
                file_type="xlsx",
                mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                upload_purpose="aop_planning",
                module="capex",
                account_id=context.account_id,
                organization_id=context.organization_id,
                uploaded_by=context.user_id,
                status=(
                    UploadStatus.COMPLETED
                    if agent_results["success"]
                    else UploadStatus.FAILED
                ),
                processing_completed_at=datetime.utcnow(),
                metadata={
                    "session_id": context.session_id,
                    "processing_results": agent_results,
                    "agent_insights": agent_results.get("processing_steps", []),
                    "quality_score": agent_results.get("overall_quality_score", 0.0),
                },
            )

            self.db.add(file_upload)
            self.db.flush()  # Get the ID

            # Step 2: Save to structured tables (new approach)
            try:
                overall_results = {
                    "success": agent_results.get("success", False),
                    "overall_quality_score": agent_results.get(
                        "overall_quality_score", 0.0
                    ),
                    "total_processing_time": agent_results.get(
                        "total_processing_time", 0.0
                    ),
                    "projects_created": agent_results.get("projects_created", 0),
                    "data_summary": agent_results.get("data_summary", {}),
                    "recommendations": agent_results.get("recommendations", []),
                    "quality_issues": agent_results.get("quality_issues", []),
                    "processing_started_at": context.upload_timestamp,
                }

                self.metadata_service.save_processing_results(
                    upload_id=file_upload.id,
                    session_id=context.session_id,
                    user_id=context.user_id,
                    account_id=context.account_id,
                    organization_id=context.organization_id,
                    agent_results=agent_results,
                    overall_results=overall_results,
                )
                logger.info(
                    f"Saved structured metadata for session {context.session_id}"
                )

            except Exception as e:
                logger.error(f"Failed to save structured metadata: {str(e)}")
                # Continue with JSON metadata only - don't fail the entire upload

            self.db.commit()
            logger.info(f"Saved upload metadata for session {context.session_id}")
            return file_upload

        except Exception as e:
            logger.error(f"Failed to save upload metadata: {str(e)}")
            self.db.rollback()
            raise

    async def _create_aop_projects(
        self, processed_data: pd.DataFrame, context: AgentContext
    ) -> List[AOPProject]:
        """Create AOP projects from processed data"""
        try:
            logger.info(
                f"Starting AOP project creation for session {context.session_id}"
            )

            # Check if account and organization exist
            account = (
                self.db.query(Account).filter(Account.id == context.account_id).first()
            )
            organization = (
                self.db.query(Organization)
                .filter(Organization.id == context.organization_id)
                .first()
            )

            if not account or not organization:
                logger.warning(
                    f"Account or organization not found for user {context.user_id} (Account: {context.account_id}, Org: {context.organization_id}). Skipping project creation for mock token."
                )
                return []

            projects = []
            for index, row in processed_data.iterrows():
                try:
                    # Extract project data
                    project_name = row.get("project_name", f"Project {index + 1}")
                    department = row.get("department", "General")
                    budget_amount = float(row.get("budget_amount", 0))
                    description = row.get("description", "")
                    fiscal_year = int(row.get("fiscal_year", datetime.now().year))
                    priority = row.get("priority", "medium")

                    # Create AOP project
                    project = AOPProject(
                        project_name=project_name,
                        department=department,
                        budget_amount=budget_amount,
                        description=description,
                        fiscal_year=fiscal_year,
                        priority=priority,
                        project_type=ProjectType.OTHER,  # Default type
                        is_active=True,
                        excel_row_number=index + 1,
                        excel_sheet_name="Sheet1",
                        import_batch_id=context.session_id,
                        account_id=context.account_id,
                        organization_id=context.organization_id,
                        created_by=context.user_id,
                    )

                    self.db.add(project)
                    projects.append(project)
                    logger.info(f"Created project: {project_name}")

                except Exception as e:
                    logger.error(f"Failed to create project {index + 1}: {str(e)}")
                    continue

            if projects:
                self.db.commit()
                logger.info(
                    f"Successfully created {len(projects)} AOP projects for session {context.session_id}"
                )

            return projects

        except Exception as e:
            logger.error(f"Failed to create AOP projects: {str(e)}")
            self.db.rollback()
            return []

    def _generate_insights(self, agent_results: Dict[str, Any]) -> Dict[str, Any]:
        """Generate insights from agent processing results"""
        insights = {
            "data_quality": {
                "overall_score": agent_results.get("overall_quality_score", 0.0),
                "processing_steps": len(agent_results.get("processing_steps", [])),
                "total_processing_time": agent_results.get(
                    "total_processing_time", 0.0
                ),
            },
            "data_summary": {},
            "quality_issues": [],
            "recommendations": [],
        }  # Extract insights from each processing step
        for step in agent_results.get("processing_steps", []):
            if step["agent"] == "data_processor":
                insights["data_summary"].update(step.get("insights", {}))
            elif step["agent"] == "validator":
                insights["quality_issues"].extend(step.get("errors", []))
                insights["recommendations"].extend(step.get("warnings", []))
            elif step["agent"] == "enricher":
                insights["data_summary"].update(step.get("insights", {}))

        return insights

    def _generate_recommendations(self, agent_results: Dict[str, Any]) -> List[str]:
        """Generate actionable recommendations based on processing results"""
        recommendations = []  # Quality-based recommendations
        quality_score = agent_results.get("overall_quality_score", 0.0)
        if quality_score < 0.5:
            recommendations.append(
                "Data quality is low - please review and clean your data before uploading"
            )
        elif quality_score < 0.8:
            recommendations.append(
                "Data quality could be improved - consider adding more details to your projects"
            )  # Processing-based recommendations
        processing_time = agent_results.get("total_processing_time", 0.0)
        if processing_time > 10:
            recommendations.append(
                "Processing took longer than expected - consider breaking large files into smaller chunks"
            )  # Extract recommendations from validation step
        for step in agent_results.get("processing_steps", []):
            if step["agent"] == "validator":
                recommendations.extend(step.get("warnings", []))

        return list(set(recommendations))  # Remove duplicates

    async def get_upload_history(
        self, account_id: str, organization_id: str, limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Get upload history with processing insights"""
        try:
            uploads = (
                self.db.query(FileUpload)
                .filter(
                    FileUpload.account_id == account_id,
                    FileUpload.organization_id == organization_id,
                    FileUpload.upload_purpose == "aop_planning",
                )
                .order_by(FileUpload.created_at.desc())
                .limit(limit)
                .all()
            )

            history = []
            for upload in uploads:
                try:
                    metadata = upload.metadata or {}
                    history.append(
                        {
                            "id": str(upload.id),
                            "filename": upload.filename,
                            "uploaded_at": upload.created_at.isoformat(),
                            "status": upload.status.value,
                            "file_size": upload.file_size,
                            "quality_score": (
                                metadata.get("quality_score", 0.0)
                                if isinstance(metadata, dict)
                                else 0.0
                            ),
                            "session_id": (
                                metadata.get("session_id")
                                if isinstance(metadata, dict)
                                else None
                            ),
                            "processing_time": (
                                metadata.get("processing_results", {}).get(
                                    "total_processing_time", 0.0
                                )
                                if isinstance(metadata, dict)
                                else 0.0
                            ),
                        }
                    )
                except Exception as e:
                    logger.error(f"Error processing upload {upload.id}: {str(e)}")
                    # Add basic info even if metadata processing fails
                    history.append(
                        {
                            "id": str(upload.id),
                            "filename": upload.filename,
                            "uploaded_at": upload.created_at.isoformat(),
                            "status": upload.status.value,
                            "file_size": upload.file_size,
                            "quality_score": 0.0,
                            "session_id": None,
                            "processing_time": 0.0,
                        }
                    )

            return history

        except Exception as e:
            logger.error(f"Failed to get upload history: {str(e)}")
            return []

    async def get_upload_details(self, upload_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed information about a specific upload"""
        try:
            upload = (
                self.db.query(FileUpload).filter(FileUpload.id == upload_id).first()
            )

            if not upload:
                return None

            metadata = upload.metadata or {}
            processing_results = metadata.get("processing_results", {})

            return {
                "id": str(upload.id),
                "filename": upload.filename,
                "uploaded_at": upload.created_at.isoformat(),
                "status": upload.status.value,
                "file_size": upload.file_size,
                "uploaded_by": upload.uploaded_by,
                "processing_results": processing_results,
                "agent_insights": metadata.get("agent_insights", []),
                "quality_score": metadata.get("quality_score", 0.0),
                "session_id": metadata.get("session_id"),
            }

        except Exception as e:
            logger.error(f"Failed to get upload details: {str(e)}")
            return None
