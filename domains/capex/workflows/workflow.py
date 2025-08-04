
import asyncio
import logging
from typing import Dict, Any, Tuple, List

from agents.proposal_number import extract_proposal_number

logger = logging.getLogger(__name__)


# Legacy wrapper functions for agents
def extract_cost_details(context: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str], str, float, List[Dict[str, str]]]:
    """Legacy wrapper for cost estimation."""
    try:
        # Simple cost extraction from context
        text = context.get("user_context_text", "") if isinstance(context, dict) else str(context)
        
        # Look for cost patterns in text
        import re
        cost_patterns = [
            r'\$\s*([\d,]+(?:\.\d{2})?)',  # $50,000
            r'([\d,]+)\s*(?:dollars?|USD)',  # 50000 dollars
            r'([\d,]+)\s*[kK]',  # 100k
            r'([\d.]+)\s*[mM](?:illion)?',  # 2M or 2.5 million
        ]
        
        estimated_cost = "50000"  # Default
        confidence = 0.3
        explanation = "Default cost estimate"
        
        for pattern in cost_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                amount_str = matches[0]
                try:
                    if 'k' in text.lower():
                        cost_value = float(amount_str.replace(',', '')) * 1000
                    elif 'm' in text.lower():
                        cost_value = float(amount_str.replace(',', '')) * 1000000
                    else:
                        cost_value = float(amount_str.replace(',', ''))
                    
                    estimated_cost = str(int(cost_value))
                    confidence = 0.8
                    explanation = f"Extracted cost from text: {amount_str}"
                    break
                except ValueError:
                    continue
        
        return (
            {"estimated_cost": estimated_cost},
            ["context_analysis"],
            explanation,
            confidence,
            [{"source": "text_analysis", "text": f"Cost: {estimated_cost}"}]
        )
    except Exception as e:
        logger.error(f"Cost extraction error: {e}")
        return (
            {"estimated_cost": "50000"},
            [],
            "Error in cost extraction, using default",
            0.2,
            []
        )


def estimate_roi(cost_details: Dict[str, Any], context: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str], str, float, List[Dict[str, str]]]:
    """Legacy wrapper for ROI estimation."""
    try:
        # Simple ROI calculation based on cost and context
        cost = float(cost_details.get("estimated_cost", "50000").replace(",", ""))
        
        # Default ROI based on cost ranges
        if cost < 10000:
            roi_percentage = "35"
        elif cost < 50000:
            roi_percentage = "25"
        elif cost < 200000:
            roi_percentage = "20"
        else:
            roi_percentage = "15"
        
        explanation = f"Estimated ROI based on cost tier: ${cost:,.0f}"
        confidence = 0.6
        
        # Look for ROI keywords in context to adjust
        text = context.get("user_context_text", "") if isinstance(context, dict) else str(context)
        roi_keywords = ["efficiency", "automation", "save", "reduce costs", "productivity"]
        
        if any(keyword in text.lower() for keyword in roi_keywords):
            roi_percentage = str(int(roi_percentage) + 5)
            confidence = 0.7
            explanation += " (boosted for efficiency benefits)"
        
        return (
            {"roi_percentage": roi_percentage},
            ["cost_analysis", "benefit_assessment"],
            explanation,
            confidence,
            [{"source": "calculation", "text": f"ROI: {roi_percentage}%"}]
        )
    except Exception as e:
        logger.error(f"ROI estimation error: {e}")
        return (
            {"roi_percentage": "20"},
            [],
            "Error in ROI estimation, using default",
            0.3,
            []
        )


def generate_description(context: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str], str, float, List[Dict[str, str]]]:
    """Legacy wrapper for description generation."""
    try:
        text = context.get("user_context_text", "") if isinstance(context, dict) else str(context)
        
        if len(text) > 50:
            # Use first part of the context as description
            description = text[:500].strip()
            if len(text) > 500:
                description += "..."
            confidence = 0.8
            explanation = "Generated description from user context"
        else:
            description = "Capital expenditure project requiring detailed analysis and approval"
            confidence = 0.4
            explanation = "Generated default description"
        
        return (
            {"description": description},
            ["context_analysis"],
            explanation,
            confidence,
            [{"source": "user_input", "text": description[:100] + "..."}]
        )
    except Exception as e:
        logger.error(f"Description generation error: {e}")
        return (
            {"description": "CapEx project description"},
            [],
            "Error in description generation",
            0.2,
            []
        )


