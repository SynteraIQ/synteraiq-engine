from sqlalchemy import Column, Boolean, String, JSON, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity

class AccountAIConfig(BaseEntity):
    """AI assistant settings and preferences"""
    __tablename__ = "account_ai_configs"

    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), unique=True, nullable=False)
    enabled_assistants = Column(JSON, default=list, nullable=False)    # e.g., ["capex", "hr"]
    ai_approval_suggestions = Column(Boolean, default=False, nullable=False)
    auto_categorization = Column(Boolean, default=False, nullable=False)
    smart_notifications = Column(Boolean, default=True, nullable=False)
    predictive_analytics = Column(Boolean, default=False, nullable=False)
    assistant_preferences = Column(JSON, default=dict, nullable=False)
    ai_usage_metrics = Column(JSON, default=dict, nullable=False)
    last_ai_training_update = Column(String(50), nullable=True)       # ISO date

    account = relationship("Account", back_populates="ai_config")
