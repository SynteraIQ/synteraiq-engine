from langchain_openai import ChatOpenAI
from langchain.agents import create_react_agent, AgentExecutor
from langchain.prompts import ChatPromptTemplate
from app.tools.check_budget import check_budget_tool
from app.tools.validate_fields import validate_fields_tool
from app.tools.match_against_aop import match_against_aop
from typing import Any
from dotenv import load_dotenv
from pydantic import SecretStr
import os
import json
import re

# Load environment variables
load_dotenv()

# Debug: Print API key (first few characters)
api_key = os.getenv("OPENAI_API_KEY")
if api_key:
    print(f"API Key found: {api_key[:8]}...")
else:
    print("No API key found in environment variables!")

def run_capex_agent(input_text: str) -> Any:
    llm = ChatOpenAI(model="gpt-3.5-turbo", api_key=SecretStr(api_key) if api_key else None)
    tools = [
        check_budget_tool,
        validate_fields_tool,
        match_against_aop
    ]
    
    prompt = ChatPromptTemplate.from_template("""You are a CapEx approval assistant. Help validate and process CapEx requests.
    You have access to the following tools:
    {tools}
    
    Use the following format:
    Question: the input question you must answer
    Thought: you should always think about what to do
    Action: the action to take, should be one of [{tool_names}]
    Action Input: the input to the action
    Observation: the result of the action
    ... (this Thought/Action/Action Input/Observation can repeat N times)
    Thought: I now know the final answer
    Final Answer: the final answer to the original input question

    Question: {input}
    {agent_scratchpad}""")
    
    agent = create_react_agent(llm, tools, prompt)
    agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)
    
    try:
        # Run all tools and collect their responses
        validation_result = json.loads(validate_fields_tool(input_text))
        budget_result = json.loads(check_budget_tool(input_text))
        aop_result = json.loads(match_against_aop(input_text))
        
        # Combine all results
        combined_result = {
            "validation": validation_result,
            "budget": budget_result,
            "aop_match": aop_result,
            "overall_status": "approved" if (
                validation_result["status"] == "valid" and
                budget_result["status"] == "approved" and
                aop_result["status"] == "found"
            ) else "requires_review"
        }
        
        return combined_result
    except Exception as e:
        return {
            "error": str(e),
            "status": "error"
        }

def validate_request(input_text: str) -> dict:
    """Validate and extract fields from a CapEx request."""
    errors = []
    
    # Extract amount
    amount_match = re.search(r'\$(\d+(?:,\d+)*(?:\.\d+)?)', input_text)
    if not amount_match:
        errors.append("Invalid amount format")
    else:
        amount = float(amount_match.group(1).replace(',', ''))
        if amount <= 0:
            errors.append("Amount must be positive")
    
    # Extract project name
    project_match = re.search(r"project name:?\s*['\"]([^'\"]+)['\"]|for\s+([^,]+?)(?:\s+in\s+|\s*$)", input_text, re.IGNORECASE)
    if not project_match:
        errors.append("Project name is required")
    else:
        project_name = project_match.group(1) or project_match.group(2)
    
    # Extract department
    department_match = re.search(r"in\s+(?:the\s+)?(\w+)(?:\s+department)?", input_text, re.IGNORECASE)
    if not department_match:
        errors.append("Department is required")
    else:
        department = department_match.group(1).lower()
        valid_departments = ["it", "finance", "hr", "facilities", "operations"]
        if department not in valid_departments:
            errors.append(f"Invalid department: {department}")
    
    if errors:
        raise ValueError("Missing required fields: " + ", ".join(errors))
    
    # Determine approval level
    approval_level = determine_approval_level(amount)
    
    return {
        "project_name": project_name.strip(),
        "department": department,
        "amount": amount,
        "approval_level": approval_level
    }

def determine_approval_level(amount: float) -> str:
    """Determine the required approval level based on amount."""
    if amount <= 10000:
        return "auto"
    elif amount <= 15000:
        return "manager"
    elif amount <= 50000:
        return "executive"
    else:
        return "board"