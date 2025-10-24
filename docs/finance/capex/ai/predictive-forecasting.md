# Predictive Forecasting

**Feature Category:** ML-Based Time Series Forecasting
**Priority:** Medium-High
**Complexity:** High
**Estimated Timeline:** 4-5 weeks

---

## Overview

Predictive Forecasting uses machine learning and time series analysis to forecast future CapEx spending, budget needs, and financial trends. It helps finance teams plan budgets more accurately and anticipate future cash flow requirements.

---

## 🎯 Business Value

### Problems Solved
1. **Inaccurate Budgets:** Annual budgets based on guesswork rather than data
2. **Seasonal Blindness:** Missing seasonal spending patterns
3. **Cash Flow Surprises:** Unexpected large expenditures
4. **Poor Planning:** Unable to predict when budget will be exhausted
5. **Reactive Decisions:** Always reacting to issues instead of planning ahead

### Expected Benefits
- 📊 **85%+ Forecast Accuracy:** Predict spending within 15% margin
- 📅 **12-Month Forecasts:** See future spending trends clearly
- 💰 **Better Budget Planning:** Data-driven budget requests
- ⚠️ **Early Warnings:** Predict budget shortfalls 2-3 months ahead
- 🎯 **What-If Scenarios:** Model impact of budget changes

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│             Forecasting Dashboard UI                     │
│  (Interactive charts, scenarios, confidence intervals)  │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│           Forecasting Engine                             │
│                                                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │     Time     │  │   Feature    │  │     ML       │ │
│  │    Series    │→ │  Engineering │→ │    Models    │ │
│  │    Data      │  │              │  │              │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
│         ↓                  ↓                  ↓         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │   Seasonal   │  │  Confidence  │  │   Scenario   │ │
│  │    Pattern   │→ │  Intervals   │→ │   Analysis   │ │
│  │  Detection   │  │              │  │              │ │
│  └──────────────┘  └──────────────┘  └──────────────┘ │
└─────────────────────────────────────────────────────────┘
                           ↓
┌─────────────────────────────────────────────────────────┐
│              ML Models & Libraries                       │
│  • Prophet (Facebook) - Time series forecasting          │
│  • statsmodels - Statistical models                      │
│  • scikit-learn - Regression models                      │
└─────────────────────────────────────────────────────────┘
```

---

## 🔧 Key Features

### 1. Spending Forecasts

**Purpose:** Predict future spending based on historical patterns

**Forecast Horizons:**
- **Short-term:** 1-3 months (high accuracy)
- **Medium-term:** 3-6 months (good accuracy)
- **Long-term:** 6-12 months (directional guidance)

**Forecast Output:**
```
Next 6 Months Spending Forecast (IT Department)

May 2025:    ₹1.35M  (±₹180K)  [Confidence: 85%]
June 2025:   ₹1.42M  (±₹195K)  [Confidence: 82%]
July 2025:   ₹1.28M  (±₹210K)  [Confidence: 78%]
Aug 2025:    ₹1.40M  (±₹225K)  [Confidence: 75%]
Sep 2025:    ₹1.55M  (±₹245K)  [Confidence: 70%]
Oct 2025:    ₹1.65M  (±₹265K)  [Confidence: 65%]

Total 6-Month Forecast: ₹8.65M (±₹1.32M)

