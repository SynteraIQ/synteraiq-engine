"""
OpEx Assistant

Domain-specific assistant for Operating Expenditure requests using the SynteraIQ engine.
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


class OpExAssistant(BaseAssistant):
    """OpEx Assistant for operating expenditure requests"""

    def __init__(self):
        super().__init__(AssistantType.OPEX)

    def define_fields(self) -> List[AssistantField]:
        """Define OpEx-specific fields"""
        return [
            AssistantField(
                name="expense_name",
                field_type=FieldType.TEXT,
                required=True,
                description="Name of the operating expense",
            ),
            AssistantField(
                name="monthly_cost",
                field_type=FieldType.CURRENCY,
                required=True,
                description="Monthly cost in USD",
                validation_rules={"min_value": 100, "max_value": 1_000_000},
            ),
            AssistantField(
                name="expense_category",
                field_type=FieldType.ENUM,
                required=True,
                description="Category of operating expense",
                enum_values=[
                    "software_subscription",
                    "service_contract",
                    "utilities",
                    "rent",
                    "marketing",
                    "travel",
                    "training",
                    "other",
                ],
            ),
            AssistantField(
                name="department",
                field_type=FieldType.TEXT,
                required=True,
                description="Department requesting the OpEx",
            ),
            AssistantField(
                name="description",
                field_type=FieldType.TEXT,
                required=True,
                description="Detailed description of the expense",
            ),
            AssistantField(
                name="business_justification",
                field_type=FieldType.TEXT,
                description="Business justification for the expense",
            ),
            AssistantField(
                name="contract_duration_months",
                field_type=FieldType.NUMBER,
                description="Contract duration in months",
                validation_rules={"min_value": 1, "max_value": 60},
            ),
            AssistantField(
                name="recurring_frequency",
                field_type=FieldType.ENUM,
                description="How often this expense occurs",
                enum_values=["monthly", "quarterly", "annually", "one_time"],
            ),
            AssistantField(
                name="vendor",
                field_type=FieldType.TEXT,
                description="Vendor or service provider",
            ),
            AssistantField(
                name="urgency",
                field_type=FieldType.ENUM,
                description="Urgency level",
                enum_values=["low", "medium", "high", "critical"],
            ),
        ]

    def get_system_prompt(self) -> str:
        """AI system prompt for OpEx analysis"""
        return """You are an OpEx (Operating Expenditure) assistant.

Analyze user input and generate structured suggestions for OpEx requests. Focus on:
- Extracting recurring expense details from user descriptions
- Identifying subscription services, contracts, and ongoing costs
- Estimating monthly/annual costs
- Categorizing expenses appropriately
- Understanding contract terms and vendor relationships
- Assessing business impact of ongoing expenses

