"""
Financial Insights Generation Prompt Templates

Templates for generating financial insights, trend analysis, and forecasts.
"""

from ..templates import PromptTemplate


class InsightGenerator:
    """Generate financial insights from data"""
    
    FINANCIAL_ANALYST_SYSTEM = """You are a senior financial analyst with expertise in data analysis, 
    pattern recognition, and strategic insights. You provide actionable insights based on thorough 
    analysis of financial data, identifying trends, anomalies, and opportunities. Your insights are 
    data-driven, specific, and include clear recommendations."""
    
    @staticmethod
    def comprehensive_insights() -> PromptTemplate:
        """Generate comprehensive financial insights"""
        return PromptTemplate(
            name="comprehensive_financial_insights",
            template="""Analyze the financial data and generate comprehensive insights:

FINANCIAL DATA:
{financial_data}

TIME PERIOD: {time_period}
COMPARISON PERIOD: {comparison_period}
INDUSTRY: {industry}
COMPANY SIZE: {company_size}

GENERATE INSIGHTS ON:

1. PERFORMANCE ANALYSIS:
   - Revenue trends and drivers
   - Profitability analysis
   - Cost structure evaluation
   - Efficiency metrics
   - YoY and QoQ comparisons

2. KEY OBSERVATIONS:
   - Notable patterns
   - Significant changes
   - Outliers and anomalies
   - Seasonal effects
   - Correlation insights

3. FINANCIAL HEALTH:
   - Liquidity position
   - Leverage analysis
   - Working capital trends
   - Cash flow adequacy
   - Credit risk indicators

4. OPERATIONAL INSIGHTS:
   - Operational efficiency
   - Productivity metrics
   - Resource utilization
   - Process bottlenecks
   - Cost optimization opportunities

5. MARKET POSITION:
   - Competitive positioning
   - Market share trends
   - Pricing power
   - Growth vs industry

6. RISK FACTORS:
   - Identified risks
   - Risk magnitude
   - Mitigation strategies
   - Early warning signals

7. OPPORTUNITIES:
   - Growth opportunities
   - Cost reduction potential
   - Efficiency improvements
   - Strategic initiatives

8. RECOMMENDATIONS:
   - Immediate actions (0-3 months)
   - Short-term initiatives (3-12 months)
   - Long-term strategies (1+ years)
   - Key metrics to monitor

Provide specific, quantified insights with clear action items.""",
            required_variables={
                "financial_data", "time_period", "comparison_period",
                "industry", "company_size"
            },
            system_prompt=FINANCIAL_ANALYST_SYSTEM,
            temperature=0.3,
            max_tokens=2500
        )
    
    @staticmethod
    def executive_summary_insights() -> PromptTemplate:
        """Generate executive-level insights summary"""
        return PromptTemplate(
            name="executive_summary_insights",
            template="""Create an executive summary of financial insights:

DATA SUMMARY:
{data_summary}

KEY METRICS:
{key_metrics}

PERIOD: {period}

Generate a concise executive summary covering:

1. HEADLINE INSIGHTS (3 bullet points):
   - Most important finding
   - Critical trend
   - Key opportunity/risk

2. PERFORMANCE SNAPSHOT:
   - Overall performance rating
   - Top 3 KPIs with trends
   - Performance vs targets

3. CRITICAL OBSERVATIONS:
   - What's working well
   - Areas of concern
   - Emerging patterns

4. STRATEGIC IMPLICATIONS:
   - Impact on strategy
   - Required pivots
   - Investment priorities

5. ACTION REQUIRED:
   - Immediate decisions needed
   - Resource allocations
   - Risk mitigations

6. OUTLOOK:
   - Next quarter projection
   - Key assumptions
   - Watch points

Keep it to one page equivalent, use bullet points, include specific numbers.""",
            required_variables={
                "data_summary", "key_metrics", "period"
            },
            system_prompt=FINANCIAL_ANALYST_SYSTEM,
            temperature=0.3,
            max_tokens=800
        )
    
    @staticmethod
    def variance_insights() -> PromptTemplate:
        """Generate insights from variance analysis"""
        return PromptTemplate(
            name="variance_analysis_insights",
            template="""Analyze variances and provide insights:

ACTUAL VS BUDGET:
{actual_vs_budget}

ACTUAL VS FORECAST:
{actual_vs_forecast}

ACTUAL VS PRIOR PERIOD:
{actual_vs_prior}

MATERIALITY THRESHOLD: {materiality_threshold}%

ANALYZE:

1. SIGNIFICANT VARIANCES:
   For each material variance:
   - Item and amount
   - Percentage variance
   - Root cause analysis
   - Impact assessment
   - Corrective actions

2. VARIANCE PATTERNS:
   - Recurring variances
   - Trending variances
   - Correlated variances
   - Seasonal patterns

3. BUDGET ACCURACY:
   - Forecasting accuracy
   - Systematic biases
   - Areas needing reforecast
   - Budget methodology issues

4. BUSINESS DRIVERS:
   - Volume variances
   - Price variances
   - Mix variances
   - Efficiency variances

5. RISK INDICATORS:
   - Negative trends
   - Control weaknesses
   - Process breakdowns
   - External factors

6. OPPORTUNITIES:
   - Favorable variances to sustain
   - Best practices identified
   - Replication potential
   - Budget reallocation options

7. RECOMMENDATIONS:
   - Immediate corrections
   - Process improvements
   - Forecast adjustments
   - Budget revisions

Prioritize by financial impact and actionability.""",
            required_variables={
                "actual_vs_budget", "actual_vs_forecast",
                "actual_vs_prior", "materiality_threshold"
            },
            default_values={"materiality_threshold": 5},
            system_prompt=FINANCIAL_ANALYST_SYSTEM,
            temperature=0.2,
            max_tokens=1500
        )


