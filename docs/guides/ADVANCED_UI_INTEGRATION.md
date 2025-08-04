"""
Advanced Agent Router

Enhanced endpoints for sophisticated UI integration with real-time features,
streaming responses, and detailed agent monitoring.
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, AsyncGenerator
from datetime import datetime, timedelta
import json

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

# Import our orchestrator and agents
from orchestrator.capex_orchestrator import (
    process_capex_auto_fill, 
    process_single_agent,
    get_available_agents,
    get_orchestrator_status
)
from agents.base_agent import get_orchestrator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v3/capex", tags=["Advanced CapEx Agents"])


class StreamingRequest(BaseModel):
    """Request model for streaming autofill"""
    user_context: str = Field(..., min_length=10, max_length=10000)
    enable_streaming: bool = True
    agent_selection: Optional[List[str]] = None  # Specific agents to use


class AgentMetrics(BaseModel):
    """Agent performance metrics"""
    agent_name: str
    total_executions: int
    success_rate: float
    avg_processing_time: float
    avg_confidence: float
    last_execution: Optional[datetime]


class SystemMetrics(BaseModel):
    """Overall system metrics"""
    uptime: float
    total_requests: int
    success_rate: float
    avg_response_time: float
    active_agents: int
    memory_usage: float
    cpu_usage: float


# In-memory metrics storage (in production, use Redis or database)
agent_metrics: Dict[str, AgentMetrics] = {}
system_metrics = SystemMetrics(
    uptime=0,
    total_requests=0,
    success_rate=1.0,
    avg_response_time=0,
    active_agents=0,
    memory_usage=0,
    cpu_usage=0
)


@router.post("/stream-autofill")
async def stream_autofill_processing(request: StreamingRequest):
    """
    Stream CapEx autofill processing in real-time.
    
    Provides step-by-step updates as each agent processes the request,
    allowing the UI to show live progress and intermediate results.
    """
    
    async def generate_stream():
        try:
            yield f"data: {json.dumps({'type': 'start', 'message': 'Starting CapEx processing...'})}\n\n"
            
            # Simulate step-by-step processing
            steps = [
                ("initializing", "Initializing agent orchestrator"),
                ("extracting_costs", "Extracting cost information"),
                ("generating_proposal", "Generating proposal number"),
                ("calculating_roi", "Calculating ROI estimates"),
                ("creating_description", "Creating project description"),
                ("building_justification", "Building business justification"),
                ("finalizing", "Finalizing form data")
            ]
            
            accumulated_data = {}
            
            for i, (step_name, step_description) in enumerate(steps):
                await asyncio.sleep(0.5)  # Simulate processing time
                
                # Simulate agent output for this step
                step_data = await simulate_agent_step(step_name, request.user_context)
                accumulated_data.update(step_data)
                
                progress = {
                    'type': 'progress',
                    'step': step_name,
                    'description': step_description,
                    'progress': (i + 1) / len(steps),
                    'data': step_data,
                    'accumulated_data': accumulated_data
                }
                
                yield f"data: {json.dumps(progress)}\n\n"
            
            # Final result
            result = await process_capex_auto_fill([], request.user_context)
            
            final_response = {
                'type': 'complete',
                'success': True,
                'result': result,
                'processing_time': sum(0.5 for _ in steps)
            }
            
            yield f"data: {json.dumps(final_response)}\n\n"
            
        except Exception as e:
            error_response = {
                'type': 'error',
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }
            yield f"data: {json.dumps(error_response)}\n\n"
    
    return EventSourceResponse(generate_stream())


@router.get("/agents/metrics")
async def get_agent_metrics():
    """
    Get detailed performance metrics for all agents.
    
    Provides insights into agent performance, success rates,
    and processing times for optimization.
    """
    try:
        orchestrator = get_orchestrator()
        available_agents = get_available_agents()
        
        metrics = []
        for agent_name in available_agents:
            # Get or create metrics for this agent
            if agent_name not in agent_metrics:
                agent_metrics[agent_name] = AgentMetrics(
                    agent_name=agent_name,
                    total_executions=0,
                    success_rate=1.0,
                    avg_processing_time=100,
                    avg_confidence=0.8,
                    last_execution=None
                )
            
            metrics.append(agent_metrics[agent_name])
        
        return {
            "success": True,
            "metrics": metrics,
            "system_metrics": system_metrics,
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        logger.error(f"Failed to get agent metrics: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/agents/benchmark")
async def benchmark_agents(
    test_context: str = Form(...),
    iterations: int = Form(default=5),
    background_tasks: BackgroundTasks = None
):
    """
    Benchmark all agents with test data to measure performance.
    
    Useful for performance tuning and comparing agent effectiveness.
    """
    try:
        results = {}
        available_agents = get_available_agents()
        
        for agent_name in available_agents:
            agent_results = []
            
            for i in range(iterations):
                start_time = datetime.now()
                
                try:
                    result = await process_single_agent(
                        agent_name, 
                        test_context,
                        {"iteration": i}
                    )
                    
                    processing_time = (datetime.now() - start_time).total_seconds() * 1000
                    
                    agent_results.append({
                        "iteration": i,
                        "success": result["success"],
                        "confidence": result.get("confidence", 0),
                        "processing_time_ms": processing_time,
                        "output_size": len(str(result.get("output", "")))
                    })
                    
                except Exception as e:
                    agent_results.append({
                        "iteration": i,
                        "success": False,
                        "error": str(e),
                        "processing_time_ms": 0,
                        "confidence": 0
                    })
            
            # Calculate aggregate metrics
            successful_runs = [r for r in agent_results if r["success"]]
            
            results[agent_name] = {
                "total_runs": iterations,
                "successful_runs": len(successful_runs),
                "success_rate": len(successful_runs) / iterations,
                "avg_processing_time": sum(r["processing_time_ms"] for r in successful_runs) / len(successful_runs) if successful_runs else 0,
                "avg_confidence": sum(r["confidence"] for r in successful_runs) / len(successful_runs) if successful_runs else 0,
                "detailed_results": agent_results
            }
        
        return {
            "success": True,
            "benchmark_results": results,
            "test_context": test_context,
            "iterations": iterations,
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        logger.error(f"Benchmarking failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/workflow/custom")
async def create_custom_workflow(
    agents: List[str] = Form(...),
    user_context: str = Form(...),
    parallel_execution: bool = Form(default=False)
):
    """
    Execute a custom workflow with specific agents in a defined order.
    
    Allows UI to create custom processing pipelines for specialized use cases.
    """
    try:
        results = {}
        errors = []
        
        if parallel_execution:
            # Execute all agents in parallel
            tasks = []
            for agent_name in agents:
                task = process_single_agent(agent_name, user_context)
                tasks.append((agent_name, task))
            
            for agent_name, task in tasks:
                try:
                    result = await task
                    results[agent_name] = result
                except Exception as e:
                    errors.append({"agent": agent_name, "error": str(e)})
        else:
            # Execute agents sequentially
            accumulated_context = user_context
            
            for agent_name in agents:
                try:
                    result = await process_single_agent(agent_name, accumulated_context)
                    results[agent_name] = result
                    
                    # Add result to context for next agent
                    if result.get("success") and result.get("output"):
                        accumulated_context += f"\n\nPrevious agent ({agent_name}) output: {result['output']}"
                        
                except Exception as e:
                    errors.append({"agent": agent_name, "error": str(e)})
                    break  # Stop sequential execution on error
        
        # Combine results into final form
        combined_form = {}
        overall_confidence = 0
        successful_agents = 0
        
        for agent_name, result in results.items():
            if result.get("success"):
                # Map agent output to form fields
                agent_output = result.get("output", {})
                combined_form.update(map_agent_output_to_form(agent_name, agent_output))
                overall_confidence += result.get("confidence", 0)
                successful_agents += 1
        
        if successful_agents > 0:
            overall_confidence /= successful_agents
        
        return {
            "success": len(errors) == 0,
            "workflow_results": results,
            "combined_form": combined_form,
            "overall_confidence": overall_confidence,
            "execution_order": agents,
            "parallel_execution": parallel_execution,
            "errors": errors,
            "timestamp": datetime.now()
        }
        
    except Exception as e:
        logger.error(f"Custom workflow failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/monitoring/live")
async def live_monitoring():
    """
    Server-Sent Events endpoint for real-time system monitoring.
    
    Provides continuous updates on system health, agent status,
    and performance metrics.
    """
    
    async def generate_monitoring_data():
        while True:
            try:
                # Get current system status
                orchestrator_status = get_orchestrator_status()
                available_agents = get_available_agents()
                
                monitoring_data = {
                    "timestamp": datetime.now().isoformat(),
                    "system_status": orchestrator_status,
                    "agent_count": len(available_agents),
                    "available_agents": available_agents,
                    "system_metrics": {
                        "uptime": (datetime.now() - datetime.now().replace(hour=0, minute=0, second=0)).total_seconds(),
                        "memory_usage": 45.2,  # Mock data
                        "cpu_usage": 23.8,     # Mock data
                        "active_connections": 12
                    }
                }
                
                yield f"data: {json.dumps(monitoring_data)}\n\n"
                await asyncio.sleep(2)  # Update every 2 seconds
                
            except Exception as e:
                error_data = {
                    "error": str(e),
                    "timestamp": datetime.now().isoformat()
                }
                yield f"data: {json.dumps(error_data)}\n\n"
                await asyncio.sleep(5)  # Longer delay on error
    
    return EventSourceResponse(generate_monitoring_data())


@router.post("/agents/{agent_name}/test")
async def test_agent_individually(
    agent_name: str,
    test_input: Dict[str, Any],
    iterations: int = 1
):
    """
    Test an individual agent with specific input data.
    
    Useful for debugging and fine-tuning individual agent performance.
    """
    try:
        if agent_name not in get_available_agents():
            raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' not found")
        
        test_results = []
        
        for i in range(iterations):
            start_time = datetime.now()
            
            try:
                result = await process_single_agent(
                    agent_name,
                    test_input.get("user_context", ""),
                    test_input
                )
                
                processing_time = (datetime.now() - start_time).total_seconds() * 1000
                
                test_results.append({
                    "iteration": i + 1,
                    "success": result.get("success", False),
                    "output": result.get("output"),
                    "confidence": result.get("confidence", 0),
                    "processing_time_ms": processing_time,
                    "error": result.get("error")
                })
                
            except Exception as e:
                test_results.append({
                    "iteration": i + 1,
                    "success": False,
                    "error": str(e),
                    "processing_time_ms": 0,
                    "confidence": 0
                })
        
        # Calculate summary statistics
        successful_tests = [t for t in test_results if t["success"]]
        
        summary = {
            "agent_name": agent_name,
            "total_tests": iterations,
            "successful_tests": len(successful_tests),
            "success_rate": len(successful_tests) / iterations,
            "avg_processing_time": sum(t["processing_time_ms"] for t in successful_tests) / len(successful_tests) if successful_tests else 0,
            "avg_confidence": sum(t["confidence"] for t in successful_tests) / len(successful_tests) if successful_tests else 0
        }
        
        return {
            "success": True,
            "agent_name": agent_name,
            "test_summary": summary,
            "detailed_results": test_results,
            "test_input": test_input,
            "timestamp": datetime.now()
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Agent testing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Helper functions
async def simulate_agent_step(step_name: str, context: str) -> Dict[str, Any]:
    """Simulate agent processing for streaming demo"""
    step_outputs = {
        "extracting_costs": {"estimated_cost": "50000", "confidence": 0.85},
        "generating_proposal": {"proposal_number": "PROP-2024-001", "confidence": 0.90},
        "calculating_roi": {"expected_roi": "25", "confidence": 0.75},
        "creating_description": {"description": context[:200] + "...", "confidence": 0.80},
        "building_justification": {"business_case": "Strategic investment...", "confidence": 0.85}
    }
    
    return step_outputs.get(step_name, {})


def map_agent_output_to_form(agent_name: str, output: Dict[str, Any]) -> Dict[str, Any]:
    """Map agent-specific output to standardized form fields"""
    field_mappings = {
        "cost_extractor": {"cost": "estimated_cost", "cost_estimate": "estimated_cost"},
        "proposal_number": {"proposal_number": "proposal_number"},
        "roi_estimator": {"roi": "expected_roi", "roi_percentage": "expected_roi"},
        "description_agent": {"description": "description", "title": "project_name"},
        "justification_agent": {"justification": "business_case"}
    }
    
    mapping = field_mappings.get(agent_name, {})
    result = {}
    
    for output_key, form_field in mapping.items():
        if output_key in output:
            result[form_field] = output[output_key]
    
    return result