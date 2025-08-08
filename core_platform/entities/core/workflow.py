"""
Workflow entities for managing workflow definitions, executions, and step tracking.

This module defines the core entities for the workflow engine that powers
multi-tenant assistant-driven processes like CapEx approvals.
"""
from enum import Enum as PyEnum
from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
from sqlalchemy import (
    Column, String, Text, Boolean, DateTime, ForeignKey, Integer,
    DECIMAL, JSON, Enum, ARRAY, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity


class WorkflowRunStatus(PyEnum):
    """Status states for workflow execution."""
    PENDING = "pending"
    RUNNING = "running"
    APPROVED = "approved"
    REJECTED = "rejected"
    ON_HOLD = "on_hold"
    RESUBMITTED = "resubmitted"


class StepRunStatus(PyEnum):
    """Status states for individual step execution."""
    PENDING = "pending"
    WAITING = "waiting"
    APPROVED = "approved"
    REJECTED = "rejected"
    SKIPPED = "skipped"
    ERROR = "error"


class Workflow(BaseEntity):
    """
    Blueprint for workflow execution defining steps, groups, and flow.
    
    Represents the definition of a workflow process (e.g., CapEx Approval Flow)
    including all steps, their grouping, and execution order.
    
    This is the SINGLE SOURCE OF TRUTH for workflow definitions.
    Runtime execution should use this entity directly via helper methods.
    """
    __tablename__ = "workflows"
    
    # Core fields
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text)
    version = Column(String(50), nullable=False, default="1.0.0")
    
    # Workflow definition (stored as JSONB for flexibility)
    steps = Column(JSON, nullable=False, default=list)  # List of step definitions
    groups = Column(JSON, nullable=False, default=list)  # List of step groups
    flow = Column(JSON, nullable=False, default=list)  # Ordered list of group IDs
    
    # Versioning support
    parent_version_id = Column(PGUUID(as_uuid=True), ForeignKey("workflows.id"), nullable=True)
    
    # Hooks for workflow events
    hooks = Column(JSON, nullable=False, default=dict)  # Event hooks configuration
    
    # Workflow-level configuration
    config = Column(JSON, nullable=False, default=dict)  # Additional configuration
    timeout_minutes = Column(Integer, default=1440)  # Default 24 hours
    
    # Multi-tenancy and ownership
    created_by = Column(PGUUID(as_uuid=True), nullable=False, index=True)
    tenant_id = Column(PGUUID(as_uuid=True), nullable=False, index=True)
    
    # Status
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    templates = relationship("WorkflowTemplate", back_populates="workflow", cascade="all, delete-orphan")
    runs = relationship("WorkflowRun", back_populates="workflow", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index("ix_workflow_tenant_active", "tenant_id", "is_active"),
        Index("ix_workflow_name_version", "name", "version"),
    )
    
    def get_execution_plan(self) -> List[Dict[str, Any]]:
        """
        Generate execution plan from this workflow definition.
        
        Returns:
            List of group dictionaries with resolved steps
        """
        plan = []
        for group_id in self.flow:
            group = next((g for g in self.groups if g["id"] == group_id), None)
            if not group:
                continue
                
            # Resolve step IDs to full step definitions
            resolved_steps = []
            for step_id in group.get("steps", []):
                step = next((s for s in self.steps if s["id"] == step_id), None)
                if step:
                    resolved_steps.append(step)
            
            plan.append({
                "id": group["id"],
                "name": group.get("name", group["id"]),
                "type": group.get("type", "sequential"),
                "steps": resolved_steps,
                "stop_on_failure": group.get("stop_on_failure", True)
            })
        
        return plan
    
    def validate_definition(self) -> List[str]:
        """
        Validate the workflow definition for consistency.
        
        Returns:
            List of validation errors, empty if valid
        """
        errors = []
        
        # Check all group IDs in flow exist
        group_ids = {g["id"] for g in self.groups}
        for group_id in self.flow:
            if group_id not in group_ids:
                errors.append(f"Group '{group_id}' in flow not found in groups")
        
        # Check all step IDs in groups exist
        step_ids = {s["id"] for s in self.steps}
        for group in self.groups:
            for step_id in group.get("steps", []):
                if step_id not in step_ids:
                    errors.append(f"Step '{step_id}' in group '{group['id']}' not found")
        
        # Check step dependencies are valid
        for step in self.steps:
            if "depends_on" in step:
                for dep_id in step["depends_on"]:
                    if dep_id not in step_ids:
                        errors.append(f"Step '{step['id']}' depends on unknown step '{dep_id}'")
        
        return errors
    
    def create_new_version(self, changes: Dict[str, Any]) -> 'Workflow':
        """
        Create a new version of this workflow.
        
        Args:
            changes: Dictionary of fields to update
            
        Returns:
            New Workflow instance with incremented version
        """
        from uuid import uuid4
        current_version = self.version.split('.')
        new_version = f"{current_version[0]}.{int(current_version[1]) + 1}.0"
        
        new_workflow = Workflow(
            id=uuid4(),
            name=changes.get('name', self.name),
            description=changes.get('description', self.description),
            version=new_version,
            steps=changes.get('steps', self.steps),
            groups=changes.get('groups', self.groups),
            flow=changes.get('flow', self.flow),
            hooks=changes.get('hooks', self.hooks),
            config=changes.get('config', self.config),
            parent_version_id=self.id,
            created_by=self.created_by,
            tenant_id=self.tenant_id,
            is_active=True
        )
        
        # Deactivate current version
        self.is_active = False
        
        return new_workflow
    
    def get_step_dependencies(self, step_id: str) -> List[str]:
        """Get list of steps that must complete before this step."""
        step = next((s for s in self.steps if s["id"] == step_id), None)
        if step:
            return step.get("depends_on", [])
        return []


