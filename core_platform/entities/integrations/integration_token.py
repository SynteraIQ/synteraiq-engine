"""
IntegrationToken entity - Persistent token storage.
"""

from sqlalchemy import Column, String, ForeignKey, DateTime, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins.base import TenantScopedMixin


class IntegrationToken(BaseEntity, TenantScopedMixin):
    """
    Persistent token storage for integrations.
    
    Stores refresh tokens and long-lived tokens encrypted in PostgreSQL.
    Access tokens may be cached by the integration layer for fast lookup.
    
    Attributes:
        user_integration_id: Reference to user's integration
        token_type: Type of token (refresh, long_lived)
        encrypted_token: Encrypted token value (Fernet encryption)
        expires_at: Token expiration timestamp
        scopes: Scopes associated with this token (JSONB array)
        token_metadata: Additional token metadata (JSONB)
    """
    
    __tablename__ = "integration_tokens"
    
    # Relationships
    user_integration_id = Column(
        UUID(as_uuid=True), 
        ForeignKey("user_integrations.id", ondelete="CASCADE"), 
        nullable=False, 
        index=True
    )
    
    # Token details
    token_type = Column(String(50), nullable=False, default="refresh", index=True)
    # Values: refresh, long_lived
    
    encrypted_token = Column(Text, nullable=False)
    # Encrypted with Fernet for secure storage
    
    expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    # Null means token doesn't expire
    
    # Token scopes
    scopes = Column(JSONB, nullable=False, default=list)
    # Scopes associated with this specific token
    
    # Additional metadata
    token_metadata = Column(JSONB, nullable=False, default=dict)
    # Example: {"issued_at": "2024-01-01T00:00:00Z", "token_endpoint": "https://..."}
    
    # Relationships
    user_integration = relationship("UserIntegration", back_populates="tokens")
    
    def __repr__(self) -> str:
        return f"<IntegrationToken(user_integration_id='{self.user_integration_id}', token_type='{self.token_type}')>"
    
    def is_expired(self) -> bool:
        """Check if token is expired"""
        if self.expires_at is None:
            return False  # Never expires
        return datetime.now(timezone.utc) > self.expires_at
    
    def is_valid(self) -> bool:
        """Check if token is valid (not expired)"""
        return not self.is_expired()

