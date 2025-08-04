"""
Description Suggester Agent - Suggests detailed descriptions for finance proposals
"""

from typing import Any, Dict, List

from agents.framework import (
    AgentCapability,
    AgentRequest,
    AgentResponse,
    AgentType,
    BaseAgent,
)


class DescriptionSuggesterAgent(BaseAgent):
    """Agent that suggests comprehensive project descriptions"""

    def __init__(self):
        super().__init__(
            name="description_suggester",
            agent_type=AgentType.DESCRIPTION_GENERATOR,
            description="Suggests detailed, professional project descriptions",
        )

        self.add_capability(
            AgentCapability(
                name="suggest_description",
                description="Suggest comprehensive project description",
                input_schema={
                    "project_name": "string",
                    "project_type": "string",
                    "key_features": "array",
                    "context": "string",
                },
                output_schema={
                    "description": "string",
                    "executive_summary": "string",
                    "key_points": "array",
                },
            )
        )

        self.add_capability(
            AgentCapability(
                name="enhance_description",
                description="Enhance existing description with more details",
                input_schema={
                    "existing_description": "string",
                    "additional_context": "string",
                },
                output_schema={
                    "enhanced_description": "string",
                    "improvements": "array",
                },
            )
        )

    async def _setup(self):
        """Initialize description templates and patterns"""
        self.templates = {
            "it_infrastructure": {
                "intro": "This project involves the implementation of {project_name} to modernize our IT infrastructure.",
                "body": "The initiative will {key_benefits} through {approach}. Key components include {components}.",
                "conclusion": "This investment will position the organization for {outcomes}.",
            },
            "software": {
                "intro": "The {project_name} project aims to deploy enterprise software solutions that will {primary_goal}.",
                "body": "The solution encompasses {features} and will integrate with {integrations}. Implementation will follow {methodology}.",
                "conclusion": "Expected outcomes include {benefits} with measurable ROI through {metrics}.",
            },
            "hardware": {
                "intro": "{project_name} involves the procurement and deployment of {equipment_type} to {purpose}.",
                "body": "The hardware refresh will include {specifications} across {locations}. This upgrade addresses {pain_points}.",
                "conclusion": "The new infrastructure will provide {improvements} and support growth for {timeline}.",
            },
        }

        self.enhancement_phrases = [
            "Additionally, this will enable",
            "Furthermore, the project includes",
            "Key differentiators include",
            "The strategic value lies in",
            "This aligns with organizational goals by",
        ]

    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process description generation request"""
        try:
            if request.task_type == "generate_description":
                return await self._generate_description(request)
            elif request.task_type == "enhance_description":
                return await self._enhance_description(request)
            else:
                return AgentResponse(
                    result=None,
                    confidence=0.0,
                    reasoning=f"Unknown task type: {request.task_type}",
                    error=f"Task type {request.task_type} not supported",
                )
        except Exception as e:
            self.logger.error(f"Error generating description: {str(e)}")
            return AgentResponse(
                result=None, confidence=0.0, reasoning="Processing error", error=str(e)
            )

    async def _generate_description(self, request: AgentRequest) -> AgentResponse:
        """Generate comprehensive project description"""
        params = request.parameters
        project_name = params.get("project_name", "Project")
        project_type = params.get("project_type", "it_infrastructure")
        key_features = params.get("key_features", [])
        context = params.get("context", "")

        # Select appropriate template
        template = self.templates.get(project_type, self.templates["it_infrastructure"])

        # Extract key information from context
        key_benefits = self._extract_benefits(context)
        approach = self._determine_approach(context, project_type)
        outcomes = self._project_outcomes(key_features, project_type)

        # Generate executive summary
        executive_summary = (
            f"{project_name} is a strategic initiative to {approach}. "
            f"This project will deliver {', '.join(key_benefits[:3])} "
            f"through the implementation of {len(key_features)} key components."
        )

        # Generate full description
        description_parts = []

        # Introduction
        intro = template["intro"].format(
            project_name=project_name,
            primary_goal=(
                key_benefits[0] if key_benefits else "improve operational efficiency"
            ),
        )
        description_parts.append(intro)

        # Body
        body = template["body"].format(
            key_benefits=", ".join(key_benefits[:2]),
            approach=approach,
            components=(
                ", ".join(key_features[:3]) if key_features else "modern solutions"
            ),
            features=(
                ", ".join(key_features)
                if key_features
                else "comprehensive capabilities"
            ),
            integrations="existing systems",
            methodology="phased approach",
            specifications="latest technology standards",
            locations="all critical areas",
            pain_points="current limitations",
        )
        description_parts.append(body)

        # Additional details
        if key_features:
            features_detail = f"The solution encompasses the following key features: {', '.join(key_features)}. "
            description_parts.append(features_detail)

        # Conclusion
        conclusion = template["conclusion"].format(
            outcomes=outcomes,
            benefits=", ".join(key_benefits),
            metrics="defined KPIs",
            improvements="significant operational improvements",
            timeline="the next 3-5 years",
        )
        description_parts.append(conclusion)

        full_description = " ".join(description_parts)

        # Extract key points
        key_points = [
            f"Strategic initiative: {project_name}",
            f"Primary objective: {key_benefits[0] if key_benefits else 'Operational improvement'}",
            f"Implementation approach: {approach}",
            f"Expected outcome: {outcomes}",
        ]

        return AgentResponse(
            result={
                "description": full_description,
                "executive_summary": executive_summary,
                "key_points": key_points,
            },
            confidence=0.85,
            reasoning=f"Generated description using {project_type} template with {len(key_features)} features",
        )

    async def _enhance_description(self, request: AgentRequest) -> AgentResponse:
        """Enhance existing description"""
        existing = request.parameters.get("existing_description", "")
        additional_context = request.parameters.get("additional_context", "")

        if not existing:
            return AgentResponse(
                result=None,
                confidence=0.0,
                reasoning="No existing description provided",
                error="Existing description is required for enhancement",
            )

        # Identify areas for improvement
        improvements = []
        enhanced_parts = [existing]

        # Add quantitative details if missing
        if not any(char.isdigit() for char in existing):
            improvements.append("Added quantitative metrics")
            enhanced_parts.append(
                "The project is expected to deliver 20-30% improvement in efficiency."
            )

        # Add strategic alignment if missing
        if "strategic" not in existing.lower() and "align" not in existing.lower():
            improvements.append("Added strategic alignment")
            enhanced_parts.append(
                "This initiative aligns with our digital transformation strategy."
            )

        # Add benefits if not detailed
        if "benefit" not in existing.lower():
            improvements.append("Added benefit details")
            benefits = self._extract_benefits(additional_context)
            if benefits:
                enhanced_parts.append(
                    f"Key benefits include: {', '.join(benefits[:3])}."
                )

        # Add implementation timeline if missing
        if not any(
            word in existing.lower() for word in ["timeline", "schedule", "phase"]
        ):
            improvements.append("Added implementation timeline")
            enhanced_parts.append(
                "Implementation will follow a phased approach over 6-12 months."
            )

        # Combine with enhancement phrases
        enhanced_description = existing
        for i, part in enumerate(enhanced_parts[1:], 1):
            phrase = self.enhancement_phrases[
                min(i - 1, len(self.enhancement_phrases) - 1)
            ]
            enhanced_description += f" {phrase} {part}"

        return AgentResponse(
            result={
                "enhanced_description": enhanced_description,
                "improvements": improvements,
                "additions": len(enhanced_parts) - 1,
            },
            confidence=0.8,
            reasoning=f"Enhanced description with {len(improvements)} improvements",
        )

    def _extract_benefits(self, context: str) -> List[str]:
        """Extract benefits from context"""
        benefits = []
        benefit_keywords = {
            "cost reduction": ["save", "reduce cost", "cut expense", "lower cost"],
            "efficiency improvement": [
                "efficient",
                "streamline",
                "optimize",
                "automate",
            ],
            "revenue growth": ["increase revenue", "grow sales", "expand market"],
            "risk mitigation": ["reduce risk", "compliance", "security", "protect"],
            "innovation enablement": ["innovate", "transform", "modernize", "upgrade"],
        }

        context_lower = context.lower()
        for benefit, keywords in benefit_keywords.items():
            if any(keyword in context_lower for keyword in keywords):
                benefits.append(benefit)

        return (
            benefits
            if benefits
            else [
                "operational excellence",
                "cost optimization",
                "enhanced capabilities",
            ]
        )

    def _determine_approach(self, context: str, project_type: str) -> str:
        """Determine implementation approach"""
        if "phase" in context.lower():
            return "implement a phased rollout strategy"
        elif "pilot" in context.lower():
            return "begin with a pilot program"
        elif "rapid" in context.lower() or "quick" in context.lower():
            return "execute a rapid deployment"
        else:
            return f"deploy best-in-class {project_type} solutions"

    def _project_outcomes(self, features: List[str], project_type: str) -> str:
        """Project expected outcomes"""
        if project_type == "software":
            return "enhanced digital capabilities and user experience"
        elif project_type == "hardware":
            return "improved performance and reliability"
        else:
            return "transformational business outcomes"
