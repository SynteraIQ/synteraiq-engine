"""
LLM agent for AI-powered extraction and decision steps.
"""
from typing import Dict, Any, Optional, List
import json
from datetime import datetime, timezone

from flow.agents.base import BaseStepAgent, StepConfig, StepResult, ExecutionContext, StepStatus
from flow.core.registry import register_agent


@register_agent("llm_extract")
class LLMExtractionAgent(BaseStepAgent):
    """
    Agent that uses LLM for intelligent data extraction.
    
    Can extract structured information from unstructured text,
    classify content, and make intelligent decisions.
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute LLM extraction.
        
        Args:
            config: Step configuration with extraction instructions
            context: Execution context
            
        Returns:
            StepResult with extracted data
        """
        # Get extraction configuration
        source_field = config.inputs.get("source_field", "description")
        extract_fields = config.inputs.get("extract_fields", [])
        model = config.inputs.get("model", "gpt-3.5-turbo")
        prompt_template = config.inputs.get("prompt_template")
        
        # Get source text from context
        source_text = context.get(source_field)
        if not source_text:
            return StepResult.error(
                config.id,
                f"Source field '{source_field}' not found in context"
            )
        
        self.logger.info(
            f"Extracting {len(extract_fields)} fields using {model}",
            extra={
                "step_id": config.id,
                "source_length": len(str(source_text))
            }
        )
        
        # Build extraction prompt
        prompt = self._build_prompt(source_text, extract_fields, prompt_template)
        
        # Simulate LLM extraction (in production, call actual LLM API)
        extracted_data = await self._mock_llm_extract(
            source_text,
            extract_fields,
            model,
            prompt
        )
        
        # Validate extracted data
        validation_errors = self._validate_extraction(extracted_data, extract_fields)
        if validation_errors:
            return StepResult.error(
                config.id,
                f"Extraction validation failed: {'; '.join(validation_errors)}",
                {"partial_extraction": extracted_data}
            )
        
        return StepResult.success(
            config.id,
            {
                "extracted": extracted_data,
                "model": model,
                "source_field": source_field,
                "extraction_timestamp": datetime.now(timezone.utc).isoformat()
            }
        )
    
    def _build_prompt(
        self,
        source_text: str,
        extract_fields: List[str],
        template: Optional[str] = None
    ) -> str:
        """
        Build extraction prompt for LLM.
        
        Args:
            source_text: Text to extract from
            extract_fields: Fields to extract
            template: Optional prompt template
            
        Returns:
            Formatted prompt
        """
        if template:
            return template.format(
                source_text=source_text,
                fields=", ".join(extract_fields)
            )
        
        # Default prompt
        return f"""
Extract the following information from the provided text:

Fields to extract: {', '.join(extract_fields)}

Text:
{source_text}

Return the extracted information as a JSON object with the requested fields.
If a field cannot be found, set its value to null.
"""
    
    async def _mock_llm_extract(
        self,
        source_text: str,
        extract_fields: List[str],
        model: str,
        prompt: str
    ) -> Dict[str, Any]:
        """
        Mock LLM extraction for testing.
        
        In production, this would call OpenAI, Anthropic, or other LLM APIs.
        """
        # Simulate extraction with mock data
        extracted = {}
        
        for field in extract_fields:
            if field == "objectives":
                extracted[field] = [
                    "Improve infrastructure",
                    "Increase capacity",
                    "Enhance reliability"
                ]
            elif field == "risks":
                extracted[field] = [
                    "Budget overrun",
                    "Timeline delays",
                    "Technical challenges"
                ]
            elif field == "timeline":
                extracted[field] = "6 months"
            elif field == "budget_justification":
                extracted[field] = "Required for business growth and operational efficiency"
            elif field == "category":
                if "infrastructure" in source_text.lower():
                    extracted[field] = "Infrastructure"
                elif "software" in source_text.lower():
                    extracted[field] = "Software"
                else:
                    extracted[field] = "General"
            else:
                # Generic extraction
                extracted[field] = f"Extracted value for {field}"
        
        return extracted
    
    def _validate_extraction(
        self,
        extracted_data: Dict[str, Any],
        required_fields: List[str]
    ) -> List[str]:
        """
        Validate extracted data.
        
        Args:
            extracted_data: Data extracted by LLM
            required_fields: Required fields
            
        Returns:
            List of validation errors
        """
        errors = []
        
        for field in required_fields:
            if field not in extracted_data:
                errors.append(f"Required field '{field}' was not extracted")
            elif extracted_data[field] is None:
                errors.append(f"Required field '{field}' has null value")
        
        return errors


