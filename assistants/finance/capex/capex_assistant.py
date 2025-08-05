"""
CapEx Assistant

Domain-specific assistant for Capital Expenditure proposals using the SynteraIQ engine.
"""

import logging
import re
import time
from typing import Any, Dict, List

from assistants.framework import (
    AssistantField,
    AssistantRequest,
    AssistantResponse,
    AssistantSuggestion,
    AssistantType,
    BaseAssistant,
    FieldType,
)

logger = logging.getLogger(__name__)


class CapExAssistant(BaseAssistant):
    """CapEx Assistant for capital expenditure proposals"""

    def __init__(self):
        super().__init__(AssistantType.CAPEX)

    def define_fields(self) -> List[AssistantField]:
        """Define CapEx-specific fields"""
        return [
            AssistantField(
                name="project_name",
                field_type=FieldType.TEXT,
                required=True,
                description="Name of the capital expenditure project",
            ),
            AssistantField(
                name="estimated_cost",
                field_type=FieldType.CURRENCY,
                required=True,
                description="Estimated project cost in USD",
                validation_rules={"min_value": 1000, "max_value": 100_000_000},
            ),
            AssistantField(
                name="project_type",
                field_type=FieldType.ENUM,
                required=True,
                description="Type of capital expenditure",
                enum_values=[
                    "equipment",
                    "software",
                    "infrastructure",
                    "building",
                    "vehicle",
                    "technology",
                    "other",
                ],
            ),
            AssistantField(
                name="department",
                field_type=FieldType.TEXT,
                required=True,
                description="Department requesting the CapEx",
            ),
            AssistantField(
                name="description",
                field_type=FieldType.TEXT,
                required=True,
                description="Detailed project description",
            ),
            AssistantField(
                name="business_case",
                field_type=FieldType.TEXT,
                description="Business justification for the expenditure",
            ),
            AssistantField(
                name="timeline_months",
                field_type=FieldType.NUMBER,
                description="Project timeline in months",
                validation_rules={"min_value": 1, "max_value": 60},
            ),
            AssistantField(
                name="expected_roi",
                field_type=FieldType.NUMBER,
                description="Expected return on investment as percentage",
            ),
            AssistantField(
                name="priority",
                field_type=FieldType.ENUM,
                description="Project priority level",
                enum_values=["low", "medium", "high", "critical"],
            ),
        ]

    def get_system_prompt(self) -> str:
        """AI system prompt for CapEx analysis"""
        return """You are a CapEx (Capital Expenditure) proposal assistant.

Analyze user input and generate structured suggestions for CapEx proposals. Focus on:
- Extracting project details from user descriptions
- Estimating reasonable costs based on project type and scope
- Suggesting appropriate timelines
- Identifying business benefits and ROI potential
- Classifying project types accurately

Be practical and conservative in cost estimates. Consider industry standards and typical project durations."""

    async def process_request(self, request: AssistantRequest) -> AssistantResponse:
        """Process CapEx request and generate suggestions"""
        start_time = time.time()
        suggestions = {}

        try:
            # Extract suggestions for each field
            suggestions = await self._generate_suggestions(
                request.user_input, request.context
            )

            # Calculate overall confidence
            confidences = [s.confidence for s in suggestions.values()]
            overall_confidence = (
                sum(confidences) / len(confidences) if confidences else 0.0
            )

            processing_time = (time.time() - start_time) * 1000

            return AssistantResponse(
                assistant_type=self.assistant_type,
                suggestions=suggestions,
                overall_confidence=overall_confidence,
                processing_time_ms=processing_time,
                success=True,
            )

        except Exception as e:
            logger.error(f"CapEx assistant error: {e}")
            processing_time = (time.time() - start_time) * 1000

            return AssistantResponse(
                assistant_type=self.assistant_type,
                suggestions={},
                overall_confidence=0.0,
                processing_time_ms=processing_time,
                success=False,
                error_message=str(e),
            )

    async def _generate_suggestions(
        self, user_input: str, context: Dict[str, Any]
    ) -> Dict[str, AssistantSuggestion]:
        """Generate field suggestions using rule-based and AI logic"""
        suggestions = {}

        # Rule-based extraction
        suggestions.update(self._extract_cost(user_input))
        suggestions.update(self._extract_project_type(user_input))
        suggestions.update(self._extract_timeline(user_input))
        suggestions.update(self._extract_department(user_input, context))
        suggestions.update(self._generate_project_name(user_input))
        suggestions.update(self._generate_description(user_input))
        suggestions.update(self._estimate_roi(user_input, suggestions))
        suggestions.update(self._determine_priority(user_input, suggestions))

        return suggestions

    def _extract_cost(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Extract cost information from text"""
        # Patterns for currency detection
        patterns = [
            r"\$\s*([\d,]+(?:\.\d{2})?)"  # $50,000
            r"([\d,]+)\s*(?:dollars?|USD)"  # 50000 dollars
            r"([\d,]+)\s*[kK]"  # 100k
            r"([\d.]+)\s*[mM](?:illion)?"  # 2M or 2.5 million
        ]

        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                amount_str = matches[0]
                try:
                    if "k" in text.lower():
                        amount = float(amount_str.replace(",", "")) * 1000
                    elif "m" in text.lower():
                        amount = float(amount_str.replace(",", "")) * 1000000
                    else:
                        amount = float(amount_str.replace(",", ""))

                    return {
                        "estimated_cost": AssistantSuggestion(
                            field_name="estimated_cost",
                            suggested_value=amount,
                            confidence=0.9,
                            reasoning=f"Extracted cost from user input: {amount_str}",
                        )
                    }
                except ValueError:
                    continue

        return {}

    def _extract_project_type(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Determine project type from text"""
        text_lower = text.lower()

        type_keywords = {
            "software": [
                "software",
                "application",
                "system",
                "platform",
                "tool",
                "license",
            ],
            "equipment": ["equipment", "machinery", "hardware", "device", "machine"],
            "infrastructure": [
                "server",
                "network",
                "cloud",
                "infrastructure",
                "datacenter",
                "data center",
            ],
            "building": [
                "building",
                "facility",
                "office",
                "construction",
                "renovation",
            ],
            "vehicle": ["vehicle", "car", "truck", "fleet", "transportation"],
            "technology": ["technology", "tech", "digital", "automation", "ai", "ml"],
        }

        for project_type, keywords in type_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                return {
                    "project_type": AssistantSuggestion(
                        field_name="project_type",
                        suggested_value=project_type,
                        confidence=0.8,
                        reasoning=f"Identified as {project_type} based on keywords",
                    )
                }

        return {
            "project_type": AssistantSuggestion(
                field_name="project_type",
                suggested_value="other",
                confidence=0.3,
                reasoning="Could not determine specific project type",
            )
        }

    def _extract_timeline(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Extract timeline information"""
        # Look for timeline indicators
        timeline_patterns = [
            r"(\d+)\s*months?",
            r"(\d+)\s*years?",
            r"by\s+(\w+\s+\d{4})",  # by March 2024
        ]

        for pattern in timeline_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                value = matches[0]
                try:
                    if "year" in text.lower():
                        months = int(value) * 12
                    else:
                        months = int(value)

                    return {
                        "timeline_months": AssistantSuggestion(
                            field_name="timeline_months",
                            suggested_value=months,
                            confidence=0.8,
                            reasoning=f"Extracted timeline from user input",
                        )
                    }
                except ValueError:
                    continue

        return {}

    def _extract_department(
        self, text: str, context: Dict[str, Any]
    ) -> Dict[str, AssistantSuggestion]:
        """Extract or infer department"""
        # First check context
        if "department" in context:
            return {
                "department": AssistantSuggestion(
                    field_name="department",
                    suggested_value=context["department"],
                    confidence=1.0,
                    reasoning="Department provided in context",
                )
            }

        # Look for department keywords
        dept_keywords = {
            "IT": ["it", "technology", "software", "server", "network"],
            "HR": ["hr", "human resources", "employee", "staff"],
            "Finance": ["finance", "accounting", "budget"],
            "Operations": ["operations", "manufacturing", "production"],
            "Marketing": ["marketing", "advertising", "promotion"],
            "Sales": ["sales", "customer", "revenue"],
        }

        text_lower = text.lower()
        for dept, keywords in dept_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                return {
                    "department": AssistantSuggestion(
                        field_name="department",
                        suggested_value=dept,
                        confidence=0.7,
                        reasoning=f"Inferred department based on keywords",
                    )
                }

        return {}

    def _generate_project_name(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Generate a project name from the description"""
        # Simple approach: take first sentence or up to 60 chars
        first_sentence = text.split(".")[0].strip()
        if len(first_sentence) > 60:
            project_name = first_sentence[:57] + "..."
        else:
            project_name = first_sentence

        # Clean up the name
        project_name = project_name.replace("\n", " ").strip()

        if project_name:
            return {
                "project_name": AssistantSuggestion(
                    field_name="project_name",
                    suggested_value=project_name,
                    confidence=0.6,
                    reasoning="Generated from user input description",
                )
            }

        return {}

    def _generate_description(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Use the full user input as description"""
        if len(text.strip()) > 10:
            return {
                "description": AssistantSuggestion(
                    field_name="description",
                    suggested_value=text.strip(),
                    confidence=0.9,
                    reasoning="Using user input as project description",
                )
            }

        return {}

    def _estimate_roi(
        self, text: str, suggestions: Dict[str, AssistantSuggestion]
    ) -> Dict[str, AssistantSuggestion]:
        """Estimate ROI based on project type and content"""
        project_type = suggestions.get("project_type")
        if not project_type:
            return {}

        # Default ROI estimates by project type
        roi_estimates = {
            "software": 25,
            "technology": 30,
            "equipment": 15,
            "infrastructure": 20,
            "building": 10,
            "vehicle": 12,
            "other": 15,
        }

        estimated_roi = roi_estimates.get(project_type.suggested_value, 15)

        # Adjust based on keywords that suggest high value
        high_value_keywords = [
            "efficiency",
            "automation",
            "cost reduction",
            "revenue",
            "productivity",
        ]
        if any(keyword in text.lower() for keyword in high_value_keywords):
            estimated_roi += 10

        return {
            "expected_roi": AssistantSuggestion(
                field_name="expected_roi",
                suggested_value=estimated_roi,
                confidence=0.5,
                reasoning=f"Estimated based on {project_type.suggested_value} project type",
            )
        }

    def _determine_priority(
        self, text: str, suggestions: Dict[str, AssistantSuggestion]
    ) -> Dict[str, AssistantSuggestion]:
        """Determine project priority"""
        text_lower = text.lower()

        # High priority indicators
        if any(
            word in text_lower
            for word in ["urgent", "critical", "asap", "immediately", "emergency"]
        ):
            priority = "critical"
            confidence = 0.9
        elif any(word in text_lower for word in ["high priority", "important", "soon"]):
            priority = "high"
            confidence = 0.8
        elif any(
            word in text_lower
            for word in ["low priority", "future", "eventual", "nice to have"]
        ):
            priority = "low"
            confidence = 0.7
        else:
            # Check cost to infer priority
            cost_suggestion = suggestions.get("estimated_cost")
            if cost_suggestion and cost_suggestion.suggested_value > 500000:
                priority = "high"
                confidence = 0.6
            else:
                priority = "medium"
                confidence = 0.5

        return {
            "priority": AssistantSuggestion(
                field_name="priority",
                suggested_value=priority,
                confidence=confidence,
                reasoning=f"Determined priority based on content analysis",
            )
        }

    def validate_suggestion(
        self, field_name: str, value: Any, context: Dict[str, Any]
    ) -> bool:
        """Validate CapEx-specific rules"""
        field = self.get_field(field_name)
        if not field:
            return False

        # Cost validation
        if field_name == "estimated_cost":
            return isinstance(value, (int, float)) and value >= 1000

        # Timeline validation
        if field_name == "timeline_months":
            return isinstance(value, (int, float)) and 1 <= value <= 60

        # Enum validation
        if field.field_type == FieldType.ENUM:
            return value in field.enum_values

        # Text validation
        if field.field_type == FieldType.TEXT:
            return isinstance(value, str) and len(value.strip()) > 0

        return True
