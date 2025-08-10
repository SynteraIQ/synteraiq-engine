"""
Repository layer for workflow persistence.

This module provides database operations for WorkflowRun and StepRun entities.
"""
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
import json

from core_platform.entities.core.workflow_types import (
    WorkflowRun as WorkflowRunEntity, 
    StepRun as StepRunEntity,
    Workflow as WorkflowEntity,
    WorkflowTemplate as WorkflowTemplateEntity,
    StepRule as StepRuleEntity
)


class WorkflowRunRepository:
    """Repository for WorkflowRun database operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, data: Dict[str, Any]) -> str:
        """
        Create a new WorkflowRun in the database.
        
        Args:
            data: Dictionary containing WorkflowRun data
            
        Returns:
            The created WorkflowRun ID
        """
        # Convert string UUIDs to UUID objects if needed
        if isinstance(data.get('workflow_id'), str):
            data['workflow_id'] = UUID(data['workflow_id']) if data.get('workflow_id') else None
        if isinstance(data.get('template_id'), str):
            data['template_id'] = UUID(data['template_id']) if data.get('template_id') else None
        if isinstance(data.get('account_id'), str):
            data['account_id'] = UUID(data['account_id']) if data.get('account_id') else None
        if isinstance(data.get('created_by'), str):
            data['created_by'] = UUID(data['created_by']) if data.get('created_by') else None
        if isinstance(data.get('target_entity_id'), str):
            data['target_entity_id'] = UUID(data['target_entity_id'])
        
        # Ensure context is JSON-serializable
        if 'context' in data and not isinstance(data['context'], str):
            data['context'] = json.dumps(data['context'])
        
        # Create entity
        workflow_run = WorkflowRunEntity(**data)
        
        self.session.add(workflow_run)
        await self.session.commit()
        await self.session.refresh(workflow_run)
        
        return str(workflow_run.id)
    
    async def update_status(
        self,
        workflow_run_id: str,
        status: str,
        completed_at: Optional[str] = None,
        error: Optional[str] = None,
        outputs: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Update WorkflowRun status and completion data.
        
        Args:
            workflow_run_id: The workflow run ID to update
            status: New status
            completed_at: Completion timestamp (ISO format)
            error: Error message if failed
            outputs: Output data to store
        """
        values = {
            'status': status
        }
        
        if completed_at:
            values['completed_at'] = datetime.fromisoformat(completed_at)
        
        if error:
            values['error_message'] = error
            
        if outputs is not None:
            values['outputs'] = json.dumps(outputs) if not isinstance(outputs, str) else outputs
        
        stmt = (
            update(WorkflowRunEntity)
            .where(WorkflowRunEntity.id == UUID(workflow_run_id))
            .values(**values)
        )
        
        await self.session.execute(stmt)
        await self.session.commit()
    
    async def get_by_id(
        self,
        workflow_run_id: str,
        include_steps: bool = False
    ) -> Optional[WorkflowRunEntity]:
        """
        Get a WorkflowRun by ID.
        
        Args:
            workflow_run_id: The workflow run ID
            include_steps: Whether to include step runs
            
        Returns:
            WorkflowRunEntity or None
        """
        query = select(WorkflowRunEntity).where(
            WorkflowRunEntity.id == UUID(workflow_run_id)
        )
        
        if include_steps:
            query = query.options(selectinload(WorkflowRunEntity.step_runs))
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def list_by_workflow(
        self,
        workflow_id: str,
        limit: int = 10
    ) -> List[WorkflowRunEntity]:
        """
        List WorkflowRuns for a specific workflow.
        
        Args:
            workflow_id: The workflow ID
            limit: Maximum number of results
            
        Returns:
            List of WorkflowRunEntity
        """
        query = (
            select(WorkflowRunEntity)
            .where(WorkflowRunEntity.workflow_id == UUID(workflow_id))
            .order_by(WorkflowRunEntity.started_at.desc())
            .limit(limit)
        )
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def count_resubmissions(self, original_run_id: UUID) -> int:
        """
        Count the number of resubmissions for a workflow run.
        
        Args:
            original_run_id: The original workflow run ID
            
        Returns:
            Number of resubmissions
        """
        from sqlalchemy import func
        
        query = select(func.count(WorkflowRunEntity.id)).where(
            WorkflowRunEntity.resubmitted_from == original_run_id
        )
        
        result = await self.session.execute(query)
        return result.scalar() or 0
    
    async def get_active_runs_for_target(
        self,
        target_entity_type: str,
        target_entity_id: UUID
    ) -> List[WorkflowRunEntity]:
        """
        Get active workflow runs for a target entity.
        
        Args:
            target_entity_type: Type of the target entity
            target_entity_id: ID of the target entity
            
        Returns:
            List of active WorkflowRunEntity
        """
        query = (
            select(WorkflowRunEntity)
            .where(
                (WorkflowRunEntity.target_entity_type == target_entity_type) &
                (WorkflowRunEntity.target_entity_id == target_entity_id) &
                (WorkflowRunEntity.status.in_(["pending", "running"]))
            )
        )
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def get_with_steps(self, workflow_run_id: UUID) -> Optional[WorkflowRunEntity]:
        """
        Get a WorkflowRun with all its step runs.
        
        Args:
            workflow_run_id: The workflow run ID
            
        Returns:
            WorkflowRunEntity with step_runs loaded or None
        """
        query = (
            select(WorkflowRunEntity)
            .options(selectinload(WorkflowRunEntity.step_runs))
            .where(WorkflowRunEntity.id == workflow_run_id)
        )
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()


