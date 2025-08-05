from sqlalchemy import Column, String, JSON, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity

class AccountIntegrationConfig(BaseEntity):
    """Integration settings for ERP, APIs, and webhooks"""
    __tablename__ = "account_integration_configs"

    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), unique=True, nullable=False)
    erp_system = Column(String(100), nullable=True)         # e.g., SAP, Oracle
    erp_endpoint = Column(String(255), nullable=True)
    webhook_urls = Column(JSON, default=list, nullable=False)
    api_keys = Column(JSON, default=dict, nullable=False)   # Encrypted storage recommended

    account = relationship("Account", back_populates="integration_config")
