"""
LLM Configuration Management
"""

import os
from dataclasses import dataclass
from typing import Dict, Any, Optional
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
env_path = Path(__file__).parent.parent / ".env"
if env_path.exists():
    load_dotenv(env_path)


@dataclass
class ModelConfig:
    """Model configuration for routing and pricing"""
    provider: str = "claude"
    api_key: Optional[str] = None
    models: Dict[str, str] = None
    pricing: Dict[str, Dict[str, float]] = None
    
    def __init__(self):
        self.provider = os.getenv("LLM_PROVIDER", "claude")
        self.api_key = os.getenv("CLAUDE_API_KEY") or os.getenv("ANTHROPIC_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.models = {}
        self.pricing = {}


def get_llm_config(
    provider: Optional[str] = None,
    model_size: Optional[str] = None
) -> Dict[str, Any]:
    """
    Get LLM configuration from environment or defaults
    
    Args:
        provider: Override provider (claude/openai)
        model_size: Override model size (small/medium/large)
        
    Returns:
        Configuration dictionary
    """
    # Determine provider
    if not provider:
        # Check environment for preference
        provider = os.getenv("LLM_PROVIDER", "claude")
    
    # Get API key
    api_key = None
    if provider == "claude":
        api_key = os.getenv("CLAUDE_API_KEY", os.getenv("ANTHROPIC_API_KEY"))
    elif provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
    
    # Base configuration
    config = {
        "provider": provider,
        "api_key": api_key,
    }
    
    # Provider-specific configuration
    if provider == "claude":
        config["claude_config"] = {
            "default_model": os.getenv("CLAUDE_MODEL", "claude-3-sonnet-20240229"),
            "requests_per_minute": int(os.getenv("CLAUDE_RPM", "50")),
        }
    elif provider == "openai":
        config["openai_config"] = {
            "default_model": os.getenv("OPENAI_MODEL", "gpt-4-turbo-preview"),
            "embedding_model": os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
            "requests_per_minute": int(os.getenv("OPENAI_RPM", "60")),
        }
    
    return config


# Default configurations for different use cases
CONFIGS = {
    "production": {
        "provider": "claude",
        "claude_config": {
            "default_model": "claude-3-sonnet-20240229",  # Balanced
            "requests_per_minute": 50,
        },
        "openai_config": {
            "default_model": "gpt-4-turbo-preview",
            "embedding_model": "text-embedding-3-small",
            "requests_per_minute": 60,
        }
    },
    "development": {
        "provider": "claude",
        "claude_config": {
            "default_model": "claude-3-haiku-20240307",  # Cheap for testing
            "requests_per_minute": 100,
        },
        "openai_config": {
            "default_model": "gpt-3.5-turbo",  # Cheap for testing
            "embedding_model": "text-embedding-3-small",
            "requests_per_minute": 100,
        }
    },
    "quality": {
        "provider": "claude",
        "claude_config": {
            "default_model": "claude-3-opus-20240229",  # Best quality
            "requests_per_minute": 20,
        },
        "openai_config": {
            "default_model": "gpt-4-turbo-preview",  # Best quality
            "requests_per_minute": 30,
        }
    }
}


def get_config_preset(preset: str = "production") -> Dict[str, Any]:
    """
    Get configuration preset
    
    Args:
        preset: Preset name (production/development/quality)
        
    Returns:
        Configuration dictionary
    """
    base_config = CONFIGS.get(preset, CONFIGS["production"]).copy()
    
    # Add API keys from environment
    provider = base_config["provider"]
    if provider == "claude":
        base_config["api_key"] = os.getenv("CLAUDE_API_KEY", os.getenv("ANTHROPIC_API_KEY"))
    elif provider == "openai":
        base_config["api_key"] = os.getenv("OPENAI_API_KEY")
    
    return base_config


# Model selection helpers
MODEL_RECOMMENDATIONS = {
    "extraction": {
        "claude": "claude-3-haiku-20240307",
        "openai": "gpt-3.5-turbo",
    },
    "generation": {
        "claude": "claude-3-sonnet-20240229",
        "openai": "gpt-4-turbo-preview",
    },
    "analysis": {
        "claude": "claude-3-opus-20240229",
        "openai": "gpt-4-turbo-preview",
    },
    "chat": {
        "claude": "claude-3-sonnet-20240229",
        "openai": "gpt-4-turbo-preview",
    }
}


def get_model_for_task(task: str, provider: str = "claude") -> str:
    """
    Get recommended model for a specific task
    
    Args:
        task: Task type (extraction/generation/analysis/chat)
        provider: Provider name
        
    Returns:
        Model name
    """
    return MODEL_RECOMMENDATIONS.get(task, {}).get(
        provider,
        "claude-3-sonnet-20240229" if provider == "claude" else "gpt-4-turbo-preview"
    )