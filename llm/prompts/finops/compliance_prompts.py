"""
Compliance and Regulatory Prompt Templates

Templates for compliance checking, regulatory validation, and audit trails.
"""

from ..templates import PromptTemplate
from ..chains import PromptChain, ChainStep, StepType


class ComplianceTemplates:
    """Collection of compliance and regulatory templates"""
    
    COMPLIANCE_ANALYST_SYSTEM = """You are a compliance and regulatory expert specializing in financial regulations.
    You have deep knowledge of SOX, GDPR, BASEL III, IFRS, GAAP, and other regulatory frameworks.
    Always provide specific regulatory references and ensure accuracy in compliance assessments."""
    
    @staticmethod
    def compliance_check() -> PromptTemplate:
        """Template for comprehensive compliance checking"""
        return PromptTemplate(
            name="compliance_check",
            template="""Perform a comprehensive compliance check on the following:

DOCUMENT/TRANSACTION:
{document_content}

COMPLIANCE FRAMEWORKS TO CHECK:
- SOX (Sarbanes-Oxley): {check_sox}
- GDPR (Data Privacy): {check_gdpr}
- Financial Regulations: {financial_regs}
- Internal Policies: {internal_policies}
- Industry Standards: {industry_standards}

ORGANIZATION CONTEXT:
- Industry: {industry}
- Jurisdiction: {jurisdiction}
- Company Size: {company_size}
- Risk Profile: {risk_profile}

CHECK FOR:
1. REGULATORY COMPLIANCE:
   - Applicable regulations
   - Specific requirements
   - Compliance status (Compliant/Non-compliant/Partial)
   - Required documentation

2. POLICY VIOLATIONS:
   - Internal policy breaches
   - Approval threshold violations
   - Process deviations
   - Documentation gaps

3. RISK INDICATORS:
   - Red flags identified
   - Potential violations
   - Areas of concern
   - Mitigation requirements

4. AUDIT TRAIL:
   - Required documentation present
   - Approval chain complete
   - Timestamps and versioning
   - Change tracking

5. RECOMMENDATIONS:
   - Immediate actions required
   - Documentation needed
   - Process improvements
   - Risk mitigation steps

Provide detailed findings with specific regulatory references.""",
            required_variables={
                "document_content", "industry", "jurisdiction",
                "company_size", "risk_profile"
            },
            default_values={
                "check_sox": "Yes",
                "check_gdpr": "Yes",
                "financial_regs": "All applicable",
                "internal_policies": "Standard corporate policies",
                "industry_standards": "ISO 27001, COBIT",
                "company_size": "Large Enterprise",
                "risk_profile": "Medium"
            },
            system_prompt=COMPLIANCE_ANALYST_SYSTEM,
            temperature=0.1,
            max_tokens=2000
        )
    
    @staticmethod
    def sox_compliance() -> PromptTemplate:
        """Template for SOX compliance verification"""
        return PromptTemplate(
            name="sox_compliance_check",
            template="""Evaluate SOX (Sarbanes-Oxley) compliance for this financial process/transaction:

PROCESS/TRANSACTION DETAILS:
{transaction_details}

CONTROL ENVIRONMENT:
- Control Activities: {control_activities}
- Risk Assessment: {risk_assessment}
- Information Systems: {information_systems}
- Monitoring: {monitoring_activities}

SOX SECTIONS TO EVALUATE:
1. Section 302 - Corporate Responsibility
   - Management certification requirements
   - Internal control assessment
   - Disclosure controls

2. Section 404 - Internal Control Assessment
   - Management assessment of internal controls
   - Auditor attestation
   - Material weakness identification

3. Section 409 - Real-Time Disclosure
   - Material changes reporting
   - Timely disclosure requirements

4. Section 802 - Records Retention
   - Document retention policies
   - Audit trail maintenance
   - Penalties for alteration/destruction

EVALUATE:
1. Control Design Effectiveness
2. Control Operating Effectiveness
3. Documentation Adequacy
4. Testing Requirements
5. Deficiency Severity (Control Deficiency/Significant Deficiency/Material Weakness)

Provide:
- Compliance Status: [COMPLIANT/NON-COMPLIANT/NEEDS REMEDIATION]
- Specific findings with SOX section references
- Remediation requirements if any
- Testing recommendations""",
            required_variables={
                "transaction_details", "control_activities",
                "risk_assessment", "information_systems", "monitoring_activities"
            },
            system_prompt=COMPLIANCE_ANALYST_SYSTEM,
            temperature=0.1,
            max_tokens=1500
        )
    
    @staticmethod
    def gdpr_compliance() -> PromptTemplate:
        """Template for GDPR compliance checking"""
        return PromptTemplate(
            name="gdpr_compliance_check",
            template="""Assess GDPR compliance for the following data processing activity:

DATA PROCESSING ACTIVITY:
{processing_activity}

DATA DETAILS:
- Data Types: {data_types}
- Data Subjects: {data_subjects}
- Processing Purpose: {processing_purpose}
- Legal Basis: {legal_basis}
- Data Recipients: {data_recipients}
- Retention Period: {retention_period}
- Cross-Border Transfer: {cross_border}

GDPR PRINCIPLES CHECK:
1. Lawfulness, Fairness, and Transparency
2. Purpose Limitation
3. Data Minimization
4. Accuracy
5. Storage Limitation
6. Integrity and Confidentiality
7. Accountability

RIGHTS ASSESSMENT:
- Right to Access
- Right to Rectification
- Right to Erasure
- Right to Data Portability
- Right to Object
- Rights related to automated decision-making

TECHNICAL & ORGANIZATIONAL MEASURES:
- Encryption: {encryption_used}
- Pseudonymization: {pseudonymization}
- Access Controls: {access_controls}
- Data Protection by Design: {dpbd_implemented}

Provide:
1. Compliance status for each GDPR principle
2. Identified gaps and violations
3. Required remediation actions
4. Documentation requirements
5. Risk assessment
6. Recommendations for compliance""",
            required_variables={
                "processing_activity", "data_types", "data_subjects",
                "processing_purpose", "legal_basis", "retention_period"
            },
            default_values={
                "data_recipients": "Internal only",
                "cross_border": "No",
                "encryption_used": "Yes",
                "pseudonymization": "Partial",
                "access_controls": "Role-based",
                "dpbd_implemented": "Yes"
            },
            system_prompt=COMPLIANCE_ANALYST_SYSTEM,
            temperature=0.1,
            max_tokens=1500
        )
    
    @staticmethod
    def regulatory_change_impact() -> PromptTemplate:
        """Template for assessing regulatory change impact"""
        return PromptTemplate(
            name="regulatory_change_impact",
            template="""Assess the impact of regulatory changes on our operations:

REGULATORY CHANGE:
{regulatory_change}

EFFECTIVE DATE: {effective_date}
JURISDICTION: {jurisdiction}
REGULATORY BODY: {regulatory_body}

CURRENT STATE:
{current_processes}

ORGANIZATION PROFILE:
- Industry: {industry}
- Size: {organization_size}
- Geographic Presence: {geographic_presence}
- Current Compliance Status: {current_compliance}

IMPACT ASSESSMENT REQUIRED:
1. PROCESS IMPACT:
   - Affected processes
   - Required changes
   - Implementation complexity
   - Timeline requirements

2. SYSTEM IMPACT:
   - IT system changes
   - Data requirements
   - Integration needs
   - Testing requirements

3. FINANCIAL IMPACT:
   - Implementation costs
   - Ongoing compliance costs
   - Potential penalties
   - Resource requirements

4. ORGANIZATIONAL IMPACT:
   - Training needs
   - New roles/responsibilities
   - Policy updates
   - Cultural changes

5. RISK ASSESSMENT:
   - Compliance risks
   - Implementation risks
   - Timeline risks
   - Reputation risks

6. IMPLEMENTATION ROADMAP:
   - Priority actions
   - Quick wins
   - Major milestones
   - Dependencies

Provide detailed impact analysis with specific recommendations.""",
            required_variables={
                "regulatory_change", "effective_date", "jurisdiction",
                "regulatory_body", "current_processes", "industry",
                "organization_size", "geographic_presence", "current_compliance"
            },
            system_prompt=COMPLIANCE_ANALYST_SYSTEM,
            temperature=0.2,
            max_tokens=2000
        )


