import logging
from typing import Optional
from langchain_community.chat_models import ChatOpenAI
from langchain.prompts import PromptTemplate
from langchain.chains import LLMChain

DEFAULT_PROMPT_PATH = "assistants/capex/prompts/autofill_prompt.txt"
DEFAULT_MODEL = "gpt-4o"

def get_autofill_chain(
    temperature: float = 0.3,
    model: str = DEFAULT_MODEL,
    prompt_path: Optional[str] = None,
    prompt_string: Optional[str] = None,
) -> LLMChain:
    """
    Returns an LLMChain for CapEx proposal autofill.
    Args:
        temperature (float): LLM temperature.
        model (str): Model name for ChatOpenAI.
        prompt_path (str, optional): Path to prompt file. Used if prompt_string is not provided.
        prompt_string (str, optional): Prompt template as a string. If provided, overrides prompt_path.
    Returns:
        LLMChain: Configured chain for autofill.
    """
    if prompt_string is not None:
        prompt_content = prompt_string
        logging.info("Using provided prompt string for autofill chain.")
    else:
        path = prompt_path or DEFAULT_PROMPT_PATH
        try:
            with open(path, "r") as f:
                prompt_content = f.read()
            logging.info(f"Loaded prompt from {path}")
        except FileNotFoundError:
            logging.error(f"Prompt file not found: {path}")
            raise
        except Exception as e:
            logging.error(f"Error loading prompt file: {e}")
            raise

    prompt_template = PromptTemplate.from_template(prompt_content)
    llm = ChatOpenAI(model=model, temperature=temperature)
    return LLMChain(llm=llm, prompt=prompt_template)