class StepRunRepository:
    """Repository for StepRun database operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, data: Dict[str, Any]) -> str:
        """
        Create a new StepRun in the database.
        
        Args:
            data: Dictionary containing StepRun data
            
        Returns:
            The created StepRun ID
        """
        # Convert string UUIDs to UUID objects if needed
        if isinstance(data.get('workflow_run_id'), str):
            data['workflow_run_id'] = UUID(data['workflow_run_id'])
        if isinstance(data.get('assigned_to'), str) and len(data.get('assigned_to', '')) == 36:
            try:
                data['assigned_to'] = UUID(data['assigned_to'])
            except:
                data['assigned_to'] = None
        
        # Ensure inputs/outputs are JSON-serializable
        if 'inputs' in data and not isinstance(data['inputs'], str):
            data['inputs'] = json.dumps(data['inputs'])
        if 'outputs' in data and not isinstance(data['outputs'], str):
            data['outputs'] = json.dumps(data['outputs'])
        
        # Create entity
        step_run = StepRunEntity(**data)
        
        self.session.add(step_run)
        await self.session.commit()
        await self.session.refresh(step_run)
        
        return str(step_run.id)
    
    async def update_status(
        self,
        step_run_id: str,
        status: str,
        outputs: Optional[Dict[str, Any]] = None,
        completed_at: Optional[str] = None,
        error: Optional[str] = None
    ) -> None:
        """
        Update StepRun status and completion data.
        
        Args:
            step_run_id: The step run ID to update
            status: New status
            outputs: Output data from step execution
            completed_at: Completion timestamp (ISO format)
            error: Error message if failed
        """
        values = {
            'status': status
        }
        
        if completed_at:
            values['completed_at'] = datetime.fromisoformat(completed_at)
        
        if error:
            values['error_message'] = error
            
        if outputs is not None:
            values['outputs'] = json.dumps(outputs) if not isinstance(outputs, str) else outputs
        
        stmt = (
            update(StepRunEntity)
            .where(StepRunEntity.id == UUID(step_run_id))
            .values(**values)
        )
        
        await self.session.execute(stmt)
        await self.session.commit()
    
    async def get_by_id(self, step_run_id: str) -> Optional[StepRunEntity]:
        """
        Get a StepRun by ID.
        
        Args:
            step_run_id: The step run ID
            
        Returns:
            StepRunEntity or None
        """
        query = select(StepRunEntity).where(
            StepRunEntity.id == UUID(step_run_id)
        )
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def list_by_workflow_run(
        self,
        workflow_run_id: str
    ) -> List[StepRunEntity]:
        """
        List all StepRuns for a workflow run.
        
        Args:
            workflow_run_id: The workflow run ID
            
        Returns:
            List of StepRunEntity ordered by started_at
        """
        query = (
            select(StepRunEntity)
            .where(StepRunEntity.workflow_run_id == UUID(workflow_run_id))
            .order_by(StepRunEntity.started_at)
        )
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def bulk_create(self, step_runs: List[Dict[str, Any]]) -> List[str]:
        """
        Create multiple StepRuns in a single transaction.
        
        Args:
            step_runs: List of step run data dictionaries
            
        Returns:
            List of created StepRun IDs
        """
        entities = []
        for data in step_runs:
            # Convert UUIDs
            if isinstance(data.get('workflow_run_id'), str):
                data['workflow_run_id'] = UUID(data['workflow_run_id'])
            if isinstance(data.get('assigned_to'), str) and len(data.get('assigned_to', '')) == 36:
                try:
                    data['assigned_to'] = UUID(data['assigned_to'])
                except:
                    data['assigned_to'] = None
            
            # Convert JSON fields
            if 'inputs' in data and not isinstance(data['inputs'], str):
                data['inputs'] = json.dumps(data['inputs'])
            if 'outputs' in data and not isinstance(data['outputs'], str):
                data['outputs'] = json.dumps(data['outputs'])
            
            entities.append(StepRunEntity(**data))
        
        self.session.add_all(entities)
        await self.session.commit()
        
        # Refresh all entities to get their IDs
        for entity in entities:
            await self.session.refresh(entity)
        
        return [str(entity.id) for entity in entities]
    
    async def get_pending_steps(self, workflow_run_id: UUID) -> List[StepRunEntity]:
        """Get pending steps for a workflow run."""
        query = (
            select(StepRunEntity)
            .where(
                (StepRunEntity.workflow_run_id == workflow_run_id) &
                (StepRunEntity.status == "pending")
            )
            .order_by(StepRunEntity.created_at)
        )
        
        result = await self.session.execute(query)
        return result.scalars().all()
    
    async def get_by_workflow_and_step(
        self,
        workflow_run_id: UUID,
        step_id: str
    ) -> Optional[StepRunEntity]:
        """Get a specific step run by workflow run ID and step ID."""
        query = select(StepRunEntity).where(
            (StepRunEntity.workflow_run_id == workflow_run_id) &
            (StepRunEntity.step_id == step_id)
        )
        
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def add_approval(self, step_run_id: UUID, approver_id: str) -> StepRunEntity:
        """Add an approval to a step run."""
        step_run = await self.get_by_id(str(step_run_id))
        if step_run:
            # Add approver to approved_by list (implementation depends on entity structure)
            step_run.approved_by = step_run.approved_by or []
            step_run.approved_by.append(approver_id)
            await self.session.commit()
            await self.session.refresh(step_run)
        return step_run


class WorkflowRepository:
    """Repository for Workflow entity operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, workflow: WorkflowEntity) -> WorkflowEntity:
        """Create a new workflow."""
        self.session.add(workflow)
        await self.session.commit()
        await self.session.refresh(workflow)
        return workflow
    
    async def get_by_id(self, workflow_id: UUID) -> Optional[WorkflowEntity]:
        """Get workflow by ID."""
        query = select(WorkflowEntity).where(WorkflowEntity.id == workflow_id)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
    
    async def get_active_by_name(self, name: str, tenant_id: UUID) -> Optional[WorkflowEntity]:
        """Get active workflow by name for a tenant."""
        query = select(WorkflowEntity).where(
            (WorkflowEntity.name == name) &
            (WorkflowEntity.tenant_id == tenant_id) &
            (WorkflowEntity.is_active == True)
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()


class WorkflowTemplateRepository:
    """Repository for WorkflowTemplate entity operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, template: WorkflowTemplateEntity) -> WorkflowTemplateEntity:
        """Create a new workflow template."""
        self.session.add(template)
        await self.session.commit()
        await self.session.refresh(template)
        return template
    
    async def get_by_name(self, name: str, tenant_id: UUID) -> Optional[WorkflowTemplateEntity]:
        """Get template by name for a tenant."""
        query = select(WorkflowTemplateEntity).where(
            (WorkflowTemplateEntity.name == name) &
            (WorkflowTemplateEntity.tenant_id == tenant_id)
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()


class StepRuleRepository:
    """Repository for StepRule entity operations."""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, rule: StepRuleEntity) -> StepRuleEntity:
        """Create a new step rule."""
        self.session.add(rule)
        await self.session.commit()
        await self.session.refresh(rule)
        return rule
    
    async def check_amount_rule(
        self,
        step_run_id: UUID,
        amount: float,
        currency: str = "INR"
    ) -> bool:
        """Check if an amount satisfies step rules."""
        query = select(StepRuleEntity).where(
            (StepRuleEntity.step_run_id == step_run_id) &
            (StepRuleEntity.currency == currency)
        )
        
        result = await self.session.execute(query)
        rules = result.scalars().all()
        
        for rule in rules:
            if rule.min_amount and amount < rule.min_amount:
                return False
            if rule.max_amount and amount > rule.max_amount:
                return False
        
        return True