"""
Budget Management for LLM Usage
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Callable
from enum import Enum


class BudgetPeriod(Enum):
    """Budget period types"""
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"
    CUSTOM = "custom"


class AlertLevel(Enum):
    """Alert severity levels"""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class BudgetAlert:
    """Budget alert notification"""
    timestamp: datetime
    user_id: str
    level: AlertLevel
    message: str
    current_spend: float
    budget_limit: float
    percentage_used: float
    period: BudgetPeriod


@dataclass
class BudgetStatus:
    """Current budget status"""
    user_id: str
    period: BudgetPeriod
    limit: float
    spent: float
    remaining: float
    percentage_used: float
    is_exceeded: bool
    alerts_triggered: List[AlertLevel]
    reset_date: datetime
    

class BudgetManager:
    """Manage budgets and spending limits"""
    
    def __init__(self):
        self.budgets: Dict[str, Dict[BudgetPeriod, float]] = {}
        self.alert_thresholds = {
            AlertLevel.INFO: 0.5,      # 50%
            AlertLevel.WARNING: 0.8,    # 80%
            AlertLevel.CRITICAL: 0.95,  # 95%
        }
        self.alerts: List[BudgetAlert] = []
        self.spending_cache: Dict[str, Dict[str, float]] = {}
        self.alert_callbacks: List[Callable[[BudgetAlert], None]] = []
        
    def set_budget(
        self,
        user_id: str,
        limit: float,
        period: BudgetPeriod = BudgetPeriod.MONTHLY
    ):
        """Set budget limit for user"""
        if user_id not in self.budgets:
            self.budgets[user_id] = {}
        self.budgets[user_id][period] = limit
    
    def set_multi_period_budgets(
        self,
        user_id: str,
        daily: Optional[float] = None,
        weekly: Optional[float] = None,
        monthly: Optional[float] = None,
        annual: Optional[float] = None
    ):
        """Set multiple budget periods at once"""
        if user_id not in self.budgets:
            self.budgets[user_id] = {}
        
        if daily is not None:
            self.budgets[user_id][BudgetPeriod.DAILY] = daily
        if weekly is not None:
            self.budgets[user_id][BudgetPeriod.WEEKLY] = weekly
        if monthly is not None:
            self.budgets[user_id][BudgetPeriod.MONTHLY] = monthly
        if annual is not None:
            self.budgets[user_id][BudgetPeriod.ANNUAL] = annual
    
    def check_budget(
        self,
        user_id: str,
        current_spend: float,
        period: Optional[BudgetPeriod] = None
    ) -> BudgetStatus:
        """Check budget status and trigger alerts if needed"""
        if user_id not in self.budgets:
            return BudgetStatus(
                user_id=user_id,
                period=BudgetPeriod.MONTHLY,
                limit=float('inf'),
                spent=current_spend,
                remaining=float('inf'),
                percentage_used=0,
                is_exceeded=False,
                alerts_triggered=[],
                reset_date=self._get_period_reset_date(BudgetPeriod.MONTHLY)
            )
        
        # Check specific period or all periods
        periods_to_check = [period] if period else list(self.budgets[user_id].keys())
        
        statuses = []
        for p in periods_to_check:
            if p not in self.budgets[user_id]:
                continue
            
            limit = self.budgets[user_id][p]
            remaining = limit - current_spend
            percentage = (current_spend / limit) * 100 if limit > 0 else 0
            
            # Check for alerts
            alerts_triggered = []
            for alert_level, threshold in self.alert_thresholds.items():
                if percentage >= threshold * 100:
                    alerts_triggered.append(alert_level)
                    self._trigger_alert(
                        user_id, alert_level, current_spend, limit, percentage, p
                    )
            
            status = BudgetStatus(
                user_id=user_id,
                period=p,
                limit=limit,
                spent=current_spend,
                remaining=max(0, remaining),
                percentage_used=min(100, percentage),
                is_exceeded=current_spend >= limit,
                alerts_triggered=alerts_triggered,
                reset_date=self._get_period_reset_date(p)
            )
            statuses.append(status)
        
        # Return most restrictive status
        return min(statuses, key=lambda s: s.remaining) if statuses else statuses[0]
    
    def _trigger_alert(
        self,
        user_id: str,
        level: AlertLevel,
        current_spend: float,
        limit: float,
        percentage: float,
        period: BudgetPeriod
    ):
        """Trigger budget alert"""
        # Check if alert was already triggered recently
        recent_alerts = [
            a for a in self.alerts
            if a.user_id == user_id and 
            a.level == level and 
            a.period == period and
            a.timestamp > datetime.utcnow() - timedelta(hours=1)
        ]
        
        if recent_alerts:
            return  # Don't spam alerts
        
        alert = BudgetAlert(
            timestamp=datetime.utcnow(),
            user_id=user_id,
            level=level,
            message=self._format_alert_message(level, percentage, period),
            current_spend=current_spend,
            budget_limit=limit,
            percentage_used=percentage,
            period=period
        )
        
        self.alerts.append(alert)
        
        # Call registered callbacks
        for callback in self.alert_callbacks:
            try:
                callback(alert)
            except Exception as e:
                print(f"Error in alert callback: {e}")
    
    def _format_alert_message(
        self,
        level: AlertLevel,
        percentage: float,
        period: BudgetPeriod
    ) -> str:
        """Format alert message"""
        period_str = period.value.lower()
        
        if level == AlertLevel.INFO:
            return f"You've used {percentage:.1f}% of your {period_str} budget"
        elif level == AlertLevel.WARNING:
            return f"⚠️ Warning: {percentage:.1f}% of {period_str} budget used"
        elif level == AlertLevel.CRITICAL:
            return f"🚨 Critical: {percentage:.1f}% of {period_str} budget used - approaching limit!"
        else:
            return f"Budget alert: {percentage:.1f}% used"
    
    def _get_period_reset_date(self, period: BudgetPeriod) -> datetime:
        """Get next reset date for budget period"""
        now = datetime.utcnow()
        
        if period == BudgetPeriod.DAILY:
            return now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        elif period == BudgetPeriod.WEEKLY:
            days_until_monday = (7 - now.weekday()) % 7
            if days_until_monday == 0:
                days_until_monday = 7
            return now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=days_until_monday)
        elif period == BudgetPeriod.MONTHLY:
            next_month = now.replace(day=1) + timedelta(days=32)
            return next_month.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        elif period == BudgetPeriod.QUARTERLY:
            quarter_month = ((now.month - 1) // 3 + 1) * 3 + 1
            if quarter_month > 12:
                return datetime(now.year + 1, 1, 1)
            else:
                return datetime(now.year, quarter_month, 1)
        elif period == BudgetPeriod.ANNUAL:
            return datetime(now.year + 1, 1, 1)
        else:
            return now + timedelta(days=30)  # Default to 30 days
    
    def register_alert_callback(self, callback: Callable[[BudgetAlert], None]):
        """Register callback for budget alerts"""
        self.alert_callbacks.append(callback)
    
    def get_spending_summary(self, user_id: str) -> Dict[str, Any]:
        """Get spending summary across all budget periods"""
        if user_id not in self.budgets:
            return {"user_id": user_id, "budgets": {}}
        
        summary = {
            "user_id": user_id,
            "budgets": {}
        }
        
        for period, limit in self.budgets[user_id].items():
            # This would need actual spending data from CostTracker
            # For now, returning structure
            summary["budgets"][period.value] = {
                "limit": limit,
                "reset_date": self._get_period_reset_date(period).isoformat(),
                "alerts_enabled": True,
                "thresholds": {
                    level.value: threshold * 100 
                    for level, threshold in self.alert_thresholds.items()
                }
            }
        
        return summary
    
    def get_alerts_history(
        self,
        user_id: Optional[str] = None,
        level: Optional[AlertLevel] = None,
        since: Optional[datetime] = None
    ) -> List[BudgetAlert]:
        """Get alert history with filters"""
        alerts = self.alerts
        
        if user_id:
            alerts = [a for a in alerts if a.user_id == user_id]
        if level:
            alerts = [a for a in alerts if a.level == level]
        if since:
            alerts = [a for a in alerts if a.timestamp >= since]
        
        return sorted(alerts, key=lambda a: a.timestamp, reverse=True)
    
    def clear_alerts(self, user_id: Optional[str] = None, older_than_days: int = 30):
        """Clear old alerts"""
        cutoff = datetime.utcnow() - timedelta(days=older_than_days)
        
        self.alerts = [
            a for a in self.alerts
            if a.timestamp > cutoff and (not user_id or a.user_id == user_id)
        ]
    
    def export_budget_config(self) -> Dict[str, Any]:
        """Export budget configuration"""
        return {
            "budgets": {
                user_id: {
                    period.value: limit
                    for period, limit in user_budgets.items()
                }
                for user_id, user_budgets in self.budgets.items()
            },
            "alert_thresholds": {
                level.value: threshold * 100
                for level, threshold in self.alert_thresholds.items()
            }
        }
    
    def import_budget_config(self, config: Dict[str, Any]):
        """Import budget configuration"""
        if "budgets" in config:
            for user_id, user_budgets in config["budgets"].items():
                self.budgets[user_id] = {
                    BudgetPeriod(period): limit
                    for period, limit in user_budgets.items()
                }
        
        if "alert_thresholds" in config:
            self.alert_thresholds = {
                AlertLevel(level): threshold / 100
                for level, threshold in config["alert_thresholds"].items()
            }