"""
Analytics Agent - Provides budget analysis, forecasting, and insights

This agent performs data analysis on proposals and generates actionable insights.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from statistics import mean, median, stdev
import json

from agents.core.base_agent import BaseAgent, AgentRequest, AgentResponse

logger = logging.getLogger(__name__)


@dataclass
class TrendAnalysis:
    """Trend analysis results"""
    trend_direction: str  # "increasing", "decreasing", "stable"
    trend_strength: float  # 0-1 scale
    change_percentage: float
    projection_next_period: Decimal
    confidence: float
    key_drivers: List[str]


@dataclass
class BudgetForecast:
    """Budget forecast results"""
    forecast_period: str
    projected_spend: Decimal
    confidence_interval: Tuple[Decimal, Decimal]
    burn_rate: Decimal
    remaining_budget: Decimal
    risk_of_overrun: float  # 0-1 scale
    recommendations: List[str]


@dataclass
class AnomalyDetection:
    """Anomaly detection results"""
    anomaly_detected: bool
    anomaly_type: Optional[str]  # "outlier", "pattern_break", "unusual_spike"
    severity: Optional[str]  # "low", "medium", "high"
    affected_metrics: List[str]
    deviation_from_normal: Optional[float]
    recommended_action: Optional[str]


@dataclass
class InsightReport:
    """Comprehensive insight report"""
    summary: str
    key_findings: List[str]
    trends: List[TrendAnalysis]
    anomalies: List[AnomalyDetection]
    recommendations: List[Dict[str, Any]]
    visualizations: List[Dict[str, Any]]  # Chart specifications
    generated_at: datetime = field(default_factory=datetime.utcnow)


class AnalyticsAgent(BaseAgent):
    """
    Analytics agent for budget analysis and insights
    
    Capabilities:
    - Budget trend analysis
    - Spend forecasting
    - Anomaly detection
    - Comparative analysis
    - Insight generation
    - Visualization data preparation
    """
    
    def __init__(self):
        super().__init__(agent_type="analytics")
        
        # Historical data cache (mock data for demonstration)
        self._historical_data = self._load_mock_historical_data()
        self._benchmarks = self._load_mock_benchmarks()
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process analytics requests"""
        task_type = request.task_type
        
        if task_type == "analyze_trends":
            return await self._handle_trend_analysis(request)
        elif task_type == "forecast_budget":
            return await self._handle_budget_forecast(request)
        elif task_type == "detect_anomalies":
            return await self._handle_anomaly_detection(request)
        elif task_type == "generate_insights":
            return await self._handle_insight_generation(request)
        elif task_type == "compare_proposals":
            return await self._handle_comparison(request)
        elif task_type == "visualize_data":
            return await self._handle_visualization(request)
        else:
            return AgentResponse(
                result=None,
                error=f"Unknown task type: {task_type}",
                metadata={"supported_tasks": [
                    "analyze_trends", "forecast_budget", "detect_anomalies",
                    "generate_insights", "compare_proposals", "visualize_data"
                ]}
            )
    
    async def analyze_trends(self, data_points: List[Dict[str, Any]], metric: str = "budget") -> TrendAnalysis:
        """
        Analyze trends in the provided data
        
        Args:
            data_points: List of data points with timestamps and values
            metric: The metric to analyze
            
        Returns:
            TrendAnalysis with identified trends
        """
        if not data_points:
            return TrendAnalysis(
                trend_direction="stable",
                trend_strength=0.0,
                change_percentage=0.0,
                projection_next_period=Decimal("0"),
                confidence=0.0,
                key_drivers=[]
            )
        
        # Extract values
        values = [float(dp.get(metric, 0)) for dp in data_points]
        
        # Calculate trend
        if len(values) >= 2:
            # Simple linear regression
            x = list(range(len(values)))
            x_mean = mean(x)
            y_mean = mean(values)
            
            numerator = sum((x[i] - x_mean) * (values[i] - y_mean) for i in range(len(values)))
            denominator = sum((x[i] - x_mean) ** 2 for i in range(len(values)))
            
            if denominator != 0:
                slope = numerator / denominator
                intercept = y_mean - slope * x_mean
                
                # Determine trend direction
                if slope > 0.05:
                    trend_direction = "increasing"
                elif slope < -0.05:
                    trend_direction = "decreasing"
                else:
                    trend_direction = "stable"
                
                # Calculate trend strength (normalized)
                trend_strength = min(abs(slope) / y_mean if y_mean != 0 else 0, 1.0)
                
                # Calculate change percentage
                if values[0] != 0:
                    change_percentage = ((values[-1] - values[0]) / values[0]) * 100
                else:
                    change_percentage = 0
                
                # Project next period
                next_value = slope * len(values) + intercept
                projection_next_period = Decimal(str(max(0, next_value)))
                
                # Calculate confidence based on R-squared
                y_pred = [slope * x[i] + intercept for i in range(len(values))]
                ss_res = sum((values[i] - y_pred[i]) ** 2 for i in range(len(values)))
                ss_tot = sum((values[i] - y_mean) ** 2 for i in range(len(values)))
                r_squared = 1 - (ss_res / ss_tot) if ss_tot != 0 else 0
                confidence = max(0, min(r_squared, 1.0))
            else:
                trend_direction = "stable"
                trend_strength = 0.0
                change_percentage = 0.0
                projection_next_period = Decimal(str(values[-1]))
                confidence = 0.5
        else:
            trend_direction = "stable"
            trend_strength = 0.0
            change_percentage = 0.0
            projection_next_period = Decimal(str(values[0]))
            confidence = 0.3
        
        # Identify key drivers (mock)
        key_drivers = []
        if trend_direction == "increasing":
            key_drivers = ["Increased project scope", "Market expansion", "Inflation"]
        elif trend_direction == "decreasing":
            key_drivers = ["Cost optimization", "Process efficiency", "Budget constraints"]
        
        return TrendAnalysis(
            trend_direction=trend_direction,
            trend_strength=trend_strength,
            change_percentage=change_percentage,
            projection_next_period=projection_next_period,
            confidence=confidence,
            key_drivers=key_drivers
        )
    
    async def forecast_budget(self, current_spend: Decimal, budget_limit: Decimal, 
                            historical_data: List[Dict[str, Any]], periods_ahead: int = 3) -> BudgetForecast:
        """
        Forecast budget utilization
        
        Args:
            current_spend: Current spending amount
            budget_limit: Total budget limit
            historical_data: Historical spending data
            periods_ahead: Number of periods to forecast
            
        Returns:
            BudgetForecast with projections
        """
        # Calculate burn rate
        if historical_data:
            spend_values = [float(d.get("spend", 0)) for d in historical_data]
            avg_spend = mean(spend_values)
            burn_rate = Decimal(str(avg_spend))
            
            # Calculate standard deviation for confidence interval
            if len(spend_values) > 1:
                std_dev = stdev(spend_values)
            else:
                std_dev = avg_spend * 0.1  # 10% assumed variability
        else:
            # Assume linear burn rate
            burn_rate = current_spend / Decimal("3")  # Assume 3 months so far
            std_dev = float(burn_rate) * 0.1
        
        # Project future spend
        projected_spend = current_spend + (burn_rate * Decimal(str(periods_ahead)))
        
        # Calculate confidence interval
        lower_bound = Decimal(str(max(0, float(projected_spend) - 2 * std_dev)))
        upper_bound = Decimal(str(float(projected_spend) + 2 * std_dev))
        
        # Calculate remaining budget
        remaining_budget = budget_limit - projected_spend
        
        # Calculate risk of overrun
        if budget_limit > 0:
            utilization_rate = float(projected_spend / budget_limit)
            if utilization_rate > 1.0:
                risk_of_overrun = 1.0
            elif utilization_rate > 0.9:
                risk_of_overrun = 0.8
            elif utilization_rate > 0.8:
                risk_of_overrun = 0.5
            elif utilization_rate > 0.7:
                risk_of_overrun = 0.3
            else:
                risk_of_overrun = 0.1
        else:
            risk_of_overrun = 0.0
        
        # Generate recommendations
        recommendations = []
        if risk_of_overrun > 0.7:
            recommendations.append("High risk of budget overrun - immediate action required")
            recommendations.append("Consider deferring non-critical expenses")
            recommendations.append("Review and optimize current commitments")
        elif risk_of_overrun > 0.4:
            recommendations.append("Monitor spending closely - trending toward limit")
            recommendations.append("Identify cost-saving opportunities")
        else:
            recommendations.append("Budget utilization is on track")
            recommendations.append("Continue current spending patterns")
        
        return BudgetForecast(
            forecast_period=f"Next {periods_ahead} periods",
            projected_spend=projected_spend,
            confidence_interval=(lower_bound, upper_bound),
            burn_rate=burn_rate,
            remaining_budget=remaining_budget,
            risk_of_overrun=risk_of_overrun,
            recommendations=recommendations
        )
    
    async def detect_anomalies(self, data_points: List[Dict[str, Any]], sensitivity: float = 2.0) -> List[AnomalyDetection]:
        """
        Detect anomalies in the data
        
        Args:
            data_points: List of data points to analyze
            sensitivity: Sensitivity factor (lower = more sensitive)
            
        Returns:
            List of detected anomalies
        """
        anomalies = []
        
        if len(data_points) < 3:
            return anomalies
        
        # Extract values for different metrics
        metrics = ["budget", "cost", "timeline", "roi"]
        
        for metric in metrics:
            values = [float(dp.get(metric, 0)) for dp in data_points if metric in dp]
            
            if len(values) < 3:
                continue
            
            # Calculate statistics
            mean_val = mean(values)
            std_val = stdev(values) if len(values) > 1 else 0
            
            if std_val == 0:
                continue
            
            # Detect outliers using z-score
            for i, value in enumerate(values):
                z_score = abs((value - mean_val) / std_val)
                
                if z_score > sensitivity:
                    # Determine anomaly type and severity
                    if z_score > 3:
                        severity = "high"
                        anomaly_type = "extreme_outlier"
                    elif z_score > 2.5:
                        severity = "medium"
                        anomaly_type = "outlier"
                    else:
                        severity = "low"
                        anomaly_type = "unusual_value"
                    
                    # Calculate deviation
                    deviation = ((value - mean_val) / mean_val * 100) if mean_val != 0 else 0
                    
                    # Determine action
                    if severity == "high":
                        action = f"Investigate {metric} value immediately - significant deviation detected"
                    elif severity == "medium":
                        action = f"Review {metric} value for accuracy"
                    else:
                        action = f"Monitor {metric} for continued deviation"
                    
                    anomalies.append(AnomalyDetection(
                        anomaly_detected=True,
                        anomaly_type=anomaly_type,
                        severity=severity,
                        affected_metrics=[metric],
                        deviation_from_normal=deviation,
                        recommended_action=action
                    ))
        
        # Check for pattern breaks (simplified)
        if len(data_points) >= 5:
            # Check for sudden changes in consecutive values
            for metric in metrics:
                values = [float(dp.get(metric, 0)) for dp in data_points if metric in dp]
                if len(values) < 2:
                    continue
                
                for i in range(1, len(values)):
                    if values[i-1] != 0:
                        change_rate = abs((values[i] - values[i-1]) / values[i-1])
                        if change_rate > 0.5:  # 50% change
                            anomalies.append(AnomalyDetection(
                                anomaly_detected=True,
                                anomaly_type="pattern_break",
                                severity="medium",
                                affected_metrics=[metric],
                                deviation_from_normal=change_rate * 100,
                                recommended_action=f"Sudden change in {metric} detected - verify data accuracy"
                            ))
                            break
        
        return anomalies
    
    async def generate_insights(self, proposals: List[Dict[str, Any]]) -> InsightReport:
        """
        Generate comprehensive insights from proposals
        
        Args:
            proposals: List of proposal data
            
        Returns:
            InsightReport with findings and recommendations
        """
        insights = InsightReport(
            summary="",
            key_findings=[],
            trends=[],
            anomalies=[],
            recommendations=[],
            visualizations=[]
        )
        
        if not proposals:
            insights.summary = "No data available for analysis"
            return insights
        
        # Analyze overall metrics
        total_budget = sum(Decimal(str(p.get("budget", 0))) for p in proposals)
        avg_budget = total_budget / len(proposals)
        
        total_roi = sum(float(p.get("roi", 0)) for p in proposals)
        avg_roi = total_roi / len(proposals) if proposals else 0
        
        # Generate summary
        insights.summary = f"Analysis of {len(proposals)} proposals with total budget of {total_budget} and average ROI of {avg_roi:.1f}%"
        
        # Key findings
        insights.key_findings.append(f"Average proposal budget: {avg_budget}")
        insights.key_findings.append(f"Average ROI: {avg_roi:.1f}%")
        
        # Find high-value proposals
        high_value = [p for p in proposals if Decimal(str(p.get("budget", 0))) > avg_budget * Decimal("1.5")]
        if high_value:
            insights.key_findings.append(f"{len(high_value)} high-value proposals identified (>50% above average)")
        
        # Find high-ROI proposals
        high_roi = [p for p in proposals if float(p.get("roi", 0)) > avg_roi * 1.5]
        if high_roi:
            insights.key_findings.append(f"{len(high_roi)} high-ROI proposals identified")
        
        # Analyze trends
        trend_analysis = await self.analyze_trends(proposals, "budget")
        insights.trends.append(trend_analysis)
        
        # Detect anomalies
        anomalies = await self.detect_anomalies(proposals)
        insights.anomalies.extend(anomalies)
        
        # Generate recommendations
        if avg_roi < 15:
            insights.recommendations.append({
                "priority": "high",
                "category": "roi_improvement",
                "action": "Focus on higher ROI projects",
                "impact": "Improve portfolio performance"
            })
        
        if len(high_value) > len(proposals) * 0.3:
            insights.recommendations.append({
                "priority": "medium",
                "category": "risk_management",
                "action": "Diversify proposal portfolio",
                "impact": "Reduce concentration risk"
            })
        
        # Prepare visualization data
        insights.visualizations.append({
            "type": "bar_chart",
            "title": "Budget Distribution",
            "data": [{"label": p.get("project_name", f"Project {i}"), 
                     "value": float(p.get("budget", 0))} 
                    for i, p in enumerate(proposals[:10])]  # Top 10
        })
        
        insights.visualizations.append({
            "type": "scatter_plot",
            "title": "Budget vs ROI",
            "data": [{"x": float(p.get("budget", 0)), 
                     "y": float(p.get("roi", 0)),
                     "label": p.get("project_name", "")} 
                    for p in proposals]
        })
        
        return insights
    
    async def compare_proposals(self, proposal_a: Dict[str, Any], proposal_b: Dict[str, Any]) -> Dict[str, Any]:
        """
        Compare two proposals
        
        Args:
            proposal_a: First proposal
            proposal_b: Second proposal
            
        Returns:
            Comparison results
        """
        comparison = {
            "winner": None,
            "scores": {"proposal_a": 0, "proposal_b": 0},
            "analysis": {},
            "recommendation": ""
        }
        
        # Compare budget efficiency
        budget_a = Decimal(str(proposal_a.get("budget", 0)))
        budget_b = Decimal(str(proposal_b.get("budget", 0)))
        
        if budget_a < budget_b:
            comparison["scores"]["proposal_a"] += 1
            comparison["analysis"]["budget"] = "Proposal A is more cost-effective"
        elif budget_b < budget_a:
            comparison["scores"]["proposal_b"] += 1
            comparison["analysis"]["budget"] = "Proposal B is more cost-effective"
        else:
            comparison["analysis"]["budget"] = "Equal budget requirements"
        
        # Compare ROI
        roi_a = float(proposal_a.get("roi", 0))
        roi_b = float(proposal_b.get("roi", 0))
        
        if roi_a > roi_b:
            comparison["scores"]["proposal_a"] += 2  # ROI weighted more
            comparison["analysis"]["roi"] = f"Proposal A has higher ROI ({roi_a:.1f}% vs {roi_b:.1f}%)"
        elif roi_b > roi_a:
            comparison["scores"]["proposal_b"] += 2
            comparison["analysis"]["roi"] = f"Proposal B has higher ROI ({roi_b:.1f}% vs {roi_a:.1f}%)"
        else:
            comparison["analysis"]["roi"] = "Equal ROI"
        
        # Compare timeline
        timeline_a = int(proposal_a.get("timeline_months", 12))
        timeline_b = int(proposal_b.get("timeline_months", 12))
        
        if timeline_a < timeline_b:
            comparison["scores"]["proposal_a"] += 1
            comparison["analysis"]["timeline"] = "Proposal A has shorter timeline"
        elif timeline_b < timeline_a:
            comparison["scores"]["proposal_b"] += 1
            comparison["analysis"]["timeline"] = "Proposal B has shorter timeline"
        else:
            comparison["analysis"]["timeline"] = "Equal timelines"
        
        # Determine winner
        if comparison["scores"]["proposal_a"] > comparison["scores"]["proposal_b"]:
            comparison["winner"] = "proposal_a"
            comparison["recommendation"] = "Recommend Proposal A based on overall scoring"
        elif comparison["scores"]["proposal_b"] > comparison["scores"]["proposal_a"]:
            comparison["winner"] = "proposal_b"
            comparison["recommendation"] = "Recommend Proposal B based on overall scoring"
        else:
            comparison["winner"] = "tie"
            comparison["recommendation"] = "Both proposals have equal merit - consider strategic fit"
        
        return comparison
    
    # Private helper methods
    
    async def _handle_trend_analysis(self, request: AgentRequest) -> AgentResponse:
        """Handle trend analysis request"""
        try:
            data_points = request.parameters.get("data_points", [])
            metric = request.parameters.get("metric", "budget")
            
            trend = await self.analyze_trends(data_points, metric)
            
            return AgentResponse(
                result=trend.__dict__,
                confidence=trend.confidence,
                metadata={"data_points_analyzed": len(data_points)}
            )
        except Exception as e:
            logger.error(f"Trend analysis failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_budget_forecast(self, request: AgentRequest) -> AgentResponse:
        """Handle budget forecast request"""
        try:
            current_spend = Decimal(str(request.parameters.get("current_spend", 0)))
            budget_limit = Decimal(str(request.parameters.get("budget_limit", 0)))
            historical_data = request.parameters.get("historical_data", [])
            periods_ahead = request.parameters.get("periods_ahead", 3)
            
            forecast = await self.forecast_budget(current_spend, budget_limit, historical_data, periods_ahead)
            
            # Convert Decimal to string for JSON serialization
            result = forecast.__dict__.copy()
            result["projected_spend"] = str(result["projected_spend"])
            result["burn_rate"] = str(result["burn_rate"])
            result["remaining_budget"] = str(result["remaining_budget"])
            result["confidence_interval"] = (str(result["confidence_interval"][0]), str(result["confidence_interval"][1]))
            
            return AgentResponse(
                result=result,
                confidence=1.0 - forecast.risk_of_overrun,
                metadata={"forecast_period": forecast.forecast_period}
            )
        except Exception as e:
            logger.error(f"Budget forecast failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_anomaly_detection(self, request: AgentRequest) -> AgentResponse:
        """Handle anomaly detection request"""
        try:
            data_points = request.parameters.get("data_points", [])
            sensitivity = request.parameters.get("sensitivity", 2.0)
            
            anomalies = await self.detect_anomalies(data_points, sensitivity)
            
            return AgentResponse(
                result=[a.__dict__ for a in anomalies],
                confidence=0.85,
                metadata={"anomalies_detected": len(anomalies)}
            )
        except Exception as e:
            logger.error(f"Anomaly detection failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_insight_generation(self, request: AgentRequest) -> AgentResponse:
        """Handle insight generation request"""
        try:
            proposals = request.parameters.get("proposals", [])
            
            insights = await self.generate_insights(proposals)
            
            # Convert to dict for serialization
            result = {
                "summary": insights.summary,
                "key_findings": insights.key_findings,
                "trends": [t.__dict__ for t in insights.trends],
                "anomalies": [a.__dict__ for a in insights.anomalies],
                "recommendations": insights.recommendations,
                "visualizations": insights.visualizations,
                "generated_at": insights.generated_at.isoformat()
            }
            
            # Convert Decimal values in trends
            for trend in result["trends"]:
                if "projection_next_period" in trend:
                    trend["projection_next_period"] = str(trend["projection_next_period"])
            
            return AgentResponse(
                result=result,
                confidence=0.9,
                metadata={"proposals_analyzed": len(proposals)}
            )
        except Exception as e:
            logger.error(f"Insight generation failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_comparison(self, request: AgentRequest) -> AgentResponse:
        """Handle proposal comparison request"""
        try:
            proposal_a = request.parameters.get("proposal_a", {})
            proposal_b = request.parameters.get("proposal_b", {})
            
            comparison = await self.compare_proposals(proposal_a, proposal_b)
            
            return AgentResponse(
                result=comparison,
                confidence=0.85,
                metadata={"comparison_criteria": ["budget", "roi", "timeline"]}
            )
        except Exception as e:
            logger.error(f"Comparison failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_visualization(self, request: AgentRequest) -> AgentResponse:
        """Handle visualization data preparation request"""
        try:
            data = request.parameters.get("data", [])
            chart_type = request.parameters.get("chart_type", "bar")
            
            # Prepare visualization data based on chart type
            viz_data = {
                "type": chart_type,
                "data": data,
                "config": {
                    "responsive": True,
                    "maintainAspectRatio": False
                }
            }
            
            return AgentResponse(
                result=viz_data,
                confidence=1.0,
                metadata={"chart_type": chart_type}
            )
        except Exception as e:
            logger.error(f"Visualization preparation failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    def _load_mock_historical_data(self) -> List[Dict[str, Any]]:
        """Load mock historical data for testing"""
        return [
            {"period": "2024-Q1", "spend": 50000, "proposals": 10, "avg_roi": 25},
            {"period": "2024-Q2", "spend": 65000, "proposals": 12, "avg_roi": 28},
            {"period": "2024-Q3", "spend": 55000, "proposals": 8, "avg_roi": 22},
            {"period": "2024-Q4", "spend": 70000, "proposals": 15, "avg_roi": 30},
        ]
    
    def _load_mock_benchmarks(self) -> Dict[str, Any]:
        """Load mock benchmark data"""
        return {
            "avg_budget": 60000,
            "avg_roi": 25,
            "avg_timeline_months": 6,
            "approval_rate": 0.75
        }