# app/tools/validate_fields.py
from langchain.tools import tool
import re
import json
import logging
from decimal import Decimal
from app.utils.validators import (
    validate_currency,
    validate_department,
    validate_project_name,
    sanitize_input
)

# Configure logging
logger = logging.getLogger(__name__)

@tool
def validate_fields_tool(input: str) -> str:
    """Validate the fields in a CapEx request.
    
    Args:
        input: The input string containing the CapEx request
        
    Returns:
        A JSON string with validation results
    """
    logger.info(f"Validating fields for input: {input}")
    
    # Sanitize input
    input = sanitize_input(input)
    logger.debug(f"Sanitized input: '{input}'")
    
    # Log the original input for comparison
    logger.debug(f"Original input: '{input}'")
    
    # Extract amount using improved regex - handles more formats
    amount_patterns = [
        r"\$?(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?)",  # $50,000 or 50000
        r"(\d+)\s*(?:k|K)",  # 50K or 50k
        r"(\d+)\s*(?:thousand)",  # 50 thousand
        r"(\d+)\s*(?:million)",  # 1 million
    ]
    amount = None
    for pattern in amount_patterns:
        amount_match = re.search(pattern, input, re.IGNORECASE)
        if amount_match:
            amount_str = amount_match.group(1)
            # Handle K/thousand format
            if re.search(r"k|thousand", input, re.IGNORECASE):
                amount_str = str(int(amount_str) * 1000)
            # Handle million format
            elif re.search(r"million", input, re.IGNORECASE):
                amount_str = str(int(amount_str) * 1000000)
            amount = amount_str
            break
    logger.debug(f"Extracted amount: {amount}")
    
    # Extract department using improved regex - more flexible patterns
    dept_patterns = [
        r"Department:\s*([a-zA-Z\s]+)",
        r"in\s+([a-zA-Z\s]+)(?:\s+department)?",
        r"([a-zA-Z\s]+)\s+department",
        r"for\s+[^,]*,\s*([a-zA-Z\s]+)",
        r"([a-zA-Z\s]+)\s+upgrade",  # IT upgrade
        r"([a-zA-Z\s]+)\s+infrastructure",  # IT infrastructure
        r"([a-zA-Z\s]+)\s+equipment",  # Manufacturing equipment
        r"([a-zA-Z\s]+)\s+renovation",  # Office renovation
    ]
    department = None
    for pattern in dept_patterns:
        dept_match = re.search(pattern, input, re.IGNORECASE)
        if dept_match:
            department = dept_match.group(1).strip()
            # Clean up common words that aren't departments
            department = re.sub(r'\b(upgrade|infrastructure|equipment|renovation|request|project)\b', '', department, flags=re.IGNORECASE).strip()
            if department:  # Only use if something remains after cleaning
                break
    logger.debug(f"Extracted department: {department}")
    
    # Extract project name using improved regex - more flexible patterns
    project_patterns = [
        r"Project name:\s*([a-zA-Z0-9\s\-]+)",
        r"for\s+([a-zA-Z0-9\s\-]+)(?:\s+in|\s*$)",
        r"([a-zA-Z0-9\s\-]+)\s+upgrade",
        r"([a-zA-Z0-9\s\-]+)\s+request",
        r"([a-zA-Z0-9\s\-]+)\s+infrastructure",
        r"([a-zA-Z0-9\s\-]+)\s+equipment",
        r"([a-zA-Z0-9\s\-]+)\s+renovation",
        # More specific patterns for common request types
        r"(IT\s+Upgrade\s+\d{4})",  # IT Upgrade 2024
        r"(Manufacturing\s+Upgrade)",
        r"(Office\s+Renovation\s+\d{4})",
        # Additional patterns to catch more variations
        r"Project name:\s*([^,]+)",  # Everything after "Project name:" until comma
        r"name:\s*([^,]+)",  # Everything after "name:" until comma
        r"([A-Z]{2}\s+Upgrade\s+\d{4})",  # Any 2-letter code + Upgrade + year
        r"([A-Za-z]+\s+Upgrade\s+\d{4})",  # Any word + Upgrade + year
    ]
    project_name = None
    for i, pattern in enumerate(project_patterns):
        project_match = re.search(pattern, input, re.IGNORECASE)
        if project_match:
            project_name = project_match.group(1).strip()
            logger.debug(f"Project name matched with pattern {i}: '{project_name}'")
            break
    logger.debug(f"Final extracted project name: '{project_name}'")
    
    # Validate fields
    amount_result, amount_error = validate_currency(amount) if amount else (None, "Amount not found")
    if amount_error:
        logger.warning(f"Amount validation failed: {amount_error}")
    
    dept_result, dept_error = validate_department(department) if department else (None, "Department not found")
    if dept_error:
        logger.warning(f"Department validation failed: {dept_error}")
    
    project_result, project_error = validate_project_name(project_name) if project_name else (None, "Project name not found")
    if project_error:
        logger.warning(f"Project name validation failed: {project_error}")
    
    # Collect errors
    errors = []
    if amount_error:
        errors.append(amount_error)
    if dept_error:
        errors.append(dept_error)
    if project_error:
        errors.append(project_error)
    
    # Determine overall status
    status = "valid" if not errors else "invalid"
    logger.info(f"Validation status: {status}")
    if errors:
        logger.warning(f"Validation errors: {errors}")
    
    # Format amount with 2 decimal places if present
    formatted_amount = str(amount_result.quantize(Decimal('0.01'))) if amount_result else None
    
    result = {
        "status": status,
        "fields": {
            "amount": formatted_amount,
            "department": dept_result,
            "project_name": project_result
        },
        "errors": errors
    }
    
    logger.debug(f"Validation result: {result}")
    return json.dumps(result)

validate_fields_tool = validate_fields_tool