"""
Annual Operating Plan (AOP) Prompt Templates

Templates for budget analysis, variance analysis, and allocation optimization.
"""

from ..templates import PromptTemplate


class AOPTemplates:
    """Collection of AOP-related prompt templates"""
    
    BUDGET_ANALYST_SYSTEM = """You are a senior budget analyst with expertise in annual operating plans, 
    budget management, and financial planning. You provide detailed analysis of budget performance, 
    identify variances, and recommend optimizations. Your analysis is data-driven and focuses on 
    achieving organizational objectives while maintaining fiscal discipline."""
    
    @staticmethod
    def aop_analysis() -> PromptTemplate:
        """Comprehensive AOP analysis template"""
        return PromptTemplate(
            name="aop_comprehensive_analysis",
            template="""Perform comprehensive analysis of the Annual Operating Plan:

AOP BUDGET DATA:
{aop_budget}

ACTUAL PERFORMANCE:
{actual_performance}

PERIOD: {analysis_period}
ORGANIZATION: {organization}
FISCAL YEAR: {fiscal_year}

ANALYZE:

1. BUDGET PERFORMANCE:
   - Overall budget utilization
   - By department/cost center
   - By category (OpEx/CapEx)
   - By project/initiative
   - Burn rate analysis

2. VARIANCE ANALYSIS:
   - Budget vs Actual variances
   - Favorable/unfavorable analysis
   - Variance drivers
   - Trend analysis
   - Forecast accuracy

3. DEPARTMENT ANALYSIS:
   For each department:
   - Budget allocation
   - Utilization rate
   - Major variances
   - Performance metrics
   - Efficiency indicators

4. CATEGORY BREAKDOWN:
   - Personnel costs
   - Operating expenses
   - Capital expenditures
   - Marketing/Sales
   - R&D investments
   - Administrative costs

5. INITIATIVE TRACKING:
   - Strategic initiative funding
   - Progress vs milestones
   - ROI tracking
   - Resource allocation
   - Success metrics

6. QUARTERLY TRENDS:
   - Q1-Q4 progression
   - Seasonal patterns
   - Run rate analysis
   - Projection accuracy
   - Adjustment needs

7. RISK ASSESSMENT:
   - Budget risks
   - Overspend areas
   - Underfunded initiatives
   - External factors
   - Mitigation strategies

8. OPTIMIZATION OPPORTUNITIES:
   - Reallocation recommendations
   - Cost saving opportunities
   - Efficiency improvements
   - Investment priorities
   - Quick wins

9. FORECAST UPDATE:
   - Full year projection
   - Confidence level
   - Key assumptions
   - Scenario planning

10. RECOMMENDATIONS:
    - Immediate actions
    - Budget adjustments
    - Process improvements
    - Next quarter focus
    - Long-term considerations

Provide specific, actionable insights with quantified impact.""",
            required_variables={
                "aop_budget", "actual_performance", "analysis_period",
                "organization", "fiscal_year"
            },
            system_prompt=AOPTemplates.BUDGET_ANALYST_SYSTEM,
            temperature=0.2,
            max_tokens=3000
        )
    
    @staticmethod
    def budget_vs_actual() -> PromptTemplate:
        """Budget vs actual comparison template"""
        return PromptTemplate(
            name="budget_vs_actual_analysis",
            template="""Compare budget versus actual performance:

BUDGET DATA:
{budget_data}

ACTUAL DATA:
{actual_data}

PERIOD: {period}
DEPARTMENT: {department}

PERFORM ANALYSIS:

1. SUMMARY METRICS:
   - Total budget: $
   - Total actual: $
   - Variance: $ and %
   - YTD performance
   - Projected full year

2. LINE ITEM ANALYSIS:
   For each line item:
   - Budget amount
   - Actual amount
   - Variance ($)
   - Variance (%)
   - YTD totals
   - Explanation required if >{variance_threshold}%

3. VARIANCE CATEGORIES:
   - Volume variances
   - Rate/price variances
   - Timing differences
   - One-time items
   - Structural changes

4. TOP VARIANCES:
   - Top 5 favorable
   - Top 5 unfavorable
   - Root causes
   - Action items
   - Accountability

5. TREND ANALYSIS:
   - Monthly progression
   - Variance trends
   - Forecast reliability
   - Seasonal factors
   - Emerging patterns

6. BUDGET HEALTH:
   - Utilization rate
   - Risk indicators
   - Flexibility remaining
   - Contingency status
   - Reforecast needs

7. CORRECTIVE ACTIONS:
   - Immediate steps
   - Budget transfers needed
   - Spending controls
   - Revenue enhancements
   - Process improvements

Format as executive dashboard with drill-down details.""",
            required_variables={
                "budget_data", "actual_data", "period", "department"
            },
            default_values={
                "variance_threshold": 10
            },
            system_prompt=AOPTemplates.BUDGET_ANALYST_SYSTEM,
            temperature=0.1,
            max_tokens=1500
        )
    
    @staticmethod
    def zero_based_budgeting() -> PromptTemplate:
        """Zero-based budgeting analysis template"""
        return PromptTemplate(
            name="zero_based_budget_analysis",
            template="""Perform zero-based budgeting analysis:

CURRENT BUDGET:
{current_budget}

ACTIVITIES/SERVICES:
{activities_list}

COST DRIVERS:
{cost_drivers}

STRATEGIC PRIORITIES:
{strategic_priorities}

ANALYZE:

1. ACTIVITY ANALYSIS:
   For each activity:
   - Purpose and value
   - Cost breakdown
   - Volume/frequency
   - Quality/service level
   - Strategic alignment

2. COST-BENEFIT EVALUATION:
   - Quantified benefits
   - Cost per unit
   - ROI/value creation
   - Alternative approaches
   - Benchmark comparison

3. PRIORITY RANKING:
   - Must have (critical)
   - Should have (important)
   - Nice to have (desirable)
   - Eliminate (no value)
   Score each on 1-10 scale

4. RESOURCE OPTIMIZATION:
   - Minimum viable budget
   - Optimal budget level
   - Maximum value budget
   - Trade-off analysis
   - Synergy opportunities

5. ALTERNATIVE SCENARIOS:
   - Outsourcing options
   - Automation potential
   - Process redesign
   - Shared services
   - Elimination impact

6. BUILD-UP APPROACH:
   Starting from zero:
   - Essential costs
   - Incremental additions
   - Value at each level
   - Breakpoints
   - Optimal allocation

7. SAVINGS IDENTIFICATION:
   - Immediate savings
   - Medium-term opportunities
   - Transformation potential
   - Investment requirements
   - Payback periods

8. IMPLEMENTATION PLAN:
   - Quick wins
   - Phased approach
   - Change management
   - Risk mitigation
   - Success metrics

Provide recommended budget with full justification.""",
            required_variables={
                "current_budget", "activities_list",
                "cost_drivers", "strategic_priorities"
            },
            system_prompt=AOPTemplates.BUDGET_ANALYST_SYSTEM,
            temperature=0.3,
            max_tokens=2000
        )


