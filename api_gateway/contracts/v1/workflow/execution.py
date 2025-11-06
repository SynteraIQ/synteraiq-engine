"""
Workflow execution contracts for API endpoints.

NOTE: This file previously contained multiple request/response models that are no longer used
after workflow execution router cleanup (Nov 2025).

Removed unused models:
- StartWorkflowRunRequest (start endpoint removed)
- StartWorkflowRunResponse (start endpoint removed)
- ResubmitWorkflowRunRequest (resubmit endpoint removed)
- StepRunResponse (responses now use mappers)
- WorkflowRunResponse (responses now use mappers)
- WorkflowRunDetailResponse (responses now use mappers)
- WorkflowRunListResponse (responses now use mappers)
- WorkflowRunError (unused)
- WorkflowRunStatus (unused enum)

Current workflow execution endpoints use:
- WorkflowRunMapper.to_dict() for workflow run serialization
- StepRunMapper.to_dict() for step run serialization
- Standard pagination helpers for list responses
- Generic action request models in the router itself

If you need to add new contracts, use the mapper pattern instead of Pydantic response models.
"""

# This file is kept for documentation purposes.
# All actual request/response serialization is handled by mappers in:
# - api_gateway/mappers/workflow/workflow_run_mapper.py
# - api_gateway/mappers/workflow/step_run_mapper.py