def generate_justification(context: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str], str, float, List[Dict[str, str]]]:
    """Legacy wrapper for justification generation."""
    try:
        text = context.get("user_context_text", "") if isinstance(context, dict) else str(context)
        
        # Generate business justification based on context keywords
        justification_parts = []
        
        if any(word in text.lower() for word in ["efficiency", "improve", "optimize"]):
            justification_parts.append("This investment will improve operational efficiency")
        
        if any(word in text.lower() for word in ["technology", "software", "system", "upgrade"]):
            justification_parts.append("Technology upgrade is necessary to maintain competitive advantage")
        
        if any(word in text.lower() for word in ["compliance", "regulation", "requirement"]):
            justification_parts.append("Required for regulatory compliance and risk management")
        
        if any(word in text.lower() for word in ["growth", "expansion", "scale"]):
            justification_parts.append("Essential for supporting business growth and expansion plans")
        
        if not justification_parts:
            justification_parts.append("Strategic investment to enhance business capabilities")
        
        justification = ". ".join(justification_parts) + ". The expected benefits outweigh the costs and align with our strategic objectives."
        
        confidence = min(0.9, 0.5 + len(justification_parts) * 0.1)
        
        return (
            {"justification": justification},
            ["context_analysis", "benefit_assessment"],
            f"Generated justification with {len(justification_parts)} key points",
            confidence,
            [{"source": "analysis", "text": justification[:100] + "..."}]
        )
    except Exception as e:
        logger.error(f"Justification generation error: {e}")
        return (
            {"justification": "This capital expenditure is strategically important for business operations"},
            [],
            "Error in justification generation",
            0.3,
            []
        )

async def run_workflow(context):
    proposal, prop_prov, prop_exp, prop_conf, prop_snip = extract_proposal_number(context)
    yield {"step": "proposal_number", "data": proposal, "explanation": prop_exp, "confidence": prop_conf, "snippets": prop_snip}
    await asyncio.sleep(0.3)

    cost_details, cost_prov, cost_exp, cost_conf, cost_snip = extract_cost_details(context)
    yield {"step": "cost_details", "data": cost_details, "explanation": cost_exp, "confidence": cost_conf, "snippets": cost_snip}
    await asyncio.sleep(0.3)

    roi, roi_prov, roi_exp, roi_conf, roi_snip = estimate_roi(cost_details, context)
    yield {"step": "roi_estimate", "data": roi, "explanation": roi_exp, "confidence": roi_conf, "snippets": roi_snip}
    await asyncio.sleep(0.3)

    description, desc_prov, desc_exp, desc_conf, desc_snip = generate_description(context)
    yield {"step": "description", "data": description, "explanation": desc_exp, "confidence": desc_conf, "snippets": desc_snip}
    await asyncio.sleep(0.3)

    justification, just_prov, just_exp, just_conf, just_snip = generate_justification(context)
    yield {"step": "justification", "data": justification, "explanation": just_exp, "confidence": just_conf, "snippets": just_snip}
    await asyncio.sleep(0.3)

    provenance = {
        "proposal_number": prop_prov,
        "cost_details": cost_prov,
        "roi_estimate": roi_prov,
        "description": desc_prov,
        "justification": just_prov
    }
    confidence = {
        "proposal_number": prop_conf,
        "cost_details": cost_conf,
        "roi_estimate": roi_conf,
        "description": desc_conf,
        "justification": just_conf
    }
    snippets = {
        "proposal_number": prop_snip,
        "cost_details": cost_snip,
        "roi_estimate": roi_snip,
        "description": desc_snip,
        "justification": just_snip
    }
    summary = (
        f"Proposal {proposal['proposal_number']} with estimated cost {cost_details['estimated_cost']} "
        f"and ROI {roi['roi_percentage']}. Project: {description['description']}. "
        "Justification generated based on all provided documents."
    )

    yield {"step": "summary", "data": summary, "provenance": provenance, "confidence": confidence, "snippets": snippets}
