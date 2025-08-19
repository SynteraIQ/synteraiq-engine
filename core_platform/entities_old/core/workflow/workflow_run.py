"""
Workflow Run Entities - MVP Version

Simplified workflow execution tracking for MVP.
"""

from datetime import datetime
from sqlalchemy import (
    Column, String, Text, DateTime, ForeignKey, Integer, Boolean
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.core.base import BaseEntity
from core_platform.entities.core.mixins import TenantScopedMixin, WorkspaceScopedMixin


class WorkflowRun(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    Simplified workflow execution instance for MVP.
    
    Tracks basic execution state with minimal fields.
    """
    __tablename__ = "workflow_runs"
    
    # ========== Link to Definition ==========
    workflow_definition_id = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("workflow_definitions.id"), 
        nullable=False, 
        index=True,
        comment="Workflow definition being executed"
    )
    
    # ========== Target Entity ==========
    entity_type = Column(
        String(50), 
        nullable=False,
        comment="Entity type: CapExProposal, etc."
    )
    
    entity_id = Column(
        PGUUID(as_uuid=True), 
        nullable=False,
        comment="ID of the target entity"
    )
    
    # ========== Basic State ==========
    status = Column(
        String(20), 
        nullable=False, 
        default="PENDING",
        comment="PENDING, RUNNING, COMPLETED, FAILED"
    )
    
    # ========== Context ==========
    context = Column(
        JSONB, 
        nullable=False, 
        default={},
        comment="Runtime context and variables"
    )
    
    # ========== Timing ==========
    started_at = Column(
        DateTime, 
        nullable=True,
        comment="When execution started"
    )
    
    completed_at = Column(
        DateTime, 
        nullable=True,
        comment="When execution completed"
    )
    
    # ========== User ==========
    triggered_by = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("users.id"),
        nullable=True,
        comment="User who triggered the workflow"
    )
    
    # ========== External Integration ==========
    external_run_id = Column(
        String(255), 
        nullable=True,
        comment="External workflow engine ID"
    )
    
    # ========== Relationships ==========
    definition_ref = relationship(
        "WorkflowDefinition",
        back_populates="runs"
    )
    
    step_runs = relationship(
        "StepRun",
        back_populates="workflow_run",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self):
        return f"<WorkflowRun {self.id} ({self.status})>"


class StepRun(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    Simplified step execution for MVP.
    
    Tracks individual step state with minimal fields.
    """
    __tablename__ = "step_runs"
    
    # ========== Parent Workflow ==========
    workflow_run_id = Column(
        PGUUID(as_uuid=True), 
        ForeignKey("workflow_runs.id", ondelete='CASCADE'), 
        nullable=False,
        index=True,
        comment="Parent workflow run"
    )
    
    # ========== Step Identity ==========
    step_name = Column(
        String(100), 
        nullable=False,
        comment="Human-readable step name"
    )
    
    step_type = Column(
        String(50), 
        nullable=False,
        comment="Type: approval, validation, notification, etc."
    )
    
    # ========== Assignment ==========
    assigned_to = Column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
        comment="User assigned to this step"
    )
    
    # ========== State ==========
    status = Column(
        String(20), 
        nullable=False, 
        default="PENDING",
        comment="PENDING, RUNNING, COMPLETED, FAILED, SKIPPED, PENDING_APPROVAL, APPROVED, REJECTED"
    )
    
    # ========== Approval Fields ==========
    decision = Column(
        String(20),
        nullable=True,
        comment="APPROVED, REJECTED, etc."
    )
    
    comments = Column(
        Text,
        nullable=True,
        comment="Step comments or approval notes"
    )
    
    # ========== Timing ==========
    started_at = Column(
        DateTime, 
        nullable=True,
        comment="When step started"
    )
    
    completed_at = Column(
        DateTime, 
        nullable=True,
        comment="When step completed"
    )
    
    due_at = Column(
        DateTime,
        nullable=True,
        comment="Step due date"
    )
    
    # ========== Configuration ==========
    step_config = Column(
        JSONB,
        nullable=False,
        default={},
        comment="Step configuration data"
    )
    
    step_order = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Step execution order"
    )
    
    # ========== Relationships ==========
    workflow_run = relationship(
        "WorkflowRun",
        back_populates="step_runs"
    )
    
    def __repr__(self):
        return f"<StepRun {self.step_name} ({self.status})>"