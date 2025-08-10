#!/usr/bin/env python3
"""
Provision Sample AOP Data

Script to upload sample AOP Excel/CSV data for testing.
Accepts account_id and user_id as inputs.

Usage:
    python provision_aop_sample.py --account-id <uuid> --user-id <uuid>
    python provision_aop_sample.py  # Uses defaults from test@example.com account
"""

import argparse
import asyncio
import sys
import os
from pathlib import Path
from uuid import UUID, uuid4
from decimal import Decimal
from datetime import datetime
import tempfile
import logging

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from core_platform.db.async_session import AsyncSessionLocal
from core_platform.services.finance.capex import AOPUploadService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# Sample data configuration
SAMPLE_PROJECTS = [
    {
        'Project Name': 'Cloud Infrastructure Modernization',
        'Department': 'IT Department',
        'Project No': 'IT-2025-001',
        'Description': 'Migrate on-premise infrastructure to cloud platform',
        'Type': 'growth',
        'Nature': 'new',
        'Priority': 'high',
        'Category': 'Infrastructure',
        'Cost': 2500000,
        'WBS Number': 'WBS-IT-001',
        'FY2025_Planned': 1000000,
        'FY2025_Approved': 900000,
        'FY2026_Planned': 1000000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 500000,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'ERP System Upgrade',
        'Department': 'Finance',
        'Project No': 'FIN-2025-001',
        'Description': 'Upgrade existing ERP system to latest version',
        'Type': 'maintenance',
        'Nature': 'upgrade',
        'Priority': 'critical',
        'Category': 'Software',
        'Cost': 1500000,
        'WBS Number': 'WBS-FIN-001',
        'FY2025_Planned': 750000,
        'FY2025_Approved': 750000,
        'FY2026_Planned': 750000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 0,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Cybersecurity Enhancement Program',
        'Department': 'Security',
        'Project No': 'SEC-2025-001',
        'Description': 'Implement advanced threat detection and response systems',
        'Type': 'regulatory',
        'Nature': 'new',
        'Priority': 'critical',
        'Category': 'Security',
        'Cost': 3000000,
        'WBS Number': 'WBS-SEC-001',
        'FY2025_Planned': 1200000,
        'FY2025_Approved': 1000000,
        'FY2026_Planned': 1000000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 800000,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Data Analytics Platform',
        'Department': 'IT Department',
        'Project No': 'IT-2025-002',
        'Description': 'Build enterprise-wide data analytics and BI platform',
        'Type': 'strategic',
        'Nature': 'new',
        'Priority': 'high',
        'Category': 'Analytics',
        'Cost': 1800000,
        'WBS Number': 'WBS-IT-002',
        'FY2025_Planned': 600000,
        'FY2025_Approved': 500000,
        'FY2026_Planned': 700000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 500000,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Office Renovation Phase 1',
        'Department': 'Operations',
        'Project No': 'OPS-2025-001',
        'Description': 'Renovate headquarters office space for hybrid work',
        'Type': 'replacement',
        'Nature': 'refurbishment',
        'Priority': 'medium',
        'Category': 'Facilities',
        'Cost': 800000,
        'WBS Number': 'WBS-OPS-001',
        'FY2025_Planned': 400000,
        'FY2025_Approved': 350000,
        'FY2026_Planned': 400000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 0,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Customer Portal Enhancement',
        'Department': 'Marketing',
        'Project No': 'MKT-2025-001',
        'Description': 'Redesign and enhance customer self-service portal',
        'Type': 'growth',
        'Nature': 'upgrade',
        'Priority': 'high',
        'Category': 'Customer Experience',
        'Cost': 650000,
        'WBS Number': 'WBS-MKT-001',
        'FY2025_Planned': 300000,
        'FY2025_Approved': 250000,
        'FY2026_Planned': 350000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 0,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Supply Chain Optimization',
        'Department': 'Operations',
        'Project No': 'OPS-2025-002',
        'Description': 'Implement AI-driven supply chain optimization system',
        'Type': 'strategic',
        'Nature': 'new',
        'Priority': 'high',
        'Category': 'Operations',
        'Cost': 2200000,
        'WBS Number': 'WBS-OPS-002',
        'FY2025_Planned': 800000,
        'FY2025_Approved': 700000,
        'FY2026_Planned': 800000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 600000,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'HR System Integration',
        'Department': 'Operations',
        'Project No': 'HR-2025-001',
        'Description': 'Integrate HR systems with payroll and benefits platforms',
        'Type': 'maintenance',
        'Nature': 'upgrade',
        'Priority': 'medium',
        'Category': 'HR Systems',
        'Cost': 450000,
        'WBS Number': 'WBS-HR-001',
        'FY2025_Planned': 200000,
        'FY2025_Approved': 180000,
        'FY2026_Planned': 250000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 0,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Mobile App Development',
        'Department': 'IT Department',
        'Project No': 'IT-2025-003',
        'Description': 'Develop native mobile applications for iOS and Android',
        'Type': 'growth',
        'Nature': 'new',
        'Priority': 'medium',
        'Category': 'Mobile',
        'Cost': 900000,
        'WBS Number': 'WBS-IT-003',
        'FY2025_Planned': 400000,
        'FY2025_Approved': 350000,
        'FY2026_Planned': 300000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 200000,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Compliance Reporting Automation',
        'Department': 'Finance',
        'Project No': 'FIN-2025-002',
        'Description': 'Automate regulatory compliance reporting processes',
        'Type': 'regulatory',
        'Nature': 'new',
        'Priority': 'high',
        'Category': 'Compliance',
        'Cost': 550000,
        'WBS Number': 'WBS-FIN-002',
        'FY2025_Planned': 300000,
        'FY2025_Approved': 280000,
        'FY2026_Planned': 250000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 0,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Network Infrastructure Refresh',
        'Department': 'IT Department',
        'Project No': 'IT-2025-004',
        'Description': 'Replace aging network equipment and upgrade bandwidth',
        'Type': 'replacement',
        'Nature': 'upgrade',
        'Priority': 'critical',
        'Category': 'Infrastructure',
        'Cost': 1200000,
        'WBS Number': 'WBS-IT-004',
        'FY2025_Planned': 600000,
        'FY2025_Approved': 550000,
        'FY2026_Planned': 600000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 0,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Training and Development Platform',
        'Department': 'Operations',
        'Project No': 'HR-2025-002',
        'Description': 'Implement comprehensive e-learning and training platform',
        'Type': 'growth',
        'Nature': 'new',
        'Priority': 'medium',
        'Category': 'Training',
        'Cost': 380000,
        'WBS Number': 'WBS-HR-002',
        'FY2025_Planned': 150000,
        'FY2025_Approved': 120000,
        'FY2026_Planned': 130000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 100000,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Disaster Recovery Site',
        'Department': 'IT Department',
        'Project No': 'IT-2025-005',
        'Description': 'Establish secondary disaster recovery data center',
        'Type': 'regulatory',
        'Nature': 'new',
        'Priority': 'critical',
        'Category': 'Business Continuity',
        'Cost': 3500000,
        'WBS Number': 'WBS-IT-005',
        'FY2025_Planned': 1500000,
        'FY2025_Approved': 1200000,
        'FY2026_Planned': 1200000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 800000,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Green Energy Initiative',
        'Department': 'Operations',
        'Project No': 'OPS-2025-003',
        'Description': 'Install solar panels and energy-efficient systems',
        'Type': 'strategic',
        'Nature': 'new',
        'Priority': 'medium',
        'Category': 'Sustainability',
        'Cost': 1750000,
        'WBS Number': 'WBS-OPS-003',
        'FY2025_Planned': 700000,
        'FY2025_Approved': 600000,
        'FY2026_Planned': 600000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 450000,
        'FY2027_Approved': 0
    },
    {
        'Project Name': 'Quality Management System',
        'Department': 'Operations',
        'Project No': 'OPS-2025-004',
        'Description': 'Implement ISO 9001 quality management system',
        'Type': 'regulatory',
        'Nature': 'new',
        'Priority': 'high',
        'Category': 'Quality',
        'Cost': 420000,
        'WBS Number': 'WBS-OPS-004',
        'FY2025_Planned': 200000,
        'FY2025_Approved': 180000,
        'FY2026_Planned': 220000,
        'FY2026_Approved': 0,
        'FY2027_Planned': 0,
        'FY2027_Approved': 0
    }
]


