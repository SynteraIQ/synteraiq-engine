"""
Compliance Agent - Ensures proposals meet regulatory and policy requirements

This agent validates proposals against compliance rules and generates audit trails.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from enum import Enum
import hashlib
import json

from agents.core.base_agent import BaseAgent, AgentRequest, AgentResponse

logger = logging.getLogger(__name__)


class ComplianceStatus(Enum):
    """Compliance status levels"""
    COMPLIANT = "compliant"
    NON_COMPLIANT = "non_compliant"
    NEEDS_REVIEW = "needs_review"
    CONDITIONAL = "conditional"


class RiskLevel(Enum):
    """Risk levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ComplianceCheck:
    """Individual compliance check result"""
    check_id: str
    check_name: str
    category: str  # "policy", "regulatory", "financial", "operational"
    status: ComplianceStatus
    details: str
    evidence: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class RiskAssessment:
    """Risk assessment result"""
    risk_id: str
    risk_type: str
    description: str
    likelihood: RiskLevel
    impact: RiskLevel
    overall_risk: RiskLevel
    mitigation_strategies: List[str]
    monitoring_required: bool
    owner: Optional[str] = None


@dataclass
class AuditEntry:
    """Audit trail entry"""
    audit_id: str
    timestamp: datetime
    action: str
    entity_type: str
    entity_id: str
    performed_by: str
    details: Dict[str, Any]
    compliance_impact: Optional[str] = None
    hash: Optional[str] = None  # For tamper detection


@dataclass
class ComplianceScore:
    """Overall compliance score"""
    overall_score: float  # 0-100
    category_scores: Dict[str, float]
    status: ComplianceStatus
    total_checks: int
    passed_checks: int
    failed_checks: int
    warnings: int
    risk_level: RiskLevel
    certification_eligible: bool
    next_review_date: Optional[datetime] = None