Key Factors:
• Seasonal uptick in Q3 (historically +18%)
• Pending large projects (₹2.1M) expected to close
• Annual license renewals in September
```

---

### 2. Budget Exhaustion Prediction

**Purpose:** Predict when department budgets will be fully consumed

**Prediction Algorithm:**

```python
class BudgetExhaustionPredictor:
    async def predict_exhaustion_date(
        self,
        department_id: UUID,
        fiscal_year: int
    ) -> ExhaustionPrediction:
        """
        Predict when department budget will be exhausted.
        """
        # Get current state
        budget = await self.get_department_budget(department_id, fiscal_year)

        available = budget.total_budget - budget.spent_amount
        days_elapsed = self._days_elapsed_in_fy(fiscal_year)
        days_remaining = self._days_remaining_in_fy(fiscal_year)

        # Get historical daily spending
        daily_spending = await self.get_daily_spending_history(
            department_id,
            lookback_days=90
        )

        # Calculate burn rate trends
        recent_burn = np.mean(daily_spending[-30:])  # Last 30 days
        historical_burn = np.mean(daily_spending)     # All 90 days

        # Detect if burn rate is changing
        if recent_burn > historical_burn * 1.2:
            # Accelerating
            burn_rate = recent_burn
            trend = "accelerating"
        else:
            # Use moving average
            burn_rate = (recent_burn * 0.7) + (historical_burn * 0.3)
            trend = "stable"

        # Predict exhaustion
        if burn_rate > 0:
            days_until_exhaustion = available / burn_rate
            exhaustion_date = datetime.now() + timedelta(days=days_until_exhaustion)

            if days_until_exhaustion < days_remaining:
                # Will exhaust before fiscal year end
                severity = "critical" if days_until_exhaustion < 30 else "high"
                status = "at_risk"
            else:
                # Will last through fiscal year
                severity = "low"
                status = "healthy"
        else:
            days_until_exhaustion = None
            exhaustion_date = None
            severity = "info"
            status = "no_spending"

        # Generate forecast with confidence interval
        forecast = await self._generate_spending_forecast(
            department_id,
            days=int(days_until_exhaustion) if days_until_exhaustion else days_remaining
        )

        return ExhaustionPrediction(
            department=department,
            budget_total=budget.total_budget,
            spent_to_date=budget.spent_amount,
            available=available,
            burn_rate_daily=burn_rate,
            burn_rate_trend=trend,
            days_until_exhaustion=days_until_exhaustion,
            exhaustion_date=exhaustion_date,
            severity=severity,
            status=status,
            confidence=self._calculate_confidence(daily_spending),
            forecast_chart=forecast,
            recommendations=await self._generate_recommendations(...)
        )
```

**UI Display:**
```
⚠️ Budget Exhaustion Warning

Department: Operations
Current Budget: ₹5.0M
Spent to Date: ₹3.8M (76%)
Available: ₹1.2M

Predicted Exhaustion: June 22, 2025 (52 days)
Fiscal Year End: August 31, 2025 (122 days)

⚠️ Budget will exhaust 70 days before fiscal year end

Burn Rate: ₹23,077/day (accelerating)
Trend: +15% vs last month

Recommendations:
1. Review pending proposals (₹850K) - defer non-critical
2. Implement spending freeze for non-essential purchases
3. Request emergency budget allocation (₹400K recommended)
```

---

### 3. Seasonal Pattern Detection

**Purpose:** Identify recurring seasonal spending patterns

**Pattern Types:**
- **Monthly patterns:** End-of-month spikes
- **Quarterly patterns:** Q4 rush
- **Yearly patterns:** Budget use-it-or-lose-it
- **Event-driven:** License renewals, annual contracts

**Detection Algorithm:**

```python
class SeasonalPatternDetector:
    async def detect_patterns(
        self,
        department_id: UUID,
        years_back: int = 3
    ) -> SeasonalPatterns:
        """
        Detect seasonal spending patterns.
        """
        # Get multi-year monthly data
        monthly_data = await self.get_monthly_spending(
            department_id,
            years=years_back
        )

        # Group by month across years
        month_groups = defaultdict(list)
        for entry in monthly_data:
            month_groups[entry.month].append(entry.amount)

        # Calculate average and variation per month
        patterns = []
        for month in range(1, 13):
            amounts = month_groups[month]
            if len(amounts) >= 2:
                avg_amount = np.mean(amounts)
                std_dev = np.std(amounts)
                coefficient_of_variation = std_dev / avg_amount if avg_amount > 0 else 0

                # Detect if this month is significantly different
                overall_avg = np.mean([a for amounts in month_groups.values() for a in amounts])

                if avg_amount > overall_avg * 1.3:
                    pattern_type = "high_spending_month"
                    significance = "high"
                elif avg_amount < overall_avg * 0.7:
                    pattern_type = "low_spending_month"
                    significance = "medium"
                else:
                    pattern_type = "normal"
                    significance = "low"

                patterns.append(MonthPattern(
                    month=month,
                    month_name=calendar.month_name[month],
                    average_amount=avg_amount,
                    std_dev=std_dev,
                    coefficient_of_variation=coefficient_of_variation,
                    vs_annual_average=((avg_amount / overall_avg) - 1) * 100,
                    pattern_type=pattern_type,
                    significance=significance,
                    sample_size=len(amounts)
                ))

        # Detect quarterly patterns
        quarterly_patterns = self._detect_quarterly_patterns(monthly_data)

        # Generate insights
        insights = await self._generate_seasonal_insights(patterns, quarterly_patterns)

        return SeasonalPatterns(
            monthly_patterns=patterns,
            quarterly_patterns=quarterly_patterns,
            insights=insights,
            confidence=self._calculate_pattern_confidence(patterns)
        )