class TrendAnalyzer:
    """Analyze financial trends and patterns"""
    
    @staticmethod
    def trend_analysis() -> PromptTemplate:
        """Comprehensive trend analysis template"""
        return PromptTemplate(
            name="financial_trend_analysis",
            template="""Perform comprehensive trend analysis on the financial data:

HISTORICAL DATA:
{historical_data}

TIME SERIES: {time_periods}
METRICS TO ANALYZE: {metrics}
SEASONALITY: {consider_seasonality}

PERFORM ANALYSIS:

1. TREND IDENTIFICATION:
   For each metric:
   - Direction (increasing/decreasing/stable)
   - Trend strength (strong/moderate/weak)
   - Trend duration
   - Rate of change
   - Acceleration/deceleration

2. STATISTICAL ANALYSIS:
   - Moving averages (3, 6, 12 period)
   - Growth rates (CAGR, period-over-period)
   - Volatility measures
   - Correlation analysis
   - R-squared values

3. PATTERN RECOGNITION:
   - Seasonal patterns
   - Cyclical patterns
   - Structural breaks
   - Outliers and anomalies
   - Inflection points

4. DECOMPOSITION:
   - Trend component
   - Seasonal component
   - Irregular component
   - Underlying drivers

5. COMPARATIVE ANALYSIS:
   - Vs industry benchmarks
   - Vs peer group
   - Vs economic indicators
   - Vs internal targets

6. PREDICTIVE INSIGHTS:
   - Trend projection
   - Confidence intervals
   - Scenario analysis
   - Leading indicators

7. KEY FINDINGS:
   - Most significant trends
   - Trend reversals
   - Emerging patterns
   - Risk indicators

8. VISUALIZATION RECOMMENDATIONS:
   - Best chart types
   - Key data points to highlight
   - Comparison views needed

Provide statistical confidence levels for identified trends.""",
            required_variables={
                "historical_data", "time_periods", "metrics"
            },
            default_values={"consider_seasonality": "Yes"},
            system_prompt=FINANCIAL_ANALYST_SYSTEM,
            temperature=0.2,
            max_tokens=2000
        )
    
    @staticmethod
    def growth_analysis() -> PromptTemplate:
        """Analyze growth patterns and drivers"""
        return PromptTemplate(
            name="growth_pattern_analysis",
            template="""Analyze growth patterns and identify drivers:

REVENUE DATA:
{revenue_data}

VOLUME DATA:
{volume_data}

MARKET DATA:
{market_data}

TIME PERIOD: {time_period}

ANALYZE:

1. GROWTH METRICS:
   - Absolute growth
   - Growth rate (YoY, QoQ, MoM)
   - CAGR
   - Organic vs inorganic growth
   - Real vs nominal growth

2. GROWTH DRIVERS:
   - Volume growth contribution
   - Price growth contribution
   - Mix impact
   - New products/services
   - Market expansion
   - Customer acquisition

3. GROWTH QUALITY:
   - Sustainability assessment
   - Profitability of growth
   - Market share dynamics
   - Customer retention impact
   - Competitive position

4. SEGMENT ANALYSIS:
   - By product/service
   - By geography
   - By customer segment
   - By channel
   - Growth dispersion

5. GROWTH OBSTACLES:
   - Limiting factors
   - Capacity constraints
   - Market saturation
   - Competitive pressures
   - Regulatory limits

6. FUTURE GROWTH:
   - Pipeline analysis
   - Market opportunity
   - Achievable growth rate
   - Investment requirements
   - Risk factors

Provide specific growth recommendations with quantified impact.""",
            required_variables={
                "revenue_data", "volume_data", "market_data", "time_period"
            },
            temperature=0.3,
            max_tokens=1500
        )


