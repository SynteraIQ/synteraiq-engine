"""
Assistant Registry

Manages registration and initialization of all assistants
"""

from assistants.core import get_engine, AssistantType
from assistants.finance.capex import CapExAssistant
from assistants.finance.opex import OpExAssistant
import logging

logger = logging.getLogger(__name__)


def initialize_assistants():
    """Initialize and register all available assistants"""
    engine = get_engine()
    
    try:
        # Register CapEx Assistant
        capex_assistant = CapExAssistant()
        engine.register_assistant(capex_assistant)
        
        # Register OpEx Assistant
        opex_assistant = OpExAssistant()
        engine.register_assistant(opex_assistant)
        
        logger.info(f"Successfully initialized {len(engine._assistants)} assistants")
        
    except Exception as e:
        logger.error(f"Failed to initialize assistants: {e}")
        raise


def get_assistant_by_type(assistant_type: str):
    """Get assistant by type string"""
    engine = get_engine()
    return engine.get_assistant(assistant_type)


def list_available_assistants():
    """List all available assistants"""
    engine = get_engine()
    return engine.list_assistants()


# Initialize assistants on import
initialize_assistants()