"""
Autofill Mapper - Transforms autofill service results to response dictionaries

Following the architecture pattern:
- Service returns autofill data
- Mapper transforms to response format
- No business logic, only transformation
"""

import re
from typing import Dict, Any, Optional, List
from datetime import datetime


class AutofillMapper:
    """Mapper for transforming autofill service results to response dictionaries"""
    
    @staticmethod
    def to_autofill_response(
        extracted_fields: Dict[str, Any],
        metadata: Dict[str, Any],
        processing_time_ms: int
    ) -> Dict[str, Any]:
        """
        Transform autofill service result to response dictionary
        
        Args:
            extracted_fields: Fields extracted from documents
            metadata: Extraction metadata including confidence scores
            processing_time_ms: Processing time in milliseconds
            
        Returns:
            Dictionary with autofill response data
        """
        # Extract fields from the result with confidence handling
        fields = extracted_fields.get('fields', {})
        
        # Build extracted data with confidence scores
        extracted_data = {}
        confidence_scores = {}
        
        for field_name, field_data in fields.items():
            value = field_data.get('value')
            confidence = field_data.get('confidence', 0)
            confidence_pct = round(confidence * 100, 1)
            
            # Skip invalid values
            is_invalid = (
                value is None or 
                str(value) in ['NOT_FOUND', '-1', 'null', 'None'] or
                (isinstance(value, (int, float)) and value < 0)
            )
            
            if not is_invalid and value:
                extracted_data[field_name] = value
                confidence_scores[field_name] = confidence_pct
        
        # Get specific fields with defaults, handling nested structures
        proposal_number = AutofillMapper._get_clean_field(
            extracted_data, 'proposal_number', 
            AutofillMapper._generate_proposal_number()
        )
        
        project_name = AutofillMapper._get_clean_field(
            extracted_data, ['project_name', 'name'], ''
        )
        
        description = AutofillMapper._get_clean_field(
            extracted_data, 'description', ''
        )
        
        # Handle justification - could be string or dict
        justification = AutofillMapper._extract_justification(extracted_data)
        
        # Get estimated cost, filtering out invalid values
        estimated_cost = AutofillMapper._extract_cost(extracted_data)
        
        currency = AutofillMapper._get_clean_field(extracted_data, 'currency', 'INR')
        timeline = AutofillMapper._get_clean_field(extracted_data, 'timeline', '')
        vendor = AutofillMapper._get_clean_field(
            extracted_data, ['vendor', 'vendor_name'], ''
        )
        
        # Get ROI information
        payback_roi = AutofillMapper._extract_roi(extracted_data)
        
        # Build cost breakdown
        cost_breakdown = AutofillMapper._extract_cost_breakdown(extracted_data, estimated_cost)
        
        # Handle risks field
        risks = AutofillMapper._extract_risks(extracted_data)
        
        return {
            "proposal_number": proposal_number,
            "project_name": project_name,
            "description": description,
            "justification": justification,
            "estimated_cost": estimated_cost,
            "currency": currency,
            "timeline": timeline,
            "vendor": vendor,
            "confidence_scores": confidence_scores,
            "cost_breakdown": cost_breakdown,
            "payback_roi": payback_roi,
            "risks": risks,
            "overall_confidence": round(metadata.get('overall_confidence', 0.5) * 100, 1),
            "extraction_method": "ai_enhanced",
            "processing_time_ms": processing_time_ms,
            "status": "success"
        }
    
    @staticmethod
    def to_field_specific_response(
        extracted_fields: Dict[str, Any],
        metadata: Dict[str, Any],
        processing_time_ms: int,
        requested_field: str
    ) -> Dict[str, Any]:
        """
        Transform single field extraction result to response dictionary
        
        Args:
            extracted_fields: Fields extracted from documents
            metadata: Extraction metadata
            processing_time_ms: Processing time in milliseconds
            requested_field: The specific field that was requested
            
        Returns:
            Dictionary with field-specific response data
        """
        base_response = AutofillMapper.to_autofill_response(
            extracted_fields, metadata, processing_time_ms
        )
        
        # For field-specific requests, clear non-specific fields except proposal_no
        if requested_field and requested_field != 'proposal_no':
            base_response["proposal_number"] = None
        
        return base_response
    
    # Private helper methods
    
    @staticmethod
    def _generate_proposal_number() -> str:
        """Generate a default proposal number"""
        timestamp = datetime.now().strftime('%Y%m%d%H%M')
        return f'CAPEX-{timestamp}'
    
    @staticmethod
    def _get_clean_field(data: Dict[str, Any], field_names, default='') -> str:
        """
        Get clean field value, supporting multiple field name options
        
        Args:
            data: Data dictionary
            field_names: Field name or list of field names to try
            default: Default value if not found
            
        Returns:
            Clean field value or default
        """
        if isinstance(field_names, str):
            field_names = [field_names]
        
        for field_name in field_names:
            value = data.get(field_name)
            if value and str(value) not in ['NOT_FOUND', '-1', 'null', 'None']:
                return str(value)
        
        return default
    
    @staticmethod
    def _extract_justification(data: Dict[str, Any]) -> str:
        """Extract justification, handling nested structures"""
        justification_value = data.get('justification', '')
        
        if isinstance(justification_value, dict):
            # Extract business_need from nested structure
            return justification_value.get('business_need', '')
        else:
            return justification_value if justification_value and str(justification_value) != 'NOT_FOUND' else ''
    
    @staticmethod
    def _extract_cost(data: Dict[str, Any]) -> float:
        """Extract and validate cost value; normalizes ranges/lists to a single number."""
        raw_estimated = data.get('estimated_cost')
        raw_budget = data.get('budget_requested')
        raw = raw_estimated or raw_budget or 0

        if isinstance(raw, (int, float)):
            val = float(raw)
        elif isinstance(raw, str):
            s = raw.replace(",", "").strip()
            try:
                val = float(s)
            except ValueError:
                first = re.search(r"[\d.]+", s)
                val = float(first.group(0)) if first else 0.0
        elif isinstance(raw, (list, tuple)) and raw:
            first = raw[0]
            val = float(first) if isinstance(first, (int, float)) else 0.0
        else:
            val = 0.0

        if val == -1 or val < 0:
            val = 0.0
        return val
    
    @staticmethod
    def _extract_roi(data: Dict[str, Any]) -> Optional[str]:
        """Extract ROI information"""
        payback_roi = data.get('payback_roi')
        if payback_roi and str(payback_roi) not in ['NOT_FOUND', '-1', 'null', 'None']:
            return str(payback_roi).strip()
        return None
    
    @staticmethod
    def _extract_cost_breakdown(data: Dict[str, Any], estimated_cost: float) -> Optional[Dict[str, float]]:
        """Extract and validate cost breakdown"""
        breakdown_value = data.get('cost_breakdown')
        
        if isinstance(breakdown_value, dict) and breakdown_value:
            # Clean up the cost breakdown - remove invalid values
            cleaned_breakdown = {}
            for key, value in breakdown_value.items():
                # Skip invalid values
                if value is None or str(value) in ['NOT_FOUND', 'null']:
                    continue
                
                # Convert to number and validate
                try:
                    if isinstance(value, str):
                        num_value = float(value.replace(',', ''))
                    else:
                        num_value = float(value)
                    
                    # Only include positive values
                    if num_value > 0:
                        cleaned_breakdown[key] = num_value
                except:
                    continue
            
            if cleaned_breakdown:
                return cleaned_breakdown
        
        # Fallback to simple total if no breakdown available and cost is valid
        if not breakdown_value and estimated_cost and estimated_cost > 0:
            return {"total": estimated_cost}
        
        return None
    
    @staticmethod
    def _extract_risks(data: Dict[str, Any]) -> List[str]:
        """Extract and validate risks list"""
        risks_value = data.get('risks', [])
        
        if isinstance(risks_value, list):
            return [r for r in risks_value if r and str(r) != 'NOT_FOUND']
        
        return []

    @staticmethod
    def to_extraction_result_dict(service_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform service extraction result to response dictionary
        
        Args:
            service_data: Raw service result data
            
        Returns:
            Dictionary formatted for API response
        """
        if not service_data:
            return {
                "fields": {},
                "metadata": {
                    "overall_confidence": 0.0,
                    "extraction_timestamp": datetime.utcnow().isoformat(),
                    "documents_processed": 0
                },
                "suggestions": []
            }
        
        # Transform the service data structure to match expected API response
        fields = {}
        service_fields = service_data.get('fields', {})
        
        for field_name, field_data in service_fields.items():
            if isinstance(field_data, dict):
                fields[field_name] = {
                    "value": field_data.get('value'),
                    "confidence": field_data.get('confidence', 0.0),
                    "confidence_level": field_data.get('confidence_level', 'low'),
                    "source": field_data.get('source', 'unknown'),
                    "requires_review": field_data.get('requires_review', True)
                }
            else:
                # Handle simple value format
                fields[field_name] = {
                    "value": field_data,
                    "confidence": 0.5,
                    "confidence_level": "medium",
                    "source": "extraction",
                    "requires_review": True
                }
        
        metadata = service_data.get('metadata', {})
        suggestions = service_data.get('suggestions', [])
        
        return {
            "fields": fields,
            "metadata": {
                "overall_confidence": metadata.get('overall_confidence', 0.0),
                "confidence_level": metadata.get('confidence_level', 'low'),
                "fields_requiring_review": metadata.get('fields_requiring_review', []),
                "high_confidence_fields": metadata.get('high_confidence_fields', []),
                "low_confidence_fields": metadata.get('low_confidence_fields', []),
                "extraction_timestamp": metadata.get('extraction_timestamp', datetime.utcnow().isoformat()),
                "documents_processed": metadata.get('documents_processed', 0),
                "source_documents": metadata.get('source_documents', [])
            },
            "suggestions": suggestions
        }

    @staticmethod
    def to_history_item_dict(extraction_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform extraction history item to response dictionary
        
        Args:
            extraction_data: Raw extraction history item
            
        Returns:
            Dictionary formatted for API response
        """
        return {
            "id": extraction_data.get("id"),
            "created_at": extraction_data.get("created_at"),
            "proposal_type": extraction_data.get("proposal_type", "capex"),
            "status": extraction_data.get("status", "completed"),
            "confidence": extraction_data.get("confidence", 0.0),
            "document_count": extraction_data.get("document_count", 0),
            "extracted_fields_count": extraction_data.get("extracted_fields_count", 0)
        }

    @staticmethod
    def to_extraction_detail_dict(extraction_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform extraction details to response dictionary
        
        Args:
            extraction_data: Raw extraction details
            
        Returns:
            Dictionary formatted for API response
        """
        return {
            "id": extraction_data.get("id"),
            "created_at": extraction_data.get("created_at"),
            "status": extraction_data.get("status", "completed"),
            "confidence": extraction_data.get("confidence", 0.0),
            "fields": extraction_data.get("fields", {}),
            "documents": extraction_data.get("documents", []),
            "processing_time": extraction_data.get("processing_time"),
            "error_message": extraction_data.get("error_message")
        }