class BudgetAnalyzer:
    """Specialized budget analysis tools"""
    
    @staticmethod
    def department_budget_analysis() -> PromptTemplate:
        """Analyze department-specific budgets"""
        return PromptTemplate(
            name="department_budget_analysis",
            template="""Analyze department budget performance:

DEPARTMENT: {department_name}
BUDGET ALLOCATION: ${budget_amount}
ACTUAL SPENT: ${actual_spent}
PERIOD: {period}

HISTORICAL DATA:
{historical_performance}

ANALYZE:

1. UTILIZATION ANALYSIS:
   - Current utilization rate
   - Projected full-year utilization
   - Historical utilization patterns
   - Benchmark comparisons

2. SPENDING PATTERNS:
   - Monthly spending rhythm
   - Seasonal variations
   - Front/back loading
   - Emergency/unplanned spending

3. CATEGORY BREAKDOWN:
   - Salaries & benefits
   - Contractors/consultants
   - Software & licenses
   - Travel & entertainment
   - Training & development
   - Other operating expenses

4. PROJECT/INITIATIVE SPENDING:
   - Allocated vs actual by project
   - Project ROI tracking
   - Milestone-based spending
   - Cost overruns/savings

5. EFFICIENCY METRICS:
   - Cost per employee
   - Cost per output unit
   - Productivity indicators
   - Benchmark comparisons

6. FORECAST ACCURACY:
   - Historical forecast accuracy
   - Systematic biases
   - Improvement opportunities
   - Confidence levels

7. RISKS & OPPORTUNITIES:
   - Budget risks
   - Savings opportunities
   - Investment needs
   - Reallocation potential

8. RECOMMENDATIONS:
   - Budget adjustments
   - Spending controls
   - Process improvements
   - Performance targets

Include peer department comparisons where relevant.""",
            required_variables={
                "department_name", "budget_amount", "actual_spent",
                "period", "historical_performance"
            },
            system_prompt=AOPTemplates.BUDGET_ANALYST_SYSTEM,
            temperature=0.2,
            max_tokens=1500
        )
    
    @staticmethod
    def cost_center_analysis() -> PromptTemplate:
        """Analyze cost center performance"""
        return PromptTemplate(
            name="cost_center_analysis",
            template="""Analyze cost center budget and performance:

COST CENTER: {cost_center_id}
COST CENTER NAME: {cost_center_name}
MANAGER: {manager_name}
BUDGET: ${budget_amount}
YTD ACTUAL: ${ytd_actual}

TRANSACTION DETAILS:
{transaction_data}

ANALYZE:

1. SPENDING AUTHORIZATION:
   - Within approval limits
   - Proper authorizations
   - Policy compliance
   - Exception items

2. VENDOR ANALYSIS:
   - Top vendors by spend
   - New vendor additions
   - Contract compliance
   - Payment terms optimization

3. EXPENSE PATTERNS:
   - Recurring vs one-time
   - Fixed vs variable
   - Discretionary spending
   - Emergency purchases

4. BUDGET DISCIPLINE:
   - Adherence to budget
   - Forecast accuracy
   - Spending controls
   - Accountability measures

5. COST OPTIMIZATION:
   - Duplicate spending
   - Consolidation opportunities
   - Negotiation potential
   - Process efficiencies

6. COMPLIANCE CHECK:
   - Policy violations
   - Audit findings
   - Documentation quality
   - Approval workflows

Provide actionable recommendations for cost center manager.""",
            required_variables={
                "cost_center_id", "cost_center_name", "manager_name",
                "budget_amount", "ytd_actual", "transaction_data"
            },
            temperature=0.2,
            max_tokens=1200
        )


