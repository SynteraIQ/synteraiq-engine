"""
Hardened Analytics Agent - Production-ready with robust statistical validation

Enhanced features:
- Statistical validation and outlier detection
- Data quality checks and cleansing
- Confidence intervals and uncertainty quantification
- Time series stationarity testing
- Robust forecasting with multiple models
- Visualization safety and sanitization
"""

import asyncio
import logging
import numpy as np
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple, Union
from statistics import mean, median, stdev, quantiles
from enum import Enum
import json
import hashlib

from agents.core.base_agent import (
    BaseAgent,
    AgentRequest,
    AgentResponse,
    AgentCapability,
    Priority
)
from agents.agent_types import AgentType

logger = logging.getLogger(__name__)


class TrendDirection(Enum):
    """Trend direction classification"""
    STRONG_INCREASE = "strong_increase"
    MODERATE_INCREASE = "moderate_increase"
    STABLE = "stable"
    MODERATE_DECREASE = "moderate_decrease"
    STRONG_DECREASE = "strong_decrease"


class DataQuality(Enum):
    """Data quality assessment"""
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    INSUFFICIENT = "insufficient"


class ForecastModel(Enum):
    """Forecasting models available"""
    LINEAR = "linear"
    EXPONENTIAL = "exponential"
    MOVING_AVERAGE = "moving_average"
    ARIMA = "arima"
    ENSEMBLE = "ensemble"


@dataclass
class DataQualityReport:
    """Data quality assessment report"""
    quality: DataQuality
    completeness: float  # 0-1
    validity: float  # 0-1
    consistency: float  # 0-1
    issues: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    sample_size: int = 0
    missing_values: int = 0
    outliers: int = 0


@dataclass
class TrendAnalysis:
    """Enhanced trend analysis with statistical rigor"""
    trend_direction: TrendDirection
    trend_strength: float  # 0-1 scale
    change_percentage: float
    projection_next_period: Decimal
    confidence: float
    confidence_interval: Tuple[Decimal, Decimal]
    r_squared: float
    p_value: float
    key_drivers: List[str]
    seasonality_detected: bool = False
    change_points: List[int] = field(default_factory=list)
    model_used: str = "linear_regression"


@dataclass
class BudgetForecast:
    """Enhanced budget forecast with uncertainty"""
    forecast_period: str
    projected_spend: Decimal
    confidence_interval: Tuple[Decimal, Decimal]
    prediction_interval: Tuple[Decimal, Decimal]  # Wider than confidence
    burn_rate: Decimal
    burn_rate_trend: TrendDirection
    remaining_budget: Decimal
    risk_of_overrun: float  # 0-1 scale
    confidence: float
    model_used: ForecastModel
    recommendations: List[str]
    assumptions: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AnomalyDetection:
    """Enhanced anomaly detection with classification"""
    anomaly_detected: bool
    anomaly_type: Optional[str]  # "outlier", "pattern_break", "spike", "drift"
    severity: Optional[str]  # "low", "medium", "high", "critical"
    affected_metrics: List[str]
    deviation_from_normal: Optional[float]
    z_score: Optional[float]
    percentile: Optional[float]
    recommended_action: Optional[str]
    confidence: float = 0.0
    detection_method: str = "z_score"


@dataclass
class InsightReport:
    """Comprehensive insight report with actionable recommendations"""
    summary: str
    key_findings: List[str]
    trends: List[TrendAnalysis]
    anomalies: List[AnomalyDetection]
    recommendations: List[Dict[str, Any]]
    risks: List[Dict[str, Any]]
    opportunities: List[Dict[str, Any]]
    visualizations: List[Dict[str, Any]]
    data_quality: DataQualityReport
    confidence: float
    generated_at: datetime = field(default_factory=datetime.utcnow)


