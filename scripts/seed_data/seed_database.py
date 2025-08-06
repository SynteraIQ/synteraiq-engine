#!/usr/bin/env python3
"""
Database seeding CLI tool.

Usage:
    python scripts/seed_data/seed_database.py --env development
    python scripts/seed_data/seed_database.py --env staging
    python scripts/seed_data/seed_database.py --env production --force
    
    # Check if database needs seeding
    python scripts/seed_data/seed_database.py --check
    
    # Clear all data before seeding (dangerous!)
    python scripts/seed_data/seed_database.py --env development --clear
"""

import os
import sys
import asyncio
import argparse
import logging
from pathlib import Path
from typing import Optional

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.entities.core import Account, User, Role, Permission

# Import environment-specific seeders
from scripts.seed_data.environments.development import DevelopmentSeeder
from scripts.seed_data.environments.staging import StagingSeeder
from scripts.seed_data.environments.production import ProductionSeeder

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DatabaseSeeder:
    """Main database seeder orchestrator."""
    
    SEEDERS = {
        'development': DevelopmentSeeder,
        'staging': StagingSeeder,
        'production': ProductionSeeder
    }
    
    def __init__(self, environment: str):
        if environment not in self.SEEDERS:
            raise ValueError(f"Invalid environment: {environment}. Must be one of: {list(self.SEEDERS.keys())}")
        
        self.environment = environment
        self.seeder_class = self.SEEDERS[environment]
    
    async def check_if_empty(self) -> bool:
        """Check if database is empty (needs seeding)."""
        async with AsyncSessionLocal() as session:
            # Check for any accounts
            stmt = select(Account).limit(1)
            result = await session.execute(stmt)
            has_accounts = result.first() is not None
            
            # Check for any roles
            stmt = select(Role).limit(1)
            result = await session.execute(stmt)
            has_roles = result.first() is not None
            
            # Check for any users
            stmt = select(User).limit(1)
            result = await session.execute(stmt)
            has_users = result.first() is not None
            
            is_empty = not (has_accounts or has_roles or has_users)
            
            if is_empty:
                logger.info("Database is empty and needs seeding")
            else:
                logger.info(f"Database has existing data - Accounts: {has_accounts}, Roles: {has_roles}, Users: {has_users}")
            
            return is_empty
    
    async def clear_database(self):
        """Clear all data from database (BE CAREFUL!)."""
        logger.warning("⚠️  CLEARING ALL DATABASE DATA ⚠️")
        
        async with AsyncSessionLocal() as session:
            # Order matters due to foreign key constraints
            tables_to_clear = [
                "user_roles",
                "role_permissions",
                "workspaces",
                "account_ai_configs",
                "account_security_configs",
                "account_integration_configs",
                "account_compliance_configs",
                "account_workflow_configs",
                "accounts",
                "users",
                "roles",
                "permissions"
            ]
            
            for table in tables_to_clear:
                try:
                    await session.execute(text(f"DELETE FROM {table}"))
                    logger.info(f"Cleared table: {table}")
                except Exception as e:
                    logger.warning(f"Could not clear table {table}: {e}")
            
            await session.commit()
            logger.info("Database cleared successfully")
    
    async def seed(self, force: bool = False):
        """Seed the database with environment-specific data."""
        # Check if database is empty
        is_empty = await self.check_if_empty()
        
        if not is_empty and not force:
            logger.warning(
                "Database already contains data. Use --force to seed anyway, "
                "or --clear to remove existing data first."
            )
            return False
        
        if self.environment == 'production' and not force:
            logger.error(
                "⚠️  Production seeding requires explicit --force flag for safety. "
                "Make sure PLATFORM_ADMIN_PASSWORD environment variable is set."
            )
            return False
        
        # Run the seeder
        async with AsyncSessionLocal() as session:
            seeder = self.seeder_class(session)
            logger.info(f"Running {self.environment} seeder...")
            
            result = await seeder.seed()
            
            # Print summary
            logger.info("✅ Seeding completed successfully!")
            logger.info(f"Created entities summary:")
            for entity_type, entities in result.items():
                if entities:
                    logger.info(f"  - {entity_type}: {len(entities)} created")
            
            return True
    
    async def get_stats(self):
        """Get current database statistics."""
        async with AsyncSessionLocal() as session:
            # Count entities
            stats = {}
            
            # Accounts
            stmt = select(Account)
            result = await session.execute(stmt)
            stats['accounts'] = len(result.scalars().all())
            
            # Users
            stmt = select(User)
            result = await session.execute(stmt)
            stats['users'] = len(result.scalars().all())
            
            # Roles
            stmt = select(Role)
            result = await session.execute(stmt)
            stats['roles'] = len(result.scalars().all())
            
            # Permissions
            stmt = select(Permission)
            result = await session.execute(stmt)
            stats['permissions'] = len(result.scalars().all())
            
            return stats


async def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Database seeding tool for SynteraIQ Engine',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Seed development database
  %(prog)s --env development
  
  # Check if database needs seeding
  %(prog)s --check
  
  # Clear and reseed staging database
  %(prog)s --env staging --clear
  
  # Force seed production (requires PLATFORM_ADMIN_PASSWORD env var)
  %(prog)s --env production --force
  
  # Get database statistics
  %(prog)s --stats
        """
    )
    
    parser.add_argument(
        '--env',
        choices=['development', 'staging', 'production'],
        help='Environment to seed'
    )
    
    parser.add_argument(
        '--force',
        action='store_true',
        help='Force seeding even if database has data (required for production)'
    )
    
    parser.add_argument(
        '--clear',
        action='store_true',
        help='Clear all data before seeding (DANGEROUS!)'
    )
    
    parser.add_argument(
        '--check',
        action='store_true',
        help='Check if database needs seeding'
    )
    
    parser.add_argument(
        '--stats',
        action='store_true',
        help='Show database statistics'
    )
    
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )
    
    args = parser.parse_args()
    
    # Configure logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Handle different modes
    try:
        if args.check:
            seeder = DatabaseSeeder('development')  # Environment doesn't matter for check
            is_empty = await seeder.check_if_empty()
            sys.exit(0 if is_empty else 1)
        
        elif args.stats:
            seeder = DatabaseSeeder('development')  # Environment doesn't matter for stats
            stats = await seeder.get_stats()
            logger.info("Database Statistics:")
            for entity, count in stats.items():
                logger.info(f"  {entity}: {count}")
            sys.exit(0)
        
        elif args.env:
            seeder = DatabaseSeeder(args.env)
            
            # Clear if requested
            if args.clear:
                confirm = input(
                    f"⚠️  This will DELETE ALL DATA from the database. "
                    f"Type '{args.env}' to confirm: "
                )
                if confirm != args.env:
                    logger.error("Confirmation failed. Aborting.")
                    sys.exit(1)
                
                await seeder.clear_database()
            
            # Seed the database
            success = await seeder.seed(force=args.force)
            sys.exit(0 if success else 1)
        
        else:
            parser.print_help()
            sys.exit(1)
    
    except Exception as e:
        logger.error(f"Error: {e}")
        if args.verbose:
            logger.exception("Full error trace:")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())