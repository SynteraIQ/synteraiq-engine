"""
CapEx Orchestrator - Coordinates CapEx processing workflow using agents
"""

import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List

# Import agents from the new structure
from agents.common import AutofillAgent, CostEstimatorAgent
from agents.common import DescriptionSuggesterAgent as DescriptionAgent
from agents.common import JustificationSuggesterAgent as JustificationAgent
from agents.common import ProposalNumberSuggesterAgent as ProposalNumberAgent
from agents.common import ROIEstimatorAgent
from agents.core import AgentRequest
# Note: Old orchestrator removed - this class should be updated to use new /orchestrator module

logger = logging.getLogger(__name__)


class CapExOrchestrator:
    """
    Orchestrates CapEx processing workflow using specialized agents
    """

    def __init__(self):
        """Initialize the orchestrator with agents"""
        self.agents = {
            "cost_estimator": CostEstimatorAgent(),
            "roi_estimator": ROIEstimatorAgent(),
            "description": DescriptionAgent(),
            "justification": JustificationAgent(),
            "proposal_number": ProposalNumberAgent(),
            "autofill": AutofillAgent(),
        }
        self._initialized = False
        logger.info("CapEx Orchestrator initialized with agents")
    
    async def _ensure_agents_initialized(self):
        """Ensure all agents are initialized"""
        if not self._initialized:
            for agent_name, agent in self.agents.items():
                await agent.initialize()
                logger.info(f"Initialized agent: {agent_name}")
            self._initialized = True

    async def process_autofill(
        self, context: str, project_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Process CapEx autofill request using agent workflow

        Args:
            context: Context information for the request
            project_data: Project data to process

        Returns:
            Dict containing processed form data and metadata
        """
        # Ensure agents are initialized
        await self._ensure_agents_initialized()
        
        start_time = datetime.utcnow()
        results = {}
        errors = []
        completed_steps = []

        try:
            # Step 1: Generate proposal number
            try:
                proposal_request = AgentRequest(
                    context=context,
                    task_type="generate_proposal_number",
                    parameters=project_data,
                )
                proposal_response = await self.agents["proposal_number"].process(
                    proposal_request
                )
                results["proposal_number"] = proposal_response.result
                completed_steps.append("proposal_number_generation")
                logger.info(f"Generated proposal number: {proposal_response.result}")
            except Exception as e:
                errors.append(f"Proposal number generation failed: {str(e)}")
                logger.error(f"Proposal number generation error: {e}")

            # Step 2: Estimate costs
            try:
                cost_request = AgentRequest(
                    context=context,
                    task_type="document_cost_extraction",
                    parameters=project_data,
                )
                cost_response = await self.agents["cost_estimator"].process(
                    cost_request
                )
                results["estimated_cost"] = cost_response.result
                completed_steps.append("cost_estimation")
                logger.info("Estimated costs")
            except Exception as e:
                errors.append(f"Cost estimation failed: {str(e)}")
                logger.error(f"Cost estimation error: {e}")

            # Step 3: Calculate ROI
            try:
                roi_request = AgentRequest(
                    context=context,
                    task_type="calculate_roi",
                    parameters={**project_data, **results},
                )
                roi_response = await self.agents["roi_estimator"].process(roi_request)
                results["roi_analysis"] = roi_response.result
                completed_steps.append("roi_calculation")
                logger.info("Calculated ROI")
            except Exception as e:
                errors.append(f"ROI calculation failed: {str(e)}")
                logger.error(f"ROI calculation error: {e}")

            # Step 4: Generate description
            try:
                desc_request = AgentRequest(
                    context=context,
                    task_type="generate_description",
                    parameters={**project_data, **results},
                )
                desc_response = await self.agents["description"].process(desc_request)
                results["description"] = desc_response.result
                completed_steps.append("description_generation")
                logger.info("Generated description")
            except Exception as e:
                errors.append(f"Description generation failed: {str(e)}")
                logger.error(f"Description generation error: {e}")

            # Step 5: Generate justification
            try:
                just_request = AgentRequest(
                    context=context,
                    task_type="write_justification",
                    parameters={**project_data, **results},
                )
                just_response = await self.agents["justification"].process(just_request)
                results["justification"] = just_response.result
                completed_steps.append("justification_generation")
                logger.info("Generated justification")
            except Exception as e:
                errors.append(f"Justification generation failed: {str(e)}")
                logger.error(f"Justification generation error: {e}")

            # Step 6: Autofill form
            try:
                autofill_request = AgentRequest(
                    context=context,
                    task_type="autofill_capex_form",
                    parameters={**project_data, **results},
                )
                autofill_response = await self.agents["autofill"].process(
                    autofill_request
                )
                results["form_data"] = autofill_response.result
                completed_steps.append("form_autofill")
                logger.info("Completed form autofill")
            except Exception as e:
                errors.append(f"Form autofill failed: {str(e)}")
                logger.error(f"Form autofill error: {e}")

            processing_time = (datetime.utcnow() - start_time).total_seconds()

            return {
                "success": len(errors) == 0,
                "capex_form": results,
                "processing_time": processing_time,
                "overall_confidence": 0.8 if len(errors) == 0 else 0.5,
                "completed_steps": completed_steps,
                "errors": errors,
                "timestamp": datetime.utcnow(),
            }

        except Exception as e:
            logger.error(f"Orchestrator processing error: {e}")
            return {
                "success": False,
                "capex_form": {},
                "processing_time": (datetime.utcnow() - start_time).total_seconds(),
                "overall_confidence": 0.0,
                "completed_steps": completed_steps,
                "errors": [f"Orchestrator error: {str(e)}"],
                "timestamp": datetime.utcnow(),
            }


# Global orchestrator instance
_orchestrator = None


def get_capex_orchestrator() -> CapExOrchestrator:
    """Get the global CapEx orchestrator instance"""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = CapExOrchestrator()
    return _orchestrator


async def process_capex_auto_fill(
    context: str, project_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Main entry point for CapEx autofill processing

    Args:
        context: Context information for the request
        project_data: Project data to process

    Returns:
        Dict containing processed form data and metadata
    """
    orchestrator = get_capex_orchestrator()
    return await orchestrator.process_autofill(context, project_data)