@register_agent("decision")
class DecisionAgent(BaseStepAgent):
    """
    Agent that makes decisions based on rules and context.
    
    Can route workflows, make conditional decisions, and evaluate complex logic.
    """
    
    async def execute(
        self,
        config: StepConfig,
        context: ExecutionContext
    ) -> StepResult:
        """
        Execute decision logic.
        
        Args:
            config: Step configuration with decision rules
            context: Execution context
            
        Returns:
            StepResult with decision outcome
        """
        # Get decision configuration
        decision_type = config.inputs.get("type", "simple")
        rules = config.inputs.get("rules", [])
        default_decision = config.inputs.get("default", "continue")
        
        self.logger.info(
            f"Making {decision_type} decision with {len(rules)} rules",
            extra={"step_id": config.id}
        )
        
        # Evaluate decision based on type
        if decision_type == "simple":
            decision = self._evaluate_simple_rules(rules, context, default_decision)
        elif decision_type == "weighted":
            decision = self._evaluate_weighted_rules(rules, context, default_decision)
        elif decision_type == "ml":
            decision = await self._evaluate_ml_decision(config.inputs, context)
        else:
            decision = {"outcome": default_decision, "reason": "Unknown decision type"}
        
        # Add decision metadata
        decision["decision_type"] = decision_type
        decision["timestamp"] = datetime.now(timezone.utc).isoformat()
        decision["evaluated_rules"] = len(rules)
        
        return StepResult.success(config.id, decision)
    
    def _evaluate_simple_rules(
        self,
        rules: List[Dict[str, Any]],
        context: ExecutionContext,
        default: str
    ) -> Dict[str, Any]:
        """
        Evaluate simple if-then rules.
        
        Args:
            rules: List of decision rules
            context: Execution context
            default: Default decision
            
        Returns:
            Decision outcome
        """
        for rule in rules:
            condition = rule.get("condition")
            outcome = rule.get("outcome")
            
            if self._evaluate_condition(condition, context):
                return {
                    "outcome": outcome,
                    "reason": rule.get("reason", f"Rule matched: {condition}"),
                    "matched_rule": rule.get("id", "unnamed")
                }
        
        return {
            "outcome": default,
            "reason": "No rules matched, using default",
            "matched_rule": None
        }
    
    def _evaluate_weighted_rules(
        self,
        rules: List[Dict[str, Any]],
        context: ExecutionContext,
        default: str
    ) -> Dict[str, Any]:
        """
        Evaluate weighted scoring rules.
        
        Args:
            rules: List of weighted rules
            context: Execution context
            default: Default decision
            
        Returns:
            Decision based on weighted scores
        """
        scores = {}
        
        for rule in rules:
            condition = rule.get("condition")
            outcome = rule.get("outcome")
            weight = rule.get("weight", 1.0)
            
            if self._evaluate_condition(condition, context):
                if outcome not in scores:
                    scores[outcome] = 0
                scores[outcome] += weight
        
        if scores:
            # Choose outcome with highest score
            best_outcome = max(scores.items(), key=lambda x: x[1])
            return {
                "outcome": best_outcome[0],
                "reason": f"Highest weighted score: {best_outcome[1]}",
                "scores": scores
            }
        
        return {
            "outcome": default,
            "reason": "No weighted rules matched",
            "scores": {}
        }
    
    async def _evaluate_ml_decision(
        self,
        config: Dict[str, Any],
        context: ExecutionContext
    ) -> Dict[str, Any]:
        """
        Evaluate decision using ML model.
        
        Args:
            config: ML configuration
            context: Execution context
            
        Returns:
            ML-based decision
        """
        # In production, this would call an ML model
        # For now, return mock decision
        return {
            "outcome": "approve",
            "reason": "ML model prediction",
            "confidence": 0.85,
            "model": config.get("model", "default_model")
        }
    
    def _evaluate_condition(
        self,
        condition: Dict[str, Any],
        context: ExecutionContext
    ) -> bool:
        """
        Evaluate a single condition.
        
        Args:
            condition: Condition to evaluate
            context: Execution context
            
        Returns:
            True if condition is met
        """
        field = condition.get("field")
        operator = condition.get("operator", "equals")
        value = condition.get("value")
        
        context_value = context.get(field)
        
        # Evaluate based on operator
        if operator == "equals":
            return context_value == value
        elif operator == "not_equals":
            return context_value != value
        elif operator == "greater_than":
            return context_value > value
        elif operator == "less_than":
            return context_value < value
        elif operator == "in":
            return context_value in value
        elif operator == "not_in":
            return context_value not in value
        elif operator == "contains":
            return value in str(context_value)
        elif operator == "exists":
            return context_value is not None
        elif operator == "not_exists":
            return context_value is None
        
        return False