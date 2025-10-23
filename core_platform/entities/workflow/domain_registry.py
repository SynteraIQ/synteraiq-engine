"""
Domain and Entity Type Registry Entities

Manages the registry of business domains and their entity types.
Enables multi-domain workflow support.
"""

from datetime import datetime
from typing import List
from sqlalchemy import (
    Column, String, Text, ForeignKey, 
    Boolean, Integer, DateTime, Index, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity


class DomainRegistry(BaseEntity):
    """
    Domain Registry Entity
    
    Registry of business domains supported by the workflow engine.
    Examples: finance, hr, procurement, legal, operations
    
    Features:
    - Domain classification
    - Icon and description for UI
    - Active/inactive status
    - Sort order for display
    """
    
    __tablename__ = "domain_registry"
    
    # Primary key is the domain ID (string)
    id = Column(
        String(100),
        primary_key=True,
        comment="Domain identifier (e.g., 'finance', 'hr', 'procurement')"
    )
    
    # ========== Domain Details ==========
    name = Column(
        String(200),
        nullable=False,
        comment="Human-readable domain name"
    )
    
    description = Column(
        Text,
        nullable=True,
        comment="Detailed description of the domain"
    )
    
    icon = Column(
        String(50),
        nullable=True,
        comment="Icon identifier or emoji for UI display"
    )
    
    # ========== Status & Display ==========
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this domain is active and available for use"
    )
    
    sort_order = Column(
        Integer,
        nullable=False,
        default=0,
        comment="Display order in UI (lower numbers first)"
    )
    
    # ========== Audit ==========
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        comment="When this domain was registered"
    )
    
    updated_at = Column(
        DateTime,
        nullable=True,
        onupdate=datetime.utcnow,
        comment="When this domain was last updated"
    )
    
    # ========== Relationships ==========
    entity_types = relationship(
        "EntityTypeRegistry",
        back_populates="domain",
        cascade="all, delete-orphan",
        order_by="EntityTypeRegistry.name"
    )
    
    def __repr__(self) -> str:
        return f"<DomainRegistry(id={self.id}, name={self.name})>"


class EntityTypeRegistry(BaseEntity):
    """
    Entity Type Registry Entity
    
    Registry of entity types within each domain with their JSON schemas.
    Examples: capex_proposal, job_application, purchase_order
    
    Features:
    - Entity type definition
    - JSON Schema for validation
    - Domain linkage
    - Active/inactive status
    """
    
    __tablename__ = "entity_type_registry"
    __table_args__ = (
        # Unique constraint: domain_id + id must be unique
        UniqueConstraint('domain_id', 'id', name='entity_type_domain_unique'),
        # Index for active entity types by domain
        Index('idx_entity_types_domain', 'domain_id', 
              postgresql_where="is_active = true"),
    )
    
    # Primary key is the entity type ID (string)
    id = Column(
        String(100),
        primary_key=True,
        comment="Entity type identifier (e.g., 'capex_proposal', 'job_application')"
    )
    
    # ========== Domain Reference ==========
    domain_id = Column(
        String(100),
        ForeignKey('domain_registry.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
        comment="The domain this entity type belongs to"
    )
    
    # ========== Entity Type Details ==========
    name = Column(
        String(200),
        nullable=False,
        comment="Human-readable entity type name"
    )
    
    description = Column(
        Text,
        nullable=True,
        comment="Detailed description of the entity type"
    )
    
    # ========== JSON Schema ==========
    entity_schema = Column(
        JSONB,
        nullable=False,
        comment="JSON Schema defining the structure and validation rules for this entity type"
    )
    
    # ========== Status ==========
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this entity type is active and available for use"
    )
    
    # ========== Audit ==========
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        comment="When this entity type was registered"
    )
    
    updated_at = Column(
        DateTime,
        nullable=True,
        onupdate=datetime.utcnow,
        comment="When this entity type was last updated"
    )
    
    # ========== Relationships ==========
    domain = relationship(
        "DomainRegistry",
        back_populates="entity_types",
        foreign_keys=[domain_id]
    )
    
    # ========== Helper Methods ==========
    @property
    def schema_properties(self) -> dict:
        """Get schema properties"""
        if isinstance(self.entity_schema, dict):
            return self.entity_schema.get('properties', {})
        return {}
    
    @property
    def required_fields(self) -> List[str]:
        """Get required fields from schema"""
        if isinstance(self.entity_schema, dict):
            return self.entity_schema.get('required', [])
        return []
    
    def __repr__(self) -> str:
        return f"<EntityTypeRegistry(id={self.id}, domain={self.domain_id}, name={self.name})>"

