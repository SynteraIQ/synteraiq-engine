from sqlalchemy import Column, Boolean, Integer, String, JSON, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity

class AccountWorkflowConfig(BaseEntity):
    """Workflow and hierarchy configurations"""
    __tablename__ = "account_workflow_configs"

    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), unique=True, nullable=False)
    workspace_levels = Column(JSON, default=list, nullable=False)    # e.g., ["division", "department", "team"]
    max_depth = Column(Integer, default=5, nullable=False)
    allow_matrix_structure = Column(Boolean, default=True, nullable=False)
    approval_flow = Column(String(50), default="hierarchical", nullable=False)  # "hierarchical" | "matrix" | "custom"
    workflow_templates = Column(JSON, default=dict, nullable=False)  # Predefined workflow templates

    account = relationship("Account", back_populates="workflow_config")
