"""
ROI (Return on Investment) Calculation Prompt Templates

Templates for ROI, NPV, IRR, and payback period calculations.
"""

from ..templates import PromptTemplate
from ..chains import PromptChain, ChainStep, StepType


class ROITemplates:
    """Collection of ROI calculation templates"""
    
    FINANCIAL_ANALYST_SYSTEM = """You are a financial analyst specializing in investment analysis and ROI calculations.
    You provide accurate financial calculations with clear explanations of assumptions and methodologies.
    Always show your work step-by-step and highlight key insights for decision-making."""
    
    @staticmethod
    def roi_calculation() -> PromptTemplate:
        """Template for comprehensive ROI calculation"""
        return PromptTemplate(
            name="roi_calculation",
            template="""Calculate the Return on Investment (ROI) for the following project:

PROJECT DETAILS:
{project_description}

INVESTMENT COSTS:
- Initial Investment: ${initial_investment}
- Implementation Costs: ${implementation_costs}
- Training Costs: ${training_costs}
- Annual Maintenance: ${annual_maintenance}
- Project Duration: {project_years} years

EXPECTED BENEFITS:
- Annual Cost Savings: ${annual_cost_savings}
- Revenue Increase: ${revenue_increase}
- Productivity Gains: ${productivity_value}
- Other Benefits: {other_benefits}

FINANCIAL PARAMETERS:
- Discount Rate: {discount_rate}%
- Tax Rate: {tax_rate}%
- Inflation Rate: {inflation_rate}%

Calculate and provide:

1. SIMPLE ROI:
   - Total Investment
   - Total Returns
   - ROI Percentage
   - Payback Period

2. NPV (Net Present Value):
   - Year-by-year cash flows
   - Discounted cash flows
   - Total NPV

3. IRR (Internal Rate of Return):
   - IRR calculation
   - Comparison with hurdle rate

4. SENSITIVITY ANALYSIS:
   - Best case scenario (+20% benefits)
   - Worst case scenario (-20% benefits)
   - Break-even analysis

5. KEY INSIGHTS:
   - Investment recommendation
   - Risk factors
   - Critical success factors

Show all calculations with formulas used.""",
            required_variables={
                "project_description", "initial_investment", "implementation_costs",
                "training_costs", "annual_maintenance", "project_years",
                "annual_cost_savings", "revenue_increase", "productivity_value",
                "other_benefits", "discount_rate", "tax_rate", "inflation_rate"
            },
            default_values={
                "implementation_costs": 0,
                "training_costs": 0,
                "productivity_value": 0,
                "other_benefits": "None specified",
                "discount_rate": 10,
                "tax_rate": 25,
                "inflation_rate": 2,
                "project_years": 5
            },
            system_prompt=FINANCIAL_ANALYST_SYSTEM,
            temperature=0.2,
            max_tokens=2000
        )
    
    @staticmethod
    def quick_roi_assessment() -> PromptTemplate:
        """Template for quick ROI assessment"""
        return PromptTemplate(
            name="quick_roi_assessment",
            template="""Provide a quick ROI assessment for this investment:

INVESTMENT: ${investment_amount}
EXPECTED ANNUAL RETURN: ${annual_return}
TIME HORIZON: {time_horizon} years

Calculate:
1. Simple ROI percentage
2. Payback period
3. 5-year total return
4. Risk-adjusted recommendation

Quick assessment (2-3 paragraphs):""",
            required_variables={
                "investment_amount", "annual_return", "time_horizon"
            },
            default_values={"time_horizon": 3},
            temperature=0.3,
            max_tokens=500
        )
    
    @staticmethod
    def npv_calculation() -> PromptTemplate:
        """Template for detailed NPV calculation"""
        return PromptTemplate(
            name="npv_calculation",
            template="""Calculate the Net Present Value (NPV) for this investment:

CASH FLOWS:
Year 0 (Initial): ${year_0_flow}
Year 1: ${year_1_flow}
Year 2: ${year_2_flow}
Year 3: ${year_3_flow}
Year 4: ${year_4_flow}
Year 5: ${year_5_flow}
Additional Years: {additional_flows}

DISCOUNT RATE: {discount_rate}%

Provide:
1. Year-by-year present value calculations
2. Total NPV
3. Profitability Index (PI)
4. Modified Internal Rate of Return (MIRR)
5. Interpretation and recommendation

Use the formula: NPV = Σ [Ct / (1+r)^t] - C0

Show all steps clearly.""",
            required_variables={
                "year_0_flow", "year_1_flow", "year_2_flow",
                "year_3_flow", "year_4_flow", "year_5_flow",
                "discount_rate"
            },
            default_values={
                "additional_flows": "None",
                "discount_rate": 10
            },
            system_prompt=FINANCIAL_ANALYST_SYSTEM,
            temperature=0.1,
            max_tokens=1000
        )
    
    @staticmethod
    def comparative_roi_analysis() -> PromptTemplate:
        """Template for comparing ROI of multiple options"""
        return PromptTemplate(
            name="comparative_roi_analysis",
            template="""Compare the ROI of the following investment options:

OPTION A: {option_a_name}
- Investment: ${option_a_investment}
- Expected Annual Return: ${option_a_return}
- Risk Level: {option_a_risk}
- Duration: {option_a_duration} years

OPTION B: {option_b_name}
- Investment: ${option_b_investment}
- Expected Annual Return: ${option_b_return}
- Risk Level: {option_b_risk}
- Duration: {option_b_duration} years

OPTION C: {option_c_name}
- Investment: ${option_c_investment}
- Expected Annual Return: ${option_c_return}
- Risk Level: {option_c_risk}
- Duration: {option_c_duration} years

EVALUATION CRITERIA:
- Minimum Acceptable ROI: {min_roi}%
- Risk Tolerance: {risk_tolerance}
- Time Horizon: {time_horizon} years

Provide:
1. ROI calculation for each option
2. Risk-adjusted returns
3. Comparative matrix
4. Recommendation with rationale
5. Optimal portfolio mix (if applicable)""",
            required_variables={
                "option_a_name", "option_a_investment", "option_a_return",
                "option_a_risk", "option_a_duration",
                "option_b_name", "option_b_investment", "option_b_return",
                "option_b_risk", "option_b_duration",
                "option_c_name", "option_c_investment", "option_c_return",
                "option_c_risk", "option_c_duration",
                "min_roi", "risk_tolerance", "time_horizon"
            },
            default_values={
                "min_roi": 15,
                "risk_tolerance": "Medium",
                "time_horizon": 5
            },
            temperature=0.3,
            max_tokens=1500
        )


