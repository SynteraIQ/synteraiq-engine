"""
Visual Assistant Builder

No-code/low-code interface for building native assistants.
"""

import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class FieldType(Enum):
    """Types of fields for assistant forms"""
    TEXT = "text"
    TEXTAREA = "textarea"
    SELECT = "select"
    MULTISELECT = "multiselect"
    FILE = "file"
    DATE = "date"
    NUMBER = "number"
    BOOLEAN = "boolean"


class AssistantTemplate(BaseModel):
    """Pre-built assistant template"""
    name: str = Field(..., description="Template name")
    description: str = Field(..., description="Template description")
    category: str = Field(..., description="Template category")
    industry: List[str] = Field(..., description="Relevant industries")
    agents: List[str] = Field(..., description="Required agents")
    fields: List[Dict[str, Any]] = Field(..., description="Form fields")
    workflow: str = Field(..., description="Workflow type")
    estimated_time: str = Field(..., description="Estimated setup time")
    complexity: str = Field(..., description="Complexity level")


class AssistantConfig(BaseModel):
    """Configuration for building an assistant"""
    name: str = Field(..., description="Assistant name")
    description: str = Field(..., description="Assistant description")
    template: Optional[str] = Field(None, description="Template to use")
    agents: List[str] = Field(..., description="Selected agents")
    fields: List[Dict[str, Any]] = Field(..., description="Form fields")
    workflow: Dict[str, Any] = Field(..., description="Workflow configuration")
    company_data: Dict[str, Any] = Field(..., description="Company-specific data")
    branding: Dict[str, Any] = Field(default_factory=dict, description="Branding options")


class NativeAssistant:
    """Native assistant for enterprise companies"""
    
    def __init__(self, config: AssistantConfig):
        self.config = config
        self.name = config.name
        self.description = config.description
        self.agents = config.agents
        self.fields = config.fields
        self.workflow = config.workflow
        self.company_data = config.company_data
        self.branding = config.branding
        self.is_active = False
        self.request_count = 0
        self.success_count = 0
        self.avg_response_time = 0
    
    async def process_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process a request through the assistant"""
        try:
            self.request_count += 1
            start_time = time.time()
            
            # Validate input
            self._validate_input(request)
            
            # Process through workflow
            result = await self._process_workflow(request)
            
            # Update metrics
            response_time = time.time() - start_time
            self.avg_response_time = (self.avg_response_time + response_time) / 2
            self.success_count += 1
            
            return {
                "assistant_name": self.name,
                "result": result,
                "response_time": response_time,
                "success": True
            }
            
        except Exception as e:
            logger.error(f"Assistant processing failed: {e}")
            return {
                "assistant_name": self.name,
                "error": str(e),
                "success": False
            }
    
    def _validate_input(self, request: Dict[str, Any]):
        """Validate input against field definitions"""
        for field in self.fields:
            field_name = field["name"]
            field_type = field["type"]
            required = field.get("required", False)
            
            if required and field_name not in request:
                raise ValueError(f"Required field missing: {field_name}")
            
            if field_name in request:
                self._validate_field_type(request[field_name], field_type, field)
    
    def _validate_field_type(self, value: Any, field_type: str, field_config: Dict[str, Any]):
        """Validate field type and constraints"""
        if field_type == FieldType.SELECT.value:
            options = field_config.get("options", [])
            if value not in options:
                raise ValueError(f"Invalid option for {field_config['name']}: {value}")
        
        elif field_type == FieldType.NUMBER.value:
            try:
                float(value)
            except (ValueError, TypeError):
                raise ValueError(f"Invalid number for {field_config['name']}: {value}")
    
    async def _process_workflow(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Process request through configured workflow"""
        # This would integrate with the agent workflow system
        # For now, return a mock response
        return {
            "processed_data": request,
            "workflow_type": self.workflow.get("type", "sequential"),
            "agents_used": self.agents,
            "company_context": self.company_data
        }


