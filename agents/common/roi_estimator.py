"""
ROI Estimator Agent - Calculates Return on Investment for CapEx proposals
"""

from typing import Any, Dict

from agents.framework import (
    AgentCapability,
    AgentRequest,
    AgentResponse,
    AgentType,
    BaseAgent,
)


class ROIEstimatorAgent(BaseAgent):
    """Agent specialized in calculating ROI and payback periods"""

    def __init__(self):
        super().__init__(
            name="roi_estimator",
            agent_type=AgentType.ROI_ESTIMATOR,
            description="Calculates ROI, NPV, and payback period for investments",
        )

        self.add_capability(
            AgentCapability(
                name="calculate_roi",
                description="Calculate return on investment metrics",
                input_schema={
                    "initial_cost": "number",
                    "annual_benefits": "array",
                    "discount_rate": "number",
                },
                output_schema={
                    "roi_percentage": "number",
                    "npv": "number",
                    "payback_period": "number",
                    "irr": "number",
                },
            )
        )

        self.add_capability(
            AgentCapability(
                name="estimate_benefits",
                description="Estimate benefits from context",
                input_schema={"context": "string", "project_type": "string"},
                output_schema={"estimated_benefits": "array", "assumptions": "array"},
            )
        )

    async def _setup(self):
        """Initialize ROI calculation parameters"""
        self.default_discount_rate = 0.08  # 8% default discount rate
        self.benefit_patterns = {
            "cost_savings": ["save", "reduce", "cut", "decrease", "efficiency"],
            "revenue_increase": ["revenue", "income", "sales", "growth", "increase"],
            "productivity": ["productivity", "hours", "time", "faster", "automate"],
        }

    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process ROI calculation request"""
        try:
            if request.task_type == "calculate_roi":
                return await self._calculate_roi(request)
            elif request.task_type == "estimate_benefits":
                return await self._estimate_benefits(request)
            else:
                return AgentResponse(
                    result=None,
                    confidence=0.0,
                    reasoning=f"Unknown task type: {request.task_type}",
                    error=f"Task type {request.task_type} not supported",
                )
        except Exception as e:
            self.logger.error(f"Error processing ROI request: {str(e)}")
            return AgentResponse(
                result=None, confidence=0.0, reasoning="Processing error", error=str(e)
            )

    async def _calculate_roi(self, request: AgentRequest) -> AgentResponse:
        """Calculate ROI metrics"""
        params = request.parameters
        initial_cost = params.get("initial_cost", 0)
        annual_benefits = params.get("annual_benefits", [])
        discount_rate = params.get("discount_rate", self.default_discount_rate)

        if initial_cost <= 0:
            return AgentResponse(
                result=None,
                confidence=0.0,
                reasoning="Invalid initial cost",
                error="Initial cost must be greater than 0",
            )

        # Calculate NPV
        npv = -initial_cost
        for i, benefit in enumerate(annual_benefits):
            npv += benefit / ((1 + discount_rate) ** (i + 1))

        # Calculate simple ROI
        total_benefits = sum(annual_benefits)
        roi_percentage = ((total_benefits - initial_cost) / initial_cost) * 100

        # Calculate payback period
        cumulative = 0
        payback_period = None
        for i, benefit in enumerate(annual_benefits):
            cumulative += benefit
            if cumulative >= initial_cost:
                payback_period = i + 1 - (cumulative - initial_cost) / benefit
                break

        # Estimate IRR (simplified)
        irr = self._estimate_irr(initial_cost, annual_benefits)

        result = {
            "roi_percentage": round(roi_percentage, 2),
            "npv": round(npv, 2),
            "payback_period": round(payback_period, 2) if payback_period else None,
            "irr": round(irr * 100, 2) if irr else None,
            "total_benefits": total_benefits,
            "initial_investment": initial_cost,
        }

        confidence = (
            0.9 if payback_period and payback_period < len(annual_benefits) else 0.7
        )

        return AgentResponse(
            result=result,
            confidence=confidence,
            reasoning=f"ROI calculated with {len(annual_benefits)} years of benefits",
            metadata={"discount_rate": discount_rate},
        )

    async def _estimate_benefits(self, request: AgentRequest) -> AgentResponse:
        """Estimate benefits from context"""
        context = request.context.lower()
        project_type = request.parameters.get("project_type", "general")

        estimated_benefits = []
        assumptions = []

        # Look for benefit indicators in context
        for benefit_type, keywords in self.benefit_patterns.items():
            for keyword in keywords:
                if keyword in context:
                    if benefit_type == "cost_savings":
                        estimated_benefits.append(
                            {
                                "type": "cost_savings",
                                "annual_amount": 50000,  # Default estimate
                                "description": f"Estimated cost savings from {keyword}",
                            }
                        )
                        assumptions.append(
                            f"Assumed 15-20% cost reduction from {keyword}"
                        )
                    elif benefit_type == "revenue_increase":
                        estimated_benefits.append(
                            {
                                "type": "revenue_increase",
                                "annual_amount": 100000,
                                "description": f"Estimated revenue increase from {keyword}",
                            }
                        )
                        assumptions.append(
                            f"Assumed 5-10% revenue growth from {keyword}"
                        )
                    elif benefit_type == "productivity":
                        estimated_benefits.append(
                            {
                                "type": "productivity",
                                "annual_amount": 30000,
                                "description": f"Estimated productivity gains from {keyword}",
                            }
                        )
                        assumptions.append(
                            f"Assumed 10-15% productivity improvement from {keyword}"
                        )
                    break

        # Calculate annual benefits array (5 years)
        annual_amounts = []
        for year in range(5):
            year_total = sum(b["annual_amount"] for b in estimated_benefits)
            # Apply growth rate
            annual_amounts.append(year_total * (1.05**year))

        return AgentResponse(
            result={
                "estimated_benefits": estimated_benefits,
                "annual_amounts": annual_amounts,
                "assumptions": assumptions,
                "total_5_year": sum(annual_amounts),
            },
            confidence=0.6 if estimated_benefits else 0.3,
            reasoning=f"Estimated {len(estimated_benefits)} benefit streams from context",
        )

    def _estimate_irr(self, initial_cost: float, cash_flows: list) -> float:
        """Estimate IRR using simple approximation"""
        # Simplified IRR calculation
        total_return = sum(cash_flows)
        years = len(cash_flows)
        if years > 0 and total_return > initial_cost:
            average_return = total_return / years
            simple_return = average_return / initial_cost
            return simple_return
        return 0.0
