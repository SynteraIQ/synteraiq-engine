"""
Upload Metadata Service

This service handles structured storage and retrieval of upload processing metadata
using the new hybrid approach with both JSON and structured tables.
"""

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import and_, desc
from sqlalchemy.orm import Session

from api.entities.integrations.file_upload import FileUpload
from api.entities.integrations.upload_metadata import (
    AgentResult,
    AgentType,
    ProcessingInsight,
    UploadProcessingResult,
)

logger = logging.getLogger(__name__)


class UploadMetadataService:
    """Service for managing upload processing metadata"""

    def __init__(self, db: Session):
        self.db = db

    def save_processing_results(
        self,
        upload_id: UUID,
        session_id: str,
        user_id: UUID,
        account_id: UUID,
        organization_id: UUID,
        agent_results: Dict[str, Any],
        overall_results: Dict[str, Any],
    ) -> UploadProcessingResult:
        """Save processing results to structured tables"""
        try:  # Create main processing result
            processing_result = UploadProcessingResult(
                upload_id=upload_id,
                session_id=session_id,
                user_id=user_id,
                account_id=account_id,
                organization_id=organization_id,
                overall_success=overall_results.get("success", False),
                overall_quality_score=overall_results.get("overall_quality_score", 0.0),
                total_processing_time=overall_results.get("total_processing_time", 0.0),
                projects_created=overall_results.get("projects_created", 0),
                summary_insights=overall_results.get("data_summary", {}),
                recommendations=overall_results.get("recommendations", []),
                quality_issues=overall_results.get("quality_issues", []),
                processing_started_at=overall_results.get("processing_started_at"),
                processing_completed_at=datetime.utcnow(),
            )

            self.db.add(processing_result)
            self.db.flush()  # Get the ID  # Save individual agent results
            for step in agent_results.get("processing_steps", []):
                agent_name = step.get("agent")
                if not agent_name:
                    continue  # Map agent name to enum
                agent_enum = self._get_agent_enum(agent_name)
                if not agent_enum:
                    logger.warning(f"Unknown agent: {agent_name}")
                    continue

                agent_result = AgentResult(
                    processing_result_id=processing_result.id,
                    account_id=account_id,
                    organization_id=organization_id,
                    agent_name=agent_enum,
                    agent_display_name=self._get_agent_display_name(agent_name),
                    success=step.get("success", False),
                    processing_time=step.get("processing_time", 0.0),
                    quality_score=step.get("quality_score", 0.0),
                    insights=step.get("insights", {}),
                    errors=step.get("errors", []),
                    warnings=step.get("warnings", []),
                    data_processed=step.get("insights", {}).get("rows_processed"),
                    data_modified=step.get("insights", {}).get("data_modified"),
                    started_at=step.get("started_at"),
                    completed_at=step.get("completed_at"),
                )

                self.db.add(agent_result)
                self.db.flush()  # Save detailed insights for analytics
                self._save_processing_insights(
                    agent_result.id,
                    step.get("insights", {}),
                    account_id,
                    organization_id,
                )

            self.db.commit()
            logger.info(f"Saved processing results for session {session_id}")
            return processing_result

        except Exception as e:
            logger.error(f"Failed to save processing results: {str(e)}")
            self.db.rollback()
            raise

    def get_processing_results(self, upload_id: UUID) -> Optional[Dict[str, Any]]:
        """Get processing results for an upload"""
        try:
            processing_result = (
                self.db.query(UploadProcessingResult)
                .filter(UploadProcessingResult.upload_id == upload_id)
                .first()
            )

            if not processing_result:
                return None

            # Get agent results
            agent_results = (
                self.db.query(AgentResult)
                .filter(AgentResult.processing_result_id == processing_result.id)
                .order_by(AgentResult.created_at)
                .all()
            )

            # Format response
            return {
                "id": str(processing_result.id),
                "session_id": processing_result.session_id,
                "overall_success": processing_result.overall_success,
                "overall_quality_score": float(processing_result.overall_quality_score),
                "total_processing_time": float(processing_result.total_processing_time),
                "projects_created": processing_result.projects_created,
                "summary_insights": processing_result.summary_insights,
                "recommendations": processing_result.recommendations or [],
                "quality_issues": processing_result.quality_issues or [],
                "agent_results": [
                    {
                        "agent": agent_result.agent_name.value,
                        "agent_display_name": agent_result.agent_display_name,
                        "success": agent_result.success,
                        "processing_time": float(agent_result.processing_time),
                        "quality_score": float(agent_result.quality_score),
                        "insights": agent_result.insights or {},
                        "errors": agent_result.errors or [],
                        "warnings": agent_result.warnings or [],
                        "data_processed": agent_result.data_processed,
                        "data_modified": agent_result.data_modified,
                    }
                    for agent_result in agent_results
                ],
                "created_at": processing_result.created_at.isoformat(),
                "processing_completed_at": (
                    processing_result.processing_completed_at.isoformat()
                    if processing_result.processing_completed_at
                    else None
                ),
            }

        except Exception as e:
            logger.error(f"Failed to get processing results: {str(e)}")
            return None

    def get_upload_history(
        self, account_id: UUID, organization_id: UUID, limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Get upload history with processing results"""
        try:
            results = (
                self.db.query(UploadProcessingResult)
                .filter(
                    and_(
                        UploadProcessingResult.account_id == account_id,
                        UploadProcessingResult.organization_id == organization_id,
                    )
                )
                .order_by(desc(UploadProcessingResult.created_at))
                .limit(limit)
                .all()
            )

            history = []
            for result in results:
                # Get file upload info
                file_upload = (
                    self.db.query(FileUpload)
                    .filter(FileUpload.id == result.upload_id)
                    .first()
                )

                if file_upload:
                    history.append(
                        {
                            "id": str(result.id),
                            "upload_id": str(result.upload_id),
                            "filename": file_upload.filename,
                            "session_id": result.session_id,
                            "uploaded_at": result.created_at.isoformat(),
                            "status": (
                                "completed" if result.overall_success else "failed"
                            ),
                            "file_size": file_upload.file_size,
                            "quality_score": float(result.overall_quality_score),
                            "processing_time": float(result.total_processing_time),
                            "projects_created": result.projects_created,
                            "overall_success": result.overall_success,
                        }
                    )

            return history

        except Exception as e:
            logger.error(f"Failed to get upload history: {str(e)}")
            return []

    def get_agent_analytics(
        self, account_id: UUID, organization_id: UUID, days: int = 30
    ) -> Dict[str, Any]:
        """Get analytics for agent performance"""
        try:
            from datetime import timedelta

            cutoff_date = datetime.utcnow() - timedelta(days=days)

            # Get agent results for the period
            agent_results = (
                self.db.query(AgentResult)
                .join(UploadProcessingResult)
                .filter(
                    and_(
                        AgentResult.account_id == account_id,
                        AgentResult.organization_id == organization_id,
                        AgentResult.created_at >= cutoff_date,
                    )
                )
                .all()
            )

            analytics = {
                "total_uploads": len(
                    set(r.processing_result_id for r in agent_results)
                ),
                "agents": {},
            }

            # Group by agent
            for agent_type in AgentType:
                agent_name = agent_type.value
                agent_data = [r for r in agent_results if r.agent_name == agent_type]

                if agent_data:
                    success_count = sum(1 for r in agent_data if r.success)
                    total_count = len(agent_data)
                    avg_processing_time = (
                        sum(float(r.processing_time) for r in agent_data) / total_count
                    )
                    avg_quality_score = (
                        sum(float(r.quality_score) for r in agent_data) / total_count
                    )

                    analytics["agents"][agent_name] = {
                        "total_runs": total_count,
                        "success_rate": success_count / total_count,
                        "avg_processing_time": avg_processing_time,
                        "avg_quality_score": avg_quality_score,
                        "success_count": success_count,
                        "failure_count": total_count - success_count,
                    }

            return analytics

        except Exception as e:
            logger.error(f"Failed to get agent analytics: {str(e)}")
            return {}

    def _get_agent_enum(self, agent_name: str) -> Optional[AgentType]:
        """Map agent name string to enum"""
        mapping = {
            "data_processor": AgentType.DATA_PROCESSOR,
            "validator": AgentType.VALIDATOR,
            "enricher": AgentType.ENRICHER,
        }
        return mapping.get(agent_name)

    def _get_agent_display_name(self, agent_name: str) -> str:
        """Get human-readable agent name"""
        mapping = {
            "data_processor": "Data Processing",
            "validator": "Validation",
            "enricher": "Data Enrichment",
        }
        return mapping.get(agent_name, agent_name)

    def _save_processing_insights(
        self,
        agent_result_id: UUID,
        insights: Dict[str, Any],
        account_id: UUID,
        organization_id: UUID,
    ):
        """Save detailed insights for analytics"""
        try:
            for key, value in insights.items():
                if value is not None:
                    insight = ProcessingInsight(
                        agent_result_id=agent_result_id,
                        account_id=account_id,
                        organization_id=organization_id,
                        insight_key=key,
                        insight_value=str(value),
                        insight_type=self._get_value_type(value),
                        insight_category=self._get_insight_category(key),
                    )
                    self.db.add(insight)

            self.db.flush()

        except Exception as e:
            logger.error(f"Failed to save processing insights: {str(e)}")

    def _get_value_type(self, value: Any) -> str:
        """Determine the type of a value"""
        if isinstance(value, bool):
            return "boolean"
        elif isinstance(value, (int, float)):
            return "number"
        elif isinstance(value, list):
            return "array"
        else:
            return "string"

    def _get_insight_category(self, key: str) -> str:
        """Categorize insight by key"""
        performance_keys = ["processing_time", "rows_processed", "columns_mapped"]
        quality_keys = ["quality_score", "data_cleaning_applied", "validation_passed"]
        data_keys = ["data_processed", "data_modified", "duplicate_rows_removed"]
        validation_keys = ["business_rules_checked", "errors", "warnings"]

        if key in performance_keys:
            return "performance"
        elif key in quality_keys:
            return "quality"
        elif key in data_keys:
            return "data"
        elif key in validation_keys:
            return "validation"
        else:
            return "general"
