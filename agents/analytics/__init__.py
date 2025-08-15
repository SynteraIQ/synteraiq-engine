"""
Analytics domain agents for CapEx platform
"""

from .analytics_agent import (
    AnalyticsAgent,
    TrendAnalysis,
    BudgetForecast,
    AnomalyDetection,
    InsightReport
)

__all__ = [
    "AnalyticsAgent",
    "TrendAnalysis",
    "BudgetForecast",
    "AnomalyDetection",
    "InsightReport"
]