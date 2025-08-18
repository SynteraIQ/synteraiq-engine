"""
LLM Integration for Chat Agents

Provides integration with various LLM providers (OpenAI, Anthropic, etc.)
for the hierarchical agent system.
"""

import os
import logging
from typing import Dict, Any, List, Optional
from abc import ABC, abstractmethod
import json
from datetime import datetime

# Optional imports - these would be installed based on which provider is used
try:
    import openai
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

logger = logging.getLogger(__name__)


class LLMProvider(ABC):
    """Abstract base class for LLM providers"""
    
    @abstractmethod
    async def generate_response(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> Dict[str, Any]:
        """Generate a response from the LLM"""
        pass
    
    @abstractmethod
    def estimate_tokens(self, text: str) -> int:
        """Estimate token count for text"""
        pass


class OpenAIProvider(LLMProvider):
    """OpenAI GPT integration"""
    
    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4-turbo-preview"):
        if not HAS_OPENAI:
            raise ImportError("OpenAI library not installed. Run: pip install openai")
        
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OpenAI API key not provided")
        
        self.client = openai.AsyncOpenAI(api_key=self.api_key)
        self.model = model
    
    async def generate_response(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> Dict[str, Any]:
        """Generate response using OpenAI"""
        try:
            start_time = datetime.utcnow()
            
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens
            )
            
            end_time = datetime.utcnow()
            processing_time = (end_time - start_time).total_seconds() * 1000
            
            return {
                "response": response.choices[0].message.content,
                "model": self.model,
                "tokens_used": response.usage.total_tokens,
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "processing_time_ms": processing_time,
                "finish_reason": response.choices[0].finish_reason,
                "provider": "openai"
            }
            
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            raise
    
    def estimate_tokens(self, text: str) -> int:
        """Estimate tokens (rough approximation)"""
        # Rough estimate: 1 token ≈ 4 characters
        return len(text) // 4


class AnthropicProvider(LLMProvider):
    """Anthropic Claude integration"""
    
    def __init__(self, api_key: Optional[str] = None, model: str = "claude-3-opus-20240229"):
        if not HAS_ANTHROPIC:
            raise ImportError("Anthropic library not installed. Run: pip install anthropic")
        
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("Anthropic API key not provided")
        
        self.client = anthropic.AsyncAnthropic(api_key=self.api_key)
        self.model = model
    
    async def generate_response(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> Dict[str, Any]:
        """Generate response using Anthropic Claude"""
        try:
            start_time = datetime.utcnow()
            
            response = await self.client.messages.create(
                model=self.model,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens
            )
            
            end_time = datetime.utcnow()
            processing_time = (end_time - start_time).total_seconds() * 1000
            
            # Extract text from response
            response_text = ""
            if response.content:
                if isinstance(response.content, list):
                    response_text = " ".join([c.text for c in response.content if hasattr(c, 'text')])
                else:
                    response_text = str(response.content)
            
            return {
                "response": response_text,
                "model": self.model,
                "tokens_used": response.usage.input_tokens + response.usage.output_tokens,
                "prompt_tokens": response.usage.input_tokens,
                "completion_tokens": response.usage.output_tokens,
                "processing_time_ms": processing_time,
                "finish_reason": response.stop_reason,
                "provider": "anthropic"
            }
            
        except Exception as e:
            logger.error(f"Anthropic API error: {e}")
            raise
    
    def estimate_tokens(self, text: str) -> int:
        """Estimate tokens (rough approximation)"""
        # Rough estimate: 1 token ≈ 4 characters
        return len(text) // 4


class MockProvider(LLMProvider):
    """Mock provider for testing without API calls"""
    
    def __init__(self):
        self.response_templates = {
            "aop": "Based on the AOP analysis, your budget allocation is optimal with 65% utilization.",
            "proposal": "Your proposal has been analyzed. Key strengths include strong ROI and clear justification.",
            "approval": "The approval workflow is progressing normally. Expected completion in 3 days.",
            "default": "I've analyzed your request and here's what I found..."
        }
    
    async def generate_response(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> Dict[str, Any]:
        """Generate mock response for testing"""
        
        # Determine response type based on prompt content
        prompt_lower = prompt.lower()
        if "aop" in prompt_lower or "budget" in prompt_lower:
            response = self.response_templates["aop"]
        elif "proposal" in prompt_lower:
            response = self.response_templates["proposal"]
        elif "approval" in prompt_lower or "workflow" in prompt_lower:
            response = self.response_templates["approval"]
        else:
            response = self.response_templates["default"]
        
        # Add some context from the prompt
        if "?" in prompt:
            response += f" To answer your specific question: Yes, this is feasible within current constraints."
        
        return {
            "response": response,
            "model": "mock-model",
            "tokens_used": len(prompt) // 4 + len(response) // 4,
            "prompt_tokens": len(prompt) // 4,
            "completion_tokens": len(response) // 4,
            "processing_time_ms": 100,
            "finish_reason": "stop",
            "provider": "mock"
        }
    
    def estimate_tokens(self, text: str) -> int:
        """Estimate tokens"""
        return len(text) // 4


class LLMService:
    """
    Main service for LLM integration.
    Manages provider selection and response generation.
    """
    
    def __init__(self, provider: Optional[str] = None):
        """
        Initialize LLM service with specified provider.
        
        Args:
            provider: Provider name ('openai', 'anthropic', 'mock')
                     If None, will try to auto-detect based on available API keys
        """
        self.provider = self._initialize_provider(provider)
        logger.info(f"LLM Service initialized with provider: {self.provider.__class__.__name__}")
    
    def _initialize_provider(self, provider_name: Optional[str]) -> LLMProvider:
        """Initialize the appropriate provider"""
        
        if provider_name == "mock" or os.getenv("LLM_MOCK_MODE") == "true":
            return MockProvider()
        
        if provider_name == "openai" or (not provider_name and os.getenv("OPENAI_API_KEY")):
            if HAS_OPENAI:
                return OpenAIProvider()
            else:
                logger.warning("OpenAI requested but library not installed")
        
        if provider_name == "anthropic" or (not provider_name and os.getenv("ANTHROPIC_API_KEY")):
            if HAS_ANTHROPIC:
                return AnthropicProvider()
            else:
                logger.warning("Anthropic requested but library not installed")
        
        # Default to mock if no provider available
        logger.warning("No LLM provider configured, using mock provider")
        return MockProvider()
    
    async def generate_agent_response(
        self,
        agent_prompt: str,
        agent_system_prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> Dict[str, Any]:
        """
        Generate a response using the configured LLM provider.
        
        Args:
            agent_prompt: The formatted prompt with context
            agent_system_prompt: The agent's system prompt
            temperature: Response temperature (0-1)
            max_tokens: Maximum tokens in response
            
        Returns:
            Response dictionary with content and metadata
        """
        try:
            # Check token limits
            estimated_tokens = self.provider.estimate_tokens(agent_prompt + agent_system_prompt)
            if estimated_tokens > 8000:  # Conservative limit
                logger.warning(f"Large prompt detected: ~{estimated_tokens} tokens")
            
            # Generate response
            result = await self.provider.generate_response(
                prompt=agent_prompt,
                system_prompt=agent_system_prompt,
                temperature=temperature,
                max_tokens=max_tokens
            )
            
            # Add confidence score based on finish reason
            if result.get("finish_reason") == "stop":
                result["confidence"] = 0.95
            elif result.get("finish_reason") == "length":
                result["confidence"] = 0.75
            else:
                result["confidence"] = 0.85
            
            logger.info(
                f"Generated response: {result.get('tokens_used', 0)} tokens, "
                f"{result.get('processing_time_ms', 0)}ms"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Error generating LLM response: {e}")
            # Return fallback response
            return {
                "response": "I apologize, but I'm having trouble processing your request. Please try again or contact support if the issue persists.",
                "error": str(e),
                "confidence": 0.0,
                "provider": "error"
            }
    
    async def generate_structured_output(
        self,
        prompt: str,
        system_prompt: str,
        output_schema: Dict[str, Any],
        temperature: float = 0.3
    ) -> Dict[str, Any]:
        """
        Generate structured output (JSON) from LLM.
        
        Args:
            prompt: The prompt
            system_prompt: System instructions
            output_schema: Expected output schema
            temperature: Lower temperature for structured output
            
        Returns:
            Parsed structured response
        """
        # Enhance prompt for structured output
        enhanced_prompt = f"{prompt}\n\nPlease respond with valid JSON matching this schema:\n{json.dumps(output_schema, indent=2)}"
        
        enhanced_system = f"{system_prompt}\n\nALWAYS respond with valid JSON only, no additional text."
        
        result = await self.provider.generate_response(
            prompt=enhanced_prompt,
            system_prompt=enhanced_system,
            temperature=temperature,
            max_tokens=2000
        )
        
        try:
            # Parse JSON response
            response_text = result["response"]
            # Try to extract JSON if wrapped in markdown
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0]
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0]
            
            parsed = json.loads(response_text.strip())
            result["parsed_output"] = parsed
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            result["parse_error"] = str(e)
            result["parsed_output"] = None
            return result
    
    def get_provider_info(self) -> Dict[str, Any]:
        """Get information about the current provider"""
        return {
            "provider": self.provider.__class__.__name__,
            "model": getattr(self.provider, 'model', 'unknown'),
            "has_openai": HAS_OPENAI,
            "has_anthropic": HAS_ANTHROPIC,
            "is_mock": isinstance(self.provider, MockProvider)
        }


# Singleton instance
_llm_service_instance: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    """Get or create the LLM service singleton"""
    global _llm_service_instance
    if _llm_service_instance is None:
        _llm_service_instance = LLMService()
    return _llm_service_instance