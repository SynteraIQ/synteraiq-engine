"""
Standard CapEx Workflow Builder.

Provides a clean approval workflow with hierarchical approval levels
based on amount thresholds. No finance hygiene or WBS/IO creation steps.
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime
from decimal import Decimal


class StandardCapExWorkflowBuilder:
    """
    Builder for standard CapEx approval workflows.
    
    Creates clean approval workflows with hierarchical approval levels:
    - GM (≤ 5L)
    - GM + VP (> 5L)  
    - GM + VP + EVP (> 10L)
    - GM + VP + EVP + Dy.CEO (> 15L)
    - GM + VP + EVP + Dy.CEO + CEO (> 20L)
    """
    
    # Standard Thresholds in Lacs (user enters amounts in Lacs)
    VP_THRESHOLD = 5        # 5 Lacs
    EVP_THRESHOLD = 10       # 10 Lacs
    DCEO_THRESHOLD = 15      # 15 Lacs
    CEO_THRESHOLD = 20       # 20 Lacs
    
    @classmethod
    def build_standard_workflow(
        cls,
        account_id: Optional[UUID] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Build a clean standard CapEx approval workflow.
        
        Args:
            account_id: Account ID for customization
            metadata: Additional metadata to include
            
        Returns:
            Complete workflow schema with standard approval steps
        """
        
        workflow_schema = {
            "name": "Standard CapEx Approval Workflow",
            "description": "Clean Capital Expenditure approval workflow with hierarchical approvals",
            "version": "1.0.0",
            "slug": "standard-capex-approval",
            
            # Only approval steps - no hygiene or WBS steps
            "steps": [
                cls._create_gm_approval_step(),
                cls._create_vp_approval_step(),
                cls._create_evp_approval_step(), 
                cls._create_dceo_approval_step(),
                cls._create_ceo_approval_step()
            ],
            
            # Single step group for clean execution
            "step_groups": [
                cls._create_gmr_approval_group()
            ],
            
            # Workflow triggers
            "triggers": [
                {
                    "type": "manual",
                    "name": "Manual Submit", 
                    "description": "User manually submits CapEx proposal"
                },
                {
                    "type": "api",
                    "name": "API Submit",
                    "description": "Proposal submitted via API integration"
                }
            ],
            
            # Input schema
            "inputs_schema": {
                "type": "object",
                "required": ["proposal_id", "amount", "currency"],
                "properties": {
                    "proposal_id": {
                        "type": "string",
                        "format": "uuid",
                        "description": "CapEx proposal ID"
                    },
                    "amount": {
                        "type": "number",
                        "minimum": 0,
                        "description": "Total CapEx amount in Lacs (e.g., 5 for 5 Lacs)"
                    },
                    "currency": {
                        "type": "string",
                        "enum": ["INR"],
                        "default": "INR",
                        "description": "Currency (INR only for GMR)"
                    },
                    "department": {
                        "type": "string",
                        "description": "Requesting department"
                    }
                }
            },
            
            # Output schema
            "outputs_schema": {
                "type": "object",
                "properties": {
                    "approval_status": {
                        "type": "string",
                        "enum": ["approved", "rejected", "pending"],
                        "description": "Final approval status"
                    },
                    "approved_amount": {
                        "type": "number",
                        "description": "Final approved amount in Lacs"
                    },
                    "approval_chain": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "approver": {"type": "string"},
                                "level": {"type": "string"},
                                "decision": {"type": "string"},
                                "timestamp": {"type": "string", "format": "date-time"},
                                "comments": {"type": "string"}
                            }
                        },
                        "description": "Complete approval chain with decisions"
                    }
                }
            },
            
            # Metadata
            "metadata": {
                "category": "finance",
                "subcategory": "capex",
                "organization": "GMR",
                "currency": "INR",
                "clean_workflow": True,  # No hygiene/WBS steps
                "created_by": "gmr_system",
                "created_at": datetime.utcnow().isoformat(),
                "thresholds": {
                    "vp": cls.VP_THRESHOLD,
                    "evp": cls.EVP_THRESHOLD,
                    "dceo": cls.DCEO_THRESHOLD, 
                    "ceo": cls.CEO_THRESHOLD
                },
                **(metadata or {})
            },
            
            "tags": ["gmr", "capex", "approval", "inr", "clean"]
        }
        
        return workflow_schema
    
    @staticmethod
    def _create_gm_approval_step() -> Dict[str, Any]:
        """GM approval step (always required)."""
        return {
            "id": "gm_approval",
            "name": "GM Approval",
            "type": "approval",
            "agent_type": "approval",
            "description": "General Manager approval (always required)",
            "inputs": {
                "level": "GM",
                "role": "General Manager",
                "required": True
            },
            "timeout_seconds": 172800,  # 48 hours
            "retries": 0,
            "metadata": {
                "ui_display": "pending_gm",
                "notification_template": "gm_approval_request",
                "email": "gm@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_vp_approval_step() -> Dict[str, Any]:
        """VP approval step (> 5L)."""
        return {
            "id": "vp_approval", 
            "name": "VP Approval",
            "type": "approval",
            "agent_type": "approval",
            "description": "Vice President approval (amounts > 5L INR)",
            "inputs": {
                "level": "VP",
                "role": "Vice President"
            },
            "timeout_seconds": 259200,  # 72 hours
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "less_than_or_equal",
                            "value": 5
                        }
                    ],
                    "action": "skip",
                    "description": "Skip VP if amount ≤ 5L INR"
                }
            ],
            "metadata": {
                "ui_display": "pending_vp", 
                "threshold": 5,
                "email": "vp@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_evp_approval_step() -> Dict[str, Any]:
        """EVP approval step (> 10L)."""
        return {
            "id": "evp_approval",
            "name": "EVP Approval", 
            "type": "approval",
            "agent_type": "approval",
            "description": "Executive Vice President approval (amounts > 10L INR)",
            "inputs": {
                "level": "EVP",
                "role": "Executive Vice President"
            },
            "timeout_seconds": 345600,  # 96 hours
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "less_than_or_equal", 
                            "value": 10
                        }
                    ],
                    "action": "skip",
                    "description": "Skip EVP if amount ≤ 10L INR"
                }
            ],
            "metadata": {
                "ui_display": "pending_evp",
                "threshold": 10,
                "email": "evp@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_dceo_approval_step() -> Dict[str, Any]:
        """Dy. CEO approval step (> 15L)."""
        return {
            "id": "dceo_approval",
            "name": "Dy. CEO Approval",
            "type": "approval", 
            "agent_type": "approval",
            "description": "Deputy CEO approval (amounts > 15L INR)",
            "inputs": {
                "level": "Dy.CEO",
                "role": "Deputy CEO"
            },
            "timeout_seconds": 432000,  # 120 hours (5 days)
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "less_than_or_equal",
                            "value": 15
                        }
                    ],
                    "action": "skip",
                    "description": "Skip Dy. CEO if amount ≤ 15L INR"
                }
            ],
            "metadata": {
                "ui_display": "pending_dceo",
                "threshold": 15,
                "email": "dceo@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_ceo_approval_step() -> Dict[str, Any]:
        """CEO approval step (> 20L)."""
        return {
            "id": "ceo_approval",
            "name": "CEO Approval",
            "type": "approval",
            "agent_type": "approval", 
            "description": "Chief Executive Officer approval (amounts > 20L INR)",
            "inputs": {
                "level": "CEO",
                "role": "Chief Executive Officer"
            },
            "timeout_seconds": 604800,  # 168 hours (7 days)
            "retries": 0,
            "rules": [
                {
                    "conditions": [
                        {
                            "field": "amount",
                            "operator": "less_than_or_equal",
                            "value": 20
                        }
                    ],
                    "action": "skip", 
                    "description": "Skip CEO if amount ≤ 20L INR"
                }
            ],
            "metadata": {
                "ui_display": "pending_ceo",
                "threshold": 20,
                "email": "ceo@gmrgroup.in"
            }
        }
    
    @staticmethod
    def _create_gmr_approval_group() -> Dict[str, Any]:
        """GMR approval group with hierarchical execution."""
        return {
            "id": "gmr_approvals",
            "name": "GMR Hierarchical Approvals",
            "description": "Sequential approval flow based on GMR hierarchy and INR thresholds",
            "execution_type": "sequential",
            "stop_on_failure": True,  # Stop if any approval is rejected
            "steps": [
                {"ref": "gm_approval"},
                {"ref": "vp_approval"}, 
                {"ref": "evp_approval"},
                {"ref": "dceo_approval"},
                {"ref": "ceo_approval"}
            ],
            "metadata": {
                "phase": "gmr_approval",
                "organization": "GMR",
                "clean_flow": True
            }
        }


def get_gmr_capex_workflow(
    account_id: Optional[UUID] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Convenience function to get the clean GMR CapEx workflow.
    
    Args:
        account_id: Account ID for customization
        **kwargs: Additional parameters
        
    Returns:
        Clean GMR workflow schema with only approval steps
    """
    return GMRCapExWorkflowBuilder.build_gmr_workflow(
        account_id=account_id,
        **kwargs
    )


# Example usage
if __name__ == "__main__":
    import json
    
    # Generate clean GMR workflow
    workflow_schema = get_gmr_capex_workflow()
    
    print("✅ Clean GMR CapEx workflow generated!")
    print(f"Workflow: {workflow_schema['name']}")
    print(f"Version: {workflow_schema['version']}")
    print(f"Steps: {len(workflow_schema['steps'])}")
    print(f"No Finance Hygiene or WBS/IO steps!")
    
    # Pretty print the schema
    print("\nGenerated Schema:")
    print(json.dumps(workflow_schema, indent=2, default=str))