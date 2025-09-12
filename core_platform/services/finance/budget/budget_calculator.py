"""
Budget Calculator

Handles complex budget calculations and forecasting.
"""

from typing import Dict, Any, List, Optional
from decimal import Decimal
from datetime import date, datetime, timedelta
import statistics


class BudgetCalculator:
    """Calculator for budget operations and forecasting."""
    
    def calculate_utilization(
        self,
        used_amount: Decimal,
        total_amount: Decimal
    ) -> float:
        """
        Calculate budget utilization percentage.
        """
        if total_amount == 0:
            return 0.0
        
        return float((used_amount / total_amount) * 100)
    
    def calculate_burn_rate(
        self,
        spent_amount: Decimal,
        days_elapsed: int,
        total_days: int
    ) -> Dict[str, Any]:
        """
        Calculate budget burn rate and projections.
        """
        if days_elapsed == 0:
            return {
                "daily_burn_rate": 0,
                "monthly_burn_rate": 0,
                "projected_total": 0,
                "days_remaining": total_days
            }
        
        daily_burn = spent_amount / days_elapsed
        monthly_burn = daily_burn * 30
        projected_total = daily_burn * total_days
        
        return {
            "daily_burn_rate": float(daily_burn),
            "monthly_burn_rate": float(monthly_burn),
            "projected_total": float(projected_total),
            "days_remaining": total_days - days_elapsed
        }
    
    def calculate_forecast(
        self,
        historical_data: Dict[str, Any],
        months_ahead: int = 3
    ) -> Dict[str, Any]:
        """
        Calculate budget forecast based on historical spending patterns.
        """
        avg_monthly_spend = historical_data.get("average_monthly_spend", 0)
        growth_rate = historical_data.get("growth_rate", 0)
        current_utilization = historical_data.get("current_utilization", 0)
        
        forecast_data = []
        cumulative_spend = 0
        
        for month in range(1, months_ahead + 1):
            # Apply growth rate
            month_spend = avg_monthly_spend * (1 + growth_rate) ** month
            cumulative_spend += month_spend
            
            forecast_data.append({
                "month": month,
                "projected_spend": month_spend,
                "cumulative_spend": cumulative_spend,
                "projected_utilization": current_utilization + (month * 5)  # Simple projection
            })
        
        # Determine if budget will be exceeded
        total_budget = historical_data.get("total_budget", 0)
        projected_overrun = cumulative_spend > (total_budget * 0.9)  # 90% threshold
        
        return {
            "months_forecasted": months_ahead,
            "forecast_data": forecast_data,
            "total_projected_spend": cumulative_spend,
            "projected_overrun": projected_overrun,
            "recommended_action": self._get_forecast_recommendation(
                projected_overrun,
                current_utilization
            )
        }
    
    def calculate_variance(
        self,
        planned_amount: Decimal,
        actual_amount: Decimal
    ) -> Dict[str, Any]:
        """
        Calculate budget variance.
        """
        variance = actual_amount - planned_amount
        
        if planned_amount > 0:
            variance_percentage = (variance / planned_amount) * 100
        else:
            variance_percentage = 0
        
        return {
            "planned": float(planned_amount),
            "actual": float(actual_amount),
            "variance": float(variance),
            "variance_percentage": float(variance_percentage),
            "status": self._get_variance_status(variance_percentage)
        }
    
    def calculate_allocation_efficiency(
        self,
        allocations: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Calculate budget allocation efficiency metrics.
        """
        if not allocations:
            return {
                "efficiency_score": 0,
                "utilization_distribution": "none",
                "recommendations": []
            }
        
        utilizations = [a.get("utilization", 0) for a in allocations]
        
        # Calculate statistics
        avg_utilization = statistics.mean(utilizations)
        std_dev = statistics.stdev(utilizations) if len(utilizations) > 1 else 0
        
        # Calculate efficiency score (0-100)
        # High score = good utilization with low variance
        if avg_utilization > 0:
            efficiency_score = min(100, (avg_utilization * (100 - std_dev)) / 100)
        else:
            efficiency_score = 0
        
        # Determine distribution pattern
        if std_dev < 10:
            distribution = "balanced"
        elif std_dev < 25:
            distribution = "moderate"
        else:
            distribution = "unbalanced"
        
        return {
            "efficiency_score": round(efficiency_score, 2),
            "average_utilization": round(avg_utilization, 2),
            "standard_deviation": round(std_dev, 2),
            "utilization_distribution": distribution,
            "recommendations": self._get_efficiency_recommendations(
                avg_utilization,
                std_dev,
                allocations
            )
        }
    
    def calculate_commitment_impact(
        self,
        current_budget: Decimal,
        committed_amount: Decimal,
        pending_commitments: Decimal
    ) -> Dict[str, Any]:
        """
        Calculate impact of commitments on available budget.
        """
        total_commitments = committed_amount + pending_commitments
        available_after_commitments = current_budget - total_commitments
        
        commitment_ratio = (total_commitments / current_budget * 100) if current_budget > 0 else 0
        
        return {
            "current_budget": float(current_budget),
            "committed_amount": float(committed_amount),
            "pending_commitments": float(pending_commitments),
            "total_commitments": float(total_commitments),
            "available_after_commitments": float(available_after_commitments),
            "commitment_ratio": round(commitment_ratio, 2),
            "risk_level": self._assess_commitment_risk(commitment_ratio)
        }
    
    def calculate_roi_metrics(
        self,
        investment_amount: Decimal,
        expected_returns: Decimal,
        timeframe_months: int
    ) -> Dict[str, Any]:
        """
        Calculate ROI metrics for budget investments.
        """
        if investment_amount == 0:
            return {
                "roi_percentage": 0,
                "monthly_roi": 0,
                "payback_period_months": 0,
                "net_present_value": 0
            }
        
        roi = ((expected_returns - investment_amount) / investment_amount) * 100
        monthly_roi = roi / timeframe_months if timeframe_months > 0 else 0
        
        # Simple payback period calculation
        if expected_returns > investment_amount:
            monthly_return = (expected_returns - investment_amount) / timeframe_months
            if monthly_return > 0:
                payback_period = float(investment_amount) / float(monthly_return)
            else:
                payback_period = 0
        else:
            payback_period = 0
        
        # Simplified NPV (without discount rate for now)
        npv = float(expected_returns - investment_amount)
        
        return {
            "roi_percentage": round(roi, 2),
            "monthly_roi": round(monthly_roi, 2),
            "payback_period_months": round(payback_period, 1),
            "net_present_value": round(npv, 2),
            "investment_grade": self._get_investment_grade(roi)
        }
    
    def calculate_seasonal_adjustments(
        self,
        base_budget: Decimal,
        month: int,
        seasonal_factors: Optional[Dict[int, float]] = None
    ) -> Dict[str, Any]:
        """
        Calculate seasonal adjustments for budget planning.
        """
        # Default seasonal factors if not provided
        if not seasonal_factors:
            seasonal_factors = {
                1: 0.9,   # January - Lower after holidays
                2: 0.95,  # February
                3: 1.1,   # March - Fiscal year end for many
                4: 1.0,   # April - New fiscal year
                5: 1.0,   # May
                6: 1.05,  # June - Mid-year
                7: 0.95,  # July
                8: 0.9,   # August - Vacation season
                9: 1.1,   # September - Q3 push
                10: 1.15, # October - Q4 planning
                11: 1.2,  # November - Year-end rush
                12: 1.25  # December - Maximum spending
            }
        
        factor = seasonal_factors.get(month, 1.0)
        adjusted_budget = base_budget * Decimal(str(factor))
        
        return {
            "base_budget": float(base_budget),
            "seasonal_factor": factor,
            "adjusted_budget": float(adjusted_budget),
            "adjustment_amount": float(adjusted_budget - base_budget),
            "month": month,
            "season": self._get_season(month)
        }
    
    # Private helper methods
    
    def _get_variance_status(self, variance_percentage: float) -> str:
        """Determine variance status based on percentage."""
        if variance_percentage < -10:
            return "significantly_under"
        elif variance_percentage < 0:
            return "under_budget"
        elif variance_percentage == 0:
            return "on_budget"
        elif variance_percentage < 10:
            return "slightly_over"
        else:
            return "significantly_over"
    
    def _get_forecast_recommendation(
        self,
        projected_overrun: bool,
        current_utilization: float
    ) -> str:
        """Get recommendation based on forecast."""
        if projected_overrun:
            return "Review and reduce non-critical spending immediately"
        elif current_utilization > 75:
            return "Monitor spending closely and prepare contingency plans"
        elif current_utilization > 50:
            return "On track - continue monitoring"
        else:
            return "Budget is underutilized - consider reallocation"
    
    def _get_efficiency_recommendations(
        self,
        avg_utilization: float,
        std_dev: float,
        allocations: List[Dict[str, Any]]
    ) -> List[str]:
        """Generate efficiency recommendations."""
        recommendations = []
        
        if avg_utilization < 50:
            recommendations.append("Overall utilization is low - review allocation strategy")
        
        if std_dev > 25:
            recommendations.append("High variance in utilization - rebalance allocations")
        
        # Find over and under utilized departments
        for allocation in allocations:
            util = allocation.get("utilization", 0)
            if util > 90:
                recommendations.append(
                    f"Department {allocation.get('name', 'Unknown')} is over-utilized - consider increasing allocation"
                )
            elif util < 30:
                recommendations.append(
                    f"Department {allocation.get('name', 'Unknown')} is under-utilized - review requirements"
                )
        
        return recommendations[:3]  # Return top 3 recommendations
    
    def _assess_commitment_risk(self, commitment_ratio: float) -> str:
        """Assess risk level based on commitment ratio."""
        if commitment_ratio < 50:
            return "low"
        elif commitment_ratio < 75:
            return "moderate"
        elif commitment_ratio < 90:
            return "high"
        else:
            return "critical"
    
    def _get_investment_grade(self, roi_percentage: float) -> str:
        """Determine investment grade based on ROI."""
        if roi_percentage >= 30:
            return "excellent"
        elif roi_percentage >= 20:
            return "good"
        elif roi_percentage >= 10:
            return "fair"
        elif roi_percentage >= 0:
            return "poor"
        else:
            return "negative"
    
    def _get_season(self, month: int) -> str:
        """Get season name for a month."""
        if month in [12, 1, 2]:
            return "winter"
        elif month in [3, 4, 5]:
            return "spring"
        elif month in [6, 7, 8]:
            return "summer"
        else:
            return "autumn"