"""
IntegrationAuditLog entity - Audit trail for integration API calls.
"""

from sqlalchemy import Column, String, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from core_platform.entities.base import BaseEntity
from core_platform.entities.mixins.base import TenantScopedMixin


class IntegrationAuditLog(BaseEntity, TenantScopedMixin):
    """
    Audit trail for integration API calls.
    
    Logs every API call made to external integration providers for
    compliance, debugging, and monitoring purposes.
    
    Attributes:
        user_integration_id: Reference to user's integration
        operation: Operation performed (e.g., "outlook.send_email")
        http_method: HTTP method used (GET, POST, PUT, DELETE)
        endpoint: API endpoint called
        status_code: HTTP response status code
        response_time_ms: Response time in milliseconds
        error_message: Error message if request failed
        request_metadata: Additional request metadata (JSONB)
    """
    
    __tablename__ = "integration_audit_logs"
    
    # Relationships
    user_integration_id = Column(
        UUID(as_uuid=True), 
        ForeignKey("user_integrations.id", ondelete="CASCADE"), 
        nullable=False, 
        index=True
    )
    
    # Operation details
    operation = Column(String(255), nullable=False, index=True)
    # Example: "outlook.send_email", "onedrive.upload_file", "teams.post_message"
    
    http_method = Column(String(10), nullable=False)
    # Values: GET, POST, PUT, DELETE, PATCH
    
    endpoint = Column(String(500), nullable=False)
    # Example: "/me/sendMail", "/me/drive/root/children"
    
    # Response details
    status_code = Column(Integer, nullable=True, index=True)
    # HTTP status code (200, 201, 400, 401, 403, 500, etc.)
    
    response_time_ms = Column(Integer, nullable=True)
    # Response time in milliseconds
    
    error_message = Column(Text, nullable=True)
    # Error message if request failed
    
    # Request metadata
    request_metadata = Column(JSONB, nullable=False, default=dict)
    # Example: {
    #     "scopes_used": ["Mail.Send"],
    #     "request_size_bytes": 1024,
    #     "response_size_bytes": 512,
    #     "user_agent": "SynteraIQ/1.0",
    #     "ip_address": "192.168.1.1"
    # }
    
    # Relationships
    user_integration = relationship("UserIntegration", back_populates="audit_logs")
    
    def __repr__(self) -> str:
        return f"<IntegrationAuditLog(operation='{self.operation}', status={self.status_code})>"
    
    def is_success(self) -> bool:
        """Check if request was successful"""
        return self.status_code is not None and 200 <= self.status_code < 300
    
    def is_error(self) -> bool:
        """Check if request resulted in error"""
        return self.status_code is not None and self.status_code >= 400