```

**UI Display:**
```
Seasonal Spending Patterns (IT Department)

📊 Monthly Patterns (Last 3 Years)

High Spending Months:
• September: ₹1.8M avg (+45% vs annual avg)
  → Annual software license renewals
• March: ₹1.6M avg (+35% vs annual avg)
  → Fiscal year-end equipment purchases

Low Spending Months:
• July: ₹850K avg (-32% vs annual avg)
  → Summer slowdown, vacation period
• December: ₹900K avg (-28% vs annual avg)
  → Holiday season, delayed approvals

📈 Quarterly Patterns:
Q1: ₹3.2M (22%)
Q2: ₹3.8M (26%)
Q3: ₹3.5M (24%)
Q4: ₹4.1M (28%) ← Highest quarter

Insights:
• Strong Q4 spending pattern (28% of annual spend)
• September spike driven by software renewals
• Consider spreading purchases to smooth cash flow
```

---

### 4. Multi-Factor Forecasting

**Purpose:** Include external factors in forecasts

**Factors Considered:**

1. **Historical Spending**
   - Time series trends
   - Seasonal patterns
   - Growth rates

2. **Pending Proposals**
   - Approved but not spent
   - In approval pipeline
   - Expected approval rate

3. **Planned Projects**
   - Roadmap items
   - Scheduled purchases
   - Multi-phase projects

4. **Budget Policies**
   - Spending caps
   - Approval thresholds
   - Carryforward rules

5. **External Factors** (optional)
   - Market conditions
   - Inflation rates
   - Currency fluctuations

**Model:**

```python
class MultiFactorForecaster:
    async def generate_forecast(
        self,
        department_id: UUID,
        months_ahead: int = 6,
        include_pending: bool = True,
        include_planned: bool = True
    ) -> MultiFactor Forecast:
        """
        Generate multi-factor forecast.
        """
        # Base forecast from historical data
        historical_forecast = await self._prophet_forecast(
            department_id,
            months_ahead
        )

        # Adjust for pending proposals
        if include_pending:
            pending = await self.get_pending_proposals(department_id)
            pending_impact = await self._model_pending_impact(pending, months_ahead)
        else:
            pending_impact = [0] * months_ahead

        # Adjust for planned projects
        if include_planned:
            planned = await self.get_planned_projects(department_id)
            planned_impact = await self._model_planned_impact(planned, months_ahead)
        else:
            planned_impact = [0] * months_ahead

        # Combine forecasts
        combined_forecast = []
        for i in range(months_ahead):
            base = historical_forecast[i]
            pending = pending_impact[i]
            planned = planned_impact[i]

            # Weighted combination
            final = base * 0.6 + pending * 0.25 + planned * 0.15

            combined_forecast.append(ForecastPoint(
                month=i + 1,
                date=self._get_future_month_date(i + 1),
                predicted_amount=final,
                confidence_lower=final * 0.85,
                confidence_upper=final * 1.15,
                base_forecast=base,
                pending_adjustment=pending,
                planned_adjustment=planned,
                confidence=self._calculate_confidence(i)
            ))

        return MultiFactorForecast(
            department=department,
            forecast_horizon_months=months_ahead,
            forecast_points=combined_forecast,
            methodology="Multi-factor (historical + pending + planned)",
            factors_included=["historical", "pending", "planned"],
            accuracy_expectation=self._estimate_accuracy(months_ahead)
        )