async def create_sample_excel(output_path: str) -> str:
    """
    Create sample Excel file with AOP project data.
    
    Args:
        output_path: Path to save the Excel file
        
    Returns:
        Path to created file
    """
    logger.info(f"Creating sample Excel file with {len(SAMPLE_PROJECTS)} projects")
    
    # Create DataFrame
    df = pd.DataFrame(SAMPLE_PROJECTS)
    
    # Write to Excel with multiple sheets
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        # Main data sheet
        df.to_excel(writer, sheet_name='AOP Projects', index=False)
        
        # Summary sheet
        summary_data = {
            'Metric': [
                'Total Projects',
                'Total Budget',
                'FY2025 Planned',
                'FY2025 Approved',
                'Departments',
                'High Priority Projects',
                'Critical Priority Projects'
            ],
            'Value': [
                len(SAMPLE_PROJECTS),
                sum(p['Cost'] for p in SAMPLE_PROJECTS),
                sum(p.get('FY2025_Planned', 0) for p in SAMPLE_PROJECTS),
                sum(p.get('FY2025_Approved', 0) for p in SAMPLE_PROJECTS),
                len(set(p['Department'] for p in SAMPLE_PROJECTS)),
                sum(1 for p in SAMPLE_PROJECTS if p['Priority'] == 'high'),
                sum(1 for p in SAMPLE_PROJECTS if p['Priority'] == 'critical')
            ]
        }
        summary_df = pd.DataFrame(summary_data)
        summary_df.to_excel(writer, sheet_name='Summary', index=False)
        
        logger.info(f"Excel file created: {output_path}")
    
    return output_path


