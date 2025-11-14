"""Compatibility adapter for FinOps prompt assets.

This module bridges the legacy `llm.prompts.finops` package into the
`ai_platform.llm_gateway.prompts` namespace so consumers can migrate away
from direct `llm.*` imports without immediately moving the prompt
implementations.
"""

from __future__ import annotations

try:  # pragma: no cover - defensive bridge
    from llm.prompts.finops.capex_prompts import (  # type: ignore
        CapExTemplates,
        CapExProposalAnalyzer,
        CapExExtractor,
        CapExApprovalChain,
    )
    from llm.prompts.finops.aop_prompts import (  # type: ignore
        AOPTemplates,
        BudgetAnalyzer,
        VarianceAnalyzer,
        AllocationOptimizer,
    )
    from llm.prompts.finops.roi_prompts import (  # type: ignore
        ROITemplates,
        ROICalculator,
        PaybackAnalyzer,
        NPVCalculator,
    )
    from llm.prompts.finops.compliance_prompts import (  # type: ignore
        ComplianceTemplates,
        ComplianceChecker,
        RegulatoryValidator,
        AuditTrailGenerator,
    )
    from llm.prompts.finops.extraction_prompts import (  # type: ignore
        DocumentExtractor,
        InvoiceExtractor,
        ContractExtractor,
        FinancialStatementExtractor,
    )
    from llm.prompts.finops.insights_prompts import (  # type: ignore
        InsightGenerator,
        TrendAnalyzer,
        AnomalyDetector,
        ForecastGenerator,
    )
except ModuleNotFoundError as exc:  # pragma: no cover
    raise RuntimeError(
        "Legacy FinOps prompt package `llm.prompts.finops` is missing. "
        "Please ensure it remains available until prompts are fully migrated."
    ) from exc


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