```

---

### 5. What-If Scenario Analysis

**Purpose:** Model impact of budget changes

**Scenario Types:**

1. **Budget Increase:**
   "What if we add ₹500K to IT budget?"

2. **Budget Cut:**
   "What if budget reduced by 10%?"

3. **Large Project:**
   "What if we approve ₹2M data center project?"

4. **Spending Freeze:**
   "What if we freeze non-critical spending for 2 months?"

**Analysis:**

```python
class ScenarioAnalyzer:
    async def analyze_scenario(
        self,
        department_id: UUID,
        scenario: Scenario
    ) -> ScenarioAnalysis:
        """
        Analyze what-if scenario.
        """
        # Get baseline forecast
        baseline = await self.get_baseline_forecast(department_id, months=12)

        # Apply scenario modifications
        if scenario.type == "budget_change":
            modified = self._apply_budget_change(
                baseline,
                change_amount=scenario.parameters["amount"]
            )

        elif scenario.type == "large_project":
            modified = self._apply_project(
                baseline,
                project_amount=scenario.parameters["amount"],
                start_month=scenario.parameters["start_month"],
                duration_months=scenario.parameters["duration"]
            )

        elif scenario.type == "spending_freeze":
            modified = self._apply_freeze(
                baseline,
                start_month=scenario.parameters["start_month"],
                duration_months=scenario.parameters["duration"],
                freeze_percentage=scenario.parameters["percentage"]
            )

        # Compare scenarios
        impact = self._calculate_impact(baseline, modified)

        # Generate insights
        insights = await self._generate_scenario_insights(
            scenario,
            baseline,
            modified,
            impact
        )

        return ScenarioAnalysis(
            scenario=scenario,
            baseline_forecast=baseline,
            modified_forecast=modified,
            impact=impact,
            insights=insights,
            recommendations=await self._generate_scenario_recommendations(impact)
        )
```

**UI Display:**
```
What-If Analysis: Add ₹500K to IT Budget

SCENARIO: Budget Increase
Amount: +₹500K (10% increase)
Applied from: May 2025

IMPACT ANALYSIS:

Budget Utilization:
├─ Baseline: Will exhaust by July 15 (76 days early)
└─ With increase: Will last through fiscal year ✓

Project Impact:
├─ Baseline: 3 projects deferred
└─ With increase: All projects can proceed

Risk Level:
├─ Baseline: HIGH (8.5/10)
└─ With increase: LOW (2.5/10)

Financial Impact:
├─ Additional capacity: ₹500K
├─ Enables projects worth: ₹1.2M (ROI: 2.4x)
└─ Reduces emergency procurement (saves 15%)

RECOMMENDATION: ✓ Approve Budget Increase

