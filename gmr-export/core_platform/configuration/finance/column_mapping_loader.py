"""
Column Mapping Configuration Loader

Loads and manages column mapping configurations for Excel uploads.
Supports JSON, YAML, and database-stored configurations.
"""

import json
import yaml
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

logger = logging.getLogger(__name__)


class ColumnMappingLoader:
    """Loads column mapping configuration from various sources."""
    
    def __init__(self, session: Optional[AsyncSession] = None):
        """
        Initialize the column mapping loader.
        
        Args:
            session: Optional database session for loading account-specific configs
        """
        self.session = session
        self._cache: Dict[str, Dict[str, Any]] = {}
        self.base_path = Path(__file__).parent
    
    async def load_mapping(
        self, 
        account_id: Optional[UUID] = None,
        config_name: str = "aop_column_mapping"
    ) -> Dict[str, Any]:
        """
        Load column mapping configuration.
        
        Priority order:
        1. Account-specific configuration from database (if account_id provided)
        2. Account-specific configuration file
        3. Default configuration file
        
        Args:
            account_id: Optional account ID for account-specific config
            config_name: Name of the configuration to load
            
        Returns:
            Dictionary containing the column mapping configuration
        """
        cache_key = f"{account_id}_{config_name}" if account_id else config_name

        # CACHING DISABLED - Always load fresh config to pick up changes immediately
        # TODO: Re-enable caching in production with proper cache invalidation
        # if cache_key in self._cache:
        #     return self._cache[cache_key]

        config = None
        
        # 1. Try to load account-specific config from database
        if account_id and self.session:
            config = await self._load_from_database(account_id, config_name)
            if config:
                logger.info(f"Loaded account-specific config from database for {account_id}")
        
        # 2. Try to load account-specific config file
        if not config and account_id:
            config = self._load_from_file(f"{config_name}_{account_id}")
            if config:
                logger.info(f"Loaded account-specific config file for {account_id}")
        
        # 3. Load default config file
        if not config:
            config = self._load_from_file(config_name)
            if config:
                logger.info(f"Loaded default config: {config_name}")
            else:
                # Return hardcoded default if no config file found
                config = self._get_default_config()
                logger.warning(f"Using hardcoded default config for {config_name}")

        # CACHING DISABLED - Don't store in cache
        # self._cache[cache_key] = config
        return config
    
    async def _load_from_database(self, account_id: UUID, config_name: str) -> Optional[Dict]:
        """
        Load configuration from database.
        
        This would query a configuration table for account-specific mappings.
        For now, returns None as the table doesn't exist yet.
        """
        # TODO: Implement database loading when config table is created
        # Example:
        # from core_platform.entities import AccountColumnConfig
        # stmt = select(AccountColumnConfig).where(
        #     AccountColumnConfig.account_id == account_id,
        #     AccountColumnConfig.config_name == config_name
        # )
        # result = await self.session.execute(stmt)
        # config = result.scalar_one_or_none()
        # if config:
        #     return json.loads(config.config_data)
        return None
    
    def _load_from_file(self, config_name: str) -> Optional[Dict]:
        """
        Load configuration from file (JSON or YAML).
        
        Args:
            config_name: Base name of the config file (without extension)
            
        Returns:
            Configuration dictionary or None if not found
        """
        # Try JSON first
        json_path = self.base_path / f"{config_name}.json"
        if json_path.exists():
            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Failed to load JSON config {json_path}: {e}")
        
        # Try YAML
        yaml_path = self.base_path / f"{config_name}.yaml"
        if yaml_path.exists():
            try:
                with open(yaml_path, 'r', encoding='utf-8') as f:
                    return yaml.safe_load(f)
            except Exception as e:
                logger.error(f"Failed to load YAML config {yaml_path}: {e}")
        
        return None
    
    def _get_default_config(self) -> Dict[str, Any]:
        """
        Return minimal default configuration.
        
        This is a fallback when no config files are available.
        """
        return {
            "column_mapping": {
                "project_name": {
                    "aliases": ["Project Name", "Name", "PROJECT_NAME"],
                    "required": True,
                    "type": "string",
                    "db_field": "name"
                },
                "department": {
                    "aliases": ["Department", "Dept", "DEPARTMENT"],
                    "required": True,
                    "type": "string",
                    "db_field": "dept_id"
                },
                "cost": {
                    "aliases": ["Cost", "Budget", "Total Cost", "Amount"],
                    "required": True,
                    "type": "decimal",
                    "db_field": "total_budget"
                }
            },
            "year_patterns": {
                "field_types": {
                    "planned": ["PLANNED", "PLAN", "BUDGET"],
                    "approved": ["APPROVED", "APPROVAL"],
                    "actuals": ["ACTUAL", "ACTUALS", "SPENT"]
                }
            }
        }
    
    def get_required_fields(self, config: Dict[str, Any]) -> List[str]:
        """
        Get list of required fields from configuration.
        
        Args:
            config: Column mapping configuration
            
        Returns:
            List of required field names
        """
        required = []
        for field_key, field_config in config.get("column_mapping", {}).items():
            if field_config.get("required", False):
                required.append(field_key)
        return required
    
    def get_field_aliases(self, config: Dict[str, Any], field_key: str) -> List[str]:
        """
        Get all aliases for a specific field.
        
        Args:
            config: Column mapping configuration
            field_key: Field key to get aliases for
            
        Returns:
            List of aliases for the field
        """
        mapping = config.get("column_mapping", {})
        if field_key in mapping:
            return mapping[field_key].get("aliases", [])
        return []
    
    def clear_cache(self, account_id: Optional[UUID] = None):
        """
        Clear cached configurations.
        
        Args:
            account_id: If provided, only clear cache for this account
        """
        if account_id:
            # Clear specific account cache
            keys_to_remove = [k for k in self._cache.keys() if str(account_id) in k]
            for key in keys_to_remove:
                del self._cache[key]
        else:
            # Clear all cache
            self._cache.clear()
    
    async def save_account_config(
        self,
        account_id: UUID,
        config_name: str,
        config_data: Dict[str, Any]
    ) -> bool:
        """
        Save account-specific configuration.
        
        Args:
            account_id: Account UUID
            config_name: Configuration name
            config_data: Configuration data to save
            
        Returns:
            True if saved successfully
        """
        # Save to file for now (database save can be implemented later)
        file_path = self.base_path / f"{config_name}_{account_id}.json"
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2)
            
            # Clear cache for this account
            self.clear_cache(account_id)
            
            logger.info(f"Saved account config for {account_id} to {file_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to save account config: {e}")
            return False