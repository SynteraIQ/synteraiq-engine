"""
Autofill Agent - Main orchestrating agent that coordinates other agents to autofill CapEx forms
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from agents.framework import (
    AgentCapability,
    AgentRequest,
    AgentResponse,
    AgentType,
    BaseAgent,
)
from agents.registry import register


@register("AutoFill")
class AutofillAgent(BaseAgent):
    """Main agent that orchestrates form autofilling using other specialized agents"""

    def __init__(self):
        super().__init__(
            name="autofill_orchestrator",
            agent_type=AgentType.INGEST,  # Primary role is data extraction/ingestion
            description="Orchestrates multiple agents to autofill CapEx forms",
        )

        self.add_capability(
            AgentCapability(
                name="autofill_capex_form",
                description="Autofill complete CapEx form using multiple agents",
                input_schema={
                    "document_content": "string",
                    "form_fields": "array",
                    "user_context": "string",
                },
                output_schema={
                    "filled_form": "object",
                    "confidence_scores": "object",
                    "processing_steps": "array",
                },
            )
        )

        self.add_capability(
            AgentCapability(
                name="extract_form_data",
                description="Extract data from documents to fill forms",
                input_schema={"documents": "array", "target_fields": "array"},
                output_schema={"extracted_data": "object", "field_mappings": "object"},
            )
        )

    async def _setup(self):
        """Initialize autofill configurations"""
        self.field_agent_mapping = {
            "proposal_number": "proposal_number_generator",
            "project_description": "description_generator",
            "business_justification": "justification_writer",
            "total_cost": "cost_estimator",
            "estimated_cost": "cost_estimator",
            "roi_percentage": "roi_estimator",
            "payback_period": "roi_estimator",
            "cost_breakdown": "cost_estimator",
        }

        self.required_fields = [
            "proposal_number",
            "project_name",
            "project_description",
            "business_justification",
            "total_cost",
            "department",
            "fiscal_year",
        ]

        self.extraction_patterns = {
            "project_name": r"(?:project|initiative|program)[\s:]+([^\n]+)",
            "department": r"(?:department|dept|division)[\s:]+([^\n]+)",
            "fiscal_year": r"(?:fiscal year|fy|year)[\s:]+(\d{4})",
            "budget": r"(?:budget|cost|amount)[\s:]+\$?([\d,]+)",
            "timeline": r"(?:timeline|schedule|duration)[\s:]+([^\n]+)",
        }

    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process autofill request"""
        try:
            if request.task_type == "autofill_capex_form":
                return await self._autofill_capex_form(request)
            elif request.task_type == "extract_form_data":
                return await self._extract_form_data(request)
            else:
                return AgentResponse(
                    result=None,
                    confidence=0.0,
                    reasoning=f"Unknown task type: {request.task_type}",
                    error=f"Task type {request.task_type} not supported",
                )
        except Exception as e:
            self.logger.error(f"Error in autofill processing: {str(e)}")
            return AgentResponse(
                result=None, confidence=0.0, reasoning="Processing error", error=str(e)
            )

    async def _autofill_capex_form(self, request: AgentRequest) -> AgentResponse:
        """Orchestrate form autofilling using multiple agents"""
        params = request.parameters
        document_content = params.get("document_content", "")
        form_fields = params.get("form_fields", self.required_fields)
        user_context = params.get("user_context", "")

        # Combine document content and user context
        full_context = f"{document_content}\n\nUser Context: {user_context}"

        filled_form = {}
        confidence_scores = {}
        processing_steps = []

        # Step 1: Extract basic information
        extracted_data = await self._extract_basic_info(full_context)
        filled_form.update(extracted_data)
        processing_steps.append(
            {
                "step": "basic_extraction",
                "fields_extracted": list(extracted_data.keys()),
                "timestamp": datetime.now().isoformat(),
            }
        )

        # Step 2: Process each field with appropriate agent
        for field in form_fields:
            if field in filled_form:
                # Already extracted
                confidence_scores[field] = 0.85
                continue

            agent_name = self.field_agent_mapping.get(field)
            if not agent_name:
                # No specific agent for this field
                continue

            # Prepare agent request based on field type
            agent_request = self._prepare_agent_request(
                field, full_context, filled_form
            )

            # In a real implementation, this would call the actual agent
            # For now, we'll simulate the response
            field_value, confidence = await self._simulate_agent_response(
                field, agent_request
            )

            if field_value:
                filled_form[field] = field_value
                confidence_scores[field] = confidence
                processing_steps.append(
                    {
                        "step": f"process_{field}",
                        "agent": agent_name,
                        "confidence": confidence,
                        "timestamp": datetime.now().isoformat(),
                    }
                )

        # Step 3: Validate and enhance the form
        validation_result = self._validate_form(filled_form, form_fields)
        processing_steps.append(
            {
                "step": "validation",
                "valid_fields": validation_result["valid_fields"],
                "missing_fields": validation_result["missing_fields"],
                "timestamp": datetime.now().isoformat(),
            }
        )

        # Calculate overall confidence
        overall_confidence = (
            sum(confidence_scores.values()) / len(confidence_scores)
            if confidence_scores
            else 0.5
        )

        return AgentResponse(
            result={
                "filled_form": filled_form,
                "confidence_scores": confidence_scores,
                "processing_steps": processing_steps,
                "validation": validation_result,
            },
            confidence=overall_confidence,
            reasoning=f"Autofilled {len(filled_form)} fields with {overall_confidence:.2%} confidence",
            metadata={
                "total_fields": len(form_fields),
                "filled_fields": len(filled_form),
                "agents_used": len(
                    set(
                        step.get("agent", "")
                        for step in processing_steps
                        if "agent" in step
                    )
                ),
            },
        )

    async def _extract_form_data(self, request: AgentRequest) -> AgentResponse:
        """Extract data from documents to fill forms"""
        documents = request.parameters.get("documents", [])
        target_fields = request.parameters.get("target_fields", [])

        extracted_data = {}
        field_mappings = {}

        # Process each document
        for doc in documents:
            doc_content = doc.get("content", "")
            doc_type = doc.get("type", "general")

            # Extract data for each target field
            for field in target_fields:
                if field in extracted_data:
                    continue

                # Try extraction patterns
                pattern = self.extraction_patterns.get(field)
                if pattern:
                    import re

                    match = re.search(pattern, doc_content, re.IGNORECASE)
                    if match:
                        extracted_data[field] = match.group(1).strip()
                        field_mappings[field] = {
                            "source": doc.get("name", "document"),
                            "method": "pattern_matching",
                            "confidence": 0.8,
                        }

        # Fill in any missing required fields with defaults
        for field in target_fields:
            if field not in extracted_data:
                default_value = self._get_default_value(field)
                if default_value:
                    extracted_data[field] = default_value
                    field_mappings[field] = {
                        "source": "default",
                        "method": "fallback",
                        "confidence": 0.5,
                    }

        return AgentResponse(
            result={"extracted_data": extracted_data, "field_mappings": field_mappings},
            confidence=0.75,
            reasoning=f"Extracted {len(extracted_data)} fields from {len(documents)} documents",
        )

    async def _extract_basic_info(self, context: str) -> Dict[str, Any]:
        """Extract basic information from context"""
        import re

        extracted = {}

        # Extract project name
        project_match = re.search(
            r"(?:project|initiative|program)[\s:]+([^\n]+)", context, re.IGNORECASE
        )
        if project_match:
            extracted["project_name"] = project_match.group(1).strip()

        # Extract department
        dept_match = re.search(
            r"(?:department|dept|division)[\s:]+([^\n]+)", context, re.IGNORECASE
        )
        if dept_match:
            extracted["department"] = dept_match.group(1).strip()

        # Extract fiscal year
        year_match = re.search(
            r"(?:fiscal year|fy|year)[\s:]+(\d{4})", context, re.IGNORECASE
        )
        if year_match:
            extracted["fiscal_year"] = year_match.group(1)
        else:
            extracted["fiscal_year"] = str(datetime.now().year)

        # Extract priority
        priority_match = re.search(
            r"(?:priority|importance)[\s:]+(\w+)", context, re.IGNORECASE
        )
        if priority_match:
            extracted["priority"] = priority_match.group(1).strip()

        return extracted

    def _prepare_agent_request(
        self, field: str, context: str, current_form: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Prepare request for specific agent based on field"""
        if field == "proposal_number":
            return {
                "task_type": "generate_proposal_number",
                "parameters": {
                    "department": current_form.get("department", "general"),
                    "project_type": self._determine_project_type(context),
                    "fiscal_year": current_form.get(
                        "fiscal_year", str(datetime.now().year)
                    ),
                },
            }
        elif field == "project_description":
            return {
                "task_type": "generate_description",
                "parameters": {
                    "project_name": current_form.get("project_name", "Project"),
                    "project_type": self._determine_project_type(context),
                    "context": context,
                },
            }
        elif field == "business_justification":
            return {
                "task_type": "write_justification",
                "parameters": {
                    "project_name": current_form.get("project_name", "Project"),
                    "business_need": self._extract_business_need(context),
                    "cost": current_form.get("total_cost", 100000),
                },
            }
        elif field in ["total_cost", "estimated_cost"]:
            return {
                "task_type": "document_cost_extraction",
                "parameters": {"context": context, "document_type": "capex_proposal"},
            }
        elif field in ["roi_percentage", "payback_period"]:
            return {
                "task_type": "calculate_roi",
                "parameters": {
                    "initial_cost": current_form.get("total_cost", 100000),
                    "context": context,
                },
            }
        else:
            return {
                "task_type": "extract",
                "parameters": {"field": field, "context": context},
            }

    async def _simulate_agent_response(
        self, field: str, agent_request: Dict[str, Any]
    ) -> tuple:
        """Simulate agent response (in production, this would call actual agents)"""
        # This is a placeholder - in production, this would actually call the agent
        simulated_responses = {
            "proposal_number": ("IT-SW-24-0001", 0.95),
            "project_description": (
                "Implementation of enterprise resource planning system to streamline operations",
                0.85,
            ),
            "business_justification": (
                "This investment will reduce operational costs by 25% and improve efficiency",
                0.9,
            ),
            "total_cost": (250000, 0.8),
            "estimated_cost": (250000, 0.8),
            "roi_percentage": (35.5, 0.75),
            "payback_period": (2.8, 0.75),
        }

        return simulated_responses.get(field, (None, 0.0))

    def _validate_form(
        self, filled_form: Dict[str, Any], required_fields: List[str]
    ) -> Dict[str, Any]:
        """Validate the filled form"""
        valid_fields = []
        missing_fields = []
        warnings = []

        for field in required_fields:
            if field in filled_form and filled_form[field]:
                valid_fields.append(field)
            else:
                missing_fields.append(field)

        # Additional validation logic
        if "total_cost" in filled_form and filled_form.get("total_cost", 0) > 1000000:
            warnings.append(
                "High value proposal - additional approvals may be required"
            )

        if (
            "roi_percentage" in filled_form
            and filled_form.get("roi_percentage", 0) < 10
        ):
            warnings.append("Low ROI - consider strengthening business justification")

        return {
            "is_valid": len(missing_fields) == 0,
            "valid_fields": valid_fields,
            "missing_fields": missing_fields,
            "warnings": warnings,
            "completeness": (
                len(valid_fields) / len(required_fields) if required_fields else 0
            ),
        }

    def _determine_project_type(self, context: str) -> str:
        """Determine project type from context"""
        context_lower = context.lower()
        if "software" in context_lower:
            return "software"
        elif "hardware" in context_lower:
            return "hardware"
        elif "infrastructure" in context_lower:
            return "infrastructure"
        else:
            return "general"

    def _extract_business_need(self, context: str) -> str:
        """Extract business need from context"""
        import re

        need_match = re.search(
            r"(?:need|require|must have)[\s:]+([^\.]+)", context, re.IGNORECASE
        )
        if need_match:
            return need_match.group(1).strip()
        return "operational improvement"

    def _get_default_value(self, field: str) -> Any:
        """Get default value for a field"""
        defaults = {
            "fiscal_year": str(datetime.now().year),
            "priority": "Medium",
            "status": "Draft",
            "department": "General",
        }
        return defaults.get(field)
