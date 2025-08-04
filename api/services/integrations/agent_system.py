"""
Multi-Agent System for Smart Data Processing

This module provides a comprehensive agent system for intelligent AOP data processing,
validation, enrichment, and analysis.
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    """Result from agent processing"""

    success: bool
    data: Any
    insights: Dict[str, Any]
    errors: List[str]
    warnings: List[str]
    quality_score: float
    processing_time: float


@dataclass
class AgentContext:
    """Context shared between agents"""

    session_id: str
    user_id: str
    account_id: str
    organization_id: str
    upload_timestamp: datetime
    original_data: Any
    processed_data: Any
    metadata: Dict[str, Any]


class BaseAgent(ABC):
    """Base class for all agents in the system"""

    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description
        self.logger = logging.getLogger(f"agent.{name}")
        self.context: Optional[AgentContext] = None

    @abstractmethod
    async def process(self, data: Any, context: AgentContext) -> ProcessingResult:
        """Process data and return results"""
        pass

    def set_context(self, context: AgentContext):
        """Set the processing context"""
        self.context = context

    def log_processing(self, message: str, level: str = "info"):
        """Log processing information"""
        log_method = getattr(self.logger, level)
        log_method(f"[{self.name}] {message}")


class DataProcessingAgent(BaseAgent):
    """Agent responsible for intelligent data processing and cleaning"""

    def __init__(self):
        super().__init__("data_processor", "Intelligent data processing and cleaning")
        self.column_mappings = {
            "project_name": [
                "project name",
                "project",
                "name",
                "title",
                "project title",
            ],
            "budget_amount": [
                "budget",
                "amount",
                "budget amount",
                "cost",
                "total cost",
            ],
            "department": ["department", "dept", "division", "unit", "team"],
            "fiscal_year": ["fiscal year", "year", "fy", "fiscal", "budget year"],
            "description": ["description", "desc", "details", "summary", "notes"],
            "priority": ["priority", "importance", "level", "rank"],
            "status": ["status", "state", "phase", "stage"],
        }

    async def process(
        self, data: pd.DataFrame, context: AgentContext
    ) -> ProcessingResult:
        """Process and clean the uploaded data"""
        start_time = datetime.now()
        self.set_context(context)

        try:
            self.log_processing("Starting data processing")

            # Step 1: Auto-detect and map columns
            mapped_data = await self._auto_map_columns(data)

            # Step 2: Clean and standardize data
            cleaned_data = await self._clean_data(mapped_data)

            # Step 3: Validate data structure
            validated_data = await self._validate_structure(cleaned_data)

            # Step 4: Calculate quality metrics
            quality_score = await self._calculate_quality_score(validated_data)

            processing_time = (datetime.now() - start_time).total_seconds()

            insights = {
                "columns_mapped": len(mapped_data.columns),
                "rows_processed": len(validated_data),
                "cleaning_applied": True,
                "data_quality_issues": self._identify_quality_issues(validated_data),
            }

            return ProcessingResult(
                success=True,
                data=validated_data,
                insights=insights,
                errors=[],
                warnings=self._generate_warnings(validated_data),
                quality_score=quality_score,
                processing_time=processing_time,
            )

        except Exception as e:
            self.log_processing(f"Data processing failed: {str(e)}", "error")
            return ProcessingResult(
                success=False,
                data=data,
                insights={},
                errors=[str(e)],
                warnings=[],
                quality_score=0.0,
                processing_time=(datetime.now() - start_time).total_seconds(),
            )

    async def _auto_map_columns(self, data: pd.DataFrame) -> pd.DataFrame:
        """Automatically map Excel columns to system fields"""
        self.log_processing("Auto-mapping columns")

        mapped_data = data.copy()
        mapping_results = {}

        for system_col, possible_names in self.column_mappings.items():
            for col in data.columns:
                col_lower = col.lower().strip()
                if any(name in col_lower for name in possible_names):
                    mapped_data = mapped_data.rename(columns={col: system_col})
                    mapping_results[system_col] = col
                    self.log_processing(f"Mapped '{col}' to '{system_col}'")
                    break  # Add missing required columns with default values
        required_columns = ["project_name", "budget_amount", "department"]
        for col in required_columns:
            if col not in mapped_data.columns:
                mapped_data[col] = None
                self.log_processing(f"Added missing column: {col}")

        return mapped_data

    async def _clean_data(self, data: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardize data"""
        self.log_processing("Cleaning data")

        cleaned_data = data.copy()  # Clean project names
        if "project_name" in cleaned_data.columns:
            cleaned_data["project_name"] = (
                cleaned_data["project_name"].astype(str).str.strip()
            )
            cleaned_data["project_name"] = cleaned_data["project_name"].replace(
                "nan", ""
            )  # Clean budget amounts
        if "budget_amount" in cleaned_data.columns:
            cleaned_data["budget_amount"] = pd.to_numeric(
                cleaned_data["budget_amount"], errors="coerce"
            )
            cleaned_data["budget_amount"] = cleaned_data["budget_amount"].fillna(
                0
            )  # Clean departments
        if "department" in cleaned_data.columns:
            cleaned_data["department"] = (
                cleaned_data["department"].astype(str).str.strip()
            )
            cleaned_data["department"] = cleaned_data["department"].replace(
                "nan", "Unknown"
            )  # Clean fiscal year
        if "fiscal_year" in cleaned_data.columns:
            cleaned_data["fiscal_year"] = pd.to_numeric(
                cleaned_data["fiscal_year"], errors="coerce"
            )
            current_year = datetime.now().year
            cleaned_data["fiscal_year"] = cleaned_data["fiscal_year"].fillna(
                current_year
            )

        return cleaned_data

    async def _validate_structure(self, data: pd.DataFrame) -> pd.DataFrame:
        """Validate data structure and requirements"""
        self.log_processing(
            "Validating data structure"
        )  # Remove rows with missing critical data
        critical_columns = ["project_name", "budget_amount"]
        for col in critical_columns:
            if col in data.columns:
                data = data[data[col].notna() & (data[col] != "")]

        return data

    async def _calculate_quality_score(self, data: pd.DataFrame) -> float:
        """Calculate overall data quality score"""
        if len(data) == 0:
            return 0.0

        scores = []  # Completeness score
        completeness = 1 - (data.isnull().sum().sum() / (len(data) * len(data.columns)))
        scores.append(completeness)  # Validity score (budget amounts > 0)
        if "budget_amount" in data.columns:
            valid_budgets = (data["budget_amount"] > 0).sum() / len(data)
            scores.append(valid_budgets)  # Uniqueness score (unique project names)
        if "project_name" in data.columns:
            uniqueness = data["project_name"].nunique() / len(data)
            scores.append(uniqueness)

        return np.mean(scores) if scores else 0.0

    def _identify_quality_issues(self, data: pd.DataFrame) -> List[str]:
        """Identify specific data quality issues"""
        issues = []

        if len(data) == 0:
            issues.append("No valid data rows found")

        if "budget_amount" in data.columns:
            zero_budgets = (data["budget_amount"] == 0).sum()
            if zero_budgets > 0:
                issues.append(f"{zero_budgets} projects have zero budget")

        if "project_name" in data.columns:
            empty_names = (data["project_name"] == "").sum()
            if empty_names > 0:
                issues.append(f"{empty_names} projects have empty names")

        return issues

    def _generate_warnings(self, data: pd.DataFrame) -> List[str]:
        """Generate warnings about the data"""
        warnings = []

        if len(data) < 5:
            warnings.append("Small dataset detected - consider adding more projects")

        if "budget_amount" in data.columns:
            total_budget = data["budget_amount"].sum()
            if total_budget > 10000000:  # 10M
                warnings.append("Large total budget detected - please verify amounts")

        return warnings


