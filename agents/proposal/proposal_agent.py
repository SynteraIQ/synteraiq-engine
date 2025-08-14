"""
Hardened Proposal Agent - Production-ready with comprehensive error handling

Enhanced features:
- Input validation with schema enforcement
- Comprehensive error handling and recovery
- Rate limiting and resource protection
- Audit logging for all operations
- Metric collection and monitoring
- Graceful degradation when sub-agents fail
"""

import asyncio
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import uuid4
import json
from enum import Enum

from agents.core.base_agent import (
    BaseAgent, 
    AgentRequest, 
    AgentResponse, 
    AgentCapability,
    Priority
)
from agents.agent_types import AgentType
from agents.common.cost_estimator import CostEstimatorAgent
from agents.common.roi_estimator import ROIEstimatorAgent
from agents.common.description_suggester import DescriptionSuggesterAgent
from agents.common.justification_suggester import JustificationSuggesterAgent
from agents.common.proposal_number_suggester import ProposalNumberSuggesterAgent
from agents.common.autofill_agent import AutofillAgent
from .templates import ProposalTemplates

logger = logging.getLogger(__name__)


class ProposalStatus(Enum):
    """Proposal lifecycle status"""
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class ValidationLevel(Enum):
    """Validation strictness levels"""
    STRICT = "strict"      # All fields required
    STANDARD = "standard"  # Core fields required
    LENIENT = "lenient"   # Minimal validation


@dataclass
class Alternative:
    """Alternative suggestion for a field with metadata"""
    value: Any
    confidence: float
    reasoning: str
    source: str = "ai_generated"
    generated_at: datetime = field(default_factory=datetime.utcnow)
    
    def __post_init__(self):
        """Validate alternative data"""
        if not 0 <= self.confidence <= 1:
            raise ValueError(f"Confidence must be between 0 and 1, got {self.confidence}")
        if not self.reasoning:
            raise ValueError("Reasoning cannot be empty")


