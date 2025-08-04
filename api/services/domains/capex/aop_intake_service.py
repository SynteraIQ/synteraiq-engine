"""
AOP Intake Service

This module handles the ingestion and processing of Annual Operating Plan (AOP) data
from Excel files and stores them in the database.
"""

import logging
import uuid  # Use relative imports that work with the project structure
from datetime import datetime
from io import BytesIO
from typing import Dict, List, Optional

import pandas as pd
from fastapi import Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from api.db.database import get_db
from api.entities.assistants import AOPProject as AOPProjectModel
from api.entities.assistants import ProjectType

logger = logging.getLogger(__name__)

# Valid departments for AOP projects
VALID_DEPARTMENTS = {
    "IT",
    "Finance",
    "Operations",
    "HR",
    "Marketing",
    "Sales",
    "Engineering",
    "Facilities",
    "Legal",
    "Compliance",
}

# Required columns for AOP Excel files
REQUIRED_COLUMNS = {"Department", "Project Name", "Budget Amount", "Project Type"}


class AOPProject:
    """Data class for AOP project data"""

    def __init__(
        self,
        department: str,
        project_name: str,
        budget_amount: float,
        project_type: str,
    ):
        self.department = department
        self.project_name = project_name
        self.budget_amount = budget_amount
        self.project_type = project_type

    def to_dict(self) -> Dict:
        return {
            "department": self.department,
            "project_name": self.project_name,
            "budget_amount": self.budget_amount,
            "project_type": self.project_type,
        }


class AOPIntakeService:
    """CapEx Intake Agent for processing AOP data"""

    def __init__(self, db: Session):
        self.db = db

    def parse_aop_excel(self, file: UploadFile) -> List[AOPProject]:
        """
        Parse AOP Excel file and return list of projects

        Args:
            file: Uploaded Excel file

        Returns:
            List of AOPProject objects

        Raises:
            ValueError: If file format is invalid
        """
        try:  # Read file contents
            contents = file.file.read()
            df = pd.read_excel(BytesIO(contents))  # Validate required columns
            if not REQUIRED_COLUMNS.issubset(df.columns):
                missing_columns = REQUIRED_COLUMNS - set(df.columns)
                raise ValueError(
                    f"Missing required columns: {missing_columns}"
                )  # Process each row
            projects = []
            for index, row in df.iterrows():
                try:  # Extract and validate data
                    dept = str(row["Department"]).strip()
                    if dept not in VALID_DEPARTMENTS:
                        logger.warning(
                            f"Invalid department '{dept}' in row {index + 1}"
                        )
                        continue

                    project_name = str(row["Project Name"]).strip()
                    if not project_name:
                        logger.warning(f"Empty project name in row {index + 1}")
                        continue  # Parse budget amount
                    budget_amount = float(row["Budget Amount"])
                    if budget_amount <= 0:
                        logger.warning(
                            f"Invalid budget amount {budget_amount} in row {index + 1}"
                        )
                        continue

                    project_type = str(row["Type"]).strip()  # Create project object
                    project = AOPProject(
                        department=dept,
                        project_name=project_name,
                        budget_amount=budget_amount,
                        project_type=project_type,
                    )
                    projects.append(project)

                except (ValueError, TypeError) as e:
                    logger.warning(f"Error processing row {index + 1}: {str(e)}")
                    continue

            logger.info(f"Successfully parsed {len(projects)} projects from Excel file")
            return projects

        except Exception as e:
            logger.error(f"Failed to parse AOP Excel: {str(e)}")
            raise ValueError(f"Failed to parse AOP Excel: {str(e)}")

    def store_projects(
        self,
        projects: List[AOPProject],
        account_id: str,
        organization_id: str,
        created_by: str,
    ) -> List[Dict]:
        """
        Store AOP projects in database

        Args:
            projects: List of AOPProject objects
            account_id: Account ID for tenant scoping
            organization_id: Organization ID for tenant scoping
            created_by: User ID who created the projects

        Returns:
            List of stored project dictionaries
        """
        stored_projects = []

        for project in projects:
            try:  # Create database model
                db_project = AOPProjectModel(
                    project_name=project.project_name,
                    department=project.department,
                    budget_amount=project.budget_amount,
                    project_type=ProjectType.OTHER,  # Default, can be enhanced
                )
                db_project.account_id = account_id
                db_project.organization_id = organization_id
                db_project.created_by = created_by
                db_project.is_active = True
                db_project.is_approved = True  # AOP projects are pre-approved
                self.db.add(db_project)
                self.db.commit()
                self.db.refresh(db_project)  # Convert to dict for response
                stored_projects.append(
                    {
                        "id": str(db_project.id),
                        "project_name": db_project.project_name,
                        "department": db_project.department,
                        "budget_amount": float(db_project.budget_amount),
                        "project_type": db_project.project_type.value,
                        "created_at": db_project.created_at.isoformat(),
                    }
                )

                logger.info(f"Stored AOP project: {project.project_name}")

            except Exception as e:
                logger.error(
                    f"Failed to store project {project.project_name}: {str(e)}"
                )
                self.db.rollback()
                continue

        return stored_projects

    def get_aop_projects(
        self, account_id: str, organization_id: str, department: Optional[str] = None
    ) -> List[Dict]:
        """
        Retrieve AOP projects from database

        Args:
            account_id: Account ID for tenant scoping
            organization_id: Organization ID for tenant scoping
            department: Optional department filter

        Returns:
            List of AOP project dictionaries
        """
        query = self.db.query(AOPProjectModel).filter(
            AOPProjectModel.account_id == account_id,
            AOPProjectModel.organization_id == organization_id,
            AOPProjectModel.is_active == True,
        )

        if department:
            query = query.filter(AOPProjectModel.department == department)

        projects = query.all()

        return [
            {
                "id": str(project.id),
                "project_name": project.project_name,
                "department": project.department,
                "budget_amount": float(project.budget_amount),
                "project_type": project.project_type.value,
                "description": project.description,
                "fiscal_year": project.fiscal_year,
                "priority": project.priority,
                "is_approved": project.is_approved,
                "created_at": project.created_at.isoformat(),
            }
            for project in projects
        ]

    def delete_aop_project(
        self, project_id: str, account_id: str, organization_id: str
    ) -> bool:
        """
        Soft delete an AOP project

        Args:
            project_id: Project ID to delete
            account_id: Account ID for tenant scoping
            organization_id: Organization ID for tenant scoping

        Returns:
            True if deleted successfully, False otherwise
        """
        try:
            project = (
                self.db.query(AOPProjectModel)
                .filter(
                    AOPProjectModel.id == project_id,
                    AOPProjectModel.account_id == account_id,
                    AOPProjectModel.organization_id == organization_id,
                )
                .first()
            )

            if project:
                project.is_active = False
                self.db.commit()
                logger.info(f"Deleted AOP project: {project.project_name}")
                return True
            else:
                logger.warning(f"AOP project not found: {project_id}")
                return False

        except Exception as e:
            logger.error(f"Failed to delete AOP project {project_id}: {str(e)}")
            self.db.rollback()
            return False


def create_aop_intake_service(db: Session) -> AOPIntakeService:
    """Factory function to create AOPIntakeService instance"""
    return AOPIntakeService(db)