class VarianceAnalyzer:
    """Detailed variance analysis tools"""
    
    @staticmethod
    def variance_breakdown() -> PromptTemplate:
        """Detailed variance breakdown analysis"""
        return PromptTemplate(
            name="detailed_variance_breakdown",
            template="""Perform detailed variance breakdown:

BUDGET: {budget_data}
ACTUAL: {actual_data}
FORECAST: {forecast_data}
PERIOD: {period}

BREAKDOWN ANALYSIS:

1. TOTAL VARIANCE DECOMPOSITION:
   - Volume variance: Impact of quantity changes
   - Price/rate variance: Impact of price changes
   - Mix variance: Impact of product/service mix
   - Efficiency variance: Productivity impact
   - Other variances: One-time, timing, etc.

2. REVENUE VARIANCES:
   - Sales volume variance
   - Pricing variance
   - Customer mix variance
   - Product mix variance
   - Geographic mix variance
   - New vs existing customer impact

3. COST VARIANCES:
   Direct Costs:
   - Material price variance
   - Material usage variance
   - Labor rate variance
   - Labor efficiency variance
   
   Indirect Costs:
   - Overhead absorption variance
   - Capacity utilization variance
   - Fixed cost variance
   - Variable cost variance

4. MARGIN ANALYSIS:
   - Gross margin variance
   - Operating margin variance
   - EBITDA variance
   - Contribution margin variance

5. VARIANCE TRENDS:
   - Period-over-period changes
   - Cumulative variances
   - Variance volatility
   - Predictability analysis

6. ROOT CAUSE IDENTIFICATION:
   For each significant variance:
   - Primary driver
   - Contributing factors
   - Controllable vs uncontrollable
   - Management actions taken/needed

7. FORECAST IMPLICATIONS:
   - Impact on full-year forecast
   - Confidence adjustments
   - Risk factors
   - Mitigation strategies

Calculate all variances in both $ and % terms.""",
            required_variables={
                "budget_data", "actual_data", "forecast_data", "period"
            },
            system_prompt=AOPTemplates.BUDGET_ANALYST_SYSTEM,
            temperature=0.1,
            max_tokens=2000
        )
    
    @staticmethod
    def variance_explanation() -> PromptTemplate:
        """Generate variance explanations"""
        return PromptTemplate(
            name="variance_explanation_generator",
            template="""Generate clear explanations for budget variances:

VARIANCE DETAILS:
{variance_details}

CONTEXT:
{business_context}

PERIOD: {period}

GENERATE EXPLANATIONS:

1. EXECUTIVE SUMMARY:
   - Overall variance: $X (Y%)
   - Key drivers (top 3)
   - Business impact
   - Action required

2. DETAILED EXPLANATIONS:
   For each material variance:
   
   VARIANCE: [Line item name]
   Amount: $X (Y% variance)
   
   EXPLANATION:
   - What happened (factual description)
   - Why it happened (root cause)
   - Impact (financial and operational)
   - Action taken/planned
   - Expected resolution timeline
   
   Make explanations:
   - Clear and concise
   - Quantified where possible
   - Action-oriented
   - Accountability-focused

3. VARIANCE CATEGORIES:
   Group variances by:
   - Timing (temporary)
   - Volume-driven
   - Price/rate-driven
   - Efficiency-related
   - Strategic/planned
   - Unplanned/exceptional

4. CORRECTIVE ACTIONS:
   - Immediate actions
   - Process improvements
   - Budget amendments
   - Forecast updates
   - Control enhancements

5. LESSONS LEARNED:
   - What went well
   - What could improve
   - Process enhancements
   - Forecasting improvements

Format for board/executive presentation.""",
            required_variables={
                "variance_details", "business_context", "period"
            },
            temperature=0.2,
            max_tokens=1500
        )


