"""
Temporal Workflows

WORKFLOW:

UniversalWorkflow - The ONLY workflow
  - Domain-agnostic orchestrator for ALL entity types
  - Executes steps via dynamic agent resolution
  - All domain-specific logic in agents, NOT workflows

ARCHITECTURE:
  UniversalWorkflow (orchestration)
    └─> Agents (domain logic)
        └─> Services/Helpers (business logic)
            └─> Repositories (data access)

EXAMPLES:
  - CapEx Approval: UniversalWorkflow + BudgetCheckAgent + ApprovalAgent
  - Cross-Utilization: UniversalWorkflow + CrossUtilizationAgent (iterative)
  - Hiring: UniversalWorkflow + ResourceAllocationAgent + ApprovalAgent

DELETED (2025-11-02):
- CapExProposalWorkflow → Use UniversalWorkflow
- ConductorWorkflow → Duplicate of UniversalWorkflow
- CrossUtilizationWorkflow → Use CrossUtilizationAgent instead (domain logic in agent, not workflow)
"""

from .universal_workflow import UniversalWorkflow

__all__ = ["UniversalWorkflow"]