class VisualAssistantBuilder:
    """Visual builder for creating native assistants"""
    
    def __init__(self):
        self.templates = self._load_templates()
        self.agent_library = AgentLibrary()
    
    def create_assistant_from_template(self, template_name: str, company_data: Dict[str, Any]) -> NativeAssistant:
        """Create assistant from pre-built template"""
        template = self.templates.get(template_name)
        if not template:
            raise ValueError(f"Template not found: {template_name}")
        
        # Create configuration from template
        config = AssistantConfig(
            name=f"{template.name} - {company_data.get('company_name', 'Company')}",
            description=template.description,
            template=template_name,
            agents=template.agents,
            fields=template.fields,
            workflow={"type": template.workflow},
            company_data=company_data
        )
        
        # Create assistant
        assistant = NativeAssistant(config)
        logger.info(f"Created assistant from template: {template_name}")
        
        return assistant
    
    def build_custom_assistant(self, builder_config: Dict[str, Any]) -> NativeAssistant:
        """Build custom assistant using visual builder configuration"""
        # Parse visual builder configuration
        config = AssistantConfig(
            name=builder_config["name"],
            description=builder_config["description"],
            template=builder_config.get("template"),
            agents=builder_config.get("agents", []),
            fields=builder_config.get("fields", []),
            workflow=builder_config.get("workflow", {}),
            company_data=builder_config.get("company_data", {}),
            branding=builder_config.get("branding", {})
        )
        
        # Create assistant
        assistant = NativeAssistant(config)
        logger.info(f"Created custom assistant: {config.name}")
        
        return assistant
    
    def get_available_templates(self, industry: str = None) -> List[AssistantTemplate]:
        """Get available templates, optionally filtered by industry"""
        if industry:
            return [template for template in self.templates.values() if industry in template.industry]
        return list(self.templates.values())
    
    def get_template_by_name(self, template_name: str) -> Optional[AssistantTemplate]:
        """Get specific template by name"""
        return self.templates.get(template_name)
    
    def _load_templates(self) -> Dict[str, AssistantTemplate]:
        """Load pre-built templates"""
        return {
            "customer_service": AssistantTemplate(
                name="Customer Service Assistant",
                description="Handle customer inquiries and support requests automatically",
                category="Customer Support",
                industry=["retail", "ecommerce", "services", "healthcare"],
                agents=["intent_classifier", "knowledge_base", "response_generator"],
                fields=[
                    {"name": "customer_id", "type": "text", "required": True, "label": "Customer ID"},
                    {"name": "inquiry", "type": "textarea", "required": True, "label": "Customer Inquiry"},
                    {"name": "priority", "type": "select", "required": False, "label": "Priority", 
                     "options": ["low", "medium", "high"]},
                    {"name": "category", "type": "select", "required": False, "label": "Category",
                     "options": ["technical", "billing", "general", "complaint"]}
                ],
                workflow="sequential",
                estimated_time="30 minutes",
                complexity="beginner"
            ),
            
            "document_processor": AssistantTemplate(
                name="Document Processing Assistant",
                description="Automatically process and extract data from documents",
                category="Document Processing",
                industry=["legal", "healthcare", "finance", "government"],
                agents=["document_parser", "data_extractor", "form_filler"],
                fields=[
                    {"name": "document_type", "type": "select", "required": True, "label": "Document Type",
                     "options": ["invoice", "contract", "medical_record", "application"]},
                    {"name": "file_upload", "type": "file", "required": True, "label": "Upload Document"},
                    {"name": "extraction_fields", "type": "multiselect", "required": False, 
                     "label": "Fields to Extract", "options": ["amount", "date", "name", "address"]}
                ],
                workflow="pipeline",
                estimated_time="45 minutes",
                complexity="intermediate"
            ),
            
            "compliance_checker": AssistantTemplate(
                name="Compliance Assistant",
                description="Check documents and processes for regulatory compliance",
                category="Compliance",
                industry=["finance", "healthcare", "legal", "government"],
                agents=["compliance_scanner", "rule_checker", "violation_reporter"],
                fields=[
                    {"name": "document", "type": "file", "required": True, "label": "Document to Check"},
                    {"name": "compliance_type", "type": "select", "required": True, "label": "Compliance Type",
                     "options": ["gdpr", "hipaa", "sox", "pci"]},
                    {"name": "jurisdiction", "type": "text", "required": False, "label": "Jurisdiction"}
                ],
                workflow="conditional",
                estimated_time="60 minutes",
                complexity="advanced"
            ),
            
            "data_analyst": AssistantTemplate(
                name="Data Analysis Assistant",
                description="Analyze data and generate insights automatically",
                category="Analytics",
                industry=["manufacturing", "retail", "finance", "consulting"],
                agents=["data_processor", "statistical_analyzer", "insight_generator"],
                fields=[
                    {"name": "data_source", "type": "file", "required": True, "label": "Upload Data File"},
                    {"name": "analysis_type", "type": "select", "required": True, "label": "Analysis Type",
                     "options": ["trend_analysis", "correlation", "forecasting", "segmentation"]},
                    {"name": "output_format", "type": "select", "required": False, "label": "Output Format",
                     "options": ["report", "dashboard", "presentation"]}
                ],
                workflow="parallel",
                estimated_time="90 minutes",
                complexity="advanced"
            ),
            
            "appointment_scheduler": AssistantTemplate(
                name="Appointment Scheduler",
                description="Automatically schedule and manage appointments",
                category="Scheduling",
                industry=["healthcare", "services", "consulting"],
                agents=["intent_classifier", "calendar_manager", "confirmation_sender"],
                fields=[
                    {"name": "patient_name", "type": "text", "required": True, "label": "Patient/Client Name"},
                    {"name": "appointment_type", "type": "select", "required": True, "label": "Appointment Type",
                     "options": ["consultation", "follow_up", "emergency", "routine"]},
                    {"name": "preferred_date", "type": "date", "required": False, "label": "Preferred Date"},
                    {"name": "notes", "type": "textarea", "required": False, "label": "Additional Notes"}
                ],
                workflow="sequential",
                estimated_time="20 minutes",
                complexity="beginner"
            )
        }


# Import time for metrics
import time 