class ROICalculator:
    """Specialized ROI calculator with chain-of-thought reasoning"""
    
    @staticmethod
    def create_calculation_chain() -> PromptChain:
        """Create a multi-step ROI calculation chain"""
        chain = PromptChain(
            name="roi_calculation_chain",
            description="Step-by-step ROI calculation with validation"
        )
        
        # Step 1: Validate and structure inputs
        chain.add_step(ChainStep(
            step_id="validate_inputs",
            name="Validate Inputs",
            step_type=StepType.VALIDATION,
            prompt_template="""Validate and structure the following investment data:

{input_data}

Check for:
1. Completeness of required financial data
2. Realistic value ranges
3. Consistency in time periods
4. Currency and unit consistency

Output a structured JSON with validated data and any warnings.""",
            temperature=0.1,
            output_format="json"
        ))
        
        # Step 2: Calculate basic ROI
        chain.add_step(ChainStep(
            step_id="basic_roi",
            name="Basic ROI Calculation",
            step_type=StepType.REASONING,
            prompt_template="""Using the validated data:
{validate_inputs_output}

Calculate:
1. Total investment cost
2. Total expected returns
3. Simple ROI percentage
4. Payback period

Show formulas and step-by-step calculations.""",
            depends_on=["validate_inputs"],
            temperature=0.2
        ))
        
        # Step 3: Calculate NPV
        chain.add_step(ChainStep(
            step_id="npv_calc",
            name="NPV Calculation",
            step_type=StepType.REASONING,
            prompt_template="""Based on the cash flows from:
{validate_inputs_output}

Calculate Net Present Value:
1. Project cash flows for each year
2. Apply discount rate
3. Calculate present value of each cash flow
4. Sum to get NPV

Show detailed year-by-year calculations.""",
            depends_on=["validate_inputs"],
            temperature=0.2
        ))
        
        # Step 4: Risk assessment
        chain.add_step(ChainStep(
            step_id="risk_assessment",
            name="Risk-Adjusted Returns",
            step_type=StepType.ANALYSIS,
            prompt_template="""Given the ROI calculations:
Basic ROI: {basic_roi_output}
NPV: {npv_calc_output}

Perform risk assessment:
1. Identify key risk factors
2. Calculate risk-adjusted returns
3. Perform sensitivity analysis
4. Determine confidence intervals

Provide risk-adjusted ROI and recommendations.""",
            depends_on=["basic_roi", "npv_calc"],
            temperature=0.3
        ))
        
        # Step 5: Final recommendation
        chain.add_step(ChainStep(
            step_id="recommendation",
            name="Investment Recommendation",
            step_type=StepType.DECISION,
            prompt_template="""Based on all calculations:
Validated Data: {validate_inputs_output}
Basic ROI: {basic_roi_output}
NPV: {npv_calc_output}
Risk Assessment: {risk_assessment_output}

Provide final investment recommendation:
1. GO/NO-GO decision
2. Key financial metrics summary
3. Risk-return profile
4. Conditions or modifications to improve ROI
5. Comparison with benchmark/hurdle rate

Format as executive decision brief.""",
            depends_on=["validate_inputs", "basic_roi", "npv_calc", "risk_assessment"],
            temperature=0.2,
            max_tokens=800
        ))
        
        return chain


