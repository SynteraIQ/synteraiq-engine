# Fix Import Issues - Quick Guide

## 🚨 The Problem
Imports inside functions only fail at RUNTIME, not startup!

## ❌ BAD - Runtime Import
```python
async def some_method():
    from core_platform.services.workflow.execution_service import WorkflowExecutionService  # FAILS AT RUNTIME!
    service = WorkflowExecutionService()
```

## ✅ GOOD - Startup Import  
```python
# At top of file
from core_platform.services.workflow.execution_service import WorkflowExecutionService

async def some_method():
    service = WorkflowExecutionService()  # Already imported
```

## 📝 Files to Fix NOW

### 1. approval_service.py (Lines 544-545, 671)
Move these to top:
```python
from core_platform.services.workflow.execution_service import WorkflowExecutionService
from api_gateway.mappers.workflow.workflow import WorkflowMapper
from core_platform.repositories.core.user_role import UserRoleRepository
```

### 2. autofill_service.py (Lines 246, 471-472)
Move these to top:
```python
from llm import create_llm_client, OutputFormat
from llm.client import LLMExecutorRequest
```

### 3. execution_service.py (Lines 534-535, 582, 608, 646)
Move these to top:
```python
from sqlalchemy import select
from core_platform.entities.core.user import User
from datetime import datetime, timezone, timedelta
```

## 🔧 How to Validate

Run this to catch ALL import errors at startup:
```bash
python3 validate_imports.py
```

## 🎯 Rule: ALL imports at file top, NEVER in functions!