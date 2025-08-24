"""
CapEx services package.
"""

from .proposal_service import CapExProposalService
from .aop_dashboard_service import AOPDashboardService
from .autofill_service import CapExAutofillService

# Create stub services for missing ones
class AOPProjectService:
    """Stub service for AOP projects - implement later"""
    pass

class AOPUploadService:
    """Stub service for AOP uploads - implement later"""
    pass

__all__ = [
    "CapExProposalService", 
    "AOPDashboardService",
    "CapExAutofillService",
    "AOPProjectService", 
    "AOPUploadService"
]