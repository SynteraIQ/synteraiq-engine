#!/usr/bin/env python3
"""
Demo Data Initialization Script

This script creates demo data for the Synteraiq Engine platform.
It initializes accounts, organizations, users, and sample CapEx data.
"""

import asyncio
import logging
import os
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

# Add the project root to the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy.orm import Session

from api.db.database import SessionLocal, engine
from api.db.init_db import init_db
from api.entities.assistants.capex import (
    AOPProject,
    AOPStatus,
    ApprovalLevel,
    ApprovalStatus,
    CapExApproval,
    CapExProposal,
    ProjectStatus,
    ProposalStatus,
    RiskLevel,
)
from api.entities.core import (
    Account,
    AccountAdmin,
    Organization,
    User,
    UserRoleAssignment,
)
from api.entities.core.account import AccountStatus
from api.entities.core.enums import ProjectType, UserRole
from api.entities.integrations import Assistant, AssistantType, Conversation, FileUpload
from api.framework.auth.auth import get_password_hash

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_demo_data(db: Session):
    """Create demo data for the platform."""
    try:
        # Create Demo Account
        logger.info("Creating demo account...")
        demo_account = Account(
            id=uuid4(),
            name="Demo Corporation",
            slug="demo-corp",
            email="admin@demo-corp.com",
            status=AccountStatus.ACTIVE,
        )
        db.add(demo_account)
        db.flush()

        # Create Demo Organization
        logger.info("Creating demo organization...")
        demo_org = Organization(
            id=uuid4(),
            account_id=demo_account.id,
            name="Demo HQ",
            slug="demo-hq",
        )
        db.add(demo_org)
        db.flush()

        # Create Demo Users
        logger.info("Creating demo users...")
        users = [
            {
                "email": "admin@demo.com",
                "first_name": "Admin",
                "last_name": "User",
                "role": UserRole.SUPER_ADMIN,
                "is_admin": True,
            },
            {
                "email": "manager@demo.com",
                "first_name": "Manager",
                "last_name": "Smith",
                "role": UserRole.USER,
                "is_admin": False,
            },
            {
                "email": "director@demo.com",
                "first_name": "Director",
                "last_name": "Johnson",
                "role": UserRole.USER,
                "is_admin": False,
            },
            {
                "email": "viewer@demo.com",
                "first_name": "Viewer",
                "last_name": "Brown",
                "role": UserRole.VIEWER,
                "is_admin": False,
            },
        ]

        created_users = {}
        for user_data in users:
            user = User(
                id=uuid4(),
                account_id=demo_account.id,
                organization_id=demo_org.id,
                email=user_data["email"],
                first_name=user_data["first_name"],
                last_name=user_data["last_name"],
                password_hash=get_password_hash("demo123"),
                is_active=True,
                is_verified=True,
                last_login_at=datetime.utcnow(),
            )
            db.add(user)
            db.flush()
            created_users[user_data["email"]] = user

            # Create user role assignment
            role_assignment = UserRoleAssignment(
                id=uuid4(),
                user_id=user.id,
                account_id=demo_account.id,
                organization_id=demo_org.id,
                role=user_data["role"],
            )
            db.add(role_assignment)

            # Create account admin if needed
            if user_data["is_admin"]:
                account_admin = AccountAdmin(
                    id=uuid4(), account_id=demo_account.id, user_id=user.id
                )
                db.add(account_admin)

        # Create Demo AOP Projects
        logger.info("Creating demo AOP projects...")
        aop_projects = [
            {
                "project_name": "Cloud Infrastructure Modernization",
                "department": "IT",
                "budget_amount": Decimal("2500000.00"),
                "project_type": None,  # ProjectType.CAPEX,
                "fiscal_year": 2025,
                "description": "Modernize cloud infrastructure to support business growth",
            },
            {
                "project_name": "AI/ML Platform Implementation", 
                "department": "Data Science",
                "budget_amount": Decimal("1800000.00"),
                "project_type": None,  # ProjectType.STRATEGIC,
                "fiscal_year": 2025,
                "description": "Implement enterprise AI/ML platform for data analytics",
            },
            {
                "project_name": "Security Enhancement Initiative",
                "department": "Security",
                "budget_amount": Decimal("750000.00"),
                "project_type": None,  # ProjectType.OPERATIONAL,
                "fiscal_year": 2025,
                "description": "Enhance security infrastructure and compliance",
            },
        ]

        created_aop_projects = []
        for aop_data in aop_projects:
            aop_project = AOPProject(
                id=uuid4(),
                account_id=demo_account.id,
                organization_id=demo_org.id,
                **aop_data,
            )
            db.add(aop_project)
            db.flush()
            created_aop_projects.append(aop_project)

        # Create Demo CapEx Proposals
        logger.info("Creating demo CapEx proposals...")
        proposals = [
            {
                "aop_project_id": created_aop_projects[0].id,
                "proposal_id": "CAPEX-2025-001",
                "project_name": "AWS Infrastructure Upgrade",
                "department": "IT",
                "amount": Decimal("850000.00"),
                "description": "Upgrade AWS infrastructure to support containerization and microservices",
                "approval_status": ApprovalStatus.APPROVED,
                "risk_level": RiskLevel.MEDIUM,
                # "estimated_roi_percentage": Decimal("35.5"),
                # "payback_months": 24,
                "start_date": datetime.utcnow() + timedelta(days=30),
                # "completion_date": datetime.utcnow() + timedelta(days=180),
            },
            {
                "aop_project_id": created_aop_projects[0].id,
                "proposal_id": "CAPEX-2025-002",
                "project_name": "Database Migration to Cloud",
                "department": "IT",
                "amount": Decimal("450000.00"),
                "description": "Migrate on-premise databases to cloud-native solutions",
                "approval_status": ApprovalStatus.UNDER_REVIEW,
                "risk_level": RiskLevel.HIGH,
                # "estimated_roi_percentage": Decimal("28.0"),
                # "payback_months": 18,
                "start_date": datetime.utcnow() + timedelta(days=60),
                # "completion_date": datetime.utcnow() + timedelta(days=240),
            },
            {
                "aop_project_id": created_aop_projects[1].id,
                "proposal_id": "CAPEX-2025-003",
                "project_name": "ML Model Training Infrastructure",
                "department": "Data Science",
                "amount": Decimal("1200000.00"),
                "description": "Set up GPU clusters for ML model training",
                "approval_status": ApprovalStatus.DRAFT,
                "risk_level": RiskLevel.MEDIUM,
                # "estimated_roi_percentage": Decimal("42.0"),
                # "payback_months": 30,
                "start_date": datetime.utcnow() + timedelta(days=90),
                # "completion_date": datetime.utcnow() + timedelta(days=365),
            },
        ]

        created_proposals = []
        for proposal_data in proposals:
            proposal = CapExProposal(
                id=uuid4(),
                account_id=demo_account.id,
                organization_id=demo_org.id,
                **proposal_data,
            )
            db.add(proposal)
            db.flush()
            created_proposals.append(proposal)

        # Create Demo Approvals
        logger.info("Creating demo approvals...")
        approvals = [
            {
                "proposal_id": created_proposals[0].id,
                "approver_id": created_users["director@demo.com"].id,
                "approver_name": "Director Johnson",
                "approval_level": ApprovalLevel.DIRECTOR,
                "comments": "Approved. Critical for infrastructure scalability.",
                "approved_amount": Decimal("850000.00"),
            },
            {
                "proposal_id": created_proposals[1].id,
                "approver_id": created_users["manager@demo.com"].id,
                "approver_name": "Manager Smith",
                "approval_level": ApprovalLevel.MANAGER,
                "comments": "Approved at manager level. Forwarding to director.",
                "approved_amount": Decimal("450000.00"),
            },
            {
                "proposal_id": created_proposals[1].id,
                "approver_id": created_users["director@demo.com"].id,
                "approver_name": "Director Johnson",
                "approval_level": ApprovalLevel.DIRECTOR,
                "comments": None,
                "approved_amount": None,
            },
        ]

        for approval_data in approvals:
            approval = CapExApproval(
                id=uuid4(),
                account_id=demo_account.id,
                organization_id=demo_org.id,
                **approval_data,
            )
            db.add(approval)

        # Create Demo Assistants
        logger.info("Creating demo assistants...")
        assistants = [
            {
                "name": "CapEx Assistant",
                "slug": "capex-assistant",
                "assistant_type": AssistantType.CAPEX,
                "description": "AI assistant for CapEx proposal management",
                "is_active": True,
            },
            {
                "name": "OpEx Assistant",
                "slug": "opex-assistant",
                "assistant_type": AssistantType.OPEX,
                "description": "AI assistant for OpEx budget management",
                "is_active": True,
            },
        ]

        created_assistants = []
        for assistant_data in assistants:
            assistant = Assistant(
                id=uuid4(),
                account_id=demo_account.id,
                organization_id=demo_org.id,
                **assistant_data,
            )
            db.add(assistant)
            db.flush()
            created_assistants.append(assistant)

        # Create Demo Conversations
        logger.info("Creating demo conversations...")
        conversation = Conversation(
            id=uuid4(),
            account_id=demo_account.id,
            organization_id=demo_org.id,
            assistant_id=created_assistants[0].id,
            user_id=created_users["manager@demo.com"].id,
            title="AWS Infrastructure Upgrade Planning",
            messages=[
                {
                    "role": "user",
                    "content": "Help me create a CapEx proposal for AWS infrastructure upgrade",
                    "timestamp": datetime.utcnow().isoformat(),
                },
                {
                    "role": "assistant",
                    "content": "I'll help you create a CapEx proposal for AWS infrastructure upgrade. Based on the information provided, I've estimated the costs and ROI.",
                    "timestamp": datetime.utcnow().isoformat(),
                },
            ],
        )
        db.add(conversation)

        # Commit all changes
        db.commit()
        logger.info("Demo data created successfully!")

        # Print summary
        print("\n" + "=" * 60)
        print("DEMO DATA CREATED SUCCESSFULLY!")
        print("=" * 60)
        print(f"\nAccount: {demo_account.name} (slug: {demo_account.slug})")
        print(f"Organization: {demo_org.name} (slug: {demo_org.slug})")
        print(f"\nUsers created: {len(users)}")
        for user in users:
            print(f"  - {user['email']} (password: demo123) - Role: {user['role'].value}")
        print(f"\nAOP Projects created: {len(aop_projects)}")
        print(f"CapEx Proposals created: {len(proposals)}")
        print(f"Approvals created: {len(approvals)}")
        print(f"AI Assistants created: {len(assistants)}")
        print("\n" + "=" * 60)

    except Exception as e:
        logger.error(f"Error creating demo data: {str(e)}")
        db.rollback()
        raise


def main():
    """Main function to initialize demo data."""
    logger.info("Initializing database...")
    init_db()

    logger.info("Creating demo data...")
    db = SessionLocal()
    try:
        create_demo_data(db)
    finally:
        db.close()

    logger.info("Demo initialization complete!")


if __name__ == "__main__":
    main()