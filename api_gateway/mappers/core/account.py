"""
Account Mapper - Transforms account entities to response dictionaries

Following the architecture pattern:
- Service returns entities or dictionaries
- Mapper transforms to response format
- No business logic, only transformation
"""

from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime

from core_platform.entities.core.account import Account
from core_platform.entities.core.user import User
from core_platform.entities.core.workspace import Workspace


class AccountMapper:
    """Mapper for transforming account entities to response dictionaries"""

    @staticmethod
    def to_response_dict(account: Account) -> Dict[str, Any]:
        """
        Transform an Account entity to response dictionary

        Args:
            account: Account entity

        Returns:
            Dictionary with account data for API response
        """
        return {
            "id": str(account.id),
            "name": account.name,
            "display_name": getattr(account, 'display_name', account.name),
            "slug": account.slug,
            "description": account.description,
            "type": getattr(account, 'type', 'business'),
            "status": getattr(account, 'status', 'active'),
            "subscription_tier": getattr(account, 'subscription_tier', 'trial'),
            "created_at": account.created_at.isoformat() if account.created_at else None,
            "updated_at": account.updated_at.isoformat() if account.updated_at else None,
            # Regional settings
            "country": getattr(account, 'country', 'IND'),
            "currency": getattr(account, 'currency', 'INR'),
            "timezone": getattr(account, 'timezone', 'Asia/Kolkata'),
            "language": getattr(account, 'language', 'en-IN')
        }

    @staticmethod
    def to_admin_response_dict(account: Account) -> Dict[str, Any]:
        """
        Transform an Account entity to admin response dictionary with additional details

        Args:
            account: Account entity

        Returns:
            Dictionary with detailed account data for admin API response
        """
        return {
            "id": str(account.id),
            "name": account.name,
            "display_name": getattr(account, 'display_name', account.name),
            "slug": account.slug,
            "description": account.description,
            "type": getattr(account, 'type', 'business'),
            "status": getattr(account, 'status', 'active'),
            "subscription_tier": getattr(account, 'subscription_tier', 'trial'),
            "max_workspaces": getattr(account, 'max_workspaces', None),
            "max_users": getattr(account, 'max_users', None),
            "created_at": account.created_at.isoformat() if account.created_at else None,
            "updated_at": account.updated_at.isoformat() if account.updated_at else None,
            # Admin-only fields
            "is_active": getattr(account, 'is_active', True),
            "user_count": getattr(account, 'user_count', 0),
            "workspace_count": getattr(account, 'workspace_count', 0)
        }

    @staticmethod
    def to_create_response(
        account: Account,
        admin_user_id: UUID,
        workspace_id: UUID,
        access_token: str,
        refresh_token: str
    ) -> Dict[str, Any]:
        """
        Transform account creation result to response dictionary

        Args:
            account: Created account entity
            admin_user_id: ID of the admin user
            workspace_id: ID of the default workspace
            access_token: JWT access token
            refresh_token: JWT refresh token

        Returns:
            Dictionary with complete account creation response
        """
        return {
            "account": AccountMapper.to_response_dict(account),
            "admin_user_id": str(admin_user_id),
            "workspace_id": str(workspace_id),
            "access_token": access_token,
            "refresh_token": refresh_token
        }

    @staticmethod
    def to_list_response(accounts: List[Account]) -> Dict[str, Any]:
        """
        Transform a list of Account entities to list response

        Args:
            accounts: List of account entities

        Returns:
            Dictionary with list of accounts
        """
        return {
            "items": [AccountMapper.to_response_dict(account) for account in accounts],
            "total": len(accounts)
        }

    @staticmethod
    def from_service_result(result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transform service layer result to response format

        This is useful when the service returns a dictionary
        with additional computed fields.

        Args:
            result: Dict[str, Any]ionary from service layer

        Returns:
            Formatted response dictionary
        """
        # Handle different result structures
        if "account" in result and isinstance(result["account"], Account):
            result["account"] = AccountMapper.to_response_dict(result["account"])

        if "accounts" in result:
            result["accounts"] = [
                AccountMapper.to_response_dict(acc) if isinstance(acc, Account) else acc
                for acc in result["accounts"]
            ]

        return result

    # ==================== Signup-specific Methods ====================

    @staticmethod
    def to_signup_response(
        account: Any,
        admin_user: Any,
        workspace: Any,
        rbac_setup: Dict[str, Any],
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Transform account signup result to response dictionary

        Args:
            account: Account data (entity or dict)
            admin_user: Admin user data (entity or dict)
            workspace: Workspace data (entity or dict)
            rbac_setup: RBAC setup summary
            access_token: Optional JWT access token
            refresh_token: Optional JWT refresh token

        Returns:
            Dictionary with complete signup response
        """
        # Format account data
        account_data = AccountMapper._format_account_for_signup(account)

        # Format admin user data
        admin_user_data = AccountMapper._format_user_for_signup(admin_user)

        # Format workspace data
        workspace_data = AccountMapper._format_workspace_for_signup(workspace)

        # Build response
        response = {
            "success": True,
            "message": f"Account '{account_data['name']}' created successfully with complete RBAC setup",
            "account": account_data,
            "admin_user": admin_user_data,
            "workspace": workspace_data,
            "rbac_setup": rbac_setup,
            "next_steps": AccountMapper._get_signup_next_steps()
        }

        # Add tokens if provided
        if access_token:
            response["access_token"] = access_token
        if refresh_token:
            response["refresh_token"] = refresh_token

        return response

    @staticmethod
    def _format_account_for_signup(account: Any) -> Dict[str, Any]:
        """Format account data for signup response"""
        if hasattr(account, 'id'):  # Entity
            return {
                "id": str(account.id),
                "name": account.name,
                "slug": account.slug,
                "status": getattr(account, 'status', 'active'),
                "subscription_tier": getattr(account, 'subscription_tier', 'trial')
            }
        else:  # Dictionary
            return {
                "id": str(account.get('id', '')),
                "name": account.get('name', ''),
                "slug": account.get('slug', ''),
                "status": account.get('status', 'active'),
                "subscription_tier": account.get('subscription_tier', 'trial')
            }

    @staticmethod
    def _format_user_for_signup(user: Any) -> Dict[str, Any]:
        """Format user data for signup response"""
        if hasattr(user, 'id'):  # Entity
            return {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "status": getattr(user, 'status', 'active')
            }
        else:  # Dictionary
            return {
                "id": str(user.get('id', '')),
                "email": user.get('email', ''),
                "first_name": user.get('first_name', ''),
                "last_name": user.get('last_name', ''),
                "status": user.get('status', 'active')
            }

    @staticmethod
    def _format_workspace_for_signup(workspace: Any) -> Dict[str, Any]:
        """Format workspace data for signup response"""
        if hasattr(workspace, 'id'):  # Entity
            return {
                "id": str(workspace.id),
                "name": workspace.name,
                "slug": getattr(workspace, 'slug', workspace.name.lower().replace(' ', '-'))
            }
        else:  # Dictionary
            return {
                "id": str(workspace.get('id', '')),
                "name": workspace.get('name', ''),
                "slug": workspace.get('slug', workspace.get('name', '').lower().replace(' ', '-'))
            }

    @staticmethod
    def _get_signup_next_steps() -> List[str]:
        """Get recommended next steps after signup"""
        return [
            "Login with your admin credentials",
            "Complete company profile setup",
            "Create additional workspaces",
            "Invite team members",
            "Configure approval workflows"
        ]

    # ==================== New Signup / Setup Mappers ====================
    @staticmethod
    def to_signup_min_response(result: Dict[str, Any]) -> Dict[str, Any]:
        """Transform minimal signup result to response format"""
        from api_gateway.contracts.v1.core.account import AccountResponse, UserResponse
        
        account = result.get("account")
        user = result.get("user")
        access_token = result.get("access_token")
        refresh_token = result.get("refresh_token")
        
        # Get roles and permissions from the result (already included by service)
        roles = result.get("roles", [])
        permissions = result.get("permissions", [])

        # Map account entity to AccountResponse
        account_response = AccountResponse(
            id=account.id,
            name=account.name,
            slug=account.slug,
            display_name=getattr(account, 'display_name', account.name),
            description=account.description,
            type=getattr(account, 'type', 'business'),
            status=getattr(account, 'status', 'trial'),
            subscription_tier=getattr(account, 'subscription_tier', 'trial'),
            created_at=account.created_at,
            updated_at=account.updated_at,
            country=getattr(account, 'country', 'IND'),
            currency=getattr(account, 'currency', 'INR'),
            timezone=getattr(account, 'timezone', 'Asia/Kolkata'),
            language=getattr(account, 'language', 'en-IN'),
            user_count=0,  # Will be calculated later if needed
            workspace_count=0  # Will be calculated later if needed
        )

        # Map user entity to UserResponse with roles and permissions
        user_response = {
            "id": str(user.id),
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "roles": roles,
            "permissions": permissions
        }

        # Return tokens in the correct format (matching login endpoint)
        tokens_response = {
            "access_token": access_token,
            "refresh_token": refresh_token
        }

        response_data = {
            "account": account_response.model_dump(),
            "user": user_response,
            "tokens": tokens_response
        }

        # Include workspace if it was created
        workspace = result.get("workspace")
        if workspace:
            workspace_data = {
                "id": str(workspace.id),
                "name": workspace.name,
                "slug": workspace.slug,
                "description": workspace.description,
                "is_default": workspace.is_default,
                "created_at": workspace.created_at.isoformat() if workspace.created_at else None,
                "updated_at": workspace.updated_at.isoformat() if workspace.updated_at else None
            }
            response_data["workspace"] = workspace_data

        return response_data

    @staticmethod
    def to_setup_response(result: Dict[str, Any]) -> Dict[str, Any]:
        """Transform account setup result to response format"""
        account = result.get("account")
        admin_info = result.get("admin_info", {})
        workspace = result.get("workspace")  # Get workspace if available

        # Convert account entity to full dict if needed
        if hasattr(account, 'id'):  # It's an entity
            acc = AccountMapper.to_response_dict(account)
        else:
            acc = account

        # Build response with full account details
        out = {
            "account": acc  # Return full account details, not just subset
        }

        # Add admin info
        if admin_info:
            out["admin_info"] = admin_info

        # Add user roles and permissions
        if "user_roles" in result:
            out["user_roles"] = result["user_roles"]
        if "user_permissions" in result:
            out["user_permissions"] = result["user_permissions"]

        if "progress" in result:
            out["progress"] = result["progress"]

        # Include IQ modules catalog
        from core_platform.configuration.iq_modules_catalog import get_iq_modules_catalog

        # Get user permissions from result if available
        user_permissions = result.get("user_permissions", [])

        # Prepare workspace settings
        workspace_settings = {}
        workspace_enabled_modules = []
        if workspace and hasattr(workspace, 'settings') and workspace.settings:
            workspace_settings = workspace.settings
            workspace_enabled_modules = workspace_settings.get('iq_modules', [])
        elif workspace and isinstance(workspace, dict) and workspace.get('settings'):
            workspace_settings = workspace.get('settings', {})
            workspace_enabled_modules = workspace_settings.get('iq_modules', [])

        # Get catalog with access control fields
        catalog = get_iq_modules_catalog(
            user_permissions=user_permissions,
            workspace_settings=workspace_settings
        )

        # Add workspace context
        catalog["workspace_context"] = {
            "workspace_id": str(workspace.id) if hasattr(workspace, 'id') else str(workspace.get('id', '')) if workspace else None,
            "enabled_modules": workspace_enabled_modules,
            "account_slug": acc.get("slug", "")
        }

        out["iq_modules"] = catalog

        return out

    # ==================== List & Detail Mappers ====================
    
    @staticmethod
    def to_list_item_response(
        account: Account, 
        user_count: int = 0, 
        workspace_count: int = 0,
        admin_user_name: Optional[str] = None,
        admin_user_email: Optional[str] = None
    ) -> Dict[str, Any]:
        """Transform account entity to list item response"""
        from datetime import datetime, timezone
        
        now = datetime.now(timezone.utc)
        created_at = account.created_at if account.created_at else now
        updated_at = account.updated_at if account.updated_at else now
        
        # Calculate relative times
        created_diff = now - created_at
        updated_diff = now - updated_at
        
        def format_relative_time(diff):
            days = diff.days
            hours = diff.seconds // 3600
            if days > 0:
                return f"{days} day{'s' if days > 1 else ''} ago"
            elif hours > 0:
                return f"{hours} hour{'s' if hours > 1 else ''} ago"
            else:
                return "Just now"
        
        # Format display labels
        status = getattr(account, 'status', 'active')
        status_labels = {
            'trial': 'Trial',
            'active': 'Active', 
            'inactive': 'Inactive',
            'suspended': 'Suspended'
        }
        
        status_semantics = {
            'trial': 'warning',
            'active': 'success',
            'inactive': 'secondary',
            'suspended': 'error'
        }
        
        subscription_tier = getattr(account, 'subscription_tier', 'trial')
        tier_labels = {
            'trial': 'Trial',
            'professional': 'Professional',
            'enterprise': 'Enterprise'
        }
        
        country = getattr(account, 'country', 'IND')
        country_labels = {
            'IND': 'India',
            'USA': 'United States',
            'GBR': 'United Kingdom',
            'CAN': 'Canada',
            'AUS': 'Australia'
        }
        
        return {
            # Core Fields
            "id": str(account.id),
            "name": account.name,
            "slug": account.slug,
            "display_name": getattr(account, 'display_name', account.name),
            "description": account.description,
            
            # Status & Type
            "status": status,
            "status_label": status_labels.get(status, status.title()),
            "status_semantic": status_semantics.get(status, 'secondary'),
            "type": getattr(account, 'type', 'business'),
            "subscription_tier": subscription_tier,
            "subscription_tier_label": tier_labels.get(subscription_tier, subscription_tier.title()),
            
            # Regional Info
            "country": country,
            "country_label": country_labels.get(country, country),
            "currency": getattr(account, 'currency', 'INR'),
            "timezone": getattr(account, 'timezone', 'Asia/Kolkata'),
            "language": getattr(account, 'language', 'en-IN'),
            
            # Stats
            "user_count": user_count,
            "workspace_count": workspace_count,
            
            # Dates
            "created_at": created_at,
            "updated_at": updated_at,
            "created_at_display": created_at.strftime("%d/%m/%Y"),
            "created_at_relative": format_relative_time(created_diff),
            "updated_at_display": updated_at.strftime("%d/%m/%Y"),
            "updated_at_relative": format_relative_time(updated_diff),
            
            # Admin User Info
            "admin_user_name": admin_user_name,
            "admin_user_email": admin_user_email,
            
            # Flags
            "is_active": status == 'active',
            "has_workspaces": workspace_count > 0
        }
    
    @staticmethod
    def to_paginated_list_response(
        accounts_data: List[Dict[str, Any]],
        total: int,
        page: int,
        page_size: int
    ) -> Dict[str, Any]:
        """Transform paginated accounts data to list response"""
        total_pages = (total + page_size - 1) // page_size  # Ceiling division
        
        return {
            "success": True,
            "data": {
                "items": accounts_data,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            }
        }
    
    @staticmethod
    def to_detail_response(account: Account, user_count: int = 0, workspace_count: int = 0) -> Dict[str, Any]:
        """Transform account entity to detail response"""
        from api_gateway.contracts.v1.core.account import AccountResponse
        
        account_response = AccountResponse(
            id=account.id,
            name=account.name,
            slug=account.slug,
            display_name=getattr(account, 'display_name', account.name),
            description=account.description,
            type=getattr(account, 'type', 'business'),
            status=getattr(account, 'status', 'active'),
            subscription_tier=getattr(account, 'subscription_tier', 'trial'),
            created_at=account.created_at if account.created_at else datetime.now(),
            updated_at=account.updated_at if account.updated_at else datetime.now(),
            country=getattr(account, 'country', 'IND'),
            currency=getattr(account, 'currency', 'INR'),
            timezone=getattr(account, 'timezone', 'Asia/Kolkata'),
            language=getattr(account, 'language', 'en-IN'),
            user_count=user_count,
            workspace_count=workspace_count
        )
        
        return {
            "success": True,
            "data": account_response.model_dump()
        }
