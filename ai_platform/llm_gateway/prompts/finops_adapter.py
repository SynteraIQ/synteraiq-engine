"""FinOps prompt assets for the LLM gateway.

This module exports all FinOps prompt templates including CapEx, AOP,
ROI, compliance, extraction, and insights prompts.
"""

from __future__ import annotations

from .finops.capex_prompts import (
    CapExTemplates,
    CapExProposalAnalyzer,
    CapExExtractor,
    CapExApprovalChain,
)
from .finops.aop_prompts import (
    AOPTemplates,
    BudgetAnalyzer,
    VarianceAnalyzer,
    AllocationOptimizer,
)
from .finops.roi_prompts import (
    ROITemplates,
    ROICalculator,
    PaybackAnalyzer,
    NPVCalculator,
)
from .finops.compliance_prompts import (
    ComplianceTemplates,
    ComplianceChecker,
    RegulatoryValidator,
    AuditTrailGenerator,
)
from .finops.extraction_prompts import (
    DocumentExtractor,
    InvoiceExtractor,
    ContractExtractor,
    FinancialStatementExtractor,
)
from .finops.insights_prompts import (
    InsightGenerator,
    TrendAnalyzer,
    AnomalyDetector,
    ForecastGenerator,
)


__all__ = [
    "CapExTemplates",
    "CapExProposalAnalyzer",
    "CapExExtractor",
    "CapExApprovalChain",
    "AOPTemplates",
    "BudgetAnalyzer",
    "VarianceAnalyzer",
    "AllocationOptimizer",
    "ROITemplates",
    "ROICalculator",
    "PaybackAnalyzer",
    "NPVCalculator",
    "ComplianceTemplates",
    "ComplianceChecker",
    "RegulatoryValidator",
    "AuditTrailGenerator",
    "DocumentExtractor",
    "InvoiceExtractor",
    "ContractExtractor",
    "FinancialStatementExtractor",
    "InsightGenerator",
    "TrendAnalyzer",
    "AnomalyDetector",
    "ForecastGenerator",
]