class ComplianceChecker:
    """Automated compliance checking system"""
    
    @staticmethod
    def create_compliance_chain() -> PromptChain:
        """Create multi-step compliance checking chain"""
        chain = PromptChain(
            name="compliance_check_chain",
            description="Comprehensive compliance validation chain"
        )
        
        # Step 1: Identify applicable regulations
        chain.add_step(ChainStep(
            step_id="identify_regulations",
            name="Identify Applicable Regulations",
            step_type=StepType.ANALYSIS,
            prompt_template="""Identify all applicable regulations for:

DOCUMENT/TRANSACTION:
{input_data}

CONTEXT:
- Industry: {industry}
- Jurisdiction: {jurisdiction}
- Transaction Type: {transaction_type}

List all applicable:
1. Federal regulations
2. State/local regulations
3. Industry standards
4. International regulations (if applicable)
5. Internal policies

Output as structured JSON with regulation name, scope, and key requirements.""",
            temperature=0.1,
            output_format="json"
        ))
        
        # Step 2: Check compliance for each regulation
        chain.add_step(ChainStep(
            step_id="check_compliance",
            name="Check Compliance",
            step_type=StepType.VALIDATION,
            prompt_template="""Check compliance against identified regulations:

REGULATIONS:
{identify_regulations_output}

DOCUMENT/TRANSACTION:
{input_data}

For each regulation, verify:
1. Specific requirements met/not met
2. Documentation present/missing
3. Approval requirements satisfied
4. Timing requirements met
5. Reporting obligations fulfilled

Provide detailed compliance status for each regulation.""",
            depends_on=["identify_regulations"],
            temperature=0.1
        ))
        
        # Step 3: Risk assessment
        chain.add_step(ChainStep(
            step_id="assess_risk",
            name="Risk Assessment",
            step_type=StepType.ANALYSIS,
            prompt_template="""Assess compliance risks based on findings:

COMPLIANCE CHECK RESULTS:
{check_compliance_output}

Evaluate:
1. Severity of non-compliance (Critical/High/Medium/Low)
2. Potential penalties
3. Reputation impact
4. Remediation complexity
5. Likelihood of detection

Provide risk matrix and prioritized risk list.""",
            depends_on=["check_compliance"],
            temperature=0.2
        ))
        
        # Step 4: Generate remediation plan
        chain.add_step(ChainStep(
            step_id="remediation_plan",
            name="Remediation Plan",
            step_type=StepType.DECISION,
            prompt_template="""Create remediation plan for compliance issues:

COMPLIANCE ISSUES:
{check_compliance_output}

RISK ASSESSMENT:
{assess_risk_output}

Generate:
1. Immediate actions (within 24 hours)
2. Short-term fixes (within 1 week)
3. Long-term improvements (within 1 month)
4. Process changes required
5. Documentation needs
6. Training requirements
7. Estimated timeline and resources

Format as actionable project plan.""",
            depends_on=["check_compliance", "assess_risk"],
            temperature=0.3,
            max_tokens=1000
        ))
        
        return chain


