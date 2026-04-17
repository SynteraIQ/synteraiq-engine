"""
Temporal Workflows

WORKFLOW:

DefinitionExecutorWorkflow - Database-Driven Workflow Orchestrator
  - Executes workflow definitions stored in the database
  - Created via React Flow visual builder UI
  - Domain-agnostic: supports Finance, HR, Procurement, etc.
  - Dynamic agent resolution (core, domain, custom agents)
  - Supports 12+ step types (approval, validation, notification, computation, etc.)

ARCHITECTURE:
  DefinitionExecutorWorkflow (orchestration)
    └─> Agent Registry (dynamic resolution)
        └─> Agents (domain logic)
            └─> Services/Helpers (business logic)
                └─> Repositories (data access)

EXAMPLES:
  - CapEx Approval: DefinitionExecutorWorkflow + ApprovalAgent + WorkflowAgent (budget ops)
  - Cross-Utilization: DefinitionExecutorWorkflow + services (CrossUtilizationService) / WorkflowAgent
  - Hiring Process: DefinitionExecutorWorkflow + BackgroundCheckAgent + OfferGeneratorAgent
  - Procurement: DefinitionExecutorWorkflow + VendorVerificationAgent + PriceComparisonAgent

DESIGN PATTERN:
  This is a definition-based (database-driven) workflow pattern, similar to:
  - Zapier/n8n workflow automation
  - Camunda process orchestration
  - Temporal's workflow-as-config pattern

  For complex domain-specific workflows, consider adding code-first workflows
  alongside this definition executor.

DELETED (2025-11-02):
- CapExProposalWorkflow → Merged into DefinitionExecutorWorkflow
- ConductorWorkflow → Duplicate, removed
- CrossUtilizationWorkflow → superseded by DefinitionExecutorWorkflow + CapEx/cross-util services
"""

from .definition_executor_workflow import DefinitionExecutorWorkflow

__all__ = ["DefinitionExecutorWorkflow"]
