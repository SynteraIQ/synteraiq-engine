"""
Production environment seed data.

Contains ONLY essential system data required for production operation.
No test accounts or demo data should be included here.
"""

from typing import Dict, List, Any

from core_platform.entities.core import RoleScope
from ..base.base_seeder import BaseSeeder


class ProductionSeeder(BaseSeeder):
    """Seeder for production environment with minimal essential data only."""
    
    def get_environment_name(self) -> str:
        return "production"
    
    def get_system_roles(self) -> Dict[str, Dict[str, Any]]:
        """Essential system roles for production."""
        return {
            "super_admin": {
                "name": "Super Administrator",
                "description": "Platform-wide administrator with full access",
                "permissions": ["*"]
            },
            "account_owner": {
                "name": "Account Owner",
                "description": "Full control over an account",
                "permissions": ["account:*", "workspace:*", "user:*", "role:*", "capex:*", "workflow:*"]
            },
            "account_admin": {
                "name": "Account Administrator", 
                "description": "Manage account settings and users",
                "permissions": ["account:read", "account:update", "user:*", "role:read", "workspace:*"]
            },
            "workspace_admin": {
                "name": "Workspace Administrator",
                "description": "Manage workspace settings and projects",
                "permissions": ["workspace:*", "project:*", "capex:*"]
            },
            "capex_manager": {
                "name": "CapEx Manager",
                "description": "Manage capital expenditure requests",
                "permissions": ["capex:*", "workflow:execute", "project:read"]
            },
            "capex_approver": {
                "name": "CapEx Approver",
                "description": "Approve capital expenditure requests",
                "permissions": ["capex:read", "capex:approve", "workflow:execute"]
            },
            "finance_analyst": {
                "name": "Finance Analyst",
                "description": "View and analyze financial data",
                "permissions": ["capex:read", "project:read", "account:read", "workspace:read"]
            },
            "user": {
                "name": "User",
                "description": "Standard user with basic permissions",
                "permissions": ["account:read", "workspace:read", "project:read", "capex:create", "capex:read"]
            },
            "viewer": {
                "name": "Viewer",
                "description": "Read-only access to assigned resources",
                "permissions": ["account:read", "workspace:read", "project:read", "capex:read"]
            }
        }
    
    def get_accounts(self) -> List[Dict[str, Any]]:
        """No default accounts in production - accounts are created via signup."""
        return []
    
    def get_users(self) -> List[Dict[str, Any]]:
        """Only platform super admin in production."""
        import os
        
        # Get admin credentials from environment variables
        admin_email = os.getenv('PLATFORM_ADMIN_EMAIL', 'admin@synteraiq.com')
        admin_password = os.getenv('PLATFORM_ADMIN_PASSWORD')
        
        if not admin_password:
            raise ValueError(
                "PLATFORM_ADMIN_PASSWORD environment variable must be set for production seeding"
            )
        
        return [
            {
                "email": admin_email,
                "username": "platform_admin",
                "display_name": "Platform Administrator",
                "password": admin_password,
                "email_verified": True,
                "meta_data": {
                    "role": "platform_admin",
                    "system_user": True
                }
            }
        ]
    
    def get_workspaces(self) -> List[Dict[str, Any]]:
        """No default workspaces in production."""
        return []
    
    def get_user_role_assignments(self) -> List[Dict[str, Any]]:
        """Only platform admin role assignment."""
        return [
            {
                "user_ref": "platform_admin",
                "role_ref": "super_admin",
                "scope": RoleScope.GLOBAL
            }
        ]