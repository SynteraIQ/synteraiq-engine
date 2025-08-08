# Agent Examples

This directory contains example implementations and demonstrations of various agent patterns.

## Files

### approval_examples.py
Various approval agent examples showing different use cases:
- Basic auto-approval
- Manual approval with timeout
- Multi-level approval chains
- Conditional approval based on amount thresholds

### approval_with_strategies.py
Original approval agent implementation using the Strategy pattern:
- AutoApprovalStrategy - Automatic approval based on rules
- ManualApprovalStrategy - Requires human intervention
- HybridApprovalStrategy - Combines auto and manual approaches

This demonstrates how to use the Strategy pattern to make agents more flexible and configurable.

## Current Production Agent

The production approval agent is located at `/flow/agents/approval.py` and includes:
- PENDING state support for manual approvals
- External approval API integration
- Timeout and escalation handling
- Approval state management

## Usage

These examples are for reference and learning. To use approval functionality in production, import from:

```python
from flow.agents.approval import ApprovalAgent
```