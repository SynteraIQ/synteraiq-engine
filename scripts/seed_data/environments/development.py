"""
Development environment seed data.

Contains comprehensive test data for development and testing.
"""

from typing import Dict, List, Any

from core_platform.entities.core import (
    AccountType, RoleScope, WorkspaceType
)
from ..base.base_seeder import BaseSeeder


class DevelopmentSeeder(BaseSeeder):
    """Seeder for development environment with comprehensive test data."""

    def get_environment_name(self) -> str:
        return "development"

    def get_system_roles(self) -> Dict[str, Dict[str, Any]]:
        """Comprehensive roles for development testing."""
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
                "description": "Basic user with limited permissions",
                "permissions": ["account:read", "workspace:read", "project:read", "capex:create", "capex:read"]
            },
            "viewer": {
                "name": "Viewer",
                "description": "Read-only access",
                "permissions": ["account:read", "workspace:read", "project:read", "capex:read"]
            }
        }

    def get_accounts(self) -> List[Dict[str, Any]]:
        """Multiple test accounts for different scenarios."""
        return [
            {
                "name": "Acme Corporation",
                "slug": "acme-corp",
                "display_name": "ACME Corp",
                "type": AccountType.ENTERPRISE,
                "country": "USA",
                "currency": "USD",
                "timezone": "America/New_York",
                "subscription_tier": "enterprise",
                "primary_email": "admin@acme.com",
                "primary_phone": "+1-555-0100",
                "tax_id": "12-3456789",
                "industry": "Technology",
                "company_size": "1000-5000",
                "max_workspaces": 50,
                "max_users": 1000,
                "settings": {
                    "fiscal_year_start": "01-01",
                    "approval_thresholds": {
                        "small": 10000,
                        "medium": 50000,
                        "large": 100000
                    }
                },
                "meta_data": {
                    "test_account": True,
                    "created_for": "development"
                }
            },
            {
                "name": "Tech Startup Inc",
                "slug": "tech-startup",
                "display_name": "Tech Startup",
                "type": AccountType.BUSINESS,
                "country": "IND",
                "currency": "INR",
                "timezone": "Asia/Kolkata",
                "subscription_tier": "professional",
                "primary_email": "info@techstartup.com",
                "primary_phone": "+91-9876543210",
                "industry": "Software",
                "company_size": "50-200",
                "max_workspaces": 10,
                "max_users": 200,
                "settings": {
                    "fiscal_year_start": "04-01",
                    "approval_thresholds": {
                        "small": 500000,
                        "medium": 2500000,
                        "large": 5000000
                    }
                }
            },
            {
                "name": "Small Business LLC",
                "slug": "small-biz",
                "display_name": "Small Business",
                "type": AccountType.BUSINESS,
                "country": "USA",
                "currency": "USD",
                "timezone": "America/Chicago",
                "subscription_tier": "starter",
                "primary_email": "owner@smallbiz.com",
                "company_size": "10-50",
                "max_workspaces": 3,
                "max_users": 25
            },
            {
                "name": "Global Enterprise PLC",
                "slug": "global-ent",
                "display_name": "Global Enterprise",
                "type": AccountType.ENTERPRISE,
                "country": "GBR",
                "currency": "GBP",
                "timezone": "Europe/London",
                "subscription_tier": "enterprise",
                "primary_email": "admin@globalent.com",
                "tax_id": "GB123456789",
                "industry": "Manufacturing",
                "company_size": "5000+",
                "max_workspaces": 100,
                "max_users": 5000,
                "settings": {
                    "multi_currency": True,
                    "regions": ["EMEA", "APAC", "AMERICAS"]
                }
            },
            {
                "name": "John Doe Consulting",
                "slug": "john-doe",
                "display_name": "JD Consulting",
                "type": AccountType.INDIVIDUAL,
                "country": "USA",
                "currency": "USD",
                "timezone": "America/Los_Angeles",
                "subscription_tier": "free",
                "primary_email": "john@example.com",
                "max_workspaces": 1,
                "max_users": 1
            }
        ]

    def get_users(self) -> List[Dict[str, Any]]:
        """Comprehensive set of test users."""
        return [
            # Super admin
            {
                "email": "admin@synteraiq.com",
                "username": "super_admin",
                "display_name": "Super Admin",
                "password": "Admin@123456",
                "email_verified": True,
                "phone": "+1-555-0001",
                "meta_data": {"role": "platform_admin"}
            },
            
            # Quick test user (for easy login testing)
            {
                "email": "test@example.com",
                "username": "testuser",
                "display_name": "Test User",
                "password": "Test@123",
                "email_verified": True,
                "meta_data": {"role": "test_user", "purpose": "quick_testing"}
            },

            # Acme Corp users
            {
                "email": "john.doe@acme.com",
                "username": "john_doe",
                "display_name": "John Doe",
                "password": "Password@123",
                "email_verified": True,
                "phone": "+1-555-0101",
                "meta_data": {"department": "Executive", "employee_id": "ACME001"}
            },
            {
                "email": "jane.smith@acme.com",
                "username": "jane_smith",
                "display_name": "Jane Smith",
                "password": "Password@123",
                "email_verified": True,
                "phone": "+1-555-0102",
                "meta_data": {"department": "Finance", "employee_id": "ACME002"}
            },
            {
                "email": "bob.wilson@acme.com",
                "username": "bob_wilson",
                "display_name": "Bob Wilson",
                "password": "Password@123",
                "email_verified": True,
                "meta_data": {"department": "Engineering", "employee_id": "ACME003"}
            },
            {
                "email": "alice.johnson@acme.com",
                "username": "alice_johnson",
                "display_name": "Alice Johnson",
                "password": "Password@123",
                "email_verified": True,
                "meta_data": {"department": "Marketing", "employee_id": "ACME004"}
            },

            # Tech Startup users
            {
                "email": "raj.patel@techstartup.com",
                "username": "raj_patel",
                "display_name": "Raj Patel",
                "password": "Password@123",
                "email_verified": True,
                "phone": "+91-9876543211",
                "meta_data": {"department": "Management", "employee_id": "TS001"}
            },
            {
                "email": "priya.sharma@techstartup.com",
                "username": "priya_sharma",
                "display_name": "Priya Sharma",
                "password": "Password@123",
                "email_verified": True,
                "meta_data": {"department": "Product", "employee_id": "TS002"}
            },

            # Small Business users
            {
                "email": "owner@smallbiz.com",
                "username": "small_biz_owner",
                "display_name": "Business Owner",
                "password": "Password@123",
                "email_verified": True
            },

            # Global Enterprise users
            {
                "email": "global.admin@globalent.com",
                "username": "global_admin",
                "display_name": "Global Admin",
                "password": "Password@123",
                "email_verified": True
            },

            # Individual account
            {
                "email": "john@example.com",
                "username": "john_individual",
                "display_name": "John Doe",
                "password": "Password@123",
                "email_verified": True
            },

            # Test users without accounts (for testing invitation flow)
            {
                "email": "newuser@example.com",
                "username": "new_user",
                "display_name": "New User",
                "password": "Password@123",
                "email_verified": False
            }
        ]

    def get_workspaces(self) -> List[Dict[str, Any]]:
        """Test workspaces for different accounts."""
        return [
            # Acme Corp workspaces
            {
                "account_ref": "acme-corp",
                "name": "Engineering",
                "slug": "engineering",
                "type": WorkspaceType.DEPARTMENT,
                "description": "Engineering department workspace",
                "settings": {
                    "default_approver": "bob_wilson",
                    "budget_limit": 500000
                }
            },
            {
                "account_ref": "acme-corp",
                "name": "Marketing",
                "slug": "marketing",
                "type": WorkspaceType.DEPARTMENT,
                "description": "Marketing department workspace",
                "settings": {
                    "default_approver": "alice_johnson",
                    "budget_limit": 200000
                }
            },
            {
                "account_ref": "acme-corp",
                "name": "Finance",
                "slug": "finance",
                "type": WorkspaceType.DEPARTMENT,
                "description": "Finance department workspace",
                "settings": {
                    "default_approver": "jane_smith",
                    "requires_dual_approval": True
                }
            },
            {
                "account_ref": "acme-corp",
                "name": "Project Alpha",
                "slug": "project-alpha",
                "type": WorkspaceType.PROJECT,
                "description": "Strategic initiative Project Alpha",
                "settings": {
                    "project_code": "ALPHA-2024",
                    "budget_limit": 1000000
                }
            },

            # Tech Startup workspaces
            {
                "account_ref": "tech-startup",
                "name": "Product Team",
                "slug": "product-team",
                "type": WorkspaceType.TEAM,
                "description": "Product development team"
            },
            {
                "account_ref": "tech-startup",
                "name": "Operations",
                "slug": "operations",
                "type": WorkspaceType.DEPARTMENT,
                "description": "Operations department"
            },

            # Small Business workspace
            {
                "account_ref": "small-biz",
                "name": "Main Workspace",
                "slug": "main",
                "type": WorkspaceType.DEFAULT,
                "description": "Main business workspace"
            },

            # Global Enterprise workspaces
            {
                "account_ref": "global-ent",
                "name": "EMEA Region",
                "slug": "emea",
                "type": WorkspaceType.REGION,
                "description": "Europe, Middle East, and Africa operations"
            },
            {
                "account_ref": "global-ent",
                "name": "APAC Region",
                "slug": "apac",
                "type": WorkspaceType.REGION,
                "description": "Asia-Pacific operations"
            },

            # Individual workspace
            {
                "account_ref": "john-doe",
                "name": "Personal",
                "slug": "personal",
                "type": WorkspaceType.DEFAULT,
                "description": "Personal workspace"
            }
        ]

    def get_user_role_assignments(self) -> List[Dict[str, Any]]:
        """Comprehensive role assignments for testing."""
        return [
            # Platform super admin
            {
                "user_ref": "super_admin",
                "role_ref": "super_admin",
                "scope": RoleScope.GLOBAL
            },
            
            # Quick test user with account owner role on Acme Corp
            {
                "user_ref": "testuser",
                "role_ref": "account_owner",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "acme-corp"
            },

            # Acme Corp assignments
            {
                "user_ref": "john_doe",
                "role_ref": "account_owner",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "acme-corp"
            },
            {
                "user_ref": "jane_smith",
                "role_ref": "account_admin",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "acme-corp"
            },
            {
                "user_ref": "jane_smith",
                "role_ref": "workspace_admin",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "acme-corp",
                "workspace_ref": "finance"
            },
            {
                "user_ref": "jane_smith",
                "role_ref": "capex_approver",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "acme-corp"
            },
            {
                "user_ref": "bob_wilson",
                "role_ref": "workspace_admin",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "acme-corp",
                "workspace_ref": "engineering"
            },
            {
                "user_ref": "bob_wilson",
                "role_ref": "capex_manager",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "acme-corp",
                "workspace_ref": "engineering"
            },
            {
                "user_ref": "alice_johnson",
                "role_ref": "workspace_admin",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "acme-corp",
                "workspace_ref": "marketing"
            },
            {
                "user_ref": "alice_johnson",
                "role_ref": "user",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "acme-corp",
                "workspace_ref": "engineering"
            },

            # Tech Startup assignments
            {
                "user_ref": "raj_patel",
                "role_ref": "account_owner",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "tech-startup"
            },
            {
                "user_ref": "priya_sharma",
                "role_ref": "workspace_admin",
                "scope": RoleScope.WORKSPACE,
                "account_ref": "tech-startup",
                "workspace_ref": "product-team"
            },
            {
                "user_ref": "priya_sharma",
                "role_ref": "capex_manager",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "tech-startup"
            },

            # Small Business assignments
            {
                "user_ref": "small_biz_owner",
                "role_ref": "account_owner",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "small-biz"
            },

            # Global Enterprise assignments
            {
                "user_ref": "global_admin",
                "role_ref": "account_owner",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "global-ent"
            },

            # Individual account assignment
            {
                "user_ref": "john_individual",
                "role_ref": "account_owner",
                "scope": RoleScope.ACCOUNT,
                "account_ref": "john-doe"
            }
        ]
