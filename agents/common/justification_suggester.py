"""
Justification Suggester Agent - Suggests business justifications for finance proposals
"""

from typing import Any, Dict, List

from agents.framework import (
    AgentCapability,
    AgentRequest,
    AgentResponse,
    AgentType,
    BaseAgent,
)


class JustificationSuggesterAgent(BaseAgent):
    """Agent that suggests business justifications"""

    def __init__(self):
        super().__init__(
            name="justification_suggester",
            agent_type=AgentType.JUSTIFICATION_WRITER,
            description="Suggests business justifications for finance proposals",
        )

        self.add_capability(
            AgentCapability(
                name="suggest_justification",
                description="Suggest comprehensive business justification",
                input_schema={
                    "project_name": "string",
                    "business_need": "string",
                    "benefits": "array",
                    "risks": "array",
                    "cost": "number",
                },
                output_schema={
                    "justification": "string",
                    "key_arguments": "array",
                    "risk_mitigation": "string",
                },
            )
        )

        self.add_capability(
            AgentCapability(
                name="analyze_business_case",
                description="Analyze and strengthen business case",
                input_schema={"context": "string", "project_type": "string"},
                output_schema={
                    "business_drivers": "array",
                    "strategic_alignment": "string",
                },
            )
        )

    async def _setup(self):
        """Initialize justification frameworks"""
        self.justification_framework = {
            "business_need": {
                "compliance": "This investment is critical to meet regulatory compliance requirements for {regulation}. "
                "Non-compliance could result in {penalties} and reputational damage.",
                "growth": "To support projected {growth_rate}% business growth, this investment in {area} is essential. "
                "Without it, we risk {consequences}.",
                "efficiency": "Current {process} inefficiencies cost the organization ${cost} annually. "
                "This investment will streamline operations and deliver {savings}.",
                "competitive": "Competitors have already implemented similar {technology}, giving them {advantage}. "
                "This investment is necessary to maintain market position.",
                "risk": "The current {system} poses significant {risk_type} risks. "
                "This investment will mitigate these risks and ensure {outcome}.",
            },
            "benefit_categories": {
                "financial": [
                    "cost savings",
                    "revenue generation",
                    "ROI",
                    "payback period",
                ],
                "operational": ["efficiency", "productivity", "quality", "capacity"],
                "strategic": [
                    "competitive advantage",
                    "market position",
                    "innovation",
                    "growth",
                ],
                "risk": ["compliance", "security", "continuity", "reliability"],
            },
        }

        self.risk_mitigation_strategies = {
            "implementation": "Phased rollout with pilot testing to minimize disruption",
            "technical": "Vendor support and internal expertise development",
            "financial": "Detailed budgeting with contingency planning",
            "organizational": "Change management and comprehensive training programs",
        }

    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process justification writing request"""
        try:
            if request.task_type == "write_justification":
                return await self._write_justification(request)
            elif request.task_type == "analyze_business_case":
                return await self._analyze_business_case(request)
            else:
                return AgentResponse(
                    result=None,
                    confidence=0.0,
                    reasoning=f"Unknown task type: {request.task_type}",
                    error=f"Task type {request.task_type} not supported",
                )
        except Exception as e:
            self.logger.error(f"Error writing justification: {str(e)}")
            return AgentResponse(
                result=None, confidence=0.0, reasoning="Processing error", error=str(e)
            )

    async def _write_justification(self, request: AgentRequest) -> AgentResponse:
        """Write comprehensive business justification"""
        params = request.parameters
        project_name = params.get("project_name", "Project")
        business_need = params.get("business_need", "operational improvement")
        benefits = params.get("benefits", [])
        risks = params.get("risks", [])
        cost = params.get("cost", 0)

        # Determine primary justification type
        justification_type = self._determine_justification_type(business_need)

        # Build justification sections
        sections = []

        # 1. Executive Summary
        exec_summary = (
            f"The {project_name} project requires an investment of ${cost:,.0f} to address {business_need}. "
            f"This strategic investment will deliver {len(benefits)} key benefits with a strong business case."
        )
        sections.append(exec_summary)

        # 2. Business Need
        need_template = self.justification_framework["business_need"].get(
            justification_type,
            self.justification_framework["business_need"]["efficiency"],
        )
        business_need_section = need_template.format(
            regulation="industry standards",
            penalties="significant fines",
            growth_rate="15-20",
            area=project_name,
            consequences="capacity constraints and lost opportunities",
            process="operational",
            cost=f"{cost*0.2:,.0f}",
            savings="30% efficiency improvement",
            technology="solutions",
            advantage="15-20% operational advantage",
            system="infrastructure",
            risk_type="operational and security",
            outcome="business continuity",
        )
        sections.append(business_need_section)

        # 3. Benefits Analysis
        if benefits:
            benefits_section = "Key benefits of this investment include:\n"
            for i, benefit in enumerate(benefits, 1):
                benefit_category = self._categorize_benefit(benefit)
                benefits_section += f"{i}. {benefit} ({benefit_category})\n"
            sections.append(benefits_section)

        # 4. Strategic Alignment
        strategic_section = (
            f"This investment aligns with our strategic objectives by {self._get_strategic_alignment(project_name, benefits)}. "
            f"It supports our digital transformation journey and positions us for future growth."
        )
        sections.append(strategic_section)

        # 5. Risk Analysis and Mitigation
        risk_section = "Risk Mitigation Strategy:\n"
        if risks:
            for risk in risks:
                risk_type = self._categorize_risk(risk)
                mitigation = self.risk_mitigation_strategies.get(
                    risk_type, "Comprehensive risk management approach"
                )
                risk_section += f"• {risk}: {mitigation}\n"
        else:
            risk_section += (
                "• Implementation risks will be managed through proven methodologies\n"
            )
            risk_section += (
                "• Financial risks mitigated through detailed planning and controls\n"
            )
        sections.append(risk_section)

        # 6. Conclusion
        conclusion = (
            f"The {project_name} investment of ${cost:,.0f} represents a strategic opportunity to {business_need}. "
            f"With clear benefits, manageable risks, and strong alignment with organizational goals, "
            f"this project warrants approval and immediate implementation."
        )
        sections.append(conclusion)

        # Combine all sections
        full_justification = "\n\n".join(sections)

        # Extract key arguments
        key_arguments = [
            f"Addresses critical business need: {business_need}",
            f"Delivers {len(benefits)} quantifiable benefits",
            f"Investment of ${cost:,.0f} with strong ROI potential",
            "Aligns with strategic objectives",
            "Risks identified and mitigation planned",
        ]

        return AgentResponse(
            result={
                "justification": full_justification,
                "key_arguments": key_arguments,
                "risk_mitigation": risk_section,
            },
            confidence=0.9,
            reasoning=f"Created comprehensive justification with {len(sections)} sections",
        )

    async def _analyze_business_case(self, request: AgentRequest) -> AgentResponse:
        """Analyze and strengthen business case"""
        context = request.parameters.get("context", "")
        project_type = request.parameters.get("project_type", "general")

        # Extract business drivers
        business_drivers = []
        driver_keywords = {
            "Cost Reduction": ["cost", "expense", "budget", "save"],
            "Revenue Growth": ["revenue", "sales", "income", "profit"],
            "Compliance": ["compliance", "regulation", "audit", "requirement"],
            "Risk Mitigation": ["risk", "security", "protect", "threat"],
            "Efficiency": ["efficiency", "productivity", "streamline", "optimize"],
            "Innovation": ["innovation", "transform", "modernize", "competitive"],
        }

        context_lower = context.lower()
        for driver, keywords in driver_keywords.items():
            if any(keyword in context_lower for keyword in keywords):
                business_drivers.append(driver)

        # Determine strategic alignment
        strategic_alignments = {
            "software": "digital transformation and operational excellence",
            "hardware": "infrastructure modernization and reliability",
            "it_infrastructure": "technology foundation for business growth",
            "general": "organizational efficiency and competitive positioning",
        }

        strategic_alignment = (
            f"This initiative supports {strategic_alignments.get(project_type, strategic_alignments['general'])} "
            f"by addressing {len(business_drivers)} key business drivers."
        )

        return AgentResponse(
            result={
                "business_drivers": business_drivers,
                "strategic_alignment": strategic_alignment,
                "strength_score": len(business_drivers)
                / 6.0,  # Score based on number of drivers
            },
            confidence=0.85,
            reasoning=f"Identified {len(business_drivers)} business drivers from context",
        )

    def _determine_justification_type(self, business_need: str) -> str:
        """Determine primary justification type"""
        need_lower = business_need.lower()
        if any(word in need_lower for word in ["compliance", "regulation", "audit"]):
            return "compliance"
        elif any(word in need_lower for word in ["growth", "expansion", "scale"]):
            return "growth"
        elif any(
            word in need_lower for word in ["efficiency", "optimize", "streamline"]
        ):
            return "efficiency"
        elif any(word in need_lower for word in ["competitive", "market", "advantage"]):
            return "competitive"
        elif any(word in need_lower for word in ["risk", "security", "protect"]):
            return "risk"
        else:
            return "efficiency"

    def _categorize_benefit(self, benefit: str) -> str:
        """Categorize benefit type"""
        benefit_lower = benefit.lower()
        for category, keywords in self.justification_framework[
            "benefit_categories"
        ].items():
            if any(keyword in benefit_lower for keyword in keywords):
                return category
        return "operational"

    def _categorize_risk(self, risk: str) -> str:
        """Categorize risk type"""
        risk_lower = risk.lower()
        if any(word in risk_lower for word in ["implement", "deploy", "rollout"]):
            return "implementation"
        elif any(word in risk_lower for word in ["technical", "system", "integration"]):
            return "technical"
        elif any(word in risk_lower for word in ["cost", "budget", "financial"]):
            return "financial"
        else:
            return "organizational"

    def _get_strategic_alignment(self, project_name: str, benefits: List[str]) -> str:
        """Generate strategic alignment statement"""
        if any("efficiency" in str(b).lower() for b in benefits):
            return "enhancing operational efficiency"
        elif any("revenue" in str(b).lower() for b in benefits):
            return "driving revenue growth"
        elif any("cost" in str(b).lower() for b in benefits):
            return "optimizing cost structure"
        else:
            return "strengthening competitive position"