class ComplianceAgent(BaseAgent):
    """
    Compliance agent for policy validation and regulatory checks
    
    Capabilities:
    - Policy validation
    - Regulatory compliance checks
    - Risk assessment
    - Audit trail generation
    - Compliance scoring
    - Recommendation generation
    """
    
    def __init__(self):
        super().__init__(agent_type="compliance")
        
        # Load compliance rules and policies
        self._policies = self._load_policies()
        self._regulations = self._load_regulations()
        self._risk_matrix = self._load_risk_matrix()
        self._audit_trail: List[AuditEntry] = []
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process compliance requests"""
        task_type = request.task_type
        
        if task_type == "validate_compliance":
            return await self._handle_compliance_validation(request)
        elif task_type == "assess_risk":
            return await self._handle_risk_assessment(request)
        elif task_type == "generate_audit_trail":
            return await self._handle_audit_trail_generation(request)
        elif task_type == "calculate_score":
            return await self._handle_score_calculation(request)
        elif task_type == "check_policy":
            return await self._handle_policy_check(request)
        elif task_type == "recommend_actions":
            return await self._handle_recommendations(request)
        else:
            return AgentResponse(
                result=None,
                error=f"Unknown task type: {task_type}",
                metadata={"supported_tasks": [
                    "validate_compliance", "assess_risk", "generate_audit_trail",
                    "calculate_score", "check_policy", "recommend_actions"
                ]}
            )
    
    async def validate_compliance(self, proposal: Dict[str, Any]) -> List[ComplianceCheck]:
        """
        Validate proposal compliance
        
        Args:
            proposal: Proposal data to validate
            
        Returns:
            List of compliance check results
        """
        checks = []
        
        # Financial compliance checks
        checks.extend(await self._check_financial_compliance(proposal))
        
        # Policy compliance checks
        checks.extend(await self._check_policy_compliance(proposal))
        
        # Regulatory compliance checks
        checks.extend(await self._check_regulatory_compliance(proposal))
        
        # Operational compliance checks
        checks.extend(await self._check_operational_compliance(proposal))
        
        return checks
    
    async def assess_risks(self, proposal: Dict[str, Any]) -> List[RiskAssessment]:
        """
        Assess risks associated with the proposal
        
        Args:
            proposal: Proposal data
            
        Returns:
            List of identified risks
        """
        risks = []
        
        # Financial risks
        budget = Decimal(str(proposal.get("budget", 0)))
        if budget > Decimal("1000000"):
            risks.append(RiskAssessment(
                risk_id="FIN001",
                risk_type="financial",
                description="High-value proposal requires additional oversight",
                likelihood=RiskLevel.MEDIUM,
                impact=RiskLevel.HIGH,
                overall_risk=RiskLevel.HIGH,
                mitigation_strategies=[
                    "Implement phased approval process",
                    "Require quarterly budget reviews",
                    "Establish contingency reserves"
                ],
                monitoring_required=True
            ))
        
        # Timeline risks
        timeline = proposal.get("timeline_months", 0)
        if timeline > 24:
            risks.append(RiskAssessment(
                risk_id="OPS001",
                risk_type="operational",
                description="Extended timeline increases project risk",
                likelihood=RiskLevel.HIGH,
                impact=RiskLevel.MEDIUM,
                overall_risk=RiskLevel.MEDIUM,
                mitigation_strategies=[
                    "Define clear milestones",
                    "Implement regular progress reviews",
                    "Consider phased delivery"
                ],
                monitoring_required=True
            ))
        
        # ROI risks
        roi = proposal.get("roi", 0)
        if roi < 10:
            risks.append(RiskAssessment(
                risk_id="STR001",
                risk_type="strategic",
                description="Low ROI may not justify investment",
                likelihood=RiskLevel.MEDIUM,
                impact=RiskLevel.MEDIUM,
                overall_risk=RiskLevel.MEDIUM,
                mitigation_strategies=[
                    "Re-evaluate business case",
                    "Identify additional value streams",
                    "Consider alternative approaches"
                ],
                monitoring_required=False
            ))
        
        # Vendor risks
        if proposal.get("vendor_required", False):
            risks.append(RiskAssessment(
                risk_id="VEN001",
                risk_type="vendor",
                description="External vendor dependency",
                likelihood=RiskLevel.MEDIUM,
                impact=RiskLevel.MEDIUM,
                overall_risk=RiskLevel.MEDIUM,
                mitigation_strategies=[
                    "Conduct vendor due diligence",
                    "Include penalty clauses in contracts",
                    "Identify backup vendors"
                ],
                monitoring_required=True
            ))
        
        # Compliance risks
        if proposal.get("data_processing", False):
            risks.append(RiskAssessment(
                risk_id="COMP001",
                risk_type="compliance",
                description="Data processing requires privacy compliance",
                likelihood=RiskLevel.LOW,
                impact=RiskLevel.HIGH,
                overall_risk=RiskLevel.MEDIUM,
                mitigation_strategies=[
                    "Conduct privacy impact assessment",
                    "Implement data protection measures",
                    "Ensure GDPR/CCPA compliance"
                ],
                monitoring_required=True
            ))
        
        return risks
    
    async def generate_audit_trail(self, action: str, entity_type: str, entity_id: str,
                                  performed_by: str, details: Dict[str, Any]) -> AuditEntry:
        """
        Generate an audit trail entry
        
        Args:
            action: Action performed
            entity_type: Type of entity (proposal, approval, etc.)
            entity_id: ID of the entity
            performed_by: User who performed the action
            details: Additional details
            
        Returns:
            AuditEntry created
        """
        # Create audit entry
        audit_entry = AuditEntry(
            audit_id=self._generate_audit_id(),
            timestamp=datetime.utcnow(),
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            performed_by=performed_by,
            details=details
        )
        
        # Determine compliance impact
        if action in ["approve", "reject", "override"]:
            audit_entry.compliance_impact = "high"
        elif action in ["modify", "update"]:
            audit_entry.compliance_impact = "medium"
        else:
            audit_entry.compliance_impact = "low"
        
        # Generate hash for tamper detection
        audit_entry.hash = self._generate_audit_hash(audit_entry)
        
        # Store in audit trail
        self._audit_trail.append(audit_entry)
        
        return audit_entry
    
    async def calculate_compliance_score(self, checks: List[ComplianceCheck]) -> ComplianceScore:
        """
        Calculate overall compliance score
        
        Args:
            checks: List of compliance checks performed
            
        Returns:
            ComplianceScore with detailed breakdown
        """
        if not checks:
            return ComplianceScore(
                overall_score=0.0,
                category_scores={},
                status=ComplianceStatus.NEEDS_REVIEW,
                total_checks=0,
                passed_checks=0,
                failed_checks=0,
                warnings=0,
                risk_level=RiskLevel.HIGH,
                certification_eligible=False
            )
        
        # Count results by status
        passed = sum(1 for c in checks if c.status == ComplianceStatus.COMPLIANT)
        failed = sum(1 for c in checks if c.status == ComplianceStatus.NON_COMPLIANT)
        warnings = sum(1 for c in checks if c.status in [ComplianceStatus.NEEDS_REVIEW, ComplianceStatus.CONDITIONAL])
        
        # Calculate category scores
        category_scores = {}
        categories = set(c.category for c in checks)
        
        for category in categories:
            category_checks = [c for c in checks if c.category == category]
            category_passed = sum(1 for c in category_checks if c.status == ComplianceStatus.COMPLIANT)
            category_score = (category_passed / len(category_checks) * 100) if category_checks else 0
            category_scores[category] = category_score
        
        # Calculate overall score
        overall_score = (passed / len(checks) * 100) if checks else 0
        
        # Determine status
        if failed > 0:
            status = ComplianceStatus.NON_COMPLIANT
        elif warnings > 0:
            status = ComplianceStatus.CONDITIONAL
        elif overall_score >= 95:
            status = ComplianceStatus.COMPLIANT
        else:
            status = ComplianceStatus.NEEDS_REVIEW
        
        # Determine risk level
        if overall_score >= 90:
            risk_level = RiskLevel.LOW
        elif overall_score >= 75:
            risk_level = RiskLevel.MEDIUM
        elif overall_score >= 50:
            risk_level = RiskLevel.HIGH
        else:
            risk_level = RiskLevel.CRITICAL
        
        # Certification eligibility
        certification_eligible = (overall_score >= 85 and failed == 0)
        
        return ComplianceScore(
            overall_score=overall_score,
            category_scores=category_scores,
            status=status,
            total_checks=len(checks),
            passed_checks=passed,
            failed_checks=failed,
            warnings=warnings,
            risk_level=risk_level,
            certification_eligible=certification_eligible,
            next_review_date=datetime.utcnow().replace(month=datetime.utcnow().month + 3)
        )
    
    async def recommend_compliance_actions(self, checks: List[ComplianceCheck], 
                                          risks: List[RiskAssessment]) -> List[Dict[str, Any]]:
        """
        Generate compliance recommendations
        
        Args:
            checks: Compliance check results
            risks: Risk assessment results
            
        Returns:
            List of prioritized recommendations
        """
        recommendations = []
        
        # Address failed checks first
        for check in checks:
            if check.status == ComplianceStatus.NON_COMPLIANT:
                recommendations.append({
                    "priority": "critical",
                    "category": check.category,
                    "action": f"Address non-compliance: {check.check_name}",
                    "details": check.details,
                    "steps": check.recommendations,
                    "timeline": "immediate"
                })
        
        # Address high risks
        for risk in risks:
            if risk.overall_risk in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
                recommendations.append({
                    "priority": "high",
                    "category": "risk_mitigation",
                    "action": f"Mitigate {risk.risk_type} risk",
                    "details": risk.description,
                    "steps": risk.mitigation_strategies,
                    "timeline": "within_7_days"
                })
        
        # Address warnings
        for check in checks:
            if check.status in [ComplianceStatus.NEEDS_REVIEW, ComplianceStatus.CONDITIONAL]:
                recommendations.append({
                    "priority": "medium",
                    "category": check.category,
                    "action": f"Review and improve: {check.check_name}",
                    "details": check.details,
                    "steps": check.recommendations,
                    "timeline": "within_30_days"
                })
        
        # Sort by priority
        priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        recommendations.sort(key=lambda x: priority_order.get(x["priority"], 4))
        
        return recommendations
    
    # Private helper methods
    
    async def _check_financial_compliance(self, proposal: Dict[str, Any]) -> List[ComplianceCheck]:
        """Check financial compliance"""
        checks = []
        
        budget = Decimal(str(proposal.get("budget", 0)))
        
        # Budget threshold check
        check = ComplianceCheck(
            check_id="FIN_CHK_001",
            check_name="Budget Approval Threshold",
            category="financial",
            status=ComplianceStatus.COMPLIANT,
            details="",
            evidence=[]
        )
        
        if budget > Decimal("1000000"):
            check.status = ComplianceStatus.CONDITIONAL
            check.details = "Requires board approval for amounts over $1M"
            check.recommendations = ["Obtain board approval before proceeding"]
        elif budget > Decimal("500000"):
            check.status = ComplianceStatus.CONDITIONAL
            check.details = "Requires executive approval for amounts over $500K"
            check.recommendations = ["Obtain executive approval"]
        else:
            check.details = "Within standard approval limits"
        
        checks.append(check)
        
        # ROI requirement check
        roi = proposal.get("roi", 0)
        roi_check = ComplianceCheck(
            check_id="FIN_CHK_002",
            check_name="Minimum ROI Requirement",
            category="financial",
            status=ComplianceStatus.COMPLIANT,
            details="",
            evidence=[f"ROI: {roi}%"]
        )
        
        if roi < 15:
            roi_check.status = ComplianceStatus.NEEDS_REVIEW
            roi_check.details = "ROI below 15% threshold"
            roi_check.recommendations = ["Provide additional justification", "Consider optimization"]
        else:
            roi_check.details = "Meets minimum ROI requirements"
        
        checks.append(roi_check)
        
        return checks
    
    async def _check_policy_compliance(self, proposal: Dict[str, Any]) -> List[ComplianceCheck]:
        """Check policy compliance"""
        checks = []
        
        # Procurement policy check
        vendor_required = proposal.get("vendor_required", False)
        if vendor_required:
            check = ComplianceCheck(
                check_id="POL_CHK_001",
                check_name="Procurement Policy",
                category="policy",
                status=ComplianceStatus.CONDITIONAL,
                details="Vendor procurement required",
                evidence=["Vendor requirement flagged"],
                recommendations=[
                    "Follow procurement process",
                    "Obtain multiple quotes",
                    "Complete vendor assessment"
                ]
            )
            checks.append(check)
        
        # Documentation policy check
        has_justification = bool(proposal.get("justification"))
        doc_check = ComplianceCheck(
            check_id="POL_CHK_002",
            check_name="Documentation Requirements",
            category="policy",
            status=ComplianceStatus.COMPLIANT if has_justification else ComplianceStatus.NON_COMPLIANT,
            details="Business justification " + ("provided" if has_justification else "missing"),
            evidence=[]
        )
        
        if not has_justification:
            doc_check.recommendations = ["Provide business justification", "Include cost-benefit analysis"]
        
        checks.append(doc_check)
        
        return checks
    
    async def _check_regulatory_compliance(self, proposal: Dict[str, Any]) -> List[ComplianceCheck]:
        """Check regulatory compliance"""
        checks = []
        
        # Data privacy check (if applicable)
        if proposal.get("data_processing", False):
            check = ComplianceCheck(
                check_id="REG_CHK_001",
                check_name="Data Privacy Regulations",
                category="regulatory",
                status=ComplianceStatus.NEEDS_REVIEW,
                details="Data processing requires privacy compliance review",
                evidence=["Data processing flag detected"],
                recommendations=[
                    "Complete privacy impact assessment",
                    "Ensure GDPR/CCPA compliance",
                    "Document data handling procedures"
                ]
            )
            checks.append(check)
        
        # Environmental regulations (if applicable)
        if proposal.get("category") == "facility_expansion":
            check = ComplianceCheck(
                check_id="REG_CHK_002",
                check_name="Environmental Regulations",
                category="regulatory",
                status=ComplianceStatus.NEEDS_REVIEW,
                details="Facility expansion may require environmental assessment",
                evidence=["Project category: facility_expansion"],
                recommendations=[
                    "Conduct environmental impact assessment",
                    "Obtain necessary permits",
                    "Ensure compliance with local regulations"
                ]
            )
            checks.append(check)
        
        return checks
    
    async def _check_operational_compliance(self, proposal: Dict[str, Any]) -> List[ComplianceCheck]:
        """Check operational compliance"""
        checks = []
        
        # Timeline feasibility check
        timeline = proposal.get("timeline_months", 0)
        timeline_check = ComplianceCheck(
            check_id="OPS_CHK_001",
            check_name="Timeline Feasibility",
            category="operational",
            status=ComplianceStatus.COMPLIANT,
            details="",
            evidence=[f"Timeline: {timeline} months"]
        )
        
        if timeline < 3:
            timeline_check.status = ComplianceStatus.NEEDS_REVIEW
            timeline_check.details = "Very short timeline may impact quality"
            timeline_check.recommendations = ["Review timeline feasibility", "Consider resource availability"]
        elif timeline > 24:
            timeline_check.status = ComplianceStatus.CONDITIONAL
            timeline_check.details = "Extended timeline requires additional oversight"
            timeline_check.recommendations = ["Define clear milestones", "Implement progress tracking"]
        else:
            timeline_check.details = "Timeline within normal range"
        
        checks.append(timeline_check)
        
        return checks
    
    async def _handle_compliance_validation(self, request: AgentRequest) -> AgentResponse:
        """Handle compliance validation request"""
        try:
            proposal = request.parameters.get("proposal", {})
            checks = await self.validate_compliance(proposal)
            
            return AgentResponse(
                result=[c.__dict__ for c in checks],
                confidence=0.95,
                metadata={"total_checks": len(checks)}
            )
        except Exception as e:
            logger.error(f"Compliance validation failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_risk_assessment(self, request: AgentRequest) -> AgentResponse:
        """Handle risk assessment request"""
        try:
            proposal = request.parameters.get("proposal", {})
            risks = await self.assess_risks(proposal)
            
            return AgentResponse(
                result=[r.__dict__ for r in risks],
                confidence=0.9,
                metadata={"risks_identified": len(risks)}
            )
        except Exception as e:
            logger.error(f"Risk assessment failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_audit_trail_generation(self, request: AgentRequest) -> AgentResponse:
        """Handle audit trail generation request"""
        try:
            action = request.parameters.get("action")
            entity_type = request.parameters.get("entity_type")
            entity_id = request.parameters.get("entity_id")
            performed_by = request.parameters.get("performed_by")
            details = request.parameters.get("details", {})
            
            audit_entry = await self.generate_audit_trail(
                action, entity_type, entity_id, performed_by, details
            )
            
            # Convert datetime to ISO format for serialization
            result = audit_entry.__dict__.copy()
            result["timestamp"] = result["timestamp"].isoformat()
            
            return AgentResponse(
                result=result,
                confidence=1.0,
                metadata={"audit_id": audit_entry.audit_id}
            )
        except Exception as e:
            logger.error(f"Audit trail generation failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_score_calculation(self, request: AgentRequest) -> AgentResponse:
        """Handle compliance score calculation request"""
        try:
            checks_data = request.parameters.get("checks", [])
            
            # Convert dict data back to ComplianceCheck objects
            checks = []
            for check_data in checks_data:
                check = ComplianceCheck(
                    check_id=check_data["check_id"],
                    check_name=check_data["check_name"],
                    category=check_data["category"],
                    status=ComplianceStatus(check_data["status"]),
                    details=check_data["details"],
                    evidence=check_data.get("evidence", []),
                    recommendations=check_data.get("recommendations", [])
                )
                checks.append(check)
            
            score = await self.calculate_compliance_score(checks)
            
            # Convert for serialization
            result = score.__dict__.copy()
            result["status"] = result["status"].value
            result["risk_level"] = result["risk_level"].value
            if result["next_review_date"]:
                result["next_review_date"] = result["next_review_date"].isoformat()
            
            return AgentResponse(
                result=result,
                confidence=1.0,
                metadata={"calculation_method": "weighted_average"}
            )
        except Exception as e:
            logger.error(f"Score calculation failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_policy_check(self, request: AgentRequest) -> AgentResponse:
        """Handle policy check request"""
        try:
            proposal = request.parameters.get("proposal", {})
            policy_type = request.parameters.get("policy_type", "all")
            
            if policy_type == "financial":
                checks = await self._check_financial_compliance(proposal)
            elif policy_type == "operational":
                checks = await self._check_operational_compliance(proposal)
            else:
                checks = await self._check_policy_compliance(proposal)
            
            return AgentResponse(
                result=[c.__dict__ for c in checks],
                confidence=0.95,
                metadata={"policy_type": policy_type}
            )
        except Exception as e:
            logger.error(f"Policy check failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_recommendations(self, request: AgentRequest) -> AgentResponse:
        """Handle recommendations generation request"""
        try:
            checks_data = request.parameters.get("checks", [])
            risks_data = request.parameters.get("risks", [])
            
            # Convert data back to objects
            checks = []
            for check_data in checks_data:
                if isinstance(check_data, dict):
                    check = ComplianceCheck(
                        check_id=check_data.get("check_id", ""),
                        check_name=check_data.get("check_name", ""),
                        category=check_data.get("category", ""),
                        status=ComplianceStatus(check_data.get("status", "needs_review")),
                        details=check_data.get("details", ""),
                        evidence=check_data.get("evidence", []),
                        recommendations=check_data.get("recommendations", [])
                    )
                    checks.append(check)
            
            risks = []
            for risk_data in risks_data:
                if isinstance(risk_data, dict):
                    risk = RiskAssessment(
                        risk_id=risk_data.get("risk_id", ""),
                        risk_type=risk_data.get("risk_type", ""),
                        description=risk_data.get("description", ""),
                        likelihood=RiskLevel(risk_data.get("likelihood", "medium")),
                        impact=RiskLevel(risk_data.get("impact", "medium")),
                        overall_risk=RiskLevel(risk_data.get("overall_risk", "medium")),
                        mitigation_strategies=risk_data.get("mitigation_strategies", []),
                        monitoring_required=risk_data.get("monitoring_required", False)
                    )
                    risks.append(risk)
            
            recommendations = await self.recommend_compliance_actions(checks, risks)
            
            return AgentResponse(
                result=recommendations,
                confidence=0.9,
                metadata={"total_recommendations": len(recommendations)}
            )
        except Exception as e:
            logger.error(f"Recommendations generation failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    def _generate_audit_id(self) -> str:
        """Generate unique audit ID"""
        import uuid
        return f"AUD-{uuid.uuid4().hex[:8].upper()}"
    
    def _generate_audit_hash(self, audit_entry: AuditEntry) -> str:
        """Generate hash for audit entry"""
        data = f"{audit_entry.audit_id}{audit_entry.timestamp}{audit_entry.action}{audit_entry.entity_id}"
        return hashlib.sha256(data.encode()).hexdigest()
    
    def _load_policies(self) -> Dict[str, Any]:
        """Load compliance policies"""
        return {
            "budget_thresholds": {
                "standard": 100000,
                "executive": 500000,
                "board": 1000000
            },
            "roi_minimum": 15,
            "documentation_required": ["justification", "budget", "timeline"],
            "approval_levels": ["manager", "director", "executive", "board"]
        }
    
    def _load_regulations(self) -> Dict[str, Any]:
        """Load regulatory requirements"""
        return {
            "data_privacy": ["GDPR", "CCPA", "HIPAA"],
            "financial": ["SOX", "GAAP"],
            "environmental": ["EPA", "ISO14001"],
            "safety": ["OSHA", "ISO45001"]
        }
    
    def _load_risk_matrix(self) -> Dict[str, Any]:
        """Load risk assessment matrix"""
        return {
            "likelihood_levels": ["low", "medium", "high"],
            "impact_levels": ["low", "medium", "high", "critical"],
            "risk_categories": ["financial", "operational", "strategic", "compliance", "reputational"]
        }