class AnomalyDetector:
    """Detect anomalies in financial data"""
    
    @staticmethod
    def anomaly_detection() -> PromptTemplate:
        """Detect and analyze financial anomalies"""
        return PromptTemplate(
            name="financial_anomaly_detection",
            template="""Detect and analyze anomalies in the financial data:

FINANCIAL DATA:
{financial_data}

EXPECTED PATTERNS:
{expected_patterns}

DETECTION PARAMETERS:
- Sensitivity: {sensitivity_level}
- Time window: {time_window}
- Comparison basis: {comparison_basis}

DETECT AND ANALYZE:

1. STATISTICAL ANOMALIES:
   - Data points beyond {std_dev} standard deviations
   - Outliers by IQR method
   - Sudden spikes/drops
   - Unusual patterns
   - Missing expected patterns

2. BUSINESS RULE VIOLATIONS:
   - Threshold breaches
   - Ratio violations
   - Trend breaks
   - Sequence anomalies
   - Logical inconsistencies

3. TEMPORAL ANOMALIES:
   - Unusual timing
   - Frequency changes
   - Seasonal deviations
   - Cycle disruptions
   - Period-end anomalies

4. RELATIONSHIP ANOMALIES:
   - Correlation breaks
   - Unusual ratios
   - Divergent trends
   - Missing relationships
   - New patterns

5. ANOMALY ASSESSMENT:
   For each anomaly:
   - Description and magnitude
   - Statistical significance
   - Business impact
   - Potential causes
   - False positive probability

6. ROOT CAUSE ANALYSIS:
   - Internal factors
   - External factors
   - System issues
   - Process changes
   - Human factors

7. RISK EVALUATION:
   - Financial impact
   - Compliance risk
   - Fraud indicators
   - Control failures
   - Systemic issues

8. RECOMMENDED ACTIONS:
   - Immediate investigations
   - Control enhancements
   - Process improvements
   - Monitoring adjustments
   - Escalation requirements

Rank anomalies by severity and required action urgency.""",
            required_variables={
                "financial_data", "expected_patterns",
                "sensitivity_level", "time_window", "comparison_basis"
            },
            default_values={
                "sensitivity_level": "Medium",
                "std_dev": 2,
                "time_window": "30 days",
                "comparison_basis": "Historical average"
            },
            system_prompt=FINANCIAL_ANALYST_SYSTEM,
            temperature=0.1,
            max_tokens=2000
        )
    
    @staticmethod
    def fraud_detection() -> PromptTemplate:
        """Detect potential fraud indicators"""
        return PromptTemplate(
            name="fraud_indicator_detection",
            template="""Analyze data for potential fraud indicators:

TRANSACTION DATA:
{transaction_data}

ENTITY INFORMATION:
{entity_info}

HISTORICAL PATTERNS:
{historical_patterns}

ANALYZE FOR FRAUD INDICATORS:

1. TRANSACTION PATTERNS:
   - Unusual amounts
   - Timing anomalies
   - Frequency changes
   - Round number patterns
   - Just-below-threshold amounts

2. BEHAVIORAL INDICATORS:
   - Sudden pattern changes
   - Unusual sequences
   - Geographic anomalies
   - Time-of-day anomalies
   - Holiday/weekend activity

3. RELATIONSHIP RED FLAGS:
   - New vendor patterns
   - Related party indicators
   - Circular transactions
   - Shell company indicators
   - Conflict of interest signs

4. DOCUMENTATION ISSUES:
   - Missing documentation
   - Altered documents
   - Duplicate submissions
   - Inconsistent information
   - Backdated entries

5. CONTROL BYPASSES:
   - Override patterns
   - Segregation violations
   - Approval anomalies
   - System access issues
   - Audit trail gaps

6. STATISTICAL INDICATORS:
   - Benford's Law violations
   - Duplicate detection
   - Pattern matching
   - Outlier clustering
   - Network analysis

7. RISK SCORING:
   For each indicator:
   - Risk score (1-10)
   - Confidence level
   - Supporting evidence
   - Investigation priority

8. RECOMMENDATIONS:
   - Immediate actions
   - Investigation steps
   - Control improvements
   - Monitoring enhancements

Maintain objectivity and avoid accusations - flag for investigation only.""",
            required_variables={
                "transaction_data", "entity_info", "historical_patterns"
            },
            system_prompt="""You are a forensic financial analyst specializing in fraud detection.
            Identify potential fraud indicators objectively without making accusations.
            Focus on patterns and anomalies that warrant further investigation.""",
            temperature=0.1,
            max_tokens=2000
        )


