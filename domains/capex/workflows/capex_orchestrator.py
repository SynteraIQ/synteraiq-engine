"""
CapEx Orchestrator

Coordinates multiple specialized agents to generate complete CapEx proposals.
Integrates with the existing agent system and provides a unified interface for processing.
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

# Import available agents
from agents.core import AgentRequest, AgentResponse, AgentType, get_orchestrator
from orchestrator.workflow import run_workflow

logger = logging.getLogger(__name__)


async def process_capex_auto_fill(
    files: List[Dict[str, Any]], 
    user_context: str
) -> Dict[str, Any]:
    """
    Process CapEx autofill request using the agent orchestrator system.
    
    Args:
        files: List of uploaded files with metadata
        user_context: User-provided context and description
        
    Returns:
        Dict containing:
        - capex_form: Complete form data
        - overall_confidence: Average confidence score
        - completed_steps: List of processing steps
        - errors: Any errors encountered
        - processing_time: Time taken to process
    """
    start_time = datetime.now()
    completed_steps = []
    errors = []
    
    try:
        logger.info(f"Starting CapEx processing with {len(files)} files and context length {len(user_context)}")
        
        # Combine file content with user context
        combined_context = _prepare_context(files, user_context)
        
        # Check if we have the new agent orchestrator available
        try:
            orchestrator = get_orchestrator()
            if orchestrator and hasattr(orchestrator, '_agents') and len(orchestrator._agents) > 0:
                # Use the new agent system
                result = await _process_with_agents(combined_context, orchestrator, completed_steps)
            else:
                # Fallback to workflow-based processing
                result = await _process_with_workflow(combined_context, completed_steps)
        except Exception as agent_error:
            logger.warning(f"Agent system unavailable, using workflow fallback: {agent_error}")
            result = await _process_with_workflow(combined_context, completed_steps)
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        return {
            "capex_form": result,
            "overall_confidence": _calculate_overall_confidence(result),
            "completed_steps": completed_steps,
            "errors": errors,
            "processing_time": processing_time
        }
        
    except Exception as e:
        logger.error(f"CapEx orchestrator error: {e}")
        errors.append({"error": str(e), "step": "orchestration"})
        
        # Return a basic fallback response
        processing_time = (datetime.now() - start_time).total_seconds()
        return {
            "capex_form": _generate_fallback_response(user_context),
            "overall_confidence": 0.3,
            "completed_steps": ["fallback_generation"],
            "errors": errors,
            "processing_time": processing_time
        }


async def _process_with_agents(
    context: str, 
    orchestrator: Any, 
    completed_steps: List[str]
) -> Dict[str, Any]:
    """Process using the new agent orchestrator system."""
    logger.info("Processing with agent orchestrator system")
    
    result = {}
    
    # Process with different agent types if available
    available_agents = list(orchestrator._agents.keys()) if hasattr(orchestrator, '_agents') else []
    logger.info(f"Available agents: {available_agents}")
    
    for agent_type in available_agents:
        try:
            agent_request = AgentRequest(
                agent_type=agent_type,
                input_data={
                    "user_context_text": context,
                    "files": []
                }
            )
            
            response = await orchestrator.execute_single(agent_request)
            
            if response.success:
                # Map agent outputs to form fields
                if agent_type == AgentType.COST_EXTRACTOR:
                    # Cost estimator returns costs dictionary with estimated_cost
                    costs_data = response.output_data.get("costs", {})
                    if isinstance(costs_data, dict):
                        result["estimated_cost"] = costs_data.get("estimated_cost", "")
                        # Also store the full cost breakdown for detailed display
                        result["cost_breakdown"] = costs_data
                    else:
                        result["estimated_cost"] = response.output_data.get("estimated_cost", "")
                    completed_steps.append("cost_extraction")
                elif agent_type == AgentType.PROPOSAL_NUMBER:
                    result["proposal_number"] = response.output_data.get("proposal_number", "")
                    completed_steps.append("proposal_number_generation")
                elif agent_type == AgentType.ROI_ESTIMATOR:
                    # ROI estimator returns roi_percentage, not just roi
                    result["expected_roi"] = response.output_data.get("roi_percentage", "")
                    completed_steps.append("roi_estimation")
                elif agent_type == AgentType.DESCRIPTION:
                    result["description"] = response.output_data.get("description", "")
                    completed_steps.append("description_generation")
                elif agent_type == AgentType.JUSTIFICATION:
                    result["business_case"] = response.output_data.get("justification", "")
                    completed_steps.append("justification_generation")
                # Add other agent types as they become available
                
        except Exception as e:
            logger.warning(f"Agent {agent_type} failed: {e}")
    
    # Fill in any missing fields with context-based generation
    result = _fill_missing_fields(result, context, completed_steps)
    
    return result


async def _process_with_workflow(
    context: str, 
    completed_steps: List[str]
) -> Dict[str, Any]:
    """Process using the workflow system as fallback."""
    logger.info("Processing with workflow system")
    
    result = {}
    
    try:
        # Use the existing workflow system
        async for step_result in run_workflow(context):
            step_name = step_result.get("step", "unknown")
            step_data = step_result.get("data", {})
            
            if step_name == "proposal_number" and isinstance(step_data, dict):
                result["proposal_number"] = step_data.get("proposal_number", "")
                completed_steps.append("proposal_number_extraction")
                
            elif step_name == "cost_details" and isinstance(step_data, dict):
                result["estimated_cost"] = step_data.get("estimated_cost", "")
                completed_steps.append("cost_extraction")
                
            elif step_name == "roi_estimate" and isinstance(step_data, dict):
                result["expected_roi"] = step_data.get("roi_percentage", "")
                completed_steps.append("roi_estimation")
                
            elif step_name == "description" and isinstance(step_data, dict):
                result["description"] = step_data.get("description", "")
                completed_steps.append("description_generation")
                
            elif step_name == "justification" and isinstance(step_data, dict):
                result["business_case"] = step_data.get("justification", "")
                completed_steps.append("justification_generation")
                
            elif step_name == "summary":
                # Final summary step
                completed_steps.append("summary_generation")
                break
                
    except Exception as e:
        logger.error(f"Workflow processing error: {e}")
        # Fill with basic extracted data
        result = _fill_missing_fields(result, context, completed_steps)
    
    return result


def _prepare_context(files: List[Dict[str, Any]], user_context: str) -> str:
    """Combine file content with user context."""
    combined_parts = [user_context]
    
    if files:
        combined_parts.append("\n\n--- UPLOADED FILES ---")
        for file_data in files:
            filename = file_data.get('filename', 'unknown')
            text_content = file_data.get('text', '')
            
            if text_content and text_content != f"[Binary file: {filename}]":
                combined_parts.append(f"\nFile: {filename}")
                combined_parts.append(text_content)
            else:
                combined_parts.append(f"\nFile: {filename} (binary file, {file_data.get('size', 0)} bytes)")
    
    return "\n".join(combined_parts)


def _fill_missing_fields(
    result: Dict[str, Any], 
    context: str, 
    completed_steps: List[str]
) -> Dict[str, Any]:
    """Fill in any missing form fields with basic extraction."""
    
    # Basic project name extraction
    if "project_name" not in result:
        lines = context.split('\n')
        first_meaningful_line = next(
            (line.strip() for line in lines if len(line.strip()) > 10), 
            "CapEx Project"
        )
        result["project_name"] = first_meaningful_line[:60] + ("..." if len(first_meaningful_line) > 60 else "")
        completed_steps.append("project_name_extraction")
    
    # Basic description
    if "description" not in result:
        result["description"] = context[:500] + ("..." if len(context) > 500 else "")
        completed_steps.append("description_extraction")
    
    # Default values for missing fields
    defaults = {
        "department": "IT",
        "timeline_months": "6",
        "priority": "medium",
        "project_type": "technology",
        "estimated_cost": "50000",
        "expected_roi": "20",
        "business_case": "Investment to improve operational efficiency and productivity"
    }
    
    for field, default_value in defaults.items():
        if field not in result:
            result[field] = default_value
    
    return result


def _calculate_overall_confidence(result: Dict[str, Any]) -> float:
    """Calculate overall confidence score."""
    # Simple confidence calculation based on field completion
    required_fields = [
        "project_name", "estimated_cost", "description", 
        "business_case", "department"
    ]
    
    completed_required = sum(1 for field in required_fields if result.get(field))
    base_confidence = completed_required / len(required_fields)
    
    # Boost confidence based on content quality
    description_length = len(str(result.get("description", "")))
    if description_length > 100:
        base_confidence += 0.1
    if description_length > 300:
        base_confidence += 0.1
        
    return min(base_confidence, 1.0)


def _generate_fallback_response(context: str) -> Dict[str, Any]:
    """Generate a basic fallback response when all processing fails."""
    return {
        "project_name": "CapEx Project Request",
        "estimated_cost": "50000",
        "description": context[:300] + ("..." if len(context) > 300 else ""),
        "business_case": "Capital expenditure request requiring review and approval",
        "department": "General",
        "timeline_months": "6",
        "expected_roi": "15",
        "priority": "medium",
        "project_type": "other"
    }


# Additional utility functions for integration

async def process_single_agent(
    agent_type: str, 
    context: str, 
    additional_data: Dict[str, Any] = None
) -> Dict[str, Any]:
    """
    Process a single agent for testing/debugging purposes.
    """
    try:
        orchestrator = get_orchestrator()
        
        # Map string to enum
        agent_type_map = {
            'cost_extractor': AgentType.COST_EXTRACTOR,
            'proposal_number': AgentType.PROPOSAL_NUMBER,
            'roi_estimator': AgentType.ROI_ESTIMATOR,
        }
        
        if agent_type not in agent_type_map:
            raise ValueError(f"Unknown agent type: {agent_type}")
        
        agent_request = AgentRequest(
            agent_type=agent_type_map[agent_type],
            input_data={
                "user_context_text": context,
                **(additional_data or {})
            }
        )
        
        response = await orchestrator.execute_single(agent_request)
        
        return {
            "success": response.success,
            "output": response.output_data,
            "confidence": response.confidence,
            "processing_time_ms": response.processing_time_ms,
            "error": response.error_message
        }
        
    except Exception as e:
        logger.error(f"Single agent processing failed: {e}")
        return {
            "success": False,
            "output": {},
            "confidence": 0.0,
            "processing_time_ms": 0,
            "error": str(e)
        }


def get_available_agents() -> List[str]:
    """Get list of available agent types."""
    try:
        orchestrator = get_orchestrator()
        if hasattr(orchestrator, '_agents'):
            return [agent_type.value for agent_type in orchestrator._agents.keys()]
        return []
    except Exception:
        return []


def get_orchestrator_status() -> Dict[str, Any]:
    """Get status of the orchestrator system."""
    try:
        orchestrator = get_orchestrator()
        agent_count = len(orchestrator._agents) if hasattr(orchestrator, '_agents') else 0
        
        return {
            "status": "healthy" if agent_count > 0 else "limited",
            "agent_count": agent_count,
            "available_agents": get_available_agents(),
            "workflow_available": True
        }
    except Exception as e:
        return {
            "status": "error",
            "agent_count": 0,
            "available_agents": [],
            "workflow_available": True,
            "error": str(e)
        }