class PaybackAnalyzer:
    """Analyzer for payback period calculations"""
    
    @staticmethod
    def payback_period_template() -> PromptTemplate:
        """Template for payback period analysis"""
        return PromptTemplate(
            name="payback_period_analysis",
            template="""Calculate the payback period for this investment:

INITIAL INVESTMENT: ${initial_investment}

EXPECTED CASH FLOWS:
{cash_flows}

ADDITIONAL FACTORS:
- Consider taxes: {consider_taxes}
- Include depreciation: {include_depreciation}
- Account for inflation: {account_inflation}

Calculate:
1. Simple Payback Period
2. Discounted Payback Period (using {discount_rate}% rate)
3. Cash flow break-even point
4. Cumulative cash flow chart

Provide month-by-month or year-by-year breakdown showing when investment is recovered.""",
            required_variables={
                "initial_investment", "cash_flows", "discount_rate"
            },
            default_values={
                "consider_taxes": "Yes",
                "include_depreciation": "No",
                "account_inflation": "Yes",
                "discount_rate": 10
            },
            temperature=0.2,
            max_tokens=1000
        )


class NPVCalculator:
    """Specialized NPV calculator"""
    
    @staticmethod
    def npv_with_terminal_value() -> PromptTemplate:
        """NPV calculation including terminal value"""
        return PromptTemplate(
            name="npv_with_terminal",
            template="""Calculate NPV including terminal value:

PROJECT CASH FLOWS (Years 1-{forecast_years}):
{project_cash_flows}

TERMINAL VALUE ASSUMPTIONS:
- Growth Rate: {terminal_growth_rate}%
- Exit Multiple: {exit_multiple}x
- Method: {terminal_method}

DISCOUNT RATE: {discount_rate}%

Calculate:
1. Present value of projected cash flows
2. Terminal value calculation
3. Present value of terminal value
4. Total NPV
5. Sensitivity to terminal value assumptions

Explain the choice of terminal value method and its impact on valuation.""",
            required_variables={
                "forecast_years", "project_cash_flows",
                "terminal_growth_rate", "exit_multiple",
                "terminal_method", "discount_rate"
            },
            default_values={
                "terminal_growth_rate": 2,
                "exit_multiple": 5,
                "terminal_method": "Perpetuity Growth",
                "discount_rate": 10
            },
            temperature=0.2,
            max_tokens=1200
        )