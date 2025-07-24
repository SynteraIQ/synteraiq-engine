import logging
from typing import Optional
from langchain.chat_models import ChatOpenAI
from langchain.prompts import PromptTemplate
from langchain.chains import LLMChain

logger = logging.getLogger(__name__)

def get_summarization_chain(
    temperature: float = 0.2,
    model: str = "gpt-4o-mini",
) -> LLMChain:
    """
    Returns an LLMChain for summarizing CapEx request content.
    
    Args:
        temperature (float): LLM temperature (default: 0.2).
        model (str): Model name for ChatOpenAI (default: gpt-4o-mini).
        
    Returns:
        LLMChain: Configured chain for summarization.
    """
    
    prompt_template = PromptTemplate.from_template(
        "Summarize the following CapEx request content to retain only the most important details (project type, cost info, business purpose). Keep the summary concise (max ~2000 words) and focused on key information needed for autofill processing.\n\nRaw Text: {raw_text}\n\nSummary:"
    )
    
    llm = ChatOpenAI(model=model, temperature=temperature)
    chain = LLMChain(llm=llm, prompt=prompt_template)
    
    logger.info(f"Created summarization chain with model: {model}, temperature: {temperature}")
    return chain 