# Flow - Workflow Engine

## Overview
Flow is the core workflow orchestration engine for the SynteraIQ platform. It manages long-running business processes, approvals, and complex workflows across all domains (CapEx, OpEx, etc.).

## Architecture

### Temporal Engine
We use Temporal as our primary workflow orchestration engine, providing:
- **Durability**: Workflows survive failures and restarts
- **Scalability**: Handle thousands of concurrent workflows
- **Visibility**: Track workflow state and history
- **Reliability**: Built-in retry and error handling

### Components

#### 1. Go Workers (`temporal/go/`)
High-performance workers for CPU-intensive tasks:
- CapEx approval workflows
- OpEx processing workflows
- Data validation and transformation

#### 2. Python Workers (`temporal/python/`)
Flexible workers for AI/ML and integration tasks:
- AI agent coordination
- External API integrations
- Complex business logic

#### 3. Workflow Definitions (`workflow_definitions/`)
Shared workflow specifications:
- `/capex/` - Capital expenditure workflows
- `/opex/` - Operating expenditure workflows
- `/common/` - Shared workflow components

#### 4. Orchestration Core (`orchestration_core/`)
Core interfaces and models shared across all workflows:
- Workflow interfaces
- Data models
- Common utilities

## Usage

### Starting the Workers

#### Go Worker
```bash
cd flow/temporal/go
go run main.go
```

#### Python Worker
```bash
cd flow/temporal/python
python worker.py
```

### Creating a New Workflow

1. Define workflow in `workflow_definitions/[domain]/`
2. Implement worker logic in appropriate language
3. Register workflow with Temporal
4. Update API to trigger workflow

## Integration with Platform

Flow integrates with:
- **API Layer**: Triggers workflows via API calls
- **Agent Framework**: Coordinates AI agents within workflows
- **Domain Services**: Executes domain-specific business logic
- **Notification Engine**: Sends workflow status updates

## Benefits

1. **Reliability**: Workflows continue even after system failures
2. **Scalability**: Handle enterprise-scale workflow volumes
3. **Flexibility**: Mix Go and Python for optimal performance
4. **Visibility**: Complete audit trail of all workflows
5. **Maintainability**: Clear separation of workflow logic
