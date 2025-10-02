"""
Core platform utilities.

Commonly used utilities for logging, transactions, security, and more.
Import frequently used functions directly from this package.
"""

# Most commonly used utilities (based on usage analysis)
from .logging import get_logger, log_timing
from .transaction import transactional, transaction, service_transaction, TransactionMode
from .security import hash_password, verify_password, generate_token
from .slugify import slugify

# Additional utilities available for specific use cases  
from .database import DatabaseContext, with_retry
from .entity_utils import EntityUpdateHelper

# Note: audit_decorator not included here to avoid circular imports
# Import directly: from core_platform.utils.audit_decorator import audit_action

__all__ = [
    # Logging utilities (most used - 34+ imports)
    "get_logger", 
    "log_timing",
    
    # Transaction management (10+ imports)
    "transactional", 
    "transaction",
    "service_transaction",
    "TransactionMode",
    
    # Security utilities  
    "hash_password", 
    "verify_password",
    "generate_token",
    
    # Text processing
    "slugify",
    
    # Database utilities
    "DatabaseContext",
    "with_retry",
    
    # Entity utilities
    "EntityUpdateHelper"
]