class RegulatoryValidator:
    """Validates transactions against regulatory requirements"""
    
    @staticmethod
    def approval_threshold_check() -> PromptTemplate:
        """Check if approval thresholds are met"""
        return PromptTemplate(
            name="approval_threshold_check",
            template="""Validate approval thresholds for this transaction:

TRANSACTION DETAILS:
- Type: {transaction_type}
- Amount: ${amount}
- Department: {department}
- Requestor: {requestor}
- Requestor Level: {requestor_level}

APPROVAL MATRIX:
{approval_matrix}

CURRENT APPROVALS:
{current_approvals}

VALIDATE:
1. Required approval levels based on amount
2. Delegation of authority compliance
3. Segregation of duties
4. Conflict of interest checks
5. Special conditions (emergency, exception)

OUTPUT:
- Approval Status: [COMPLETE/PENDING/VIOLATION]
- Missing Approvals: [List required approvers]
- Violations: [List any policy violations]
- Next Steps: [Required actions]""",
            required_variables={
                "transaction_type", "amount", "department",
                "requestor", "requestor_level", "approval_matrix",
                "current_approvals"
            },
            temperature=0.1,
            output_format="json",
            max_tokens=500
        )


class AuditTrailGenerator:
    """Generates comprehensive audit trails"""
    
    @staticmethod
    def audit_trail_template() -> PromptTemplate:
        """Generate audit trail documentation"""
        return PromptTemplate(
            name="audit_trail_generation",
            template="""Generate comprehensive audit trail for:

TRANSACTION/PROCESS:
{transaction_details}

TIMELINE:
{event_timeline}

PARTICIPANTS:
{participants}

GENERATE AUDIT TRAIL INCLUDING:

1. TRANSACTION SUMMARY:
   - Transaction ID
   - Type and purpose
   - Key dates
   - Final outcome

2. CHRONOLOGICAL EVENTS:
   - Timestamp
   - Actor
   - Action taken
   - System/location
   - Changes made
   - Justification

3. APPROVAL CHAIN:
   - Approver name and role
   - Approval timestamp
   - Comments/conditions
   - Delegation details (if any)

4. DATA CHANGES:
   - Field changed
   - Old value
   - New value
   - Change reason
   - Changed by

5. COMPLIANCE MARKERS:
   - Regulatory checkpoints
   - Control validations
   - Exception approvals
   - Risk assessments

6. SUPPORTING DOCUMENTATION:
   - Document references
   - System logs
   - Communication records
   - External validations

Format as structured audit report suitable for regulatory review.""",
            required_variables={
                "transaction_details", "event_timeline", "participants"
            },
            system_prompt="""You are an audit documentation specialist. 
            Create clear, complete, and legally defensible audit trails that meet 
            regulatory requirements and support internal/external audits.""",
            temperature=0.1,
            max_tokens=2000
        )