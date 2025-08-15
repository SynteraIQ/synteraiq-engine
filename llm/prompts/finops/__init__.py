"""
FinOps-Specific Prompt Templates

Comprehensive prompt templates for financial operations including
CapEx, OpEx, ROI analysis, compliance, and financial insights.
"""

from .capex_prompts import (
    CapExTemplates,
    CapExProposalAnalyzer,
    CapExExtractor,
    CapExApprovalChain,
)

from .roi_prompts import (
    ROITemplates,
    ROICalculator,
    PaybackAnalyzer,
    NPVCalculator,
)

from .compliance_prompts import (
    ComplianceTemplates,
    ComplianceChecker,
    RegulatoryValidator,
    AuditTrailGenerator,
)

from .extraction_prompts import (
    DocumentExtractor,
    InvoiceExtractor,
    ContractExtractor,
    FinancialStatementExtractor,
)

from .insights_prompts import (
    InsightGenerator,
    TrendAnalyzer,
    AnomalyDetector,
    ForecastGenerator,
)

from .aop_prompts import (
    AOPTemplates,
    BudgetAnalyzer,
    VarianceAnalyzer,
    AllocationOptimizer,
)

__all__ = [
    # CapEx
    "CapExTemplates",
    "CapExProposalAnalyzer",
    "CapExExtractor",
    "CapExApprovalChain",
    
    # ROI
    "ROITemplates",
    "ROICalculator",
    "PaybackAnalyzer",
    "NPVCalculator",
    
    # Compliance
    "ComplianceTemplates",
    "ComplianceChecker",
    "RegulatoryValidator",
    "AuditTrailGenerator",
    
    # Extraction
    "DocumentExtractor",
    "InvoiceExtractor",
    "ContractExtractor",
    "FinancialStatementExtractor",
    
    # Insights
    "InsightGenerator",
    "TrendAnalyzer",
    "AnomalyDetector",
    "ForecastGenerator",
    
    # AOP
    "AOPTemplates",
    "BudgetAnalyzer",
    "VarianceAnalyzer",
    "AllocationOptimizer",
]