class AllocationOptimizer:
    """Optimize budget allocations"""
    
    @staticmethod
    def allocation_optimization() -> PromptTemplate:
        """Optimize budget allocation across departments/projects"""
        return PromptTemplate(
            name="budget_allocation_optimization",
            template="""Optimize budget allocation for maximum value:

CURRENT ALLOCATION:
{current_allocation}

PERFORMANCE METRICS:
{performance_metrics}

STRATEGIC PRIORITIES:
{strategic_priorities}

CONSTRAINTS:
- Total budget: ${total_budget}
- Minimum allocations: {minimum_requirements}
- Fixed commitments: {fixed_commitments}
- Policy constraints: {policy_constraints}

OPTIMIZE:

1. PERFORMANCE ANALYSIS:
   For each area/project:
   - Current ROI
   - Marginal ROI
   - Strategic value score
   - Risk-adjusted return
   - Efficiency metrics

2. OPTIMAL ALLOCATION:
   Using optimization criteria:
   - Maximize total ROI
   - Meet strategic objectives
   - Maintain risk balance
   - Ensure operational continuity
   
   Recommended allocation:
   [Department/Project]: $Amount (% of total)

3. REALLOCATION PLAN:
   From (reduce):
   - Area: $Amount - Justification
   
   To (increase):
   - Area: $Amount - Expected benefit

4. SENSITIVITY ANALYSIS:
   - Best case scenario
   - Base case scenario
   - Worst case scenario
   - Key assumptions
   - Break points

5. IMPLEMENTATION APPROACH:
   - Phase 1: Quick wins
   - Phase 2: Major shifts
   - Phase 3: Optimization
   - Timeline
   - Change management

6. EXPECTED OUTCOMES:
   - Financial impact
   - Operational benefits
   - Strategic advancement
   - Risk mitigation
   - Success metrics

7. RISK ASSESSMENT:
   - Implementation risks
   - Performance risks
   - Stakeholder risks
   - Mitigation plans

Provide specific reallocation amounts with clear justification.""",
            required_variables={
                "current_allocation", "performance_metrics",
                "strategic_priorities", "total_budget",
                "minimum_requirements", "fixed_commitments",
                "policy_constraints"
            },
            system_prompt=AOPTemplates.BUDGET_ANALYST_SYSTEM,
            temperature=0.3,
            max_tokens=2000
        )
    
    @staticmethod
    def resource_optimization() -> PromptTemplate:
        """Optimize resource allocation"""
        return PromptTemplate(
            name="resource_optimization_analysis",
            template="""Optimize resource allocation across competing priorities:

AVAILABLE RESOURCES:
{available_resources}

RESOURCE REQUESTS:
{resource_requests}

CURRENT UTILIZATION:
{current_utilization}

STRATEGIC ALIGNMENT:
{strategic_scores}

OPTIMIZE ALLOCATION:

1. REQUEST PRIORITIZATION:
   Score each request on:
   - Strategic importance (1-10)
   - ROI potential (1-10)
   - Risk mitigation (1-10)
   - Dependency criticality (1-10)
   - Time sensitivity (1-10)
   
   Overall priority score and ranking

2. RESOURCE MATCHING:
   - Required skills/capabilities
   - Availability windows
   - Cost considerations
   - Quality requirements
   - Alternative resources

3. ALLOCATION SCENARIOS:
   Scenario A: ROI Maximization
   Scenario B: Risk Minimization
   Scenario C: Balanced Approach
   
   For each scenario:
   - Allocation plan
   - Expected outcomes
   - Trade-offs
   - Success probability

4. OPTIMIZATION RESULT:
   Recommended allocation:
   - Project/Initiative: Resources assigned
   - Utilization rate achieved
   - Value delivered
   - Gaps remaining

5. CAPACITY PLANNING:
   - Current capacity
   - Required capacity
   - Gap analysis
   - Expansion options
   - Efficiency improvements

6. CONTINGENCY PLANNING:
   - Resource buffers
   - Backup options
   - Escalation paths
   - Risk mitigation

Provide clear allocation matrix with justification.""",
            required_variables={
                "available_resources", "resource_requests",
                "current_utilization", "strategic_scores"
            },
            temperature=0.3,
            max_tokens=1500
        )