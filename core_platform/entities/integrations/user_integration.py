"""
UserIntegration entity - User's connected integrations.
"""

from sqlalchemy import Column, String, ForeignKey, DateTime
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins.base import TenantScopedMixin, WorkspaceScopedMixin


class UserIntegration(BaseEntity, TenantScopedMixin, WorkspaceScopedMixin):
    """
    User's connected integrations.
    
    Represents a user's connection to an external service provider.
    Tracks connection status, granted scopes, and sync metadata.
    
    Attributes:
        user_id: User who owns this integration
        provider_id: Integration provider reference
        status: Connection status (connected, disconnected, expired, error)
        scopes: OAuth scopes granted by user (JSONB array)
        consent_granted_at: When user granted consent
        last_sync_at: Last successful sync/API call
        provider_metadata: Provider-specific metadata (JSONB)
    """
    
    __tablename__ = "user_integrations"
    
    # Relationships
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_id = Column(UUID(as_uuid=True), ForeignKey("integration_providers.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Connection status
    status = Column(String(50), nullable=False, default="connected", index=True)
    # Values: connected, disconnected, expired, error
    
    # OAuth scopes
    scopes = Column(JSONB, nullable=False, default=list)
    # Example: ["Mail.Read", "Mail.Send", "Files.ReadWrite", "offline_access"]
    
    # Timestamps
    consent_granted_at = Column(DateTime(timezone=True), nullable=True)
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    
    # Provider-specific metadata
    provider_metadata = Column(JSONB, nullable=False, default=dict)
    # Example: {"graph_user_id": "abc123", "tenant_id": "xyz789", "display_name": "John Doe"}
    
    # Relationships
    provider = relationship("IntegrationProvider", foreign_keys=[provider_id])
    user = relationship("User", foreign_keys=[user_id])
    tokens = relationship("IntegrationToken", back_populates="user_integration", cascade="all, delete-orphan")
    audit_logs = relationship("IntegrationAuditLog", back_populates="user_integration", cascade="all, delete-orphan")
    
    def __repr__(self) -> str:
        return f"<UserIntegration(user_id='{self.user_id}', provider_id='{self.provider_id}', status='{self.status}')>"
    
    def mark_synced(self):
        """Update last sync timestamp"""
        self.last_sync_at = datetime.now(timezone.utc)
    
    def is_active(self) -> bool:
        """Check if integration is active"""
        return self.status == "connected"
    
    def has_scope(self, required_scope: str) -> bool:
        """Check if integration has a required scope"""
        return required_scope in (self.scopes or [])
    
    def has_all_scopes(self, required_scopes: list) -> bool:
        """Check if integration has all required scopes"""
        granted_scopes = set(self.scopes or [])
        return all(scope in granted_scopes for scope in required_scopes)

