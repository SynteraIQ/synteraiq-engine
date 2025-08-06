"""
Staging environment seed data.

Contains realistic test data that mirrors production scenarios.
"""

from typing import Dict, List, Any

from core_platform.entities.core import (
    AccountType, RoleScope, WorkspaceType
)
from ..base.base_seeder import BaseSeeder


class StagingSeeder(BaseSeeder):
    """Seeder for staging environment with production-like test data."""
    
    def get_environment_name(self) -> str:
        return "staging"
    
    def get_system_roles(self) -> Dict[str, Dict[str, Any]]:
        """Production-ready roles for staging."""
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
            "user": {
                "name": "User",
                "description": "Standard user with basic permissions",
                "permissions": ["account:read", "workspace:read", "project:read", "capex:create", "capex:read"]
            }
        }
    
    def get_accounts(self) -> List[Dict[str, Any]]:
        """Realistic test accounts for staging."""
        return [
            {
                "name": "Demo Enterprise Corp",
                "slug": "demo-enterprise",
                "display_name": "Demo Enterprise",
                "type": AccountType.ENTERPRISE,
                "country": "USA",
                "currency": "USD",
                "timezone": "America/New_York",
                "subscription_tier": "enterprise",
                "primary_email": "admin@demo-enterprise.com",
                "primary_phone": "+1-555-1000",
                "tax_id": "98-7654321",
                "industry": "Technology",
                "company_size": "1000-5000",
                "max_workspaces": 20,
                "max_users": 500,
                "settings": {
                    "fiscal_year_start": "01-01",
                    "approval_thresholds": {
                        "small": 25000,
                        "medium": 100000,
                        "large": 500000
                    }
                }
            },
            {
                "name": "Test Business Inc",
                "slug": "test-business",
                "display_name": "Test Business",
                "type": AccountType.BUSINESS,
                "country": "USA",
                "currency": "USD",
                "timezone": "America/Chicago",
                "subscription_tier": "professional",
                "primary_email": "admin@test-business.com",
                "industry": "Services",
                "company_size": "50-200",
                "max_workspaces": 5,
                "max_users": 100,
                "settings": {
                    "fiscal_year_start": "07-01",
                    "approval_thresholds": {
                        "small": 5000,
                        "medium": 25000,
                        "large": 50000
                    }
                }
            }
        ]
    
    def get_users(self) -> List[Dict[str, Any]]:
        """Realistic test users for staging."""
        return [
            # Platform admin
            {
                "email": "staging.admin@synteraiq.com",
                "username": "staging_admin",
                "display_name": "Staging Admin",
                "password": "StagingAdmin@2024",
                "email_verified": True,
                "meta_data": {"role": "platform_admin", "environment": "staging"}
            },
            
            # Demo Enterprise users
            {
                "email": "ceo@demo-enterprise.com",
                "username": "demo_ceo",
                "display_name": "Demo CEO",
                "password": "DemoPass@2024",
                "email_verified": True,
                "meta_data": {"department": "Executive", "title": "CEO"}
            },
            {
                "email": "cfo@demo-enterprise.com",
                "username": "demo_cfo",
                "display_name": "Demo CFO",
                "password": "DemoPass@2024",
                "email_verified": True,
                "meta_data": {"department": "Finance", "title": "CFO"}
            },
            {
                "email": "finance.manager@demo-enterprise.com",
                "username": "demo_finance_mgr",
                "display_name": "Finance Manager",
                "password": "DemoPass@2024",
                "email_verified": True,
                "meta_data": {"department": "Finance", "title": "Finance Manager"}
            },
            {
                "email": "it.manager@demo-enterprise.com",
                "username": "demo_it_mgr",
                "display_name": "IT Manager",
                "password": "DemoPass@2024",
                "email_verified": True,
                "meta_data": {"department": "IT", "title": "IT Manager"}
            },
            
            # Test Business users
            {
                "email": "owner@test-business.com",
                "username": "test_owner",
                "display_name": "Business Owner",
                "password": "TestPass@2024",
                "email_verified": True,
                "meta_data": {"title": "Owner"}
            },
            {
                "email": "manager@test-business.com",
                "username": "test_manager",
                "display_name": "Operations Manager",
                "password": "TestPass@2024",
                "email_verified": True,
                "meta_data": {"title": "Operations Manager"}
            }
        ]
    
    def get_workspaces(self) -> List[Dict[str, Any]]:
        """Realistic workspaces for staging."""
        return [
            # Demo Enterprise workspaces
            {
                "account_ref": "demo-enterprise",
                "name": "Corporate Finance",
                "slug": "corporate-finance",
                "type": WorkspaceType.DEPARTMENT,
                "description": "Corporate finance department",
                "settings": {
                    "budget_code": "CORP-FIN",
                    "cost_center": "1000"
                }
            },
            {
                "account_ref": "demo-enterprise",
                "name": "Information Technology",
                "slug": "it-department",
                "type": WorkspaceType.DEPARTMENT,
                "description": "IT department",
                "settings": {
                    "budget_code": "IT-DEPT",
                    "cost_center": "2000"
                }
            },
            {
                "account_ref": "demo-enterprise",
                "name": "Operations",
                "slug": "operations",
                "type": WorkspaceType.DEPARTMENT,
                "description": "Operations department",
                "settings": {
                    "budget_code": "OPS",
                    "cost_center": "3000"
                }
            },
            {
                "account_ref": "demo-enterprise",
                "name": "Digital Transformation",
                "slug": "digital-transformation",
                "type": WorkspaceType.PROJECT,
                "description": "Digital transformation initiative",
                "settings": {
                    "project_code": "DT-2024",
                    "budget_limit": 2000000,
                    "project_manager": "demo_it_mgr"
                }
            },
            
            # Test Business workspaces
            {
                "account_ref": "test-business",
                "name": "Main Operations",
                "slug": "main-ops",
                "type": WorkspaceType.DEFAULT,
                "description": "Main operational workspace",
                "settings": {
                    "budget_code": "MAIN"
                }
            },
            {
                "account_ref": "test-business",
                "name": "Expansion Project",
                "slug": "expansion",
                "type": WorkspaceType.PROJECT,
                "description": "Business expansion project",
                "settings": {
                    "project_code": "EXP-2024",
                    "budget_limit": 100000
                }
            }
        ]
    
    def get_user_role_assignments(self) -> List[Dict[str, Any]]:
        """Realistic role assignments for staging."""
        return [
            # Platform admin
            {
                "user_ref": "staging_admin",
                "role_ref": "super_admin",
                "scope": RoleScope.GLOBAL
            },
            
            # Demo Enterprise assignments
            {
                "user_ref": "demo_ceo",
                "role_ref": "account_owner",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "demo-enterprise"
            },
            {
                "user_ref": "demo_cfo",
                "role_ref": "account_admin",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "demo-enterprise"
            },
            {
                "user_ref": "demo_cfo",
                "role_ref": "capex_approver",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "demo-enterprise"
            },
            {
                "user_ref": "demo_finance_mgr",
                "role_ref": "workspace_admin",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "demo-enterprise",
                "workspace_ref": "corporate-finance"
            },
            {
                "user_ref": "demo_finance_mgr",
                "role_ref": "capex_manager",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "demo-enterprise"
            },
            {
                "user_ref": "demo_it_mgr",
                "role_ref": "workspace_admin",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "demo-enterprise",
                "workspace_ref": "it-department"
            },
            {
                "user_ref": "demo_it_mgr",
                "role_ref": "workspace_admin",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "demo-enterprise",
                "workspace_ref": "digital-transformation"
            },
            
            # Test Business assignments
            {
                "user_ref": "test_owner",
                "role_ref": "account_owner",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "test-business"
            },
            {
                "user_ref": "test_manager",
                "role_ref": "workspace_admin",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "test-business",
                "workspace_ref": "main-ops"
            },
            {
                "user_ref": "test_manager",
                "role_ref": "capex_manager",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "test-business"
            }
        ]