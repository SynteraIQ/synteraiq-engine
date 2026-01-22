"""
Audited repository placeholder.

For MVP, this is just an alias to BaseRepository.
In production, this will implement entity-specific audit tables.
"""

from ..base_repository import BaseRepository

# For now, AuditedRepository is just BaseRepository
# TODO: Implement entity-specific audit logging
AuditedRepository = BaseRepository