Be practical in cost estimates and consider typical market rates for services."""

    async def process_request(self, request: AssistantRequest) -> AssistantResponse:
        """Process OpEx request and generate suggestions"""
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
            logger.error(f"OpEx assistant error: {e}")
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
        """Generate field suggestions using rule-based logic"""
        suggestions = {}

        # Rule-based extraction
        suggestions.update(self._extract_cost(user_input))
        suggestions.update(self._extract_category(user_input))
        suggestions.update(self._extract_frequency(user_input))
        suggestions.update(self._extract_vendor(user_input))
        suggestions.update(self._extract_department(user_input, context))
        suggestions.update(self._generate_expense_name(user_input))
        suggestions.update(self._generate_description(user_input))
        suggestions.update(self._determine_urgency(user_input))
        suggestions.update(self._extract_contract_duration(user_input))

        return suggestions

    def _extract_cost(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Extract cost information from text"""
        # Look for monthly cost patterns
        monthly_patterns = [
            r"\$\s*([\d,]+(?:\.\d{2})?)\s*(?:per\s+month|monthly|/month)",
            r"([\d,]+)\s*(?:dollars?)?\s*(?:per\s+month|monthly|/month)",
        ]

        for pattern in monthly_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                try:
                    amount = float(matches[0].replace(",", ""))
                    return {
                        "monthly_cost": AssistantSuggestion(
                            field_name="monthly_cost",
                            suggested_value=amount,
                            confidence=0.9,
                            reasoning="Extracted monthly cost from user input",
                        )
                    }
                except ValueError:
                    continue

        # Look for annual costs and convert to monthly
        annual_patterns = [
            r"\$\s*([\d,]+(?:\.\d{2})?)\s*(?:per\s+year|annually|/year)",
            r"([\d,]+)\s*(?:dollars?)?\s*(?:per\s+year|annually|/year)",
        ]

        for pattern in annual_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                try:
                    annual_amount = float(matches[0].replace(",", ""))
                    monthly_amount = annual_amount / 12
                    return {
                        "monthly_cost": AssistantSuggestion(
                            field_name="monthly_cost",
                            suggested_value=monthly_amount,
                            confidence=0.85,
                            reasoning=f"Converted annual cost ${annual_amount:,.2f} to monthly",
                        )
                    }
                except ValueError:
                    continue

        return {}

    def _extract_category(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Determine expense category from text"""
        text_lower = text.lower()

        category_keywords = {
            "software_subscription": [
                "software",
                "saas",
                "subscription",
                "license",
                "platform",
                "tool",
                "app",
            ],
            "service_contract": [
                "service",
                "contract",
                "support",
                "maintenance",
                "consulting",
            ],
            "utilities": [
                "utility",
                "electricity",
                "water",
                "gas",
                "internet",
                "phone",
            ],
            "rent": ["rent", "lease", "office", "facility", "space"],
            "marketing": ["marketing", "advertising", "promotion", "campaign", "ads"],
            "travel": ["travel", "flight", "hotel", "transportation", "trip"],
            "training": [
                "training",
                "education",
                "course",
                "certification",
                "learning",
            ],
        }

        for category, keywords in category_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                return {
                    "expense_category": AssistantSuggestion(
                        field_name="expense_category",
                        suggested_value=category,
                        confidence=0.8,
                        reasoning=f"Identified as {category.replace('_', ' ')} based on keywords",
                    )
                }

        return {
            "expense_category": AssistantSuggestion(
                field_name="expense_category",
                suggested_value="other",
                confidence=0.3,
                reasoning="Could not determine specific expense category",
            )
        }

    def _extract_frequency(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Extract recurring frequency"""
        text_lower = text.lower()

        if any(word in text_lower for word in ["monthly", "per month", "/month"]):
            frequency = "monthly"
            confidence = 0.9
        elif any(
            word in text_lower
            for word in ["quarterly", "per quarter", "every 3 months"]
        ):
            frequency = "quarterly"
            confidence = 0.9
        elif any(
            word in text_lower for word in ["annually", "per year", "/year", "yearly"]
        ):
            frequency = "annually"
            confidence = 0.9
        elif any(word in text_lower for word in ["one time", "one-time", "once"]):
            frequency = "one_time"
            confidence = 0.8
        else:
            frequency = "monthly"  # Default assumption for OpEx
            confidence = 0.4

        return {
            "recurring_frequency": AssistantSuggestion(
                field_name="recurring_frequency",
                suggested_value=frequency,
                confidence=confidence,
                reasoning=f"Determined frequency based on text analysis",
            )
        }

    def _extract_vendor(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Extract vendor/provider information"""
        # Look for common vendor patterns
        vendor_patterns = [
            r"from\s+([A-Z][a-zA-Z\s]+)",
            r"vendor\s+([A-Z][a-zA-Z\s]+)",
            r"provider\s+([A-Z][a-zA-Z\s]+)",
            r"([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)\s+subscription",
        ]

        for pattern in vendor_patterns:
            matches = re.findall(pattern, text)
            if matches:
                vendor = matches[0].strip()
                if len(vendor) > 2:  # Avoid single characters
                    return {
                        "vendor": AssistantSuggestion(
                            field_name="vendor",
                            suggested_value=vendor,
                            confidence=0.7,
                            reasoning="Extracted vendor name from text",
                        )
                    }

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
            "IT": ["it", "technology", "software", "system", "technical"],
            "HR": ["hr", "human resources", "employee", "staff", "training"],
            "Finance": ["finance", "accounting", "budget"],
            "Operations": ["operations", "ops", "facility", "utilities"],
            "Marketing": ["marketing", "advertising", "promotion", "sales"],
            "Legal": ["legal", "compliance", "contract"],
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

    def _generate_expense_name(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Generate expense name from description"""
        # Simple approach: take first sentence or up to 50 chars
        first_sentence = text.split(".")[0].strip()
        if len(first_sentence) > 50:
            expense_name = first_sentence[:47] + "..."
        else:
            expense_name = first_sentence

        expense_name = expense_name.replace("\n", " ").strip()

        if expense_name:
            return {
                "expense_name": AssistantSuggestion(
                    field_name="expense_name",
                    suggested_value=expense_name,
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
                    reasoning="Using user input as expense description",
                )
            }

        return {}

    def _determine_urgency(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Determine expense urgency"""
        text_lower = text.lower()

        if any(
            word in text_lower
            for word in ["urgent", "critical", "asap", "immediately", "emergency"]
        ):
            urgency = "critical"
            confidence = 0.9
        elif any(
            word in text_lower
            for word in ["high priority", "important", "soon", "needed"]
        ):
            urgency = "high"
            confidence = 0.8
        elif any(word in text_lower for word in ["low priority", "future", "eventual"]):
            urgency = "low"
            confidence = 0.7
        else:
            urgency = "medium"
            confidence = 0.5

        return {
            "urgency": AssistantSuggestion(
                field_name="urgency",
                suggested_value=urgency,
                confidence=confidence,
                reasoning="Determined urgency based on content analysis",
            )
        }

    def _extract_contract_duration(self, text: str) -> Dict[str, AssistantSuggestion]:
        """Extract contract duration"""
        duration_patterns = [
            r"(\d+)\s*month\s*contract",
            r"(\d+)\s*year\s*contract",
            r"contract\s+(?:for\s+)?(\d+)\s*months?",
            r"contract\s+(?:for\s+)?(\d+)\s*years?",
        ]

        for pattern in duration_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                try:
                    duration = int(matches[0])
                    if "year" in text.lower():
                        duration *= 12  # Convert to months

                    return {
                        "contract_duration_months": AssistantSuggestion(
                            field_name="contract_duration_months",
                            suggested_value=duration,
                            confidence=0.8,
                            reasoning="Extracted contract duration from text",
                        )
                    }
                except ValueError:
                    continue

        return {}

    def validate_suggestion(
        self, field_name: str, value: Any, context: Dict[str, Any]
    ) -> bool:
        """Validate OpEx-specific rules"""
        field = self.get_field(field_name)
        if not field:
            return False

        # Cost validation
        if field_name == "monthly_cost":
            return isinstance(value, (int, float)) and value >= 100

        # Duration validation
        if field_name == "contract_duration_months":
            return isinstance(value, (int, float)) and 1 <= value <= 60

        # Enum validation
        if field.field_type == FieldType.ENUM:
            return value in field.enum_values

        # Text validation
        if field.field_type == FieldType.TEXT:
            return isinstance(value, str) and len(value.strip()) > 0

        return True
