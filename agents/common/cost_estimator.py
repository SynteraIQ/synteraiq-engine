"""
Cost Estimator Agent - Extracts and estimates costs from documents
"""

import re
from typing import Any, Dict, List

from agents.framework import (
    AgentCapability,
    AgentRequest,
    AgentResponse,
    AgentType,
    BaseAgent,
)
from agents.registry import register


@register("CostEstimator")
class CostEstimatorAgent(BaseAgent):
    """Agent specialized in extracting and estimating costs"""

    def __init__(self):
        super().__init__(
            name="cost_estimator",
            agent_type=AgentType.INGEST,  # Data extraction from documents
            description="Extracts cost information and provides estimates from documents",
        )

        # Define capabilities
        self.add_capability(
            AgentCapability(
                name="document_cost_extraction",
                description="Extract cost information from documents",
                input_schema={"context": "string", "document_type": "string"},
                output_schema={
                    "costs": "array",
                    "total_estimate": "number",
                    "currency": "string",
                },
            )
        )

        self.add_capability(
            AgentCapability(
                name="cost_breakdown",
                description="Provide detailed cost breakdown",
                input_schema={"total_cost": "number", "categories": "array"},
                output_schema={"breakdown": "object", "assumptions": "array"},
            )
        )

    async def _setup(self):
        """Initialize any required resources"""
        # Load cost patterns, models, etc.
        self.cost_patterns = [
            r"\$[\d,]+\.?\d*",
            r"USD\s*[\d,]+\.?\d*",
            r"(?:cost|price|budget|amount)[\s:]*\$?[\d,]+\.?\d*",
            r"[\d,]+\.?\d*\s*(?:dollars|usd)",
        ]
        self.logger.info("Cost estimator agent initialized")

    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process cost extraction request"""
        try:
            if request.task_type == "document_cost_extraction":
                return await self._extract_costs(request)
            elif request.task_type == "cost_breakdown":
                return await self._breakdown_costs(request)
            else:
                return AgentResponse(
                    result=None,
                    confidence=0.0,
                    reasoning=f"Unknown task type: {request.task_type}",
                    error=f"Task type {request.task_type} not supported",
                )
        except Exception as e:
            self.logger.error(f"Error processing request: {str(e)}")
            return AgentResponse(
                result=None, confidence=0.0, reasoning="Processing error", error=str(e)
            )

    async def _extract_costs(self, request: AgentRequest) -> AgentResponse:
        """Extract costs from document context"""
        context = request.context
        costs_found = []

        # Extract costs using patterns
        for pattern in self.cost_patterns:
            matches = re.findall(pattern, context, re.IGNORECASE)
            for match in matches:
                # Clean and parse the cost
                cost_value = self._parse_cost(match)
                if cost_value > 0:
                    costs_found.append(
                        {"value": cost_value, "raw_text": match, "confidence": 0.9}
                    )

        # Calculate total estimate
        total_estimate = sum(cost["value"] for cost in costs_found)

        # Determine confidence based on number of costs found
        confidence = min(0.95, 0.5 + (len(costs_found) * 0.1))

        result = {
            "costs": costs_found,
            "total_estimate": total_estimate,
            "currency": "USD",
            "cost_count": len(costs_found),
        }

        return AgentResponse(
            result=result,
            confidence=confidence,
            reasoning=f"Extracted {len(costs_found)} cost values from document",
            metadata={"patterns_used": len(self.cost_patterns)},
        )

    async def _breakdown_costs(self, request: AgentRequest) -> AgentResponse:
        """Provide cost breakdown"""
        total_cost = request.parameters.get("total_cost", 0)
        categories = request.parameters.get(
            "categories", ["Hardware", "Software", "Services", "Other"]
        )

        # Simple percentage-based breakdown (in real implementation, this would be more sophisticated)
        breakdown = {
            "Hardware": total_cost * 0.4,
            "Software": total_cost * 0.25,
            "Services": total_cost * 0.25,
            "Other": total_cost * 0.1,
        }

        assumptions = [
            "Hardware typically represents 40% of IT CapEx",
            "Software licenses account for 25% of costs",
            "Implementation services are estimated at 25%",
            "Contingency and other costs at 10%",
        ]

        return AgentResponse(
            result={
                "breakdown": breakdown,
                "assumptions": assumptions,
                "total": total_cost,
            },
            confidence=0.75,
            reasoning="Cost breakdown based on industry averages",
        )

    def _parse_cost(self, cost_string: str) -> float:
        """Parse cost string to float value"""
        # Remove currency symbols and words
        cleaned = re.sub(r"[^\d,.]", "", cost_string)
        # Remove commas
        cleaned = cleaned.replace(",", "")
        try:
            return float(cleaned)
        except ValueError:
            return 0.0