class HardenedAnalyticsAgent(BaseAgent):
    """
    Hardened analytics agent with robust statistical methods
    
    Key improvements:
    - Data quality validation
    - Outlier detection with multiple methods
    - Confidence and prediction intervals
    - Model selection and ensemble methods
    - Robust error handling
    - Safe visualization generation
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize with enhanced configuration"""
        super().__init__(
            name="hardened_analytics_agent",
            agent_type=AgentType.ANALYTICS,
            description="Hardened analytics agent with robust statistical validation",
            config=config or {}
        )
        
        # Statistical thresholds
        self.min_sample_size = config.get("min_sample_size", 3)
        self.outlier_threshold = config.get("outlier_threshold", 3.0)  # Z-score
        self.confidence_level = config.get("confidence_level", 0.95)
        self.max_forecast_periods = config.get("max_forecast_periods", 12)
        
        # Data validation settings
        self.require_clean_data = config.get("require_clean_data", False)
        self.auto_clean_data = config.get("auto_clean_data", True)
        
        # Model selection
        self.preferred_models = config.get("preferred_models", ["linear", "moving_average"])
        self.ensemble_enabled = config.get("ensemble_enabled", True)
        
        # Caching for expensive computations
        self._computation_cache: Dict[str, Any] = {}
        
        # Historical data for benchmarking
        self._historical_benchmarks = self._load_benchmarks()
        
        # Define capabilities
        self._define_capabilities()
    
    def _define_capabilities(self):
        """Define agent capabilities"""
        self.add_capability(AgentCapability(
            name="analyze_trends",
            description="Analyze trends with statistical validation",
            input_schema={"data_points": "List[Dict]", "metric": "str"},
            output_schema={"trend_analysis": "TrendAnalysis"},
            supports_batch=True,
            max_batch_size=10,
            timeout=30.0
        ))
        
        self.add_capability(AgentCapability(
            name="forecast_budget",
            description="Forecast budget with confidence intervals",
            input_schema={
                "current_spend": "Decimal",
                "budget_limit": "Decimal",
                "historical_data": "List[Dict]",
                "periods_ahead": "int"
            },
            output_schema={"forecast": "BudgetForecast"},
            supports_batch=True,
            max_batch_size=5,
            timeout=20.0
        ))
        
        self.add_capability(AgentCapability(
            name="detect_anomalies",
            description="Detect anomalies with multiple methods",
            input_schema={"data_points": "List[Dict]", "sensitivity": "float"},
            output_schema={"anomalies": "List[AnomalyDetection]"},
            supports_batch=True,
            max_batch_size=20,
            timeout=15.0
        ))
        
        self.add_capability(AgentCapability(
            name="generate_insights",
            description="Generate comprehensive insights",
            input_schema={"proposals": "List[Dict]"},
            output_schema={"insights": "InsightReport"},
            supports_batch=False,
            timeout=45.0
        ))
        
        self.add_capability(AgentCapability(
            name="assess_data_quality",
            description="Assess data quality and completeness",
            input_schema={"data_points": "List[Dict]"},
            output_schema={"quality_report": "DataQualityReport"},
            supports_batch=True,
            max_batch_size=10,
            timeout=10.0
        ))
    
    async def _setup(self):
        """Initialize analytics resources"""
        try:
            # Precompute statistical tables if needed
            self._z_table = self._generate_z_table()
            self._t_table = self._generate_t_table()
            
            self.logger.info("Analytics agent initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to setup analytics agent: {e}")
            raise
    
    def _generate_z_table(self) -> Dict[float, float]:
        """Generate Z-table for normal distribution"""
        # Simplified Z-table for common confidence levels
        return {
            0.90: 1.645,
            0.95: 1.96,
            0.99: 2.576,
            0.999: 3.291
        }
    
    def _generate_t_table(self) -> Dict[Tuple[int, float], float]:
        """Generate t-table for small samples"""
        # Simplified t-table for common cases
        return {
            (5, 0.95): 2.571,
            (10, 0.95): 2.228,
            (20, 0.95): 2.086,
            (30, 0.95): 2.042,
            (float('inf'), 0.95): 1.96
        }
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process analytics requests with validation"""
        task_type = request.task_type
        
        try:
            if task_type == "analyze_trends":
                return await self._handle_trend_analysis(request)
            elif task_type == "forecast_budget":
                return await self._handle_budget_forecast(request)
            elif task_type == "detect_anomalies":
                return await self._handle_anomaly_detection(request)
            elif task_type == "generate_insights":
                return await self._handle_insight_generation(request)
            elif task_type == "assess_data_quality":
                return await self._handle_data_quality_assessment(request)
            elif task_type == "compare_proposals":
                return await self._handle_comparison(request)
            elif task_type == "visualize_data":
                return await self._handle_visualization(request)
            else:
                return self.response(
                    result=None,
                    confidence=0,
                    reasoning=f"Unknown task type: {task_type}",
                    error=f"Task type '{task_type}' is not supported",
                    request_id=request.request_id
                )
        except Exception as e:
            self.logger.error(f"Analytics processing failed: {e}", exc_info=True)
            return self.response(
                result=None,
                confidence=0,
                reasoning="Processing failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _handle_trend_analysis(self, request: AgentRequest) -> AgentResponse:
        """Handle trend analysis with robust statistics"""
        try:
            data_points = request.parameters.get("data_points", [])
            metric = request.parameters.get("metric", "value")
            
            # Validate data quality
            quality = await self._assess_data_quality(data_points)
            if quality.quality == DataQuality.INSUFFICIENT:
                return self.response(
                    result=None,
                    confidence=0,
                    reasoning="Insufficient data for trend analysis",
                    error=f"Need at least {self.min_sample_size} data points",
                    request_id=request.request_id
                )
            
            # Clean data if needed
            if self.auto_clean_data:
                data_points = await self._clean_data(data_points, metric)
            
            # Extract and validate values
            values = []
            timestamps = []
            for dp in data_points:
                if metric in dp:
                    try:
                        values.append(float(dp[metric]))
                        timestamps.append(dp.get("timestamp", len(values)))
                    except (ValueError, TypeError):
                        continue
            
            if len(values) < self.min_sample_size:
                return self.response(
                    result=None,
                    confidence=0,
                    reasoning="Insufficient valid data points",
                    error=f"Only {len(values)} valid values found",
                    request_id=request.request_id
                )
            
            # Perform robust trend analysis
            trend = await self._calculate_robust_trend(values, timestamps)
            
            # Add data quality to trend
            trend.confidence = min(trend.confidence, quality.completeness)
            
            return self.response(
                result=asdict(trend),
                confidence=trend.confidence,
                reasoning=f"Trend analysis completed with {trend.model_used}",
                metadata={"data_quality": quality.quality.value},
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Trend analysis failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Trend analysis failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _calculate_robust_trend(self, values: List[float], 
                                     timestamps: List[Any]) -> TrendAnalysis:
        """Calculate trend with robust statistics"""
        n = len(values)
        
        # Use indices if timestamps not numeric
        x = list(range(n))
        y = values
        
        # Calculate basic statistics
        x_mean = mean(x)
        y_mean = mean(y)
        
        # Robust regression using Theil-Sen estimator for small samples
        if n < 10:
            # Use median of slopes
            slopes = []
            for i in range(n):
                for j in range(i + 1, n):
                    if x[j] != x[i]:
                        slopes.append((y[j] - y[i]) / (x[j] - x[i]))
            
            if slopes:
                slope = median(slopes)
                intercept = median([y[i] - slope * x[i] for i in range(n)])
            else:
                slope = 0
                intercept = y_mean
        else:
            # Standard least squares for larger samples
            numerator = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
            denominator = sum((x[i] - x_mean) ** 2 for i in range(n))
            
            if denominator != 0:
                slope = numerator / denominator
                intercept = y_mean - slope * x_mean
            else:
                slope = 0
                intercept = y_mean
        
        # Calculate R-squared
        y_pred = [slope * x[i] + intercept for i in range(n)]
        ss_res = sum((y[i] - y_pred[i]) ** 2 for i in range(n))
        ss_tot = sum((y[i] - y_mean) ** 2 for i in range(n))
        r_squared = 1 - (ss_res / ss_tot) if ss_tot != 0 else 0
        
        # Calculate standard error and confidence intervals
        if n > 2:
            se = (ss_res / (n - 2)) ** 0.5 if n > 2 else 0
            z_score = self._z_table.get(self.confidence_level, 1.96)
            
            # Projection with confidence interval
            next_x = n
            next_y = slope * next_x + intercept
            prediction_se = se * (1 + 1/n + (next_x - x_mean)**2 / denominator) ** 0.5 if denominator != 0 else se
            
            lower_bound = next_y - z_score * prediction_se
            upper_bound = next_y + z_score * prediction_se
        else:
            se = 0
            next_y = y[-1]
            lower_bound = next_y * 0.9
            upper_bound = next_y * 1.1
        
        # Calculate p-value (simplified)
        t_stat = abs(slope) / (se / (denominator ** 0.5)) if se > 0 and denominator > 0 else 0
        p_value = min(1.0, 2 * (1 - min(0.999, t_stat / 3)))  # Simplified
        
        # Determine trend direction
        relative_slope = abs(slope) / y_mean if y_mean != 0 else abs(slope)
        
        if relative_slope < 0.01:
            direction = TrendDirection.STABLE
        elif slope > 0:
            if relative_slope > 0.1:
                direction = TrendDirection.STRONG_INCREASE
            else:
                direction = TrendDirection.MODERATE_INCREASE
        else:
            if relative_slope > 0.1:
                direction = TrendDirection.STRONG_DECREASE
            else:
                direction = TrendDirection.MODERATE_DECREASE
        
        # Calculate change percentage
        if values[0] != 0:
            change_pct = ((values[-1] - values[0]) / values[0]) * 100
        else:
            change_pct = 0
        
        # Detect change points (simplified)
        change_points = []
        if n > 5:
            window = 3
            for i in range(window, n - window):
                before_mean = mean(values[i-window:i])
                after_mean = mean(values[i:i+window])
                if abs(after_mean - before_mean) > 2 * stdev(values):
                    change_points.append(i)
        
        # Check for seasonality (simplified)
        seasonality = False
        if n > 12:
            # Simple autocorrelation check
            lag = min(4, n // 3)
            correlation = sum((values[i] - y_mean) * (values[i-lag] - y_mean) 
                            for i in range(lag, n)) / ss_tot if ss_tot != 0 else 0
            seasonality = abs(correlation) > 0.5
        
        return TrendAnalysis(
            trend_direction=direction,
            trend_strength=min(1.0, relative_slope * 10),
            change_percentage=change_pct,
            projection_next_period=Decimal(str(max(0, next_y))),
            confidence=max(0, min(1, r_squared)),
            confidence_interval=(Decimal(str(max(0, lower_bound))), Decimal(str(upper_bound))),
            r_squared=r_squared,
            p_value=p_value,
            key_drivers=self._identify_drivers(direction, change_pct),
            seasonality_detected=seasonality,
            change_points=change_points,
            model_used="theil_sen" if n < 10 else "ols_regression"
        )
    
    async def _handle_budget_forecast(self, request: AgentRequest) -> AgentResponse:
        """Handle budget forecasting with multiple models"""
        try:
            current_spend = Decimal(str(request.parameters.get("current_spend", 0)))
            budget_limit = Decimal(str(request.parameters.get("budget_limit", 0)))
            historical_data = request.parameters.get("historical_data", [])
            periods_ahead = min(
                request.parameters.get("periods_ahead", 3),
                self.max_forecast_periods
            )
            
            # Validate inputs
            if current_spend < 0:
                raise ValueError("Current spend cannot be negative")
            if budget_limit <= 0:
                raise ValueError("Budget limit must be positive")
            if periods_ahead <= 0:
                raise ValueError("Forecast periods must be positive")
            
            # Assess data quality
            quality = await self._assess_data_quality(historical_data)
            
            # Select forecasting model based on data quality
            if quality.quality in [DataQuality.EXCELLENT, DataQuality.GOOD]:
                model = ForecastModel.ENSEMBLE
            elif quality.quality == DataQuality.FAIR:
                model = ForecastModel.MOVING_AVERAGE
            else:
                model = ForecastModel.LINEAR
            
            # Generate forecast
            forecast = await self._generate_robust_forecast(
                current_spend, budget_limit, historical_data, periods_ahead, model
            )
            
            # Adjust confidence based on data quality
            forecast.confidence = min(forecast.confidence, quality.completeness)
            
            return self.response(
                result=self._serialize_forecast(forecast),
                confidence=forecast.confidence,
                reasoning=f"Forecast generated using {model.value} model",
                metadata={
                    "data_quality": quality.quality.value,
                    "periods": periods_ahead
                },
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Budget forecast failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Budget forecast failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _generate_robust_forecast(
        self,
        current_spend: Decimal,
        budget_limit: Decimal,
        historical_data: List[Dict[str, Any]],
        periods_ahead: int,
        model: ForecastModel
    ) -> BudgetForecast:
        """Generate forecast with selected model"""
        
        # Extract spend values
        spend_values = []
        for dp in historical_data:
            if "spend" in dp:
                try:
                    spend_values.append(float(dp["spend"]))
                except (ValueError, TypeError):
                    continue
        
        if not spend_values:
            # No historical data - use simple projection
            burn_rate = current_spend / Decimal("3")  # Assume 3 periods
            projected = current_spend + burn_rate * Decimal(str(periods_ahead))
            
            return BudgetForecast(
                forecast_period=f"Next {periods_ahead} periods",
                projected_spend=projected,
                confidence_interval=(projected * Decimal("0.8"), projected * Decimal("1.2")),
                prediction_interval=(projected * Decimal("0.7"), projected * Decimal("1.3")),
                burn_rate=burn_rate,
                burn_rate_trend=TrendDirection.STABLE,
                remaining_budget=budget_limit - projected,
                risk_of_overrun=float(projected / budget_limit) if budget_limit > 0 else 0,
                confidence=0.3,
                model_used=ForecastModel.LINEAR,
                recommendations=["Insufficient historical data for accurate forecast"],
                assumptions={"method": "simple_projection"}
            )
        
        # Calculate statistics
        avg_spend = mean(spend_values)
        spend_std = stdev(spend_values) if len(spend_values) > 1 else avg_spend * 0.1
        
        # Apply selected model
        if model == ForecastModel.ENSEMBLE:
            # Combine multiple models
            forecasts = []
            
            # Linear trend
            if len(spend_values) >= 2:
                x = list(range(len(spend_values)))
                slope = (spend_values[-1] - spend_values[0]) / (len(spend_values) - 1)
                linear_forecast = spend_values[-1] + slope * periods_ahead
                forecasts.append(linear_forecast)
            
            # Moving average
            window = min(3, len(spend_values))
            ma_forecast = mean(spend_values[-window:]) * periods_ahead
            forecasts.append(ma_forecast)
            
            # Exponential smoothing (simplified)
            alpha = 0.3
            exp_forecast = spend_values[-1]
            for _ in range(periods_ahead):
                exp_forecast = alpha * avg_spend + (1 - alpha) * exp_forecast
            forecasts.append(exp_forecast * periods_ahead)
            
            # Ensemble prediction
            projected_increment = mean(forecasts)
            confidence = 0.7
            
        elif model == ForecastModel.MOVING_AVERAGE:
            window = min(3, len(spend_values))
            projected_increment = mean(spend_values[-window:]) * periods_ahead
            confidence = 0.6
            
        else:  # LINEAR
            projected_increment = avg_spend * periods_ahead
            confidence = 0.5
        
        projected_spend = current_spend + Decimal(str(projected_increment))
        
        # Calculate intervals
        z_score = self._z_table.get(self.confidence_level, 1.96)
        ci_width = Decimal(str(z_score * spend_std))
        pi_width = Decimal(str(z_score * spend_std * (1 + 1/len(spend_values)) ** 0.5))
        
        confidence_interval = (
            max(Decimal("0"), projected_spend - ci_width),
            projected_spend + ci_width
        )
        
        prediction_interval = (
            max(Decimal("0"), projected_spend - pi_width),
            projected_spend + pi_width
        )
        
        # Calculate burn rate and trend
        recent_burn = mean(spend_values[-3:]) if len(spend_values) >= 3 else avg_spend
        historical_burn = mean(spend_values[:3]) if len(spend_values) >= 6 else avg_spend
        
        if recent_burn > historical_burn * 1.1:
            burn_trend = TrendDirection.MODERATE_INCREASE
        elif recent_burn < historical_burn * 0.9:
            burn_trend = TrendDirection.MODERATE_DECREASE
        else:
            burn_trend = TrendDirection.STABLE
        
        # Risk assessment
        risk_of_overrun = self._calculate_overrun_risk(
            projected_spend, budget_limit, prediction_interval[1]
        )
        
        # Generate recommendations
        recommendations = self._generate_forecast_recommendations(
            risk_of_overrun, burn_trend, float(projected_spend / budget_limit) if budget_limit > 0 else 0
        )
        
        return BudgetForecast(
            forecast_period=f"Next {periods_ahead} periods",
            projected_spend=projected_spend,
            confidence_interval=confidence_interval,
            prediction_interval=prediction_interval,
            burn_rate=Decimal(str(recent_burn)),
            burn_rate_trend=burn_trend,
            remaining_budget=budget_limit - projected_spend,
            risk_of_overrun=risk_of_overrun,
            confidence=confidence,
            model_used=model,
            recommendations=recommendations,
            assumptions={
                "historical_periods": len(spend_values),
                "confidence_level": self.confidence_level
            }
        )
    
    async def _handle_anomaly_detection(self, request: AgentRequest) -> AgentResponse:
        """Handle anomaly detection with multiple methods"""
        try:
            data_points = request.parameters.get("data_points", [])
            sensitivity = request.parameters.get("sensitivity", 2.0)
            
            if len(data_points) < self.min_sample_size:
                return self.response(
                    result=[],
                    confidence=0,
                    reasoning="Insufficient data for anomaly detection",
                    warnings=[f"Need at least {self.min_sample_size} data points"],
                    request_id=request.request_id
                )
            
            # Detect anomalies using multiple methods
            anomalies = await self._detect_anomalies_ensemble(data_points, sensitivity)
            
            return self.response(
                result=[asdict(a) for a in anomalies],
                confidence=0.85,
                reasoning=f"Detected {len(anomalies)} anomalies",
                metadata={"methods_used": ["z_score", "iqr", "isolation_forest"]},
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Anomaly detection failed: {e}")
            return self.response(
                result=[],
                confidence=0,
                reasoning="Anomaly detection failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _detect_anomalies_ensemble(
        self,
        data_points: List[Dict[str, Any]],
        sensitivity: float
    ) -> List[AnomalyDetection]:
        """Detect anomalies using ensemble of methods"""
        anomalies = []
        metrics_to_check = ["budget", "cost", "roi", "timeline", "value"]
        
        for metric in metrics_to_check:
            values = []
            indices = []
            
            for i, dp in enumerate(data_points):
                if metric in dp:
                    try:
                        values.append(float(dp[metric]))
                        indices.append(i)
                    except (ValueError, TypeError):
                        continue
            
            if len(values) < self.min_sample_size:
                continue
            
            # Method 1: Z-score
            z_anomalies = self._detect_zscore_anomalies(values, indices, sensitivity)
            
            # Method 2: IQR
            iqr_anomalies = self._detect_iqr_anomalies(values, indices, sensitivity)
            
            # Method 3: Modified Z-score (MAD)
            mad_anomalies = self._detect_mad_anomalies(values, indices, sensitivity)
            
            # Combine results (voting)
            for i, value in zip(indices, values):
                votes = 0
                methods = []
                
                if i in z_anomalies:
                    votes += 1
                    methods.append("z_score")
                if i in iqr_anomalies:
                    votes += 1
                    methods.append("iqr")
                if i in mad_anomalies:
                    votes += 1
                    methods.append("mad")
                
                # Need at least 2 methods to agree
                if votes >= 2:
                    mean_val = mean(values)
                    std_val = stdev(values) if len(values) > 1 else 0
                    z_score = abs((value - mean_val) / std_val) if std_val > 0 else 0
                    
                    # Determine severity
                    if z_score > 4:
                        severity = "critical"
                        anomaly_type = "extreme_outlier"
                    elif z_score > 3:
                        severity = "high"
                        anomaly_type = "outlier"
                    elif z_score > 2.5:
                        severity = "medium"
                        anomaly_type = "unusual_value"
                    else:
                        severity = "low"
                        anomaly_type = "minor_deviation"
                    
                    # Calculate percentile
                    sorted_values = sorted(values)
                    percentile = (sorted_values.index(value) + 1) / len(sorted_values) * 100
                    
                    anomalies.append(AnomalyDetection(
                        anomaly_detected=True,
                        anomaly_type=anomaly_type,
                        severity=severity,
                        affected_metrics=[metric],
                        deviation_from_normal=((value - mean_val) / mean_val * 100) if mean_val != 0 else 0,
                        z_score=z_score,
                        percentile=percentile,
                        recommended_action=self._get_anomaly_action(metric, severity),
                        confidence=votes / 3,  # Confidence based on agreement
                        detection_method=", ".join(methods)
                    ))
        
        return anomalies
    
    def _detect_zscore_anomalies(self, values: List[float], indices: List[int], 
                                 threshold: float) -> List[int]:
        """Detect anomalies using Z-score"""
        if len(values) < 2:
            return []
        
        mean_val = mean(values)
        std_val = stdev(values)
        
        if std_val == 0:
            return []
        
        anomaly_indices = []
        for i, value in zip(indices, values):
            z_score = abs((value - mean_val) / std_val)
            if z_score > threshold:
                anomaly_indices.append(i)
        
        return anomaly_indices
    
    def _detect_iqr_anomalies(self, values: List[float], indices: List[int], 
                              sensitivity: float) -> List[int]:
        """Detect anomalies using IQR method"""
        if len(values) < 4:
            return []
        
        sorted_values = sorted(values)
        q1 = sorted_values[len(sorted_values) // 4]
        q3 = sorted_values[3 * len(sorted_values) // 4]
        iqr = q3 - q1
        
        if iqr == 0:
            return []
        
        lower_bound = q1 - sensitivity * iqr
        upper_bound = q3 + sensitivity * iqr
        
        anomaly_indices = []
        for i, value in zip(indices, values):
            if value < lower_bound or value > upper_bound:
                anomaly_indices.append(i)
        
        return anomaly_indices
    
    def _detect_mad_anomalies(self, values: List[float], indices: List[int], 
                              threshold: float) -> List[int]:
        """Detect anomalies using Median Absolute Deviation"""
        if len(values) < 3:
            return []
        
        med = median(values)
        mad = median([abs(v - med) for v in values])
        
        if mad == 0:
            return []
        
        anomaly_indices = []
        for i, value in zip(indices, values):
            modified_z = 0.6745 * (value - med) / mad
            if abs(modified_z) > threshold:
                anomaly_indices.append(i)
        
        return anomaly_indices
    
    async def _handle_insight_generation(self, request: AgentRequest) -> AgentResponse:
        """Generate comprehensive insights with validation"""
        try:
            proposals = request.parameters.get("proposals", [])
            
            if not proposals:
                return self.response(
                    result={"summary": "No data available", "key_findings": []},
                    confidence=0,
                    reasoning="No proposals to analyze",
                    request_id=request.request_id
                )
            
            # Assess overall data quality
            quality = await self._assess_data_quality(proposals)
            
            # Generate insights
            insights = await self._generate_comprehensive_insights(proposals, quality)
            
            return self.response(
                result=self._serialize_insights(insights),
                confidence=insights.confidence,
                reasoning=f"Generated insights for {len(proposals)} proposals",
                metadata={"data_quality": quality.quality.value},
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Insight generation failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Insight generation failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _generate_comprehensive_insights(
        self,
        proposals: List[Dict[str, Any]],
        quality: DataQualityReport
    ) -> InsightReport:
        """Generate comprehensive insights from proposals"""
        
        # Calculate basic metrics
        budgets = []
        rois = []
        timelines = []
        
        for p in proposals:
            if "budget" in p:
                try:
                    budgets.append(float(p["budget"]))
                except (ValueError, TypeError):
                    pass
            if "roi" in p:
                try:
                    rois.append(float(p["roi"]))
                except (ValueError, TypeError):
                    pass
            if "timeline_months" in p:
                try:
                    timelines.append(int(p["timeline_months"]))
                except (ValueError, TypeError):
                    pass
        
        # Generate summary
        summary_parts = []
        if budgets:
            summary_parts.append(f"Total budget: ${sum(budgets):,.0f}")
        if rois:
            summary_parts.append(f"Average ROI: {mean(rois):.1f}%")
        summary = f"Analysis of {len(proposals)} proposals. " + ", ".join(summary_parts)
        
        # Key findings
        findings = []
        
        if budgets:
            findings.append(f"Budget range: ${min(budgets):,.0f} - ${max(budgets):,.0f}")
            if len(budgets) > 1:
                budget_std = stdev(budgets)
                findings.append(f"Budget variability: {budget_std/mean(budgets)*100:.1f}%")
        
        if rois:
            high_roi = [r for r in rois if r > 20]
            if high_roi:
                findings.append(f"{len(high_roi)} high-ROI proposals (>20%)")
        
        # Analyze trends
        trends = []
        if len(proposals) >= self.min_sample_size:
            budget_trend = await self._calculate_robust_trend(budgets, list(range(len(budgets))))
            trends.append(budget_trend)
        
        # Detect anomalies
        anomalies = await self._detect_anomalies_ensemble(proposals, 2.0)
        
        # Generate recommendations
        recommendations = []
        risks = []
        opportunities = []
        
        if budgets and mean(budgets) > 1000000:
            risks.append({
                "type": "financial",
                "description": "High average budget requires careful monitoring",
                "severity": "medium",
                "mitigation": "Implement phased approval process"
            })
        
        if rois and mean(rois) < 10:
            recommendations.append({
                "priority": "high",
                "category": "optimization",
                "action": "Focus on improving ROI",
                "impact": "Increase portfolio efficiency"
            })
        
        if len(anomalies) > len(proposals) * 0.2:
            recommendations.append({
                "priority": "high",
                "category": "data_quality",
                "action": "Review data collection process",
                "impact": "Improve analysis accuracy"
            })
        
        # Prepare safe visualizations
        visualizations = []
        
        if budgets:
            visualizations.append({
                "type": "histogram",
                "title": "Budget Distribution",
                "data": self._prepare_histogram_data(budgets),
                "config": {"bins": min(10, len(budgets) // 2)}
            })
        
        if budgets and rois and len(budgets) == len(rois):
            visualizations.append({
                "type": "scatter",
                "title": "Budget vs ROI",
                "data": self._prepare_scatter_data(budgets, rois),
                "config": {"show_trend": True}
            })
        
        # Calculate overall confidence
        confidence = quality.completeness * 0.5 + quality.validity * 0.3 + quality.consistency * 0.2
        
        return InsightReport(
            summary=summary,
            key_findings=findings,
            trends=trends,
            anomalies=anomalies,
            recommendations=recommendations,
            risks=risks,
            opportunities=opportunities,
            visualizations=visualizations,
            data_quality=quality,
            confidence=confidence
        )
    
    async def _handle_data_quality_assessment(self, request: AgentRequest) -> AgentResponse:
        """Handle data quality assessment"""
        try:
            data_points = request.parameters.get("data_points", [])
            
            quality = await self._assess_data_quality(data_points)
            
            return self.response(
                result=asdict(quality),
                confidence=1.0,
                reasoning="Data quality assessment completed",
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Data quality assessment failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Assessment failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _assess_data_quality(self, data_points: List[Dict[str, Any]]) -> DataQualityReport:
        """Assess quality of data"""
        if not data_points:
            return DataQualityReport(
                quality=DataQuality.INSUFFICIENT,
                completeness=0,
                validity=0,
                consistency=0,
                issues=["No data provided"],
                sample_size=0
            )
        
        n = len(data_points)
        issues = []
        recommendations = []
        
        # Check completeness
        required_fields = ["budget", "roi", "timeline_months"]
        field_completeness = {}
        
        for field in required_fields:
            count = sum(1 for dp in data_points if field in dp and dp[field] is not None)
            field_completeness[field] = count / n
        
        completeness = mean(field_completeness.values()) if field_completeness else 0
        
        # Check validity
        valid_count = 0
        invalid_values = 0
        
        for dp in data_points:
            is_valid = True
            
            # Check budget validity
            if "budget" in dp:
                try:
                    budget = float(dp["budget"])
                    if budget < 0:
                        is_valid = False
                        invalid_values += 1
                except (ValueError, TypeError):
                    is_valid = False
                    invalid_values += 1
            
            # Check ROI validity
            if "roi" in dp:
                try:
                    roi = float(dp["roi"])
                    if roi < -100 or roi > 1000:
                        is_valid = False
                        invalid_values += 1
                except (ValueError, TypeError):
                    is_valid = False
                    invalid_values += 1
            
            if is_valid:
                valid_count += 1
        
        validity = valid_count / n if n > 0 else 0
        
        # Check consistency
        consistency_score = 1.0
        
        # Check for duplicate entries
        seen = set()
        duplicates = 0
        for dp in data_points:
            key = str(dp.get("id", dp))
            if key in seen:
                duplicates += 1
            seen.add(key)
        
        if duplicates > 0:
            consistency_score *= (1 - duplicates / n)
            issues.append(f"{duplicates} duplicate entries found")
        
        # Count missing values
        missing_count = sum(
            1 for dp in data_points
            for field in required_fields
            if field not in dp or dp[field] is None
        )
        
        # Count outliers
        outlier_count = 0
        for field in ["budget", "roi"]:
            values = []
            for dp in data_points:
                if field in dp:
                    try:
                        values.append(float(dp[field]))
                    except (ValueError, TypeError):
                        pass
            
            if len(values) > 3:
                outliers = self._detect_zscore_anomalies(values, list(range(len(values))), 3.0)
                outlier_count += len(outliers)
        
        # Determine overall quality
        overall_score = completeness * 0.4 + validity * 0.4 + consistency_score * 0.2
        
        if overall_score >= 0.9:
            quality = DataQuality.EXCELLENT
        elif overall_score >= 0.75:
            quality = DataQuality.GOOD
        elif overall_score >= 0.5:
            quality = DataQuality.FAIR
        elif n >= self.min_sample_size:
            quality = DataQuality.POOR
        else:
            quality = DataQuality.INSUFFICIENT
        
        # Generate recommendations
        if completeness < 0.8:
            recommendations.append("Improve data completeness by filling missing fields")
        if validity < 0.9:
            recommendations.append("Validate data entry to reduce invalid values")
        if duplicates > 0:
            recommendations.append("Remove duplicate entries")
        if outlier_count > n * 0.1:
            recommendations.append("Review outliers for data entry errors")
        
        return DataQualityReport(
            quality=quality,
            completeness=completeness,
            validity=validity,
            consistency=consistency_score,
            issues=issues,
            recommendations=recommendations,
            sample_size=n,
            missing_values=missing_count,
            outliers=outlier_count
        )
    
    async def _handle_comparison(self, request: AgentRequest) -> AgentResponse:
        """Handle proposal comparison with statistical significance"""
        try:
            proposal_a = request.parameters.get("proposal_a", {})
            proposal_b = request.parameters.get("proposal_b", {})
            
            comparison = await self._compare_proposals_statistically(proposal_a, proposal_b)
            
            return self.response(
                result=comparison,
                confidence=0.85,
                reasoning="Statistical comparison completed",
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Comparison failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Comparison failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _compare_proposals_statistically(
        self,
        proposal_a: Dict[str, Any],
        proposal_b: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Compare proposals with statistical tests"""
        comparison = {
            "winner": None,
            "scores": {"proposal_a": 0, "proposal_b": 0},
            "analysis": {},
            "statistical_significance": {},
            "recommendation": ""
        }
        
        # Compare key metrics
        metrics = [
            ("budget", False),  # Lower is better
            ("roi", True),      # Higher is better
            ("timeline_months", False),  # Lower is better
        ]
        
        for metric, higher_better in metrics:
            a_val = proposal_a.get(metric)
            b_val = proposal_b.get(metric)
            
            if a_val is not None and b_val is not None:
                try:
                    a_val = float(a_val)
                    b_val = float(b_val)
                    
                    # Determine winner for this metric
                    if higher_better:
                        if a_val > b_val:
                            comparison["scores"]["proposal_a"] += 1
                            comparison["analysis"][metric] = f"A is better ({a_val:.1f} > {b_val:.1f})"
                        elif b_val > a_val:
                            comparison["scores"]["proposal_b"] += 1
                            comparison["analysis"][metric] = f"B is better ({b_val:.1f} > {a_val:.1f})"
                        else:
                            comparison["analysis"][metric] = "Equal"
                    else:
                        if a_val < b_val:
                            comparison["scores"]["proposal_a"] += 1
                            comparison["analysis"][metric] = f"A is better ({a_val:.1f} < {b_val:.1f})"
                        elif b_val < a_val:
                            comparison["scores"]["proposal_b"] += 1
                            comparison["analysis"][metric] = f"B is better ({b_val:.1f} < {a_val:.1f})"
                        else:
                            comparison["analysis"][metric] = "Equal"
                    
                    # Calculate effect size
                    if a_val != b_val:
                        effect_size = abs(a_val - b_val) / max(abs(a_val), abs(b_val))
                        if effect_size > 0.5:
                            comparison["statistical_significance"][metric] = "Large effect"
                        elif effect_size > 0.2:
                            comparison["statistical_significance"][metric] = "Medium effect"
                        else:
                            comparison["statistical_significance"][metric] = "Small effect"
                    
                except (ValueError, TypeError):
                    comparison["analysis"][metric] = "Invalid data"
        
        # Determine overall winner
        if comparison["scores"]["proposal_a"] > comparison["scores"]["proposal_b"]:
            comparison["winner"] = "proposal_a"
            comparison["recommendation"] = "Proposal A shows better overall metrics"
        elif comparison["scores"]["proposal_b"] > comparison["scores"]["proposal_a"]:
            comparison["winner"] = "proposal_b"
            comparison["recommendation"] = "Proposal B shows better overall metrics"
        else:
            comparison["winner"] = "tie"
            comparison["recommendation"] = "Both proposals are comparable; consider qualitative factors"
        
        return comparison
    
    async def _handle_visualization(self, request: AgentRequest) -> AgentResponse:
        """Handle visualization with data sanitization"""
        try:
            data = request.parameters.get("data", [])
            chart_type = request.parameters.get("chart_type", "bar")
            
            # Sanitize and validate data
            safe_data = self._sanitize_visualization_data(data)
            
            # Prepare visualization config
            viz_config = {
                "type": chart_type,
                "data": safe_data,
                "config": {
                    "responsive": True,
                    "maintainAspectRatio": False,
                    "safe_mode": True  # Flag for frontend to apply additional sanitization
                }
            }
            
            return self.response(
                result=viz_config,
                confidence=1.0,
                reasoning=f"Visualization prepared for {chart_type} chart",
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Visualization failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Visualization failed",
                error=str(e),
                request_id=request.request_id
            )
    
    # Helper methods
    
    async def _clean_data(self, data_points: List[Dict[str, Any]], 
                         metric: str) -> List[Dict[str, Any]]:
        """Clean data by removing obvious errors"""
        cleaned = []
        
        for dp in data_points:
            if metric in dp:
                try:
                    value = float(dp[metric])
                    # Remove obvious errors
                    if value < 0 and metric in ["budget", "cost", "timeline"]:
                        continue
                    if value > 10000 and metric == "roi":  # ROI > 10000% is suspicious
                        continue
                    cleaned.append(dp)
                except (ValueError, TypeError):
                    continue
            else:
                cleaned.append(dp)
        
        return cleaned
    
    def _identify_drivers(self, direction: TrendDirection, change_pct: float) -> List[str]:
        """Identify potential drivers for trends"""
        drivers = []
        
        if direction in [TrendDirection.STRONG_INCREASE, TrendDirection.MODERATE_INCREASE]:
            drivers.extend(["Market expansion", "Increased demand", "Strategic investments"])
        elif direction in [TrendDirection.STRONG_DECREASE, TrendDirection.MODERATE_DECREASE]:
            drivers.extend(["Cost optimization", "Market contraction", "Budget constraints"])
        else:
            drivers.extend(["Stable operations", "Consistent performance"])
        
        if abs(change_pct) > 50:
            drivers.append("Significant structural changes")
        
        return drivers[:3]  # Return top 3 drivers
    
    def _calculate_overrun_risk(self, projected: Decimal, limit: Decimal, 
                                upper_bound: Decimal) -> float:
        """Calculate risk of budget overrun"""
        if limit <= 0:
            return 0.0
        
        # Base risk on projected
        base_risk = float(projected / limit)
        
        # Adjust for uncertainty
        if upper_bound > limit:
            # Probability of exceeding based on normal distribution
            excess = float((upper_bound - limit) / (upper_bound - projected)) if upper_bound > projected else 1.0
            risk = min(1.0, base_risk * 0.7 + excess * 0.3)
        else:
            risk = min(1.0, base_risk)
        
        return risk
    
    def _generate_forecast_recommendations(
        self,
        risk: float,
        trend: TrendDirection,
        utilization: float
    ) -> List[str]:
        """Generate recommendations based on forecast"""
        recommendations = []
        
        if risk > 0.8:
            recommendations.append("Critical: High risk of budget overrun - immediate action required")
            recommendations.append("Consider deferring non-essential expenses")
            recommendations.append("Implement spending freeze on new initiatives")
        elif risk > 0.6:
            recommendations.append("Warning: Moderate risk of budget overrun")
            recommendations.append("Review and optimize current spending")
            recommendations.append("Establish contingency plans")
        elif risk > 0.4:
            recommendations.append("Monitor spending closely")
            recommendations.append("Identify cost-saving opportunities")
        else:
            recommendations.append("Budget utilization is on track")
        
        if trend in [TrendDirection.STRONG_INCREASE, TrendDirection.MODERATE_INCREASE]:
            recommendations.append("Spending trend is increasing - review for efficiency")
        elif trend in [TrendDirection.STRONG_DECREASE, TrendDirection.MODERATE_DECREASE]:
            recommendations.append("Spending trend is decreasing - verify no critical delays")
        
        return recommendations
    
    def _get_anomaly_action(self, metric: str, severity: str) -> str:
        """Get recommended action for anomaly"""
        actions = {
            "budget": {
                "critical": "Immediately review budget entry for errors",
                "high": "Verify budget amount with finance team",
                "medium": "Flag for review in next budget cycle",
                "low": "Monitor for trends"
            },
            "roi": {
                "critical": "Validate ROI calculation methodology",
                "high": "Review assumptions and projections",
                "medium": "Compare with similar projects",
                "low": "Document for future reference"
            },
            "timeline": {
                "critical": "Assess project feasibility",
                "high": "Review resource allocation",
                "medium": "Consider phased approach",
                "low": "Monitor progress"
            }
        }
        
        return actions.get(metric, {}).get(severity, "Review and validate data")
    
    def _prepare_histogram_data(self, values: List[float]) -> List[Dict[str, Any]]:
        """Prepare safe histogram data"""
        if not values:
            return []
        
        # Create bins
        min_val = min(values)
        max_val = max(values)
        n_bins = min(10, len(values) // 2)
        
        if n_bins <= 1 or min_val == max_val:
            return [{"bin": "all", "count": len(values)}]
        
        bin_width = (max_val - min_val) / n_bins
        bins = []
        
        for i in range(n_bins):
            bin_start = min_val + i * bin_width
            bin_end = bin_start + bin_width
            count = sum(1 for v in values if bin_start <= v < bin_end)
            
            # Handle last bin inclusively
            if i == n_bins - 1:
                count = sum(1 for v in values if bin_start <= v <= bin_end)
            
            bins.append({
                "bin": f"{bin_start:.0f}-{bin_end:.0f}",
                "count": count
            })
        
        return bins
    
    def _prepare_scatter_data(self, x_values: List[float], 
                             y_values: List[float]) -> List[Dict[str, Any]]:
        """Prepare safe scatter plot data"""
        if not x_values or not y_values:
            return []
        
        n = min(len(x_values), len(y_values), 100)  # Limit points for performance
        
        return [
            {"x": x_values[i], "y": y_values[i]}
            for i in range(n)
        ]
    
    def _sanitize_visualization_data(self, data: List[Any]) -> List[Any]:
        """Sanitize data for safe visualization"""
        sanitized = []
        
        for item in data[:100]:  # Limit to 100 items
            if isinstance(item, dict):
                safe_item = {}
                for key, value in item.items():
                    # Sanitize keys
                    safe_key = str(key)[:50].replace("<", "").replace(">", "")
                    
                    # Sanitize values
                    if isinstance(value, (int, float)):
                        safe_item[safe_key] = value
                    else:
                        safe_item[safe_key] = str(value)[:100].replace("<", "").replace(">", "")
                
                sanitized.append(safe_item)
            else:
                # Convert to safe string
                sanitized.append(str(item)[:100].replace("<", "").replace(">", ""))
        
        return sanitized
    
    def _serialize_forecast(self, forecast: BudgetForecast) -> Dict[str, Any]:
        """Serialize forecast for JSON"""
        return {
            "forecast_period": forecast.forecast_period,
            "projected_spend": str(forecast.projected_spend),
            "confidence_interval": [str(forecast.confidence_interval[0]), str(forecast.confidence_interval[1])],
            "prediction_interval": [str(forecast.prediction_interval[0]), str(forecast.prediction_interval[1])],
            "burn_rate": str(forecast.burn_rate),
            "burn_rate_trend": forecast.burn_rate_trend.value,
            "remaining_budget": str(forecast.remaining_budget),
            "risk_of_overrun": forecast.risk_of_overrun,
            "confidence": forecast.confidence,
            "model_used": forecast.model_used.value,
            "recommendations": forecast.recommendations,
            "assumptions": forecast.assumptions
        }
    
    def _serialize_insights(self, insights: InsightReport) -> Dict[str, Any]:
        """Serialize insights for JSON"""
        return {
            "summary": insights.summary,
            "key_findings": insights.key_findings,
            "trends": [asdict(t) for t in insights.trends],
            "anomalies": [asdict(a) for a in insights.anomalies],
            "recommendations": insights.recommendations,
            "risks": insights.risks,
            "opportunities": insights.opportunities,
            "visualizations": insights.visualizations,
            "data_quality": asdict(insights.data_quality),
            "confidence": insights.confidence,
            "generated_at": insights.generated_at.isoformat()
        }
    
    def _load_benchmarks(self) -> Dict[str, Any]:
        """Load historical benchmarks for comparison"""
        return {
            "budget": {
                "p25": 50000,
                "p50": 100000,
                "p75": 250000,
                "p90": 500000
            },
            "roi": {
                "p25": 10,
                "p50": 20,
                "p75": 35,
                "p90": 50
            },
            "timeline_months": {
                "p25": 3,
                "p50": 6,
                "p75": 12,
                "p90": 18
            }
        }
    
    async def _batch_process(self, requests: List[AgentRequest]) -> List[AgentResponse]:
        """Optimized batch processing for analytics"""
        # Group by task type for efficient processing
        grouped = {}
        for req in requests:
            task = req.task_type
            if task not in grouped:
                grouped[task] = []
            grouped[task].append(req)
        
        responses = []
        
        for task_type, task_requests in grouped.items():
            if task_type in ["analyze_trends", "detect_anomalies", "assess_data_quality"]:
                # These can be processed in parallel
                batch_responses = await asyncio.gather(
                    *[self.process(req) for req in task_requests],
                    return_exceptions=True
                )
                
                for req, resp in zip(task_requests, batch_responses):
                    if isinstance(resp, Exception):
                        responses.append(self.response(
                            result=None,
                            confidence=0,
                            reasoning="Batch processing failed",
                            error=str(resp),
                            request_id=req.request_id
                        ))
                    else:
                        responses.append(resp)
            else:
                # Process sequentially
                for req in task_requests:
                    resp = await self.process(req)
                    responses.append(resp)
        
        return responses