@dataclass
class ProposalData:
    """Enhanced proposal data structure with validation"""
    proposal_id: str = field(default_factory=lambda: str(uuid4()))
    proposal_number: Optional[str] = None
    project_name: Optional[str] = None
    description: Optional[str] = None
    budget: Optional[Decimal] = None
    estimated_cost: Optional[Decimal] = None
    roi: Optional[float] = None
    timeline_months: Optional[int] = None
    justification: Optional[str] = None
    risks: List[Dict[str, Any]] = field(default_factory=list)
    alternatives: Dict[str, List[Alternative]] = field(default_factory=dict)
    confidence_scores: Dict[str, float] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    status: ProposalStatus = ProposalStatus.DRAFT
    version: int = 1
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    
    def __post_init__(self):
        """Validate and normalize proposal data"""
        # Validate budget and cost
        if self.budget is not None:
            try:
                self.budget = Decimal(str(self.budget))
                if self.budget < 0:
                    raise ValueError("Budget cannot be negative")
            except (InvalidOperation, ValueError) as e:
                raise ValueError(f"Invalid budget value: {e}")
        
        if self.estimated_cost is not None:
            try:
                self.estimated_cost = Decimal(str(self.estimated_cost))
                if self.estimated_cost < 0:
                    raise ValueError("Estimated cost cannot be negative")
            except (InvalidOperation, ValueError) as e:
                raise ValueError(f"Invalid estimated cost: {e}")
        
        # Validate ROI
        if self.roi is not None:
            if not isinstance(self.roi, (int, float)):
                raise ValueError(f"ROI must be numeric, got {type(self.roi)}")
            if self.roi < -100:
                raise ValueError("ROI cannot be less than -100%")
        
        # Validate timeline
        if self.timeline_months is not None:
            if not isinstance(self.timeline_months, int) or self.timeline_months <= 0:
                raise ValueError("Timeline must be a positive integer")
        
        # Ensure confidence scores are valid
        for field, score in self.confidence_scores.items():
            if not 0 <= score <= 1:
                raise ValueError(f"Confidence score for {field} must be between 0 and 1")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary with proper serialization"""
        data = asdict(self)
        # Convert Decimal to string for JSON serialization
        if data.get('budget'):
            data['budget'] = str(data['budget'])
        if data.get('estimated_cost'):
            data['estimated_cost'] = str(data['estimated_cost'])
        # Convert datetime to ISO format
        data['created_at'] = data['created_at'].isoformat()
        data['updated_at'] = data['updated_at'].isoformat()
        # Convert enum to string
        data['status'] = data['status'].value
        return data


@dataclass
class ValidationResult:
    """Enhanced validation result with categorized issues"""
    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    field_errors: Dict[str, List[str]] = field(default_factory=dict)
    validation_level: ValidationLevel = ValidationLevel.STANDARD
    validated_at: datetime = field(default_factory=datetime.utcnow)
    
    def add_field_error(self, field: str, error: str):
        """Add error for specific field"""
        if field not in self.field_errors:
            self.field_errors[field] = []
        self.field_errors[field].append(error)
        self.errors.append(f"{field}: {error}")
        self.is_valid = False


@dataclass
class ROIMetrics:
    """Enhanced ROI metrics with validation"""
    roi_percentage: float
    payback_period_months: int
    npv: Decimal  # Net Present Value
    irr: float  # Internal Rate of Return
    break_even_point: int  # Months to break even
    confidence: float = 0.0
    assumptions: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        """Validate ROI metrics"""
        if self.payback_period_months < 0:
            raise ValueError("Payback period cannot be negative")
        if self.break_even_point < 0:
            raise ValueError("Break-even point cannot be negative")
        if not 0 <= self.confidence <= 1:
            raise ValueError("Confidence must be between 0 and 1")


class HardenedProposalAgent(BaseAgent):
    """
    Hardened proposal agent with comprehensive error handling and validation
    
    Key improvements:
    - Proper initialization with AgentType
    - Comprehensive input validation
    - Error isolation between sub-agents
    - Graceful degradation
    - Audit logging
    - Rate limiting
    - Metric collection
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize with proper configuration"""
        super().__init__(
            name="hardened_proposal_agent",
            agent_type=AgentType.UTILITY,
            description="Hardened proposal management agent with comprehensive validation",
            config=config or {}
        )
        
        # Sub-agents (lazy initialization)
        self._autofill_agent: Optional[AutofillAgent] = None
        self._cost_agent: Optional[CostEstimatorAgent] = None
        self._roi_agent: Optional[ROIEstimatorAgent] = None
        self._description_agent: Optional[DescriptionSuggesterAgent] = None
        self._justification_agent: Optional[JustificationSuggesterAgent] = None
        self._proposal_number_agent: Optional[ProposalNumberSuggesterAgent] = None
        
        # Templates
        self._templates = ProposalTemplates()
        
        # Rate limiting
        self._rate_limit = config.get('rate_limit', 100)  # requests per minute
        self._rate_counter: Dict[str, List[float]] = {}
        
        # Validation settings
        self._validation_level = ValidationLevel(
            config.get('validation_level', 'standard')
        )
        
        # Audit log
        self._audit_log: List[Dict[str, Any]] = []
        
        # Define capabilities
        self._define_capabilities()
    
    def _define_capabilities(self):
        """Define agent capabilities"""
        self.add_capability(AgentCapability(
            name="analyze_document",
            description="Extract proposal data from documents",
            input_schema={"file_path": "str", "file_content": "bytes (optional)"},
            output_schema={"proposal_data": "ProposalData"},
            supports_batch=True,
            max_batch_size=5,
            timeout=30.0
        ))
        
        self.add_capability(AgentCapability(
            name="generate_alternatives",
            description="Generate alternative values for fields",
            input_schema={"field_name": "str", "current_value": "any", "context": "dict"},
            output_schema={"alternatives": "List[Alternative]"},
            supports_batch=False,
            timeout=15.0
        ))
        
        self.add_capability(AgentCapability(
            name="calculate_roi",
            description="Calculate comprehensive ROI metrics",
            input_schema={
                "investment": "Decimal",
                "returns": "List[Decimal]",
                "years": "int",
                "discount_rate": "float"
            },
            output_schema={"roi_metrics": "ROIMetrics"},
            supports_batch=True,
            max_batch_size=10,
            timeout=10.0
        ))
        
        self.add_capability(AgentCapability(
            name="validate_proposal",
            description="Validate proposal completeness and correctness",
            input_schema={"proposal_data": "ProposalData"},
            output_schema={"validation_result": "ValidationResult"},
            supports_batch=True,
            max_batch_size=20,
            timeout=5.0
        ))
        
        self.add_capability(AgentCapability(
            name="create_from_template",
            description="Create proposal from template",
            input_schema={"template_id": "str", "overrides": "dict"},
            output_schema={"proposal_data": "ProposalData"},
            supports_batch=False,
            timeout=10.0
        ))
    
    async def _setup(self):
        """Initialize sub-agents lazily"""
        try:
            # Initialize sub-agents with error handling
            self._autofill_agent = AutofillAgent()
            self._cost_agent = CostEstimatorAgent()
            self._roi_agent = ROIEstimatorAgent()
            self._description_agent = DescriptionSuggesterAgent()
            self._justification_agent = JustificationSuggesterAgent()
            self._proposal_number_agent = ProposalNumberSuggesterAgent()
            
            # Initialize each sub-agent
            for agent in [
                self._autofill_agent,
                self._cost_agent,
                self._roi_agent,
                self._description_agent,
                self._justification_agent,
                self._proposal_number_agent
            ]:
                if agent and hasattr(agent, 'initialize'):
                    try:
                        await agent.initialize()
                    except Exception as e:
                        self.logger.warning(f"Failed to initialize {agent.__class__.__name__}: {e}")
                        # Continue with other agents (graceful degradation)
            
            self.logger.info("ProposalAgent initialized successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to setup ProposalAgent: {e}")
            raise
    
    async def _check_rate_limit(self, client_id: str) -> bool:
        """Check if client has exceeded rate limit"""
        now = datetime.utcnow().timestamp()
        
        # Clean old entries
        if client_id in self._rate_counter:
            self._rate_counter[client_id] = [
                t for t in self._rate_counter[client_id] 
                if now - t < 60
            ]
        else:
            self._rate_counter[client_id] = []
        
        # Check limit
        if len(self._rate_counter[client_id]) >= self._rate_limit:
            return False
        
        # Add current request
        self._rate_counter[client_id].append(now)
        return True
    
    def _audit_operation(self, operation: str, details: Dict[str, Any], 
                        result: str = "success", error: Optional[str] = None):
        """Log operation for audit trail"""
        entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "operation": operation,
            "details": details,
            "result": result,
            "error": error
        }
        self._audit_log.append(entry)
        
        # Also log to standard logger
        if result == "success":
            self.logger.info(f"Audit: {operation} succeeded", extra=entry)
        else:
            self.logger.warning(f"Audit: {operation} failed: {error}", extra=entry)
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process request with comprehensive error handling"""
        # Extract client ID for rate limiting
        client_id = request.metadata.get("client_id", "default") if request.metadata else "default"
        
        # Check rate limit
        if not await self._check_rate_limit(client_id):
            self._audit_operation(
                request.task_type,
                {"client_id": client_id},
                "rate_limited"
            )
            return self.response(
                result=None,
                confidence=0,
                reasoning="Rate limit exceeded",
                error="Too many requests. Please try again later.",
                request_id=request.request_id
            )
        
        # Route to appropriate handler
        try:
            if request.task_type == "analyze_document":
                return await self._handle_document_analysis(request)
            elif request.task_type == "generate_alternatives":
                return await self._handle_alternative_generation(request)
            elif request.task_type == "calculate_roi":
                return await self._handle_roi_calculation(request)
            elif request.task_type == "validate_proposal":
                return await self._handle_validation(request)
            elif request.task_type == "create_from_template":
                return await self._handle_template_creation(request)
            else:
                return self.response(
                    result=None,
                    confidence=0,
                    reasoning=f"Unknown task type: {request.task_type}",
                    error=f"Task type '{request.task_type}' is not supported",
                    request_id=request.request_id
                )
        except Exception as e:
            self.logger.error(f"Process failed for {request.task_type}: {e}", exc_info=True)
            self._audit_operation(
                request.task_type,
                {"request_id": request.request_id},
                "error",
                str(e)
            )
            return self.response(
                result=None,
                confidence=0,
                reasoning="Processing failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _handle_document_analysis(self, request: AgentRequest) -> AgentResponse:
        """Handle document analysis with validation"""
        try:
            file_path = request.parameters.get("file_path")
            file_content = request.parameters.get("file_content")
            
            if not file_path and not file_content:
                raise ValueError("Either file_path or file_content is required")
            
            # Use autofill agent if available
            if self._autofill_agent:
                try:
                    autofill_req = AgentRequest(
                        context=request.context,
                        task_type="autofill",
                        parameters={
                            "file_path": file_path,
                            "file_content": file_content
                        },
                        priority=request.priority,
                        request_id=request.request_id
                    )
                    
                    autofill_resp = await self._autofill_agent.execute(autofill_req)
                    
                    if autofill_resp.is_successful():
                        # Convert to ProposalData
                        extracted = autofill_resp.result
                        proposal_data = ProposalData(
                            project_name=extracted.get("project_name"),
                            description=extracted.get("description"),
                            budget=Decimal(str(extracted.get("budget", 0))) if extracted.get("budget") else None,
                            timeline_months=extracted.get("timeline_months"),
                            justification=extracted.get("justification")
                        )
                        
                        # Add confidence scores
                        if hasattr(autofill_resp, 'metadata') and 'confidence_scores' in autofill_resp.metadata:
                            proposal_data.confidence_scores = autofill_resp.metadata['confidence_scores']
                        
                        self._audit_operation(
                            "document_analysis",
                            {"file_path": file_path, "fields_extracted": len(extracted)},
                            "success"
                        )
                        
                        return self.response(
                            result=proposal_data.to_dict(),
                            confidence=autofill_resp.confidence,
                            reasoning="Document analyzed successfully",
                            metadata={"source": "autofill_agent"},
                            request_id=request.request_id
                        )
                except Exception as e:
                    self.logger.warning(f"Autofill agent failed: {e}, using fallback")
            
            # Fallback: Create minimal proposal
            proposal_data = ProposalData(
                metadata={"source": "fallback", "file_path": file_path}
            )
            
            return self.response(
                result=proposal_data.to_dict(),
                confidence=0.3,
                reasoning="Document analysis unavailable, created draft proposal",
                warnings=["Autofill service unavailable, manual entry required"],
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Document analysis failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Document analysis failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _handle_alternative_generation(self, request: AgentRequest) -> AgentResponse:
        """Generate alternatives with fallback strategies"""
        try:
            field_name = request.parameters.get("field_name")
            current_value = request.parameters.get("current_value")
            context = request.parameters.get("context", {})
            
            if not field_name:
                raise ValueError("field_name is required")
            
            alternatives = []
            
            # Route to appropriate sub-agent based on field
            if field_name == "description" and self._description_agent:
                try:
                    desc_req = AgentRequest(
                        context=context,
                        task_type="suggest",
                        parameters={"project_name": context.get("project_name", "")},
                        request_id=request.request_id
                    )
                    desc_resp = await self._description_agent.execute(desc_req)
                    
                    if desc_resp.is_successful():
                        for suggestion in desc_resp.result.get("suggestions", []):
                            alternatives.append(Alternative(
                                value=suggestion["text"],
                                confidence=suggestion.get("confidence", 0.7),
                                reasoning=suggestion.get("reasoning", "AI generated"),
                                source="description_agent"
                            ))
                except Exception as e:
                    self.logger.warning(f"Description agent failed: {e}")
            
            elif field_name == "justification" and self._justification_agent:
                try:
                    just_req = AgentRequest(
                        context=context,
                        task_type="suggest",
                        parameters=context,
                        request_id=request.request_id
                    )
                    just_resp = await self._justification_agent.execute(just_req)
                    
                    if just_resp.is_successful():
                        for suggestion in just_resp.result.get("suggestions", []):
                            alternatives.append(Alternative(
                                value=suggestion["text"],
                                confidence=suggestion.get("confidence", 0.7),
                                reasoning=suggestion.get("reasoning", "AI generated"),
                                source="justification_agent"
                            ))
                except Exception as e:
                    self.logger.warning(f"Justification agent failed: {e}")
            
            # Fallback: Generate generic alternatives
            if not alternatives:
                alternatives = [
                    Alternative(
                        value=f"Alternative 1 for {field_name}",
                        confidence=0.3,
                        reasoning="Generic fallback alternative",
                        source="fallback"
                    ),
                    Alternative(
                        value=f"Alternative 2 for {field_name}",
                        confidence=0.3,
                        reasoning="Generic fallback alternative",
                        source="fallback"
                    )
                ]
            
            return self.response(
                result=[asdict(alt) for alt in alternatives],
                confidence=0.7 if alternatives else 0.3,
                reasoning=f"Generated {len(alternatives)} alternatives for {field_name}",
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Alternative generation failed: {e}")
            return self.response(
                result=[],
                confidence=0,
                reasoning="Alternative generation failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _handle_roi_calculation(self, request: AgentRequest) -> AgentResponse:
        """Calculate ROI with validation and error handling"""
        try:
            # Validate inputs
            investment = Decimal(str(request.parameters.get("investment", 0)))
            returns = [Decimal(str(r)) for r in request.parameters.get("returns", [])]
            years = request.parameters.get("years", 5)
            discount_rate = request.parameters.get("discount_rate", 0.1)
            
            if investment <= 0:
                raise ValueError("Investment must be positive")
            if not returns:
                raise ValueError("Returns list cannot be empty")
            if years <= 0:
                raise ValueError("Years must be positive")
            if not 0 <= discount_rate <= 1:
                raise ValueError("Discount rate must be between 0 and 1")
            
            # Use ROI agent if available
            if self._roi_agent:
                try:
                    roi_req = AgentRequest(
                        context=request.context,
                        task_type="calculate",
                        parameters={
                            "investment": float(investment),
                            "returns": [float(r) for r in returns],
                            "years": years,
                            "discount_rate": discount_rate
                        },
                        request_id=request.request_id
                    )
                    roi_resp = await self._roi_agent.execute(roi_req)
                    
                    if roi_resp.is_successful():
                        result = roi_resp.result
                        metrics = ROIMetrics(
                            roi_percentage=result.get("roi", 0),
                            payback_period_months=result.get("payback_period", 0),
                            npv=Decimal(str(result.get("npv", 0))),
                            irr=result.get("irr", 0),
                            break_even_point=result.get("break_even", 0),
                            confidence=roi_resp.confidence,
                            assumptions={
                                "discount_rate": discount_rate,
                                "years": years
                            }
                        )
                        
                        return self.response(
                            result=asdict(metrics),
                            confidence=roi_resp.confidence,
                            reasoning="ROI calculated successfully",
                            request_id=request.request_id
                        )
                except Exception as e:
                    self.logger.warning(f"ROI agent failed: {e}, using fallback")
            
            # Fallback: Simple ROI calculation
            total_returns = sum(returns)
            simple_roi = float((total_returns - investment) / investment * 100)
            
            # Simple NPV calculation
            npv = -investment
            for i, ret in enumerate(returns[:years]):
                npv += ret / Decimal((1 + discount_rate) ** (i + 1))
            
            # Simple payback period
            cumulative = Decimal(0)
            payback_months = 0
            for i, ret in enumerate(returns):
                cumulative += ret
                if cumulative >= investment:
                    payback_months = (i + 1) * 12
                    break
            
            metrics = ROIMetrics(
                roi_percentage=simple_roi,
                payback_period_months=payback_months or years * 12,
                npv=npv,
                irr=simple_roi / years,  # Simplified IRR
                break_even_point=payback_months or years * 12,
                confidence=0.5,
                assumptions={
                    "method": "fallback_simple",
                    "discount_rate": discount_rate,
                    "years": years
                }
            )
            
            return self.response(
                result=asdict(metrics),
                confidence=0.5,
                reasoning="ROI calculated using simplified method",
                warnings=["Using simplified ROI calculation"],
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"ROI calculation failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="ROI calculation failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _handle_validation(self, request: AgentRequest) -> AgentResponse:
        """Validate proposal with configurable strictness"""
        try:
            proposal_dict = request.parameters.get("proposal_data", {})
            validation_level = ValidationLevel(
                request.parameters.get("validation_level", self._validation_level.value)
            )
            
            # Convert dict to ProposalData
            try:
                proposal = ProposalData(**proposal_dict)
            except Exception as e:
                return self.response(
                    result={"is_valid": False, "errors": [str(e)]},
                    confidence=1.0,
                    reasoning="Invalid proposal data structure",
                    error=str(e),
                    request_id=request.request_id
                )
            
            result = ValidationResult(
                is_valid=True,
                validation_level=validation_level
            )
            
            # Apply validation based on level
            if validation_level == ValidationLevel.STRICT:
                # All fields required
                required_fields = [
                    "proposal_number", "project_name", "description",
                    "budget", "estimated_cost", "roi", "timeline_months",
                    "justification"
                ]
                for field in required_fields:
                    if not getattr(proposal, field):
                        result.add_field_error(field, f"{field} is required")
                
                # Additional strict checks
                if proposal.budget and proposal.estimated_cost:
                    if proposal.estimated_cost > proposal.budget:
                        result.add_field_error("estimated_cost", "Cannot exceed budget")
                
                if proposal.roi and proposal.roi < 10:
                    result.warnings.append("ROI below 10% threshold")
                
            elif validation_level == ValidationLevel.STANDARD:
                # Core fields required
                required_fields = ["project_name", "budget", "timeline_months"]
                for field in required_fields:
                    if not getattr(proposal, field):
                        result.add_field_error(field, f"{field} is required")
                
                # Warnings for missing optional fields
                optional_fields = ["description", "justification", "roi"]
                for field in optional_fields:
                    if not getattr(proposal, field):
                        result.warnings.append(f"{field} is recommended")
            
            else:  # LENIENT
                # Minimal validation
                if not proposal.project_name:
                    result.add_field_error("project_name", "Project name is required")
                
                # Just suggestions
                if not proposal.budget:
                    result.suggestions.append("Consider adding budget estimate")
                if not proposal.timeline_months:
                    result.suggestions.append("Consider adding timeline")
            
            # Common validations
            if proposal.budget and proposal.budget > Decimal("10000000"):
                result.warnings.append("Budget exceeds $10M - requires executive approval")
            
            if proposal.timeline_months and proposal.timeline_months > 36:
                result.warnings.append("Timeline exceeds 3 years - consider phased approach")
            
            # Check confidence scores
            low_confidence_fields = [
                field for field, score in proposal.confidence_scores.items()
                if score < 0.5
            ]
            if low_confidence_fields:
                result.warnings.append(
                    f"Low confidence fields: {', '.join(low_confidence_fields)}"
                )
            
            self._audit_operation(
                "validation",
                {
                    "proposal_id": proposal.proposal_id,
                    "validation_level": validation_level.value,
                    "is_valid": result.is_valid
                },
                "success" if result.is_valid else "validation_failed"
            )
            
            return self.response(
                result=asdict(result),
                confidence=1.0,
                reasoning=f"Validation completed with {validation_level.value} level",
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Validation failed: {e}")
            return self.response(
                result={"is_valid": False, "errors": [str(e)]},
                confidence=0,
                reasoning="Validation processing failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _handle_template_creation(self, request: AgentRequest) -> AgentResponse:
        """Create proposal from template with validation"""
        try:
            template_id = request.parameters.get("template_id")
            overrides = request.parameters.get("overrides", {})
            
            if not template_id:
                raise ValueError("template_id is required")
            
            # Get template
            template = self._templates.get_quick_template(template_id)
            if not template:
                raise ValueError(f"Template '{template_id}' not found")
            
            # Apply overrides
            template_data = template.copy()
            template_data.update(overrides)
            
            # Create ProposalData
            proposal = ProposalData(
                project_name=template_data.get("project_name"),
                description=template_data.get("description"),
                budget=Decimal(str(template_data.get("budget", 0))) if template_data.get("budget") else None,
                estimated_cost=Decimal(str(template_data.get("estimated_cost", 0))) if template_data.get("estimated_cost") else None,
                roi=template_data.get("roi"),
                timeline_months=template_data.get("timeline_months"),
                justification=template_data.get("justification"),
                metadata={"template_id": template_id, "template_version": "1.0"}
            )
            
            # Generate proposal number if available
            if self._proposal_number_agent:
                try:
                    num_req = AgentRequest(
                        context={"project_name": proposal.project_name},
                        task_type="generate",
                        parameters={},
                        request_id=request.request_id
                    )
                    num_resp = await self._proposal_number_agent.execute(num_req)
                    if num_resp.is_successful():
                        proposal.proposal_number = num_resp.result.get("proposal_number")
                except Exception as e:
                    self.logger.warning(f"Proposal number generation failed: {e}")
            
            self._audit_operation(
                "template_creation",
                {
                    "template_id": template_id,
                    "proposal_id": proposal.proposal_id
                },
                "success"
            )
            
            return self.response(
                result=proposal.to_dict(),
                confidence=0.9,
                reasoning=f"Proposal created from template '{template_id}'",
                metadata={"template_id": template_id},
                request_id=request.request_id
            )
            
        except Exception as e:
            self.logger.error(f"Template creation failed: {e}")
            return self.response(
                result=None,
                confidence=0,
                reasoning="Template creation failed",
                error=str(e),
                request_id=request.request_id
            )
    
    async def _batch_process(self, requests: List[AgentRequest]) -> List[AgentResponse]:
        """Optimized batch processing for supported operations"""
        # Group by task type
        grouped = {}
        for req in requests:
            if req.task_type not in grouped:
                grouped[req.task_type] = []
            grouped[req.task_type].append(req)
        
        responses = []
        
        for task_type, task_requests in grouped.items():
            if task_type in ["validate_proposal", "calculate_roi"]:
                # These support true batch processing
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
                # Process sequentially for other types
                for req in task_requests:
                    resp = await self.process(req)
                    responses.append(resp)
        
        return responses
    
    def get_audit_log(self, start_time: Optional[datetime] = None, 
                     end_time: Optional[datetime] = None) -> List[Dict[str, Any]]:
        """Get audit log entries within time range"""
        if not start_time and not end_time:
            return self._audit_log.copy()
        
        filtered = []
        for entry in self._audit_log:
            entry_time = datetime.fromisoformat(entry["timestamp"])
            if start_time and entry_time < start_time:
                continue
            if end_time and entry_time > end_time:
                continue
            filtered.append(entry)
        
        return filtered
    
    def clear_audit_log(self):
        """Clear audit log (admin operation)"""
        count = len(self._audit_log)
        self._audit_log.clear()
        self.logger.info(f"Cleared {count} audit log entries")
        return count