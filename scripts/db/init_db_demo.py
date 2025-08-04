#!/usr/bin/env python3
"""Initialize database with tables and demo data"""

import os
import sys

sys.path.append(".")

import uuid
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import api.entities  # This imports all entities to register them

# Import database and all entities
from api.db.database import DATABASE_URL, Base
from api.entities.assistants.approval_workflow import ApprovalWorkflow
from api.entities.assistants.capex import AOPProject

# Import specific entities for demo data
from api.entities.core.account import Account, AccountStatus
from api.entities.core.enums import ApprovalLevel, UserRole
from api.entities.core.organization import Organization, OrganizationStatus
from api.entities.core.user import User, UserRoleAssignment
from api.framework.auth.auth import get_password_hash

# Create engine
engine = create_engine(DATABASE_URL)


def create_tables():
    """Create all tables from entity definitions"""
    print("Creating all tables...")
    try:
        Base.metadata.create_all(bind=engine, checkfirst=True)
        print("✓ Tables created successfully!")
    except Exception as e:
        print(f"⚠️  Some tables may already exist: {e}")
        print("Continuing with existing tables...")


def insert_demo_data(force=False):
    """Insert demo data"""
    print("\nInserting demo data...")

    with Session(engine) as session:
        # Check if data already exists
        existing = session.query(Account).first()
        if existing and not force:
            print("⚠️  Demo data already exists, skipping...")
            return
        elif existing and force:
            print("Clearing existing data...")
            # Delete in reverse order of dependencies
            session.query(UserRoleAssignment).delete()
            session.query(User).delete()
            session.query(AOPProject).delete()
            session.query(ApprovalWorkflow).delete()
            session.query(Organization).delete()
            session.query(Account).delete()
            session.commit()
            print("✓ Existing data cleared")

        # Create demo account
        account = Account(
            id=uuid.uuid4(),
            name="Acme Corporation",
            slug="acme-corp",
            email="admin@acme.com",
            status=AccountStatus.ACTIVE,
        )
        session.add(account)

        # Create organizations
        it_org = Organization(
            id=uuid.uuid4(),
            account_id=account.id,
            name="IT Division",
            slug="it-division",
            status=OrganizationStatus.ACTIVE,
        )
        mfg_org = Organization(
            id=uuid.uuid4(),
            account_id=account.id,
            name="Manufacturing",
            slug="manufacturing",
            status=OrganizationStatus.ACTIVE,
        )
        session.add_all([it_org, mfg_org])

        # Create users
        users = []
        user_data = [
            ("Admin", "User", "admin@demo.com", UserRole.SUPER_ADMIN, it_org.id),
            ("Test", "User", "test@example.com", UserRole.USER, it_org.id),
            ("John", "Manager", "manager@acme.com", UserRole.USER, it_org.id),
            ("Jane", "Director", "director@acme.com", UserRole.USER, it_org.id),
            ("Bob", "VP", "vp@acme.com", UserRole.USER, it_org.id),
            ("Alice", "CFO", "cfo@acme.com", UserRole.USER, it_org.id),
        ]

        for first, last, email, role, org_id in user_data:
            user = User(
                id=uuid.uuid4(),
                account_id=account.id,
                organization_id=org_id,
                first_name=first,
                last_name=last,
                email=email,
                password_hash=get_password_hash("demo123"),  # password: "demo123"
                is_active=True,
                is_verified=True,
            )
            users.append(user)
            session.add(user)

            # Add role assignment
            role_assignment = UserRoleAssignment(
                id=uuid.uuid4(),
                account_id=account.id,
                organization_id=org_id,
                user_id=user.id,
                role=role,
            )
            session.add(role_assignment)

        # Create AOP projects
        aop_projects = [
            {
                "project_name": "IT Infrastructure Upgrade",
                "department": "IT",
                "budget_amount": 500000,
                "organization_id": it_org.id,
            },
            {
                "project_name": "New Manufacturing Equipment",
                "department": "Manufacturing",
                "budget_amount": 1000000,
                "organization_id": mfg_org.id,
            },
            {
                "project_name": "ERP System Implementation",
                "department": "IT",
                "budget_amount": 300000,
                "organization_id": it_org.id,
            },
        ]

        for proj_data in aop_projects:
            aop = AOPProject(id=uuid.uuid4(), account_id=account.id, **proj_data)
            session.add(aop)

        # Create approval workflow
        workflow = ApprovalWorkflow(
            id=uuid.uuid4(),
            account_id=account.id,
            organization_id=it_org.id,
            name="Standard CapEx Approval",
            description="Standard multi-level approval for CapEx requests",
            is_active=True,
            requires_all_approvals=True,
            timeout_hours=72,
        )
        session.add(workflow)

        # Commit all data
        session.commit()

        print("✓ Demo data inserted successfully!")
        print(f"\nDemo Setup:")
        print(f"- Account: {account.name}")
        print(f"- Organizations: {it_org.name}, {mfg_org.name}")
        print(f"- Users: {len(users)} created (password: 'demo123')")
        print(f"  - Admin login: admin@demo.com / demo123")
        print(f"  - Test login: test@example.com / demo123")
        print(f"- AOP Projects: {len(aop_projects)} created")
        print(f"- Approval Workflow: {workflow.name}")


def main():
    print("=== Database Initialization ===")
    
    # Check if force flag is passed
    force = "--force" in sys.argv

    # Create tables
    create_tables()

    # Insert demo data
    insert_demo_data(force=force)

    print("\n✅ Database initialization complete!")


if __name__ == "__main__":
    main()