class WorkflowTemplate(BaseEntity):
    """
    Named reusable workflow templates for administrators.
    
    Provides a way to create standard workflow templates (e.g., "Standard CapEx Flow")
    that can be reused across different contexts.
    """
    __tablename__ = "workflow_templates"
    
    # Core fields
    workflow_id = Column(PGUUID(as_uuid=True), ForeignKey("workflows.id"), nullable=False)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text)
    version = Column(String(50), nullable=False, default="1.0.0")
    
    # Multi-tenancy and ownership
    created_by = Column(PGUUID(as_uuid=True), nullable=False, index=True)
    tenant_id = Column(PGUUID(as_uuid=True), nullable=False, index=True)
    
    # Relationships
    workflow = relationship("Workflow", back_populates="templates")
    runs = relationship("WorkflowRun", back_populates="template")
    
    # Indexes
    __table_args__ = (
        Index("ix_template_tenant_name", "tenant_id", "name"),
        UniqueConstraint("tenant_id", "name", "version", name="uq_template_tenant_name_version"),
    )


class WorkflowRun(BaseEntity):
    """
    Runtime execution instance of a workflow.
    
    Tracks the execution of a workflow against a specific entity (e.g., CapEx Proposal),
    including status, context, and completion information.
    """
    __tablename__ = "workflow_runs"
    
    # Workflow references
    workflow_id = Column(PGUUID(as_uuid=True), ForeignKey("workflows.id"), nullable=False)
    template_id = Column(PGUUID(as_uuid=True), ForeignKey("workflow_templates.id"))
    
    # Target entity tracking
    target_entity_type = Column(String(100), nullable=False, index=True)  # e.g., "CapExProposal"
    target_entity_id = Column(PGUUID(as_uuid=True), nullable=False, index=True)
    
    # Status tracking
    status = Column(
        Enum(WorkflowRunStatus, name="workflow_run_status_enum"),
        nullable=False,
        default=WorkflowRunStatus.PENDING,
        index=True
    )
    
    # Runtime context (stores dynamic workflow data)
    context = Column(JSON, nullable=False, default=dict)
    
    # Resubmission tracking
    resubmitted_from = Column(PGUUID(as_uuid=True), ForeignKey("workflow_runs.id"))
    revision_comment = Column(Text)
    
    # Timestamps
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    completed_at = Column(DateTime)
    timeout_at = Column(DateTime)  # When this run should timeout
    
    # Relationships
    workflow = relationship("Workflow", back_populates="runs")
    template = relationship("WorkflowTemplate", back_populates="runs")
    step_runs = relationship("StepRun", back_populates="workflow_run", cascade="all, delete-orphan")
    resubmitted_from_run = relationship("WorkflowRun", remote_side="WorkflowRun.id")
    
    # Indexes
    __table_args__ = (
        Index("ix_workflow_run_target", "target_entity_type", "target_entity_id"),
        Index("ix_workflow_run_status_created", "status", "created_at"),
    )
    
    def is_timed_out(self) -> bool:
        """Check if this workflow run has timed out."""
        if not self.timeout_at:
            return False
        from datetime import datetime, timezone
        return datetime.now(timezone.utc) > self.timeout_at


class StepRun(BaseEntity):
    """
    Execution tracking for individual steps within a workflow run.
    
    Maintains detailed audit trail and status for each step in a workflow execution,
    including assignments, approvals, and timing information.
    """
    __tablename__ = "step_runs"
    
    # Parent workflow run
    workflow_run_id = Column(PGUUID(as_uuid=True), ForeignKey("workflow_runs.id"), nullable=False)
    
    # Step identification (matches step ID from Workflow.steps JSON)
    step_id = Column(String(100), nullable=False, index=True)
    
    # Status tracking
    status = Column(
        Enum(StepRunStatus, name="step_run_status_enum"),
        nullable=False,
        default=StepRunStatus.PENDING,
        index=True
    )
    
    # Assignment and approval tracking
    assigned_to = Column(ARRAY(String), default=list)  # Array of email/user IDs
    approvals_received = Column(ARRAY(String), default=list)  # Array of approver IDs
    
    # Timestamps
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    
    # Error tracking
    error_message = Column(Text)
    
    # Relationships
    workflow_run = relationship("WorkflowRun", back_populates="step_runs")
    rules = relationship("StepRule", back_populates="step_run", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index("ix_step_run_workflow_status", "workflow_run_id", "status"),
        Index("ix_step_run_step_id", "step_id"),
    )


class StepRule(BaseEntity):
    """
    Conditional rules for step execution based on business logic.
    
    Defines optional constraints for step execution, such as budget thresholds
    or other business rules that determine whether a step should be executed.
    """
    __tablename__ = "step_rules"
    
    # Parent step run
    step_run_id = Column(PGUUID(as_uuid=True), ForeignKey("step_runs.id"), nullable=False)
    
    # Amount-based rules (e.g., budget thresholds)
    min_amount = Column(DECIMAL(20, 2))
    max_amount = Column(DECIMAL(20, 2))
    currency = Column(String(3), nullable=False, default="INR")
    
    # Additional rule conditions can be added here as needed
    # For example: department restrictions, time-based rules, etc.
    
    # Relationships
    step_run = relationship("StepRun", back_populates="rules")
    
    # Indexes
    __table_args__ = (
        Index("ix_step_rule_amounts", "min_amount", "max_amount"),
    )