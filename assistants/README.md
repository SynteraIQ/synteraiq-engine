# Assistants Module

## Overview
AI-powered conversational assistants for domain-specific interactions.

## What are Assistants?
Assistants are conversational AI interfaces that:
- Engage in multi-turn dialogue
- Maintain conversation context
- Provide domain expertise
- Guide users through complex processes

## Available Assistants

### CapEx Assistant
Helps with Capital Expenditure processes:
- Creating proposals
- Auto-filling forms
- Budget analysis
- Approval guidance

### OpEx Assistant
Manages Operating Expenditure workflows:
- Expense tracking
- Budget monitoring
- Cost optimization

## Architecture

```
Assistants (Conversational) → Agents (Task Execution) → Services (Business Logic)
```

Assistants orchestrate agents and services to fulfill user requests through natural conversation.

## Usage

```python
from assistants.finance.capex import CapExAssistant

assistant = CapExAssistant()
response = await assistant.chat(
    user_message="I need to create a proposal for new servers",
    conversation_id="123"
)
```

## Key Features
- **Stateful** - Remembers conversation history
- **Contextual** - Understands domain context
- **Guided** - Helps users through workflows
- **Integrated** - Works with agents and services
