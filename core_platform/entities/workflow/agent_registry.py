"""
Agent Registry Entity

Manages the registry of all workflow agents (core, domain, and custom).
Enables dynamic agent resolution and extensible workflow execution.
"""

from datetime import datetime
from enum import Enum as PyEnum
from typing import Dict, Any, Optional
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    Boolean, DateTime, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity


class AgentTypeEnum(str, PyEnum):
    """Types of workflow agents."""
    CORE = "core"
    DOMAIN = "domain"
    CUSTOM = "custom"


class AgentRegistry(BaseEntity):
    """
    Agent Registry Entity
    
    Registry of all available workflow agents with their input/output schemas.
    Supports three types:
    - Core agents: Built-in, global agents (approval, notification, etc.)
    - Domain agents: Domain-specific agents (budget_check, roi_calculator, etc.)
    - Custom agents: Workspace-specific agents created by users
    
    Features:
    - Dynamic agent resolution
    - Input/output schema validation
    - Handler class configuration
    - Multi-tenancy support (workspace-specific agents)
    - Versioning support
    """
    
    __tablename__ = "agent_registry"
    __table_args__ = (
        # Unique constraint: agent_id + workspace_id + version must be unique
        UniqueConstraint('agent_id', 'workspace_id', 'version', name='agent_registry_unique'),
        # Index for active agents by type and domain
        Index('idx_agent_registry_type_domain', 'agent_type', 'domain',
              postgresql_where="is_active = true"),
        # Index for workspace-specific agents
        Index('idx_agent_registry_workspace', 'workspace_id',
              postgresql_where="workspace_id IS NOT NULL"),
    )
    
    # Primary key
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default="gen_random_uuid()",
        comment="Unique identifier for this agent registration"
    )
    
    # ========== Agent Identity ==========
    agent_id = Column(
        String(100),
        nullable=False,
        index=True,
        comment="Agent identifier (e.g., 'approval_agent', 'budget_check_agent')"
    )
    
    name = Column(
        String(200),
        nullable=False,
        comment="Human-readable agent name"
    )
    
    description = Column(
        Text,
        nullable=True,
        comment="Detailed description of what this agent does"
    )
    
    # ========== Agent Type ==========
    agent_type = Column(
        String(20),
        nullable=False,
        comment="Agent type: core (built-in), domain (domain-specific), custom (workspace-specific)"
    )
    
    domain = Column(
        String(100),
        nullable=True,
        comment="Domain for domain-specific agents (NULL for core agents)"
    )
    
    # ========== Schema (Type Safety) ==========
    input_schema = Column(
        JSONB,
        nullable=False,
        comment="JSON Schema for validating agent inputs"
    )
    
    output_schema = Column(
        JSONB,
        nullable=False,
        comment="JSON Schema for validating agent outputs"
    )
    
    config_schema = Column(
        JSONB,
        nullable=False,
        default=dict,
        comment="JSON Schema for agent configuration (optional)"
    )
    
    # ========== Implementation ==========
    handler_class = Column(
        String(500),
        nullable=False,
        comment="Python class path for the agent implementation (e.g., agents.approval.approval_agent.ApprovalAgent)"
    )
    
    handler_config = Column(
        JSONB,
        nullable=False,
        default=dict,
        comment="Default configuration for the agent handler"
    )
    
    # ========== Status & Versioning ==========
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this agent is active and available for use"
    )
    
    version = Column(
        String(20),
        nullable=False,
        default='1.0.0',
        comment="Agent version (semantic versioning)"
    )
    
    # ========== Multi-Tenancy (NULL for global agents) ==========
    account_id = Column(
        UUID(as_uuid=True),
        ForeignKey('accounts.id', ondelete='CASCADE'),
        nullable=True,
        comment="Account ID for account-specific agents (NULL for global agents)"
    )
    
    workspace_id = Column(
        UUID(as_uuid=True),
        ForeignKey('workspaces.id', ondelete='CASCADE'),
        nullable=True,
        index=True,
        comment="Workspace ID for workspace-specific agents (NULL for global agents)"
    )
    
    # ========== Audit ==========
    created_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True,
        comment="User who registered this agent"
    )
    
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        comment="When this agent was registered"
    )
    
    updated_at = Column(
        DateTime,
        nullable=True,
        onupdate=datetime.utcnow,
        comment="When this agent was last updated"
    )
    
    # ========== Relationships ==========
    creator = relationship(
        "User",
        foreign_keys=[created_by]
    )
    
    workspace = relationship(
        "Workspace",
        foreign_keys=[workspace_id]
    )
    
    account = relationship(
        "Account",
        foreign_keys=[account_id]
    )
    
    # ========== Helper Methods ==========
    @property
    def is_core_agent(self) -> bool:
        """Check if this is a core (built-in) agent"""
        return self.agent_type == 'core'
    
    @property
    def is_domain_agent(self) -> bool:
        """Check if this is a domain-specific agent"""
        return self.agent_type == 'domain'
    
    @property
    def is_custom_agent(self) -> bool:
        """Check if this is a custom workspace-specific agent"""
        return self.agent_type == 'custom'
    
    @property
    def is_global(self) -> bool:
        """Check if this agent is global (not workspace-specific)"""
        return self.workspace_id is None and self.account_id is None
    
    @property
    def input_fields(self) -> Dict[str, Any]:
        """Get input schema properties"""
        if isinstance(self.input_schema, dict):
            return self.input_schema.get('properties', {})
        return {}
    
    @property
    def output_fields(self) -> Dict[str, Any]:
        """Get output schema properties"""
        if isinstance(self.output_schema, dict):
            return self.output_schema.get('properties', {})
        return {}
    
    @property
    def required_inputs(self) -> list:
        """Get required input fields"""
        if isinstance(self.input_schema, dict):
            return self.input_schema.get('required', [])
        return []
    
    @property
    def required_outputs(self) -> list:
        """Get required output fields"""
        if isinstance(self.output_schema, dict):
            return self.output_schema.get('required', [])
        return []
    
    def __repr__(self) -> str:
        return f"<AgentRegistry(agent_id={self.agent_id}, type={self.agent_type}, version={self.version})>"

