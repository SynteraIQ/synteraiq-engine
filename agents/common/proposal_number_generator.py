"""
Proposal Number Generator Agent - Generates unique proposal numbers based on patterns
"""

from typing import Dict, Any
from datetime import datetime
import random
import hashlib
from agents.core import BaseAgent, AgentRequest, AgentResponse, AgentType, AgentCapability


class ProposalNumberAgent(BaseAgent):
    """Agent specialized in generating proposal numbers"""
    
    def __init__(self):
        super().__init__(
            name="proposal_number_generator",
            agent_type=AgentType.PROPOSAL_NUMBER_GENERATOR,
            description="Generates unique, standardized proposal numbers"
        )
        
        self.add_capability(AgentCapability(
            name="generate_proposal_number",
            description="Generate unique proposal number",
            input_schema={
                "department": "string",
                "project_type": "string",
                "fiscal_year": "string",
                "sequence": "number"
            },
            output_schema={
                "proposal_number": "string",
                "components": "object",
                "alternative_formats": "array"
            }
        ))
        
        self.add_capability(AgentCapability(
            name="validate_proposal_number",
            description="Validate proposal number format",
            input_schema={"proposal_number": "string"},
            output_schema={"is_valid": "boolean", "format_type": "string", "components": "object"}
        ))
    
    async def _setup(self):
        """Initialize proposal number patterns"""
        self.patterns = {
            "standard": "{dept}-{type}-{year}-{seq:04d}",
            "detailed": "{dept}-{type}-{year}-{month:02d}-{seq:04d}",
            "compact": "{dept}{type}{year}{seq:04d}",
            "region_based": "{region}-{dept}-{type}-{year}-{seq:04d}",
            "project_based": "P{year}-{type}-{dept}-{seq:04d}"
        }
        
        self.department_codes = {
            "information technology": "IT",
            "finance": "FIN",
            "operations": "OPS",
            "human resources": "HR",
            "marketing": "MKT",
            "sales": "SLS",
            "research": "R&D",
            "engineering": "ENG",
            "facilities": "FAC",
            "legal": "LGL"
        }
        
        self.project_type_codes = {
            "software": "SW",
            "hardware": "HW",
            "infrastructure": "INF",
            "equipment": "EQP",
            "facility": "FAC",
            "service": "SVC",
            "consulting": "CON",
            "training": "TRN",
            "maintenance": "MNT",
            "upgrade": "UPG"
        }
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process proposal number request"""
        try:
            if request.task_type == "generate_proposal_number":
                return await self._generate_proposal_number(request)
            elif request.task_type == "validate_proposal_number":
                return await self._validate_proposal_number(request)
            else:
                return AgentResponse(
                    result=None,
                    confidence=0.0,
                    reasoning=f"Unknown task type: {request.task_type}",
                    error=f"Task type {request.task_type} not supported"
                )
        except Exception as e:
            self.logger.error(f"Error processing proposal number: {str(e)}")
            return AgentResponse(
                result=None,
                confidence=0.0,
                reasoning="Processing error",
                error=str(e)
            )
    
    async def _generate_proposal_number(self, request: AgentRequest) -> AgentResponse:
        """Generate unique proposal number"""
        params = request.parameters
        department = params.get("department", "general").lower()
        project_type = params.get("project_type", "general").lower()
        fiscal_year = params.get("fiscal_year", str(datetime.now().year))
        sequence = params.get("sequence", self._generate_sequence())
        
        # Get department code
        dept_code = self.department_codes.get(department, "GEN")
        if department and department not in self.department_codes:
            # Generate code from department name
            dept_code = self._generate_code(department, 3)
        
        # Get project type code
        type_code = self.project_type_codes.get(project_type, "GEN")
        if project_type and project_type not in self.project_type_codes:
            # Generate code from project type
            type_code = self._generate_code(project_type, 3)
        
        # Extract year (last 2 digits)
        year_code = fiscal_year[-2:]
        
        # Current month
        month = datetime.now().month
        
        # Generate using different patterns
        components = {
            "dept": dept_code,
            "type": type_code,
            "year": year_code,
            "month": month,
            "seq": sequence
        }
        
        # Generate primary proposal number
        primary_number = self.patterns["standard"].format(**components)
        
        # Generate alternative formats
        alternatives = []
        for pattern_name, pattern in self.patterns.items():
            if pattern_name != "standard":
                try:
                    # Add region for region-based pattern
                    if pattern_name == "region_based":
                        components["region"] = "NA"  # Default North America
                    
                    alt_number = pattern.format(**components)
                    alternatives.append({
                        "format": pattern_name,
                        "number": alt_number
                    })
                except KeyError:
                    continue
        
        # Add a unique hash-based number as well
        unique_hash = hashlib.md5(f"{department}{project_type}{fiscal_year}{sequence}".encode()).hexdigest()[:8].upper()
        alternatives.append({
            "format": "unique_hash",
            "number": f"PRP-{unique_hash}"
        })
        
        return AgentResponse(
            result={
                "proposal_number": primary_number,
                "components": components,
                "alternative_formats": alternatives
            },
            confidence=0.95,
            reasoning=f"Generated proposal number using standard pattern with {len(alternatives)} alternatives"
        )
    
    async def _validate_proposal_number(self, request: AgentRequest) -> AgentResponse:
        """Validate proposal number format"""
        proposal_number = request.parameters.get("proposal_number", "")
        
        if not proposal_number:
            return AgentResponse(
                result={
                    "is_valid": False,
                    "format_type": "none",
                    "components": {}
                },
                confidence=1.0,
                reasoning="No proposal number provided"
            )
        
        # Try to match against known patterns
        components = {}
        format_type = "unknown"
        is_valid = False
        
        # Check standard format (DEPT-TYPE-YY-NNNN)
        import re
        standard_match = re.match(r"([A-Z]+)-([A-Z]+)-(\d{2})-(\d{4})", proposal_number)
        if standard_match:
            is_valid = True
            format_type = "standard"
            components = {
                "department": standard_match.group(1),
                "type": standard_match.group(2),
                "year": standard_match.group(3),
                "sequence": standard_match.group(4)
            }
        
        # Check detailed format (DEPT-TYPE-YY-MM-NNNN)
        detailed_match = re.match(r"([A-Z]+)-([A-Z]+)-(\d{2})-(\d{2})-(\d{4})", proposal_number)
        if detailed_match:
            is_valid = True
            format_type = "detailed"
            components = {
                "department": detailed_match.group(1),
                "type": detailed_match.group(2),
                "year": detailed_match.group(3),
                "month": detailed_match.group(4),
                "sequence": detailed_match.group(5)
            }
        
        # Check project format (PYYYY-TYPE-DEPT-NNNN)
        project_match = re.match(r"P(\d{2})-([A-Z]+)-([A-Z]+)-(\d{4})", proposal_number)
        if project_match:
            is_valid = True
            format_type = "project_based"
            components = {
                "year": project_match.group(1),
                "type": project_match.group(2),
                "department": project_match.group(3),
                "sequence": project_match.group(4)
            }
        
        # Check hash format (PRP-XXXXXXXX)
        hash_match = re.match(r"PRP-([A-F0-9]{8})", proposal_number)
        if hash_match:
            is_valid = True
            format_type = "unique_hash"
            components = {
                "hash": hash_match.group(1)
            }
        
        return AgentResponse(
            result={
                "is_valid": is_valid,
                "format_type": format_type,
                "components": components
            },
            confidence=0.95,
            reasoning=f"Validated proposal number - {'valid' if is_valid else 'invalid'} {format_type} format"
        )
    
    def _generate_sequence(self) -> int:
        """Generate a sequence number"""
        # In production, this would check against existing numbers
        return random.randint(1000, 9999)
    
    def _generate_code(self, text: str, length: int) -> str:
        """Generate a code from text"""
        # Remove spaces and special characters
        cleaned = ''.join(c for c in text if c.isalnum()).upper()
        
        if len(cleaned) >= length:
            # Use first letters of words if possible
            words = text.split()
            if len(words) >= length:
                return ''.join(word[0].upper() for word in words[:length])
            else:
                return cleaned[:length]
        else:
            # Pad with first letter repeated
            return (cleaned + cleaned[0] * length)[:length]