class ForecastGenerator:
    """Generate financial forecasts and projections"""
    
    @staticmethod
    def financial_forecast() -> PromptTemplate:
        """Generate financial forecasts"""
        return PromptTemplate(
            name="financial_forecast_generation",
            template="""Generate financial forecast based on historical data:

HISTORICAL DATA:
{historical_data}

FORECAST PARAMETERS:
- Forecast period: {forecast_period}
- Methodology: {methodology}
- Confidence level: {confidence_level}%
- Include scenarios: {include_scenarios}

KNOWN FACTORS:
{known_factors}

GENERATE FORECAST:

1. BASELINE FORECAST:
   - Trend projection
   - Seasonal adjustments
   - Cyclical factors
   - Growth assumptions
   - Key drivers

2. REVENUE FORECAST:
   - By product/service
   - By segment
   - By geography
   - Volume and price components
   - Market share assumptions

3. EXPENSE FORECAST:
   - Fixed costs
   - Variable costs
   - Semi-variable costs
   - Inflation adjustments
   - Efficiency improvements

4. CASH FLOW FORECAST:
   - Operating cash flow
   - Working capital changes
   - Capital expenditures
   - Financing activities
   - Free cash flow

5. KEY ASSUMPTIONS:
   - Economic factors
   - Market conditions
   - Competitive landscape
   - Regulatory changes
   - Internal initiatives

6. SCENARIO ANALYSIS:
   - Best case (+{scenario_range}%)
   - Base case
   - Worst case (-{scenario_range}%)
   - Probability weights
   - Key sensitivities

7. CONFIDENCE INTERVALS:
   - Statistical ranges
   - Prediction intervals
   - Margin of error
   - Key uncertainties

8. RISK FACTORS:
   - Forecast risks
   - Assumption vulnerabilities
   - External dependencies
   - Black swan events

9. VALIDATION:
   - Reasonableness checks
   - Historical accuracy
   - Benchmark comparisons
   - Stress testing

Provide monthly/quarterly projections with clear assumptions.""",
            required_variables={
                "historical_data", "forecast_period", "methodology",
                "confidence_level", "known_factors"
            },
            default_values={
                "methodology": "Time series with adjustments",
                "confidence_level": 95,
                "include_scenarios": "Yes",
                "scenario_range": 20
            },
            system_prompt=FINANCIAL_ANALYST_SYSTEM,
            temperature=0.2,
            max_tokens=2500
        )
    
    @staticmethod
    def cash_flow_forecast() -> PromptTemplate:
        """Generate detailed cash flow forecast"""
        return PromptTemplate(
            name="cash_flow_forecast",
            template="""Generate detailed cash flow forecast:

CURRENT POSITION:
{current_cash_position}

REVENUE FORECAST:
{revenue_forecast}

EXPENSE FORECAST:
{expense_forecast}

WORKING CAPITAL:
{working_capital_data}

FORECAST PERIOD: {forecast_period}

GENERATE:

1. CASH RECEIPTS:
   - Customer collections timing
   - Collection rates
   - Bad debt allowance
   - Other receipts

2. CASH DISBURSEMENTS:
   - Vendor payments
   - Payroll schedule
   - Tax payments
   - Debt service
   - Capital expenditures
   - Other disbursements

3. WORKING CAPITAL IMPACT:
   - Accounts receivable changes
   - Inventory changes
   - Accounts payable changes
   - Accruals and prepaids

4. DAILY/WEEKLY CASH POSITION:
   - Opening balance
   - Daily receipts
   - Daily disbursements
   - Closing balance
   - Minimum cash requirement

5. FINANCING NEEDS:
   - Cash shortfalls
   - Timing of needs
   - Funding options
   - Cost of financing

6. CASH OPTIMIZATION:
   - Acceleration opportunities
   - Deferral options
   - Investment of excess
   - Line of credit usage

7. STRESS SCENARIOS:
   - Delayed collections
   - Accelerated payments
   - Revenue shortfall
   - Emergency expenses

8. KEY METRICS:
   - Days cash on hand
   - Cash conversion cycle
   - Liquidity ratios
   - Burn rate (if applicable)

Provide daily detail for first month, weekly for months 2-3, monthly thereafter.""",
            required_variables={
                "current_cash_position", "revenue_forecast",
                "expense_forecast", "working_capital_data",
                "forecast_period"
            },
            temperature=0.2,
            max_tokens=2000
        )