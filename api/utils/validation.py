"""
Production Validation Service for Auto-Fill System

Comprehensive validation with business rules, data integrity checks,
and intelligent error reporting.
"""

import logging
import re
from typing import Dict, List, Any, Optional, Tuple, Union
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from enum import Enum
import json

from pydantic import BaseModel, ValidationError, validator
from api.entities.capex import ProjectType, RiskLevel

logger = logging.getLogger(__name__)


class ValidationSeverity(Enum):
    """Validation error severity levels"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ValidationResult:
    """Result of validation operation"""
    def __init__(self):
        self.is_valid = True
        self.errors: List[Dict[str, Any]] = []
        self.warnings: List[Dict[str, Any]] = []
        self.suggestions: List[Dict[str, Any]] = []
    
    def add_error(
        self, 
        field: str, 
        message: str, 
        severity: ValidationSeverity = ValidationSeverity.ERROR,
        suggestion: Optional[str] = None
    ):
        """Add validation error"""
        error = {
            "field": field,
            "message": message,
            "severity": severity.value,
            "suggestion": suggestion
        }
        
        if severity in [ValidationSeverity.ERROR, ValidationSeverity.CRITICAL]:
            self.is_valid = False
            self.errors.append(error)
        else:
            self.warnings.append(error)
    
    def add_suggestion(self, field: str, message: str, suggested_value: Any = None):
        """Add improvement suggestion"""
        self.suggestions.append({
            "field": field,
            "message": message,
            "suggested_value": suggested_value
        })
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "suggestions": self.suggestions
        }


class ValidationService:
    """
    Production-ready validation service with business rules and data integrity
    """
    
    def __init__(self):
        # Business validation rules
        self.min_cost_thresholds = {
            "equipment": 1000,
            "software": 500,
            "infrastructure": 5000,
            "building": 10000,
            "vehicle": 5000,
            "technology": 1000,
            "renovation": 2000,
            "other": 500
        }
        
        self.max_cost_thresholds = {
            "equipment": 10_000_000,
            "software": 1_000_000,
            "infrastructure": 50_000_000,
            "building": 100_000_000,
            "vehicle": 500_000,
            "technology": 5_000_000,
            "renovation": 20_000_000,
            "other": 10_000_000
        }
        
        self.timeline_ranges = {
            "equipment": (1, 12),      # 1-12 months
            "software": (1, 18),       # 1-18 months
            "infrastructure": (3, 36), # 3-36 months
            "building": (6, 60),       # 6-60 months
            "vehicle": (1, 6),         # 1-6 months
            "technology": (1, 24),     # 1-24 months
            "renovation": (2, 24),     # 2-24 months
            "other": (1, 36)           # 1-36 months
        }
        
        # Text validation patterns
        self.email_pattern = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
        self.phone_pattern = re.compile(r'^\+?1?-?\.?\s?\(?(\d{3})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})$')
        self.currency_pattern = re.compile(r'^\$?\d{1,3}(,\d{3})*(\.\d{2})?$')
        
        # Common business terms and their corrections
        self.business_term_corrections = {
            "capex": "CapEx",
            "opex": "OpEx",
            "roi": "ROI",
            "npv": "NPV",
            "irr": "IRR",
            "it": "IT",
            "hr": "HR",
            "ai": "AI",
            "ml": "ML",
            "api": "API"
        }
    
    def validate_autofill_suggestion(
        self, 
        field_name: str, 
        suggested_value: Any,
        context: Dict[str, Any] = None
    ) -> ValidationResult:
        """Validate a single auto-fill suggestion"""
        result = ValidationResult()
        context = context or {}
        
        if field_name == "estimated_cost":
            self._validate_cost(suggested_value, context, result)
        elif field_name == "timeline_months":
            self._validate_timeline(suggested_value, context, result)
        elif field_name == "project_type":
            self._validate_project_type(suggested_value, result)
        elif field_name == "department":
            self._validate_department(suggested_value, result)
        elif field_name == "risk_level":
            self._validate_risk_level(suggested_value, result)
        elif field_name == "description":
            self._validate_description(suggested_value, result)
        elif field_name == "business_case":
            self._validate_business_case(suggested_value, result)
        elif field_name == "expected_roi":
            self._validate_roi(suggested_value, context, result)
        else:
            self._validate_generic_field(field_name, suggested_value, result)
        
        return result
    
    def validate_proposal_data(
        self, 
        proposal_data: Dict[str, Any]
    ) -> ValidationResult:
        """Validate complete proposal data"""
        result = ValidationResult()
        
        # Required fields validation
        required_fields = ["project_name", "department", "estimated_cost", "description"]
        for field in required_fields:
            if field not in proposal_data or not proposal_data[field]:
                result.add_error(
                    field, 
                    f"Field '{field}' is required",
                    ValidationSeverity.CRITICAL
                )
        
        # Cross-field validation
        self._validate_cross_field_consistency(proposal_data, result)
        
        # Business rules validation
        self._validate_business_rules(proposal_data, result)
        
        # Data quality checks
        self._validate_data_quality(proposal_data, result)
        
        return result
    
    def _validate_cost(
        self, 
        cost: Any, 
        context: Dict[str, Any], 
        result: ValidationResult
    ):
        """Validate cost field"""
        try:
            if isinstance(cost, str):
                # Try to parse string cost
                cost_str = cost.replace('$', '').replace(',', '')
                cost_value = float(cost_str)
            else:
                cost_value = float(cost)
            
            if cost_value <= 0:
                result.add_error(
                    "estimated_cost",
                    "Cost must be greater than zero",
                    ValidationSeverity.ERROR
                )
                return
            
            # Project type specific validation
            project_type = context.get("project_type", "other")
            if isinstance(project_type, ProjectType):
                project_type = project_type.value
            
            min_threshold = self.min_cost_thresholds.get(project_type, 500)
            max_threshold = self.max_cost_thresholds.get(project_type, 10_000_000)
            
            if cost_value < min_threshold:
                result.add_error(
                    "estimated_cost",
                    f"Cost seems low for {project_type} projects (min: ${min_threshold:,})",
                    ValidationSeverity.WARNING,
                    f"Consider if this includes all necessary costs"
                )
            
            if cost_value > max_threshold:
                result.add_error(
                    "estimated_cost",
                    f"Cost seems high for {project_type} projects (max: ${max_threshold:,})",
                    ValidationSeverity.WARNING,
                    f"Verify cost breakdown and consider splitting into phases"
                )
            
            # Suggest formatting
            if isinstance(cost, str) and not self.currency_pattern.match(cost):
                formatted_cost = f"${cost_value:,.2f}"
                result.add_suggestion(
                    "estimated_cost",
                    "Consider using standard currency format",
                    formatted_cost
                )
                
        except (ValueError, TypeError, InvalidOperation):
            result.add_error(
                "estimated_cost",
                "Invalid cost format. Please use a valid number or currency format",
                ValidationSeverity.ERROR,
                "Example: 50000 or $50,000.00"
            )
    
    def _validate_timeline(
        self, 
        timeline: Any, 
        context: Dict[str, Any], 
        result: ValidationResult
    ):
        """Validate timeline field"""
        try:
            timeline_months = int(timeline)
            
            if timeline_months <= 0:
                result.add_error(
                    "timeline_months",
                    "Timeline must be greater than zero",
                    ValidationSeverity.ERROR
                )
                return
            
            if timeline_months > 120:  # 10 years
                result.add_error(
                    "timeline_months",
                    "Timeline exceeds 10 years - consider breaking into phases",
                    ValidationSeverity.WARNING
                )
            
            # Project type specific validation
            project_type = context.get("project_type", "other")
            if isinstance(project_type, ProjectType):
                project_type = project_type.value
            
            if project_type in self.timeline_ranges:
                min_months, max_months = self.timeline_ranges[project_type]
                
                if timeline_months < min_months:
                    result.add_error(
                        "timeline_months",
                        f"Timeline seems short for {project_type} projects (typical: {min_months}-{max_months} months)",
                        ValidationSeverity.WARNING
                    )
                
                if timeline_months > max_months:
                    result.add_error(
                        "timeline_months",
                        f"Timeline seems long for {project_type} projects (typical: {min_months}-{max_months} months)",
                        ValidationSeverity.WARNING
                    )
            
        except (ValueError, TypeError):
            result.add_error(
                "timeline_months",
                "Invalid timeline format. Please use a whole number of months",
                ValidationSeverity.ERROR,
                "Example: 6 (for 6 months)"
            )
    
    def _validate_project_type(self, project_type: Any, result: ValidationResult):
        """Validate project type field"""
        if isinstance(project_type, str):
            try:
                ProjectType(project_type.lower())
            except ValueError:
                valid_types = [pt.value for pt in ProjectType]
                result.add_error(
                    "project_type",
                    f"Invalid project type. Must be one of: {', '.join(valid_types)}",
                    ValidationSeverity.ERROR
                )
        elif not isinstance(project_type, ProjectType):
            result.add_error(
                "project_type",
                "Project type must be a valid ProjectType enum value",
                ValidationSeverity.ERROR
            )
    
    def _validate_department(self, department: Any, result: ValidationResult):
        """Validate department field"""
        if not isinstance(department, str):
            result.add_error(
                "department",
                "Department must be a text value",
                ValidationSeverity.ERROR
            )
            return
        
        if len(department.strip()) < 2:
            result.add_error(
                "department",
                "Department name too short",
                ValidationSeverity.ERROR
            )
        
        if len(department) > 100:
            result.add_error(
                "department",
                "Department name too long (max 100 characters)",
                ValidationSeverity.ERROR
            )
        
        # Suggest standardized department names
        dept_lower = department.lower()
        standard_depts = {
            "it": "Information Technology",
            "hr": "Human Resources", 
            "finance": "Finance",
            "accounting": "Finance",
            "ops": "Operations",
            "operations": "Operations",
            "marketing": "Marketing",
            "sales": "Sales",
            "facilities": "Facilities"
        }
        
        if dept_lower in standard_depts:
            suggested = standard_depts[dept_lower]
            if suggested != department:
                result.add_suggestion(
                    "department",
                    "Consider using standardized department name",
                    suggested
                )
    
    def _validate_risk_level(self, risk_level: Any, result: ValidationResult):
        """Validate risk level field"""
        if isinstance(risk_level, str):
            try:
                RiskLevel(risk_level.lower())
            except ValueError:
                valid_levels = [rl.value for rl in RiskLevel]
                result.add_error(
                    "risk_level",
                    f"Invalid risk level. Must be one of: {', '.join(valid_levels)}",
                    ValidationSeverity.ERROR
                )
        elif not isinstance(risk_level, RiskLevel):
            result.add_error(
                "risk_level",
                "Risk level must be a valid RiskLevel enum value",
                ValidationSeverity.ERROR
            )
    
    def _validate_description(self, description: Any, result: ValidationResult):
        """Validate description field"""
        if not isinstance(description, str):
            result.add_error(
                "description",
                "Description must be text",
                ValidationSeverity.ERROR
            )
            return
        
        desc_clean = description.strip()
        
        if len(desc_clean) < 10:
            result.add_error(
                "description",
                "Description too short - provide more detail",
                ValidationSeverity.WARNING,
                "Include project purpose, scope, and expected outcomes"
            )
        
        if len(desc_clean) > 2000:
            result.add_error(
                "description",
                "Description too long - consider summarizing",
                ValidationSeverity.WARNING
            )
        
        # Check for business term corrections
        corrected_desc = desc_clean
        corrections_made = []
        
        for incorrect, correct in self.business_term_corrections.items():
            if incorrect in corrected_desc.lower():
                corrected_desc = re.sub(
                    rf'\b{re.escape(incorrect)}\b', 
                    correct, 
                    corrected_desc, 
                    flags=re.IGNORECASE
                )
                corrections_made.append(f"{incorrect} -> {correct}")
        
        if corrections_made:
            result.add_suggestion(
                "description",
                f"Consider business term corrections: {', '.join(corrections_made)}",
                corrected_desc
            )
    
    def _validate_roi(
        self, 
        roi: Any, 
        context: Dict[str, Any], 
        result: ValidationResult
    ):
        """Validate ROI field"""
        try:
            roi_value = float(roi)
            
            if roi_value < 0:
                result.add_error(
                    "expected_roi",
                    "ROI cannot be negative",
                    ValidationSeverity.ERROR
                )
            
            if roi_value > 1000:  # 1000%
                result.add_error(
                    "expected_roi",
                    "ROI seems unrealistically high",
                    ValidationSeverity.WARNING,
                    "Verify ROI calculation and assumptions"
                )
            
            # Context-based ROI validation
            project_type = context.get("project_type", "other")
            if isinstance(project_type, ProjectType):
                project_type = project_type.value
            
            # Typical ROI ranges by project type
            roi_ranges = {
                "software": (15, 200),
                "equipment": (10, 150),
                "infrastructure": (5, 100),
                "technology": (20, 300),
                "building": (3, 50),
                "vehicle": (5, 75),
                "renovation": (8, 120),
                "other": (5, 200)
            }
            
            if project_type in roi_ranges:
                min_roi, max_roi = roi_ranges[project_type]
                if roi_value < min_roi:
                    result.add_error(
                        "expected_roi",
                        f"ROI seems low for {project_type} projects (typical: {min_roi}-{max_roi}%)",
                        ValidationSeverity.INFO
                    )
                elif roi_value > max_roi:
                    result.add_error(
                        "expected_roi",
                        f"ROI seems high for {project_type} projects (typical: {min_roi}-{max_roi}%)",
                        ValidationSeverity.WARNING
                    )
            
        except (ValueError, TypeError):
            result.add_error(
                "expected_roi",
                "Invalid ROI format. Please use a percentage value",
                ValidationSeverity.ERROR,
                "Example: 15 (for 15% ROI)"
            )
    
    def _validate_business_case(self, business_case: Any, result: ValidationResult):
        """Validate business case field"""
        if not isinstance(business_case, str):
            result.add_error(
                "business_case",
                "Business case must be text",
                ValidationSeverity.ERROR
            )
            return
        
        case_clean = business_case.strip()
        
        if len(case_clean) < 50:
            result.add_error(
                "business_case",
                "Business case needs more detail",
                ValidationSeverity.WARNING,
                "Include problem statement, solution, benefits, and justification"
            )
        
        # Check for key components
        key_components = {
            "problem": ["problem", "issue", "challenge", "need"],
            "solution": ["solution", "approach", "method", "resolve"],
            "benefit": ["benefit", "advantage", "value", "improvement", "save"],
            "justification": ["justify", "reason", "because", "due to", "necessary"]
        }
        
        missing_components = []
        case_lower = case_clean.lower()
        
        for component, keywords in key_components.items():
            if not any(keyword in case_lower for keyword in keywords):
                missing_components.append(component)
        
        if missing_components:
            result.add_suggestion(
                "business_case",
                f"Consider adding: {', '.join(missing_components)}",
                "A strong business case includes problem, solution, benefits, and justification"
            )
    
    def _validate_cross_field_consistency(
        self, 
        data: Dict[str, Any], 
        result: ValidationResult
    ):
        """Validate consistency across multiple fields"""
        
        # Cost vs Timeline consistency
        cost = data.get("estimated_cost")
        timeline = data.get("timeline_months")
        
        if cost and timeline:
            try:
                cost_val = float(str(cost).replace('$', '').replace(',', ''))
                timeline_val = int(timeline)
                
                # High cost should generally mean longer timeline
                if cost_val > 1_000_000 and timeline_val < 6:
                    result.add_error(
                        "timeline_months",
                        "Timeline seems short for such a high-cost project",
                        ValidationSeverity.WARNING
                    )
                
                # Very long timeline for low cost might indicate inefficiency
                if cost_val < 50_000 and timeline_val > 24:
                    result.add_error(
                        "timeline_months",
                        "Timeline seems long for this cost level",
                        ValidationSeverity.INFO
                    )
                    
            except (ValueError, TypeError):
                pass
        
        # ROI vs Cost consistency
        roi = data.get("expected_roi")
        if cost and roi:
            try:
                cost_val = float(str(cost).replace('$', '').replace(',', ''))
                roi_val = float(roi)
                
                # Very high ROI with very high cost should be scrutinized
                if cost_val > 5_000_000 and roi_val > 100:
                    result.add_error(
                        "expected_roi",
                        "High ROI with high cost needs careful validation",
                        ValidationSeverity.WARNING
                    )
                    
            except (ValueError, TypeError):
                pass
    
    def _validate_business_rules(
        self, 
        data: Dict[str, Any], 
        result: ValidationResult
    ):
        """Apply organization-specific business rules"""
        
        # Rule: Infrastructure projects > $1M need risk assessment
        project_type = data.get("project_type")
        cost = data.get("estimated_cost")
        risk_assessment = data.get("risk_assessment")
        
        if (project_type == "infrastructure" and cost and 
            float(str(cost).replace('$', '').replace(',', '')) > 1_000_000 and
            not risk_assessment):
            result.add_error(
                "risk_assessment",
                "Infrastructure projects over $1M require risk assessment",
                ValidationSeverity.WARNING
            )
        
        # Rule: Software projects should specify licensing details
        if project_type == "software":
            description = data.get("description", "").lower()
            if "license" not in description and "subscription" not in description:
                result.add_suggestion(
                    "description",
                    "Consider specifying licensing model (perpetual, subscription, etc.)"
                )
    
    def _validate_data_quality(
        self, 
        data: Dict[str, Any], 
        result: ValidationResult
    ):
        """Validate data quality and completeness"""
        
        # Check for placeholder text
        placeholder_patterns = [
            r'lorem ipsum',
            r'placeholder',
            r'tbd',
            r'to be determined',
            r'xxx',
            r'[placeholder]'
        ]
        
        text_fields = ["project_name", "description", "business_case"]
        
        for field in text_fields:
            if field in data and isinstance(data[field], str):
                text_lower = data[field].lower()
                for pattern in placeholder_patterns:
                    if re.search(pattern, text_lower):
                        result.add_error(
                            field,
                            f"Field contains placeholder text: {pattern}",
                            ValidationSeverity.WARNING,
                            "Replace with actual content"
                        )
                        break
        
        # Check for suspicious patterns
        numeric_fields = ["estimated_cost", "timeline_months", "expected_roi"]
        for field in numeric_fields:
            if field in data:
                value_str = str(data[field])
                if re.match(r'^[0-9]+0{3,}$', value_str):  # e.g., 100000, 50000
                    result.add_suggestion(
                        field,
                        "Round numbers might indicate rough estimates",
                        "Consider providing more precise values if available"
                    )
    
    def _validate_generic_field(
        self, 
        field_name: str, 
        value: Any, 
        result: ValidationResult
    ):
        """Generic validation for unknown fields"""
        
        if value is None or (isinstance(value, str) and not value.strip()):
            result.add_error(
                field_name,
                "Field cannot be empty",
                ValidationSeverity.WARNING
            )
        
        # Check string length
        if isinstance(value, str):
            if len(value) > 10000:
                result.add_error(
                    field_name,
                    "Text too long (max 10,000 characters)",
                    ValidationSeverity.ERROR
                )
    
    def suggest_improvements(
        self, 
        data: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Generate improvement suggestions for proposal data"""
        
        suggestions = []
        
        # Completeness suggestions
        optional_fields = [
            ("risk_assessment", "Adding risk assessment strengthens the proposal"),
            ("expected_roi", "Including expected ROI helps justify the investment"),
            ("business_case", "A detailed business case improves approval chances"),
            ("timeline_months", "Specifying timeline helps with planning and approval")
        ]
        
        for field, benefit in optional_fields:
            if field not in data or not data[field]:
                suggestions.append({
                    "type": "completeness",
                    "field": field,
                    "message": benefit,
                    "priority": "medium"
                })
        
        # Quality improvements
        if "description" in data:
            desc = data["description"]
            if isinstance(desc, str) and len(desc.split()) < 20:
                suggestions.append({
                    "type": "quality",
                    "field": "description",
                    "message": "Consider adding more detail about project scope and objectives",
                    "priority": "high"
                })
        
        # Structure improvements
        if "business_case" in data:
            case = data["business_case"]
            if isinstance(case, str) and len(case.split('.')) < 3:
                suggestions.append({
                    "type": "structure",
                    "field": "business_case",
                    "message": "Structure business case with clear sections: problem, solution, benefits",
                    "priority": "medium"
                })
        
        return suggestions


# Global validation service instance
_validation_service: Optional[ValidationService] = None


def get_validation_service() -> ValidationService:
    """Get global validation service instance"""
    global _validation_service
    if _validation_service is None:
        _validation_service = ValidationService()
    return _validation_service