async def provision_sample_data(
    account_id: UUID,
    user_id: UUID,
    use_excel: bool = True,
    version_note: str = None
) -> dict:
    """
    Upload sample AOP data to the system.
    
    Args:
        account_id: Account UUID
        user_id: User UUID
        use_excel: If True, create and upload Excel; if False, use CSV
        version_note: Optional note for this upload
        
    Returns:
        Upload result dictionary
    """
    logger.info(f"Starting sample data provisioning for account {account_id}")
    
    # Create temporary file
    with tempfile.NamedTemporaryFile(
        suffix='.xlsx' if use_excel else '.csv',
        delete=False
    ) as tmp_file:
        temp_path = tmp_file.name
    
    try:
        # Create sample file
        if use_excel:
            file_path = await create_sample_excel(temp_path)
        else:
            # Create CSV
            df = pd.DataFrame(SAMPLE_PROJECTS)
            df.to_csv(temp_path, index=False)
            file_path = temp_path
            logger.info(f"CSV file created: {file_path}")
        
        # Read file content
        with open(file_path, 'rb') as f:
            file_content = f.read()
        
        # Get database session and upload
        async with AsyncSessionLocal() as session:
            service = AOPUploadService(session)
            
            # Prepare version note
            if not version_note:
                version_note = f"Sample data provisioning - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            
            # Upload the file
            logger.info("Uploading sample data...")
            result = await service.upload_aop(
                file=file_content,
                filename=os.path.basename(file_path),
                account_id=account_id,
                user_id=user_id,
                version_note=version_note
            )
            
            # Log results
            if result['success']:
                logger.info("✅ Upload successful!")
                logger.info(f"  - Version: {result['version']}")
                logger.info(f"  - Projects created: {result['projects_created']}")
                logger.info(f"  - Projects skipped: {result['projects_skipped']}")
                logger.info(f"  - Total rows: {result['total_rows']}")
                logger.info(f"  - Processing time: {result['processing_time']:.2f}s")
                
                if result.get('errors'):
                    logger.warning(f"  - Errors encountered: {len(result['errors'])}")
                    for error in result['errors'][:5]:  # Show first 5 errors
                        logger.warning(f"    • {error}")
            else:
                logger.error("❌ Upload failed!")
                if result.get('errors'):
                    for error in result['errors']:
                        logger.error(f"  - {error}")
            
            return result
            
    finally:
        # Clean up temp file
        if os.path.exists(temp_path):
            os.remove(temp_path)
            logger.debug(f"Cleaned up temp file: {temp_path}")


async def get_default_account_and_user() -> tuple[UUID, UUID]:
    """
    Get default account and user IDs from test@example.com.
    
    Returns:
        Tuple of (account_id, user_id)
    """
    from sqlalchemy import select
    from core_platform.entities.core import User, Account
    
    async with AsyncSessionLocal() as session:
        # Get test user
        stmt = select(User).where(User.email == 'test@example.com')
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise ValueError("Test user (test@example.com) not found. Please run init_gateway_db.py first.")
        
        # Get Example Corporation account
        stmt = select(Account).where(Account.slug == 'example-corp')
        result = await session.execute(stmt)
        account = result.scalar_one_or_none()
        
        if not account:
            raise ValueError("Example Corporation account not found. Please run init_gateway_db.py first.")
        
        logger.info(f"Using default test account: {account.name} ({account.id})")
        logger.info(f"Using default test user: {user.email} ({user.id})")
        
        return account.id, user.id


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Provision sample AOP data for testing',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Use default test account and user
  python provision_aop_sample.py
  
  # Specify custom account and user
  python provision_aop_sample.py --account-id b16f2a41-74d2-49bd-abda-c408ae976a05 --user-id 123e4567-e89b-12d3-a456-426614174000
  
  # Use CSV format instead of Excel
  python provision_aop_sample.py --format csv
  
  # Add custom version note
  python provision_aop_sample.py --version-note "Q1 2025 Budget Test Data"
        """
    )
    
    parser.add_argument(
        '--account-id',
        type=str,
        help='Account UUID (defaults to Example Corporation)'
    )
    parser.add_argument(
        '--user-id',
        type=str,
        help='User UUID (defaults to test@example.com user)'
    )
    parser.add_argument(
        '--format',
        choices=['excel', 'csv'],
        default='excel',
        help='File format to use (default: excel)'
    )
    parser.add_argument(
        '--version-note',
        type=str,
        help='Optional note for this upload version'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        # Get account and user IDs
        if args.account_id and args.user_id:
            account_id = UUID(args.account_id)
            user_id = UUID(args.user_id)
            logger.info(f"Using provided account: {account_id}")
            logger.info(f"Using provided user: {user_id}")
        else:
            logger.info("No account/user specified, using defaults...")
            account_id, user_id = await get_default_account_and_user()
        
        # Provision sample data
        result = await provision_sample_data(
            account_id=account_id,
            user_id=user_id,
            use_excel=(args.format == 'excel'),
            version_note=args.version_note
        )
        
        # Exit with appropriate code
        if result['success']:
            logger.info("\n✅ Sample AOP data provisioned successfully!")
            sys.exit(0)
        else:
            logger.error("\n❌ Failed to provision sample data")
            sys.exit(1)
            
    except ValueError as e:
        logger.error(f"Error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    asyncio.run(main())