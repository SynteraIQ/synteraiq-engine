from langchain.tools import tool
import re
import json
import logging
from app.tools.read_aop_excel import read_aop_excel
from app.utils.validators import sanitize_input

# Configure logging
logger = logging.getLogger(__name__)

@tool
def match_against_aop(input: str) -> str:
    """Match the CapEx request against the Annual Operating Plan (AOP).
    
    Args:
        input: The input string containing the CapEx request
        
    Returns:
        A JSON string with AOP matching results
    """
    logger.info(f"Matching against AOP for input: {input}")
    
    # Sanitize input
    input = sanitize_input(input)
    logger.debug(f"Sanitized input: {input}")
    
    try:
        # Read AOP data
        aop_data = read_aop_excel()
        logger.debug(f"Read {len(aop_data)} projects from AOP")
        
        # Extract project name using regex
        project_match = re.search(r"for\s+([a-zA-Z0-9\s\-]+)(?:\s+in|\s*$)", input, re.IGNORECASE)
        if not project_match:
            logger.warning("Could not extract project name from input")
            return json.dumps({
                "status": "not_found",
                "message": "Could not determine project name.",
                "project": None
            })
        
        project_name = project_match.group(1).strip()
        logger.debug(f"Extracted project name: {project_name}")
        
        # Find matching project in AOP
        for project in aop_data:
            if project_name.lower() in project["Project Name"].lower():
                logger.info(f"Found matching project: {project['Project Name']}")
                return json.dumps({
                    "status": "found",
                    "message": f"Found matching project in AOP: {project['Project Name']}",
                    "project": project
                })
        
        logger.warning(f"No matching project found for: {project_name}")
        return json.dumps({
            "status": "not_found",
            "message": f"No matching project found for: {project_name}",
            "project": None
        })
        
    except Exception as e:
        logger.error(f"Error matching against AOP: {str(e)}")
        return json.dumps({
            "status": "error",
            "message": f"Error matching against AOP: {str(e)}",
            "project": None
        })

match_against_aop_tool = match_against_aop