class ValidationAgent(BaseAgent):
    """Agent responsible for business rule validation and data integrity"""

    def __init__(self):
        super().__init__("validator", "Business rule validation and data integrity")
        self.business_rules = {
            "budget_range": (1000, 10000000),  # Min/Max budget
            "required_fields": ["project_name", "budget_amount", "department"],
            "department_list": [
                "IT",
                "Finance",
                "Operations",
                "HR",
                "Marketing",
                "Engineering",
            ],
        }

    async def process(
        self, data: pd.DataFrame, context: AgentContext
    ) -> ProcessingResult:
        """Validate data against business rules"""
        start_time = datetime.now()
        self.set_context(context)

        try:
            self.log_processing("Starting validation")

            validation_results = {
                "passed": True,
                "rule_violations": [],
                "data_integrity": {},
                "recommendations": [],
            }

            # Validate business rules
            rule_violations = await self._validate_business_rules(data)
            validation_results["rule_violations"] = rule_violations

            # Check data integrity
            integrity_checks = await self._check_data_integrity(data)
            validation_results["data_integrity"] = integrity_checks

            # Generate recommendations
            recommendations = await self._generate_recommendations(
                data, rule_violations
            )
            validation_results["recommendations"] = recommendations

            # Determine overall validation status
            validation_results["passed"] = len(rule_violations) == 0

            processing_time = (datetime.now() - start_time).total_seconds()

            return ProcessingResult(
                success=validation_results["passed"],
                data=data,
                insights=validation_results,
                errors=rule_violations,
                warnings=recommendations,
                quality_score=1.0 if validation_results["passed"] else 0.5,
                processing_time=processing_time,
            )

        except Exception as e:
            self.log_processing(f"Validation failed: {str(e)}", "error")
            return ProcessingResult(
                success=False,
                data=data,
                insights={},
                errors=[str(e)],
                warnings=[],
                quality_score=0.0,
                processing_time=(datetime.now() - start_time).total_seconds(),
            )

    async def _validate_business_rules(self, data: pd.DataFrame) -> List[str]:
        """Validate data against business rules"""
        violations = []  # Check required fields
        for field in self.business_rules["required_fields"]:
            if field not in data.columns:
                violations.append(f"Missing required field: {field}")
            elif data[field].isnull().all():
                violations.append(
                    f"All values missing for required field: {field}"
                )  # Check budget range
        if "budget_amount" in data.columns:
            min_budget, max_budget = self.business_rules["budget_range"]
            invalid_budgets = data[
                (data["budget_amount"] < min_budget)
                | (data["budget_amount"] > max_budget)
            ]
            if len(invalid_budgets) > 0:
                violations.append(
                    f"{len(invalid_budgets)} projects have budgets outside valid range (${min_budget:,} - ${max_budget:,})"
                )  # Check department names
        if "department" in data.columns:
            unknown_departments = data[
                ~data["department"].isin(self.business_rules["department_list"])
            ]
            if len(unknown_departments) > 0:
                violations.append(
                    f"{len(unknown_departments)} projects have unknown departments"
                )

        return violations

    async def _check_data_integrity(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Check data integrity and consistency"""
        integrity_checks = {
            "duplicate_projects": [],
            "budget_anomalies": [],
            "department_distribution": {},
        }  # Check for duplicate project names
        if "project_name" in data.columns:
            duplicates = data[data["project_name"].duplicated(keep=False)]
            if len(duplicates) > 0:
                integrity_checks["duplicate_projects"] = (
                    duplicates["project_name"].unique().tolist()
                )  # Check for budget anomalies
        if "budget_amount" in data.columns:
            mean_budget = data["budget_amount"].mean()
            std_budget = data["budget_amount"].std()
            anomalies = data[abs(data["budget_amount"] - mean_budget) > 2 * std_budget]
            if len(anomalies) > 0:
                integrity_checks["budget_anomalies"] = anomalies[
                    "project_name"
                ].tolist()  # Check department distribution
        if "department" in data.columns:
            integrity_checks["department_distribution"] = (
                data["department"].value_counts().to_dict()
            )

        return integrity_checks

    async def _generate_recommendations(
        self, data: pd.DataFrame, violations: List[str]
    ) -> List[str]:
        """Generate recommendations based on validation results"""
        recommendations = []

        if "budget_amount" in data.columns:
            total_budget = data["budget_amount"].sum()
            if total_budget > 5000000:  # 5M
                recommendations.append(
                    "Consider breaking down large projects into smaller phases"
                )

        if "department" in data.columns:
            dept_counts = data["department"].value_counts()
            if len(dept_counts) < 3:
                recommendations.append(
                    "Consider diversifying projects across more departments"
                )

        if len(violations) > 0:
            recommendations.append(
                "Please review and fix validation issues before proceeding"
            )

        return recommendations


class DataEnrichmentAgent(BaseAgent):
    """Agent responsible for enriching data with additional context and metadata"""

    def __init__(self):
        super().__init__("enricher", "Data enrichment and metadata addition")

    async def process(
        self, data: pd.DataFrame, context: AgentContext
    ) -> ProcessingResult:
        """Enrich data with additional context and metadata"""
        start_time = datetime.now()
        self.set_context(context)

        try:
            self.log_processing("Starting data enrichment")

            enriched_data = data.copy()

            # Add metadata
            enriched_data = await self._add_metadata(enriched_data, context)

            # Categorize projects
            enriched_data = await self._categorize_projects(enriched_data)

            # Add risk assessments
            enriched_data = await self._assess_risks(enriched_data)

            # Add priority scores
            enriched_data = await self._calculate_priority_scores(enriched_data)

            processing_time = (datetime.now() - start_time).total_seconds()

            insights = {
                "projects_categorized": len(enriched_data),
                "risk_assessments_added": True,
                "priority_scores_calculated": True,
                "metadata_added": True,
            }

            return ProcessingResult(
                success=True,
                data=enriched_data,
                insights=insights,
                errors=[],
                warnings=[],
                quality_score=1.0,
                processing_time=processing_time,
            )

        except Exception as e:
            self.log_processing(f"Data enrichment failed: {str(e)}", "error")
            return ProcessingResult(
                success=False,
                data=data,
                insights={},
                errors=[str(e)],
                warnings=[],
                quality_score=0.0,
                processing_time=(datetime.now() - start_time).total_seconds(),
            )

    async def _add_metadata(
        self, data: pd.DataFrame, context: AgentContext
    ) -> pd.DataFrame:
        """Add metadata to the dataset"""
        data["upload_timestamp"] = context.upload_timestamp
        data["uploaded_by"] = context.user_id
        data["account_id"] = context.account_id
        data["organization_id"] = context.organization_id
        data["session_id"] = context.session_id

        return data

    async def _categorize_projects(self, data: pd.DataFrame) -> pd.DataFrame:
        """Categorize projects based on budget and department"""

        def categorize_project(row):
            budget = row.get("budget_amount", 0)
            department = row.get("department", "").lower()

            # Budget-based categorization
            if budget < 50000:
                size_category = "Small"
            elif budget < 500000:
                size_category = "Medium"
            else:
                size_category = "Large"

            # Department-based categorization
            if "it" in department or "technology" in department:
                dept_category = "Technology"
            elif "finance" in department or "accounting" in department:
                dept_category = "Finance"
            elif "hr" in department or "human" in department:
                dept_category = "Human Resources"
            else:
                dept_category = "Operations"

            return f"{size_category} {dept_category}"

        data["project_category"] = data.apply(categorize_project, axis=1)
        return data

    async def _assess_risks(self, data: pd.DataFrame) -> pd.DataFrame:
        """Assess project risks based on various factors"""

        def assess_risk(row):
            budget = row.get("budget_amount", 0)
            department = row.get("department", "").lower()

            risk_score = 0

            # Budget-based risk
            if budget > 1000000:  # High budget = higher risk
                risk_score += 3
            elif budget > 500000:
                risk_score += 2
            elif budget > 100000:
                risk_score += 1

            # Department-based risk
            if "it" in department:
                risk_score += 2  # IT projects often have technical risks
            elif "finance" in department:
                risk_score += 1  # Finance projects have compliance risks

            # Risk level classification
            if risk_score >= 4:
                return "High"
            elif risk_score >= 2:
                return "Medium"
            else:
                return "Low"

        data["risk_level"] = data.apply(assess_risk, axis=1)
        return data

    async def _calculate_priority_scores(self, data: pd.DataFrame) -> pd.DataFrame:
        """Calculate priority scores for projects"""

        def calculate_priority(row):
            budget = row.get("budget_amount", 0)
            risk_level = row.get("risk_level", "Low")

            priority_score = 0

            # Budget-based priority (higher budget = higher priority)
            priority_score += min(budget / 100000, 10)  # Cap at 10 points

            # Risk-based priority (higher risk = higher priority)
            risk_multipliers = {"Low": 1, "Medium": 1.5, "High": 2}
            priority_score *= risk_multipliers.get(risk_level, 1)

            return round(priority_score, 2)

        data["priority_score"] = data.apply(calculate_priority, axis=1)
        return data


class MultiAgentSystem:
    """Orchestrates multiple agents for comprehensive data processing"""

    def __init__(self):
        self.agents = {
            "data_processor": DataProcessingAgent(),
            "validator": ValidationAgent(),
            "enricher": DataEnrichmentAgent(),
        }
        self.logger = logging.getLogger("agent_system")

    async def process_upload(
        self, data: pd.DataFrame, context: AgentContext
    ) -> Dict[str, Any]:
        """Process upload through the entire agent pipeline"""
        self.logger.info(
            f"Starting multi-agent processing for session {context.session_id}"
        )

        results = {
            "session_id": context.session_id,
            "processing_steps": [],
            "final_data": None,
            "overall_quality_score": 0.0,
            "total_processing_time": 0.0,
            "success": False,
        }

        current_data = data
        total_processing_time = 0.0

        try:
            # Step 1: Data Processing
            self.logger.info("Step 1: Data Processing")
            processor_result = await self.agents["data_processor"].process(
                current_data, context
            )
            results["processing_steps"].append(
                {
                    "agent": "data_processor",
                    "success": processor_result.success,
                    "processing_time": processor_result.processing_time,
                    "insights": processor_result.insights,
                    "errors": processor_result.errors,
                    "warnings": processor_result.warnings,
                }
            )

            if not processor_result.success:
                raise Exception(f"Data processing failed: {processor_result.errors}")

            current_data = processor_result.data
            total_processing_time += processor_result.processing_time

            # Step 2: Validation
            self.logger.info("Step 2: Validation")
            validator_result = await self.agents["validator"].process(
                current_data, context
            )
            results["processing_steps"].append(
                {
                    "agent": "validator",
                    "success": validator_result.success,
                    "processing_time": validator_result.processing_time,
                    "insights": validator_result.insights,
                    "errors": validator_result.errors,
                    "warnings": validator_result.warnings,
                }
            )

            if not validator_result.success:
                self.logger.warning(f"Validation failed: {validator_result.errors}")

            total_processing_time += validator_result.processing_time

            # Step 3: Data Enrichment
            self.logger.info("Step 3: Data Enrichment")
            enricher_result = await self.agents["enricher"].process(
                current_data, context
            )
            results["processing_steps"].append(
                {
                    "agent": "enricher",
                    "success": enricher_result.success,
                    "processing_time": enricher_result.processing_time,
                    "insights": enricher_result.insights,
                    "errors": enricher_result.errors,
                    "warnings": enricher_result.warnings,
                }
            )

            if not enricher_result.success:
                raise Exception(f"Data enrichment failed: {enricher_result.errors}")

            current_data = enricher_result.data
            total_processing_time += enricher_result.processing_time

            # Calculate overall quality score
            quality_scores = [step["success"] for step in results["processing_steps"]]
            results["overall_quality_score"] = sum(quality_scores) / len(quality_scores)

            results["final_data"] = current_data
            results["total_processing_time"] = total_processing_time
            results["success"] = True

            self.logger.info(
                f"Multi-agent processing completed successfully in {total_processing_time:.2f}s"
            )

        except Exception as e:
            self.logger.error(f"Multi-agent processing failed: {str(e)}")
            results["success"] = False
            results["error"] = str(e)

        return results
