from sqlalchemy import Column, Boolean, Integer, JSON, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from .base import BaseEntity

class AccountComplianceConfig(BaseEntity):
    """Compliance and regulatory settings"""
    __tablename__ = "account_compliance_configs"

    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), unique=True, nullable=False)
    sox_compliant = Column(Boolean, default=False, nullable=False)
    gdpr_enabled = Column(Boolean, default=False, nullable=False)
    data_retention_days = Column(Integer, default=2555, nullable=False)
    audit_log_enabled = Column(Boolean, default=True, nullable=False)
    certifications = Column(JSON, default=list, nullable=False)  # e.g., ["SOC2", "ISO27001"]

    account = relationship("Account", back_populates="compliance_config")
