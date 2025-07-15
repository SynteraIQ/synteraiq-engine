# app/tools/check_budget.py
from langchain.tools import tool
import re
import json
import logging
from app.utils.validators import validate_currency, sanitize_input
from decimal import Decimal

# Configure logging
logger = logging.getLogger(__name__)

@tool
def check_budget_tool(input: str) -> str:
    """Check if the requested amount is within budget constraints.
    
    Args:
        input: The input string containing the amount to check
        
    Returns:
        A JSON string with budget validation results
    """
    logger.info(f"Checking budget for input: {input}")
    
    # Sanitize input
    input = sanitize_input(input)
    logger.debug(f"Sanitized input: {input}")
    
    # Extract amount using regex (allow negative numbers)
    match = re.search(r"-?\$?(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)", input)
    if not match:
        logger.warning("Could not determine budget amount")
        return json.dumps({
            "status": "error",
            "message": "Could not determine budget amount.",
            "amount": None,
            "approval_level": None,
            "errors": ["No amount found in input"]
        })
    
    amount_str = match.group(0)  # Use the full match to preserve negative sign
    logger.debug(f"Extracted amount: {amount_str}")
    
    # Validate currency
    amount, error = validate_currency(amount_str)
    if error:
        logger.warning(f"Currency validation failed: {error}")
        return json.dumps({
            "status": "error",
            "message": error,
            "amount": None,
            "approval_level": None,
            "errors": [error]
        })
    
    # Format amount as string with two decimals
    formatted_amount = str(amount.quantize(Decimal('0.01')))
    
    # Check approval levels
    if amount < 0:
        result = {
            "status": "error",
            "message": "Negative amounts are not allowed.",
            "amount": formatted_amount,
            "approval_level": None,
            "errors": ["Negative amounts are not allowed"]
        }
        logger.warning(f"Negative amount {amount} is not allowed")
    elif amount > 15000:
        result = {
            "status": "requires_approval",
            "message": "Exceeds $15,000 — requires executive approval.",
            "amount": formatted_amount,
            "approval_level": "executive",
            "errors": []
        }
        logger.info(f"Amount {amount} requires executive approval")
    elif amount > 10000:
        result = {
            "status": "requires_approval",
            "message": "Exceeds $10,000 — requires manager approval.",
            "amount": formatted_amount,
            "approval_level": "manager",
            "errors": []
        }
        logger.info(f"Amount {amount} requires manager approval")
    else:
        result = {
            "status": "approved",
            "message": "Within auto-approval limits.",
            "amount": formatted_amount,
            "approval_level": "auto",
            "errors": []
        }
        logger.info(f"Amount {amount} is auto-approved")
    
    logger.debug(f"Budget check result: {result}")
    return json.dumps(result)