Rationale:
• Eliminates budget exhaustion risk
• Enables strategic projects with strong ROI
• Prevents emergency purchases at premium prices
• Total business value: ₹1.8M vs ₹500K cost
```

---

## 💻 API Design

### POST /api/v1/finance/forecasting/predict

Generate spending forecast.

**Request:**
```json
{
  "department_id": "dept-uuid",
  "fiscal_year": 2025,
  "months_ahead": 6,
  "include_pending_proposals": true,
  "include_planned_projects": true,
  "confidence_interval": 0.90
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "forecast": {
      "department": "IT Department",
      "forecast_horizon_months": 6,
      "total_predicted_spending": 8650000,
      "confidence_interval_lower": 7318000,
      "confidence_interval_upper": 9982000,
      "accuracy_expectation": 0.85,
      "forecast_points": [
        {
          "month": 1,
          "date": "2025-05-01",
          "predicted_amount": 1350000,
          "confidence_lower": 1180000,
          "confidence_upper": 1520000,
          "confidence": 0.85,
          "factors": {
            "base_forecast": 1200000,
            "pending_proposals": 100000,
            "planned_projects": 50000
          }
        }
      ],
      "methodology": "Multi-factor (historical + pending + planned)",
      "factors_included": ["historical", "seasonal", "pending", "planned"]
    }
  }
}
```

---

### GET /api/v1/finance/forecasting/exhaustion

Predict budget exhaustion.

**Query Parameters:**
- `department_id` (uuid)
- `fiscal_year` (number)

**Response:**
```json
{
  "success": true,
  "data": {
    "prediction": {
      "department": "Operations",
      "budget_total": 5000000,
      "spent_to_date": 3800000,
      "available": 1200000,
      "burn_rate_daily": 23077,
      "burn_rate_trend": "accelerating",
      "days_until_exhaustion": 52,
      "exhaustion_date": "2025-06-22",
      "fiscal_year_end": "2025-08-31",
      "days_short": 70,
      "severity": "high",
      "status": "at_risk",
      "confidence": 0.82,
      "recommendations": [
        "Review pending proposals (₹850K) - defer non-critical",
        "Implement spending freeze for non-essential purchases",
        "Request emergency budget allocation (₹400K recommended)"
      ]
    }
  }
}
```

---

### GET /api/v1/finance/forecasting/seasonal-patterns

Get seasonal spending patterns.

**Response:**
```json
{
  "success": true,
  "data": {
    "patterns": {
      "monthly_patterns": [
        {
          "month": 9,
          "month_name": "September",
          "average_amount": 1800000,
          "vs_annual_average": 45.0,
          "pattern_type": "high_spending_month",
          "significance": "high",
          "reason": "Annual software license renewals"
        }
      ],
      "quarterly_patterns": [
        {
          "quarter": "Q4",
          "average_amount": 4100000,
          "percentage_of_annual": 28,
          "pattern": "High spending quarter"
        }
      ],
      "insights": [
        "Strong Q4 spending pattern (28% of annual spend)",
        "September spike driven by software renewals",
        "Consider spreading purchases to smooth cash flow"
      ],
      "confidence": 0.88
    }
  }
}
```

---

### POST /api/v1/finance/forecasting/scenario

Analyze what-if scenario.

**Request:**
```json
{
  "department_id": "dept-uuid",
  "scenario_type": "budget_change",
  "parameters": {
    "amount": 500000,
    "effective_from": "2025-05-01"
  }
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "analysis": {
      "scenario_name": "Budget Increase: +₹500K",
      "baseline": {
        "total_budget": 5000000,
        "projected_exhaustion": "2025-07-15",
        "risk_level": 8.5
      },
      "modified": {
        "total_budget": 5500000,
        "projected_exhaustion": "2025-08-31",
        "risk_level": 2.5
      },
      "impact": {
        "exhaustion_date_change_days": 47,
        "risk_reduction": 6.0,
        "projects_enabled": 3,
        "estimated_roi": 2.4
      },
      "recommendation": "approve",
      "rationale": "Eliminates budget exhaustion risk and enables strategic projects with strong ROI"
    }
  }
}
```

---

## 📈 Model Accuracy Metrics

### Target Accuracy

| Horizon | Target Accuracy | MAPE Target |
|---------|----------------|-------------|
| 1 Month | 90%+ | <10% |
| 3 Months | 85%+ | <15% |
| 6 Months | 80%+ | <20% |
| 12 Months | 70%+ | <30% |

**MAPE:** Mean Absolute Percentage Error

---

## 🛠️ Implementation Steps

### Phase 1: Data Preparation (Week 1)
- [ ] Extract historical spending data (3+ years)
- [ ] Clean and normalize data
- [ ] Create training dataset
- [ ] Identify features for modeling

### Phase 2: Base Model (Week 1-2)
- [ ] Implement Prophet forecasting model
- [ ] Train on historical data
- [ ] Validate accuracy
- [ ] Tune hyperparameters

### Phase 3: Multi-Factor Model (Week 2-3)
- [ ] Integrate pending proposals
- [ ] Add planned projects
- [ ] Combine forecasts
- [ ] Test accuracy improvement

### Phase 4: Seasonal & Patterns (Week 3)
- [ ] Implement pattern detection
- [ ] Create visualization
- [ ] Generate insights
- [ ] Test across departments

### Phase 5: Scenario Analysis (Week 4)
- [ ] Build scenario engine
- [ ] Create what-if models
- [ ] Build interactive UI
- [ ] Test scenarios

### Phase 6: Production (Week 4-5)
- [ ] API development
- [ ] Dashboard integration
- [ ] Performance optimization
- [ ] User acceptance testing

---

**Estimated ROI:**
- Development Cost: $50,000 (5 weeks × $10K/week)
- Annual Savings: $250,000 (better budget planning, reduced overruns)
- **Payback Period: 2.4 months**

---

**Last Updated:** October 23, 2025
**Status:** Planned
