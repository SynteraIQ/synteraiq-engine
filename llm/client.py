"""
Main LLM Client - Simple interface for LLM operations
"""

import json
import logging
from typing import Dict, Any, Optional, List, Union, Tuple
from enum import Enum

from .base import (
    BaseLLMProvider,
    LLMRequest,
    LLMResponse,
    ModelSize,
    LLMError,
)
from .providers.claude import ClaudeProvider
from .providers.openai import OpenAIProvider


logger = logging.getLogger(__name__)


class TaskType(Enum):
    """Types of tasks for automatic model selection"""
    EXTRACTION = "extraction"      # Extract specific data
    GENERATION = "generation"      # Generate new content
    ANALYSIS = "analysis"          # Analyze and reason
    CLASSIFICATION = "classification"  # Classify/categorize
    SUMMARIZATION = "summarization"    # Summarize content
    SIMPLE = "simple"              # Simple tasks (use cheap model)


class LLMClient:
    """
    Main client for LLM operations
    Simple interface for MVP - single provider, no routing
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Initialize LLM client
        
        Args:
            config: Configuration dictionary with:
                - provider: "claude" or "openai" (default: "claude")
                - api_key: API key for the provider
                - default_model_size: ModelSize enum (default: MEDIUM)
                - Other provider-specific config
        """
        self.config = config or {}
        self.provider: Optional[BaseLLMProvider] = None
        self._setup_provider()
        
    def _setup_provider(self):
        """Setup the configured provider"""
        provider_name = self.config.get("provider", "claude")
        api_key = self.config.get("api_key")
        
        if not api_key:
            # Try to get from environment
            import os
            if provider_name == "claude":
                api_key = os.getenv("CLAUDE_API_KEY")
            elif provider_name == "openai":
                api_key = os.getenv("OPENAI_API_KEY")
        
        if not api_key:
            raise ValueError(f"No API key provided for {provider_name}")
        
        # Create provider
        provider_config = self.config.get(f"{provider_name}_config", {})
        
        if provider_name == "claude":
            self.provider = ClaudeProvider(api_key, provider_config)
        elif provider_name == "openai":
            self.provider = OpenAIProvider(api_key, provider_config)
        else:
            raise ValueError(f"Unknown provider: {provider_name}")
        
        logger.info(f"Initialized LLM client with {provider_name} provider")
    
    async def complete(
        self,
        prompt: str,
        model_size: Optional[ModelSize] = None,
        **kwargs
    ) -> LLMResponse:
        """
        Simple completion interface
        
        Args:
            prompt: The prompt text
            model_size: Model size to use (SMALL, MEDIUM, LARGE)
            **kwargs: Additional parameters for LLMRequest
            
        Returns:
            LLMResponse with generated content
        """
        if not self.provider:
            raise LLMError("No provider configured")
        
        # Select model based on size
        if model_size:
            model = self.provider.get_model_for_size(model_size)
            kwargs["model"] = model
        
        # Create request
        request = LLMRequest(prompt=prompt, **kwargs)
        
        # Execute
        return await self.provider.complete(request)
    
    async def chat(
        self,
        messages: List[Dict[str, str]],
        model_size: Optional[ModelSize] = None,
        **kwargs
    ) -> LLMResponse:
        """
        Chat interface
        
        Args:
            messages: List of message dicts with "role" and "content"
            model_size: Model size to use
            **kwargs: Additional parameters
            
        Returns:
            LLMResponse with generated content
        """
        if not self.provider:
            raise LLMError("No provider configured")
        
        # Convert to LLMMessage objects
        from .base import LLMMessage
        llm_messages = [
            LLMMessage(role=msg["role"], content=msg["content"])
            for msg in messages
        ]
        
        # Select model
        if model_size:
            kwargs["model"] = self.provider.get_model_for_size(model_size)
        
        # Create request
        request = LLMRequest(messages=llm_messages, **kwargs)
        
        # Execute
        return await self.provider.complete(request)
    
    async def extract(
        self,
        text: str,
        field: str,
        examples: Optional[List[Dict[str, str]]] = None,
        model_size: ModelSize = ModelSize.SMALL
    ) -> Tuple[Optional[str], float]:
        """
        Extract specific field from text
        
        Args:
            text: Text to extract from
            field: Field name to extract
            examples: Optional examples for few-shot learning
            model_size: Model size (default: SMALL for cost)
            
        Returns:
            Tuple of (extracted_value, confidence)
        """
        # Build extraction prompt
        prompt = self._build_extraction_prompt(text, field, examples)
        
        # Use low temperature for extraction
        response = await self.complete(
            prompt,
            model_size=model_size,
            temperature=0.1,
            max_tokens=100
        )
        
        # Parse response
        content = response.content.strip()
        
        # Check for NOT_FOUND
        if "NOT_FOUND" in content or not content:
            return None, 0.0
        
        # Clean and return
        value = content.replace('"', '').strip()
        
        # Estimate confidence based on response
        confidence = 0.85 if value else 0.0
        
        return value, confidence
    
    async def generate(
        self,
        task: str,
        context: Dict[str, Any],
        style: str = "professional",
        model_size: ModelSize = ModelSize.MEDIUM
    ) -> str:
        """
        Generate content based on task and context
        
        Args:
            task: Generation task description
            context: Context dictionary
            style: Writing style
            model_size: Model size (default: MEDIUM)
            
        Returns:
            Generated content
        """
        # Build generation prompt
        prompt = f"""Task: {task}
Style: {style}

Context:
{json.dumps(context, indent=2)}

Please generate the requested content following the specified style and context.

Generated content:"""
        
        # Generate with medium temperature
        response = await self.complete(
            prompt,
            model_size=model_size,
            temperature=0.7,
            max_tokens=500
        )
        
        return response.content.strip()
    
    async def analyze(
        self,
        text: str,
        analysis_type: str,
        model_size: ModelSize = ModelSize.MEDIUM
    ) -> Dict[str, Any]:
        """
        Analyze text for specific insights
        
        Args:
            text: Text to analyze
            analysis_type: Type of analysis (sentiment, risk, compliance, etc.)
            model_size: Model size
            
        Returns:
            Analysis results as dictionary
        """
        prompt = f"""Analyze the following text for {analysis_type}.
Return your analysis in JSON format.

Text:
{text}

Analysis (JSON):"""
        
        response = await self.complete(
            prompt,
            model_size=model_size,
            temperature=0.3,
            max_tokens=300
        )
        
        # Try to parse JSON
        try:
            return json.loads(response.content)
        except json.JSONDecodeError:
            # Fallback to text response
            return {"analysis": response.content, "type": analysis_type}
    
    async def classify(
        self,
        text: str,
        categories: List[str],
        model_size: ModelSize = ModelSize.SMALL
    ) -> Tuple[str, float]:
        """
        Classify text into categories
        
        Args:
            text: Text to classify
            categories: List of possible categories
            model_size: Model size
            
        Returns:
            Tuple of (category, confidence)
        """
        categories_str = ", ".join(categories)
        
        prompt = f"""Classify the following text into one of these categories: {categories_str}

Text:
{text}

Category (respond with only the category name):"""
        
        response = await self.complete(
            prompt,
            model_size=model_size,
            temperature=0.1,
            max_tokens=20
        )
        
        category = response.content.strip()
        
        # Validate category
        if category in categories:
            return category, 0.9
        
        # Try to find closest match
        category_lower = category.lower()
        for cat in categories:
            if cat.lower() in category_lower or category_lower in cat.lower():
                return cat, 0.7
        
        return categories[0], 0.3  # Default with low confidence
    
    def _build_extraction_prompt(
        self,
        text: str,
        field: str,
        examples: Optional[List[Dict[str, str]]] = None
    ) -> str:
        """Build extraction prompt with optional examples"""
        
        prompt = f"""Extract the {field} from the following text.
Return ONLY the extracted value, nothing else.
If the {field} cannot be found, return "NOT_FOUND".
"""
        
        # Add examples if provided
        if examples:
            prompt += "\nExamples:\n"
            for ex in examples[:3]:  # Limit to 3 examples
                prompt += f"Text: {ex.get('text', '')}\n"
                prompt += f"{field}: {ex.get(field, 'NOT_FOUND')}\n\n"
        
        prompt += f"\nText:\n{text}\n\n{field}:"
        
        return prompt
    
    def select_model_for_task(self, task_type: TaskType) -> ModelSize:
        """
        Select appropriate model size for task type
        
        Args:
            task_type: Type of task
            
        Returns:
            Recommended model size
        """
        # Task to model size mapping
        mapping = {
            TaskType.EXTRACTION: ModelSize.SMALL,
            TaskType.CLASSIFICATION: ModelSize.SMALL,
            TaskType.SIMPLE: ModelSize.SMALL,
            TaskType.SUMMARIZATION: ModelSize.MEDIUM,
            TaskType.GENERATION: ModelSize.MEDIUM,
            TaskType.ANALYSIS: ModelSize.LARGE,
        }
        
        return mapping.get(task_type, ModelSize.MEDIUM)
    
    async def estimate_cost(self, text: str, task_type: TaskType) -> float:
        """
        Estimate cost for processing text
        
        Args:
            text: Input text
            task_type: Type of task
            
        Returns:
            Estimated cost in USD
        """
        if not self.provider:
            return 0.0
        
        # Estimate tokens
        input_tokens = self.provider.estimate_tokens(text)
        
        # Estimate output based on task
        output_estimates = {
            TaskType.EXTRACTION: 50,
            TaskType.CLASSIFICATION: 20,
            TaskType.SIMPLE: 100,
            TaskType.SUMMARIZATION: input_tokens // 4,
            TaskType.GENERATION: 500,
            TaskType.ANALYSIS: 300,
        }
        
        output_tokens = output_estimates.get(task_type, 200)
        
        # Get model for task
        model_size = self.select_model_for_task(task_type)
        model = self.provider.get_model_for_size(model_size)
        
        # Calculate cost
        return self.provider.estimate_cost(input_tokens, output_tokens, model)