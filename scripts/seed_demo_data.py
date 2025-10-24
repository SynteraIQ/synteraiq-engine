#!/usr/bin/env python3
"""
Demo Data Seed Script for Customer Presentations

Creates realistic, professional-looking CapEx data for demonstrations.
Run this script to prepare your demo environment.

Usage:
    python scripts/seed_demo_data.py

Or with custom account:
    python scripts/seed_demo_data.py --account-name "Acme Corp"
"""

import asyncio
import argparse
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional
from uuid import UUID, uuid4
import random

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from core_platform.db.async_session import get_async_session
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.core.user import User
from core_platform.entities.core.department import Department
from core_platform.entities.finance.capex.capex_proposal import CapExProposal
from core_platform.entities.finance.capex.aop_project import AOPProject, AOPProjectYear
from core_platform.entities.finance.capex.capex_approval_history import CapExApprovalHistory
from core_platform.services.core.password_service import PasswordService


class DemoDataSeeder:
    """Seeds the database with realistic demo data for CapEx system."""

    def __init__(self, account_name: str = "Demo Corporation"):
        self.account_name = account_name
        self.account_id: Optional[UUID] = None
        self.workspace_id: Optional[UUID] = None
        self.departments: List[Department] = []
        self.users: List[User] = []
        self.aop_projects: List[AOPProject] = []
        self.proposals: List[CapExProposal] = []

    async def seed_all(self, session: AsyncSession):
        """Seed all demo data."""
        print("🌱 Starting demo data seed...")
        print("=" * 60)

        # 1. Create account
        await self._seed_account(session)

        # 2. Create workspace
        await self._seed_workspace(session)

        # 3. Create departments
        await self._seed_departments(session)

        # 4. Create users
        await self._seed_users(session)

        # 5. Create AOP projects
        await self._seed_aop_projects(session)

        # 6. Create proposals
        await self._seed_proposals(session)

        # 7. Create approval history
        await self._seed_approval_history(session)

        print("=" * 60)
        print("✅ Demo data seed completed!")
        print(f"\n📊 Summary:")
        print(f"  - Account: {self.account_name}")
        print(f"  - Departments: {len(self.departments)}")
        print(f"  - Users: {len(self.users)}")
        print(f"  - AOP Projects: {len(self.aop_projects)}")
        print(f"  - Proposals: {len(self.proposals)}")
        print(f"\n🔑 Demo Users Created:")
        for user in self.users:
            print(f"  - {user.email} (password: Demo@2025)")
        print("\n✨ Your demo environment is ready!")

    async def _seed_account(self, session: AsyncSession):
        """Create demo account."""
        print("\n1️⃣  Creating account...")

        # Check if account exists
        result = await session.execute(
            select(Account).where(Account.name == self.account_name)
        )
        account = result.scalar_one_or_none()

        if account:
            print(f"   ⏭️  Account '{self.account_name}' already exists")
            self.account_id = account.id
        else:
            account = Account(
                id=uuid4(),
                name=self.account_name,
                subdomain=self.account_name.lower().replace(" ", "-"),
                status="active",
                settings={
                    "features": {
                        "capex_management": True,
                        "workflow_automation": True,
                        "ai_analysis": True
                    }
                }
            )
            session.add(account)
            await session.flush()
            self.account_id = account.id
            print(f"   ✅ Created account: {self.account_name}")

    async def _seed_workspace(self, session: AsyncSession):
        """Create demo workspace."""
        print("\n2️⃣  Creating workspace...")

        workspace_name = f"{self.account_name} - Main"

        result = await session.execute(
            select(Workspace).where(
                Workspace.account_id == self.account_id,
                Workspace.name == workspace_name
            )
        )
        workspace = result.scalar_one_or_none()

        if workspace:
            print(f"   ⏭️  Workspace '{workspace_name}' already exists")
            self.workspace_id = workspace.id
        else:
            workspace = Workspace(
                id=uuid4(),
                account_id=self.account_id,
                name=workspace_name,
                description="Primary workspace for CapEx management",
                is_default=True,
                settings={}
            )
            session.add(workspace)
            await session.flush()
            self.workspace_id = workspace.id
            print(f"   ✅ Created workspace: {workspace_name}")

    async def _seed_departments(self, session: AsyncSession):
        """Create demo departments."""
        print("\n3️⃣  Creating departments...")

        departments_data = [
            {"name": "Engineering", "code": "ENG", "budget": "5000000"},
            {"name": "Manufacturing", "code": "MFG", "budget": "10000000"},
            {"name": "IT & Technology", "code": "IT", "budget": "2000000"},
            {"name": "Operations", "code": "OPS", "budget": "7500000"},
            {"name": "R&D", "code": "RND", "budget": "8000000"},
        ]

        for dept_data in departments_data:
            result = await session.execute(
                select(Department).where(
                    Department.account_id == self.account_id,
                    Department.code == dept_data["code"]
                )
            )
            dept = result.scalar_one_or_none()

            if dept:
                print(f"   ⏭️  Department '{dept_data['name']}' already exists")
                self.departments.append(dept)
            else:
                dept = Department(
                    id=uuid4(),
                    account_id=self.account_id,
                    workspace_id=self.workspace_id,
                    code=dept_data["code"],
                    name=dept_data["name"],
                    annual_budget=dept_data["budget"],
                    currency="INR",
                    is_active=True
                )
                session.add(dept)
                await session.flush()
                self.departments.append(dept)
                print(f"   ✅ Created department: {dept_data['name']}")

    async def _seed_users(self, session: AsyncSession):
        """Create demo users."""
        print("\n4️⃣  Creating users...")

        password_service = PasswordService()
        hashed_password = password_service.hash_password("Demo@2025")

        users_data = [
            {
                "email": "john.smith@democorp.com",
                "first_name": "John",
                "last_name": "Smith",
                "role": "Engineer",
                "department": "Engineering"
            },
            {
                "email": "sarah.manager@democorp.com",
                "first_name": "Sarah",
                "last_name": "Johnson",
                "role": "Department Head",
                "department": "Manufacturing"
            },
            {
                "email": "mike.cfo@democorp.com",
                "first_name": "Michael",
                "last_name": "Chen",
                "role": "CFO",
                "department": None
            },
            {
                "email": "admin@democorp.com",
                "first_name": "Admin",
                "last_name": "User",
                "role": "System Admin",
                "department": None
            }
        ]

        for user_data in users_data:
            result = await session.execute(
                select(User).where(
                    User.account_id == self.account_id,
                    User.email == user_data["email"]
                )
            )
            user = result.scalar_one_or_none()

            if user:
                print(f"   ⏭️  User '{user_data['email']}' already exists")
                self.users.append(user)
            else:
                # Find department if specified
                dept_id = None
                if user_data["department"]:
                    for dept in self.departments:
                        if dept.name == user_data["department"]:
                            dept_id = dept.id
                            break

                user = User(
                    id=uuid4(),
                    account_id=self.account_id,
                    email=user_data["email"],
                    hashed_password=hashed_password,
                    first_name=user_data["first_name"],
                    last_name=user_data["last_name"],
                    is_active=True,
                    is_verified=True,
                    default_workspace_id=self.workspace_id
                )
                session.add(user)
                await session.flush()
                self.users.append(user)
                print(f"   ✅ Created user: {user_data['email']}")

        # Update department managers
        if len(self.departments) >= 2 and len(self.users) >= 2:
            self.departments[0].manager_id = self.users[0].id  # Engineering - John
            self.departments[1].manager_id = self.users[1].id  # Manufacturing - Sarah
            await session.flush()
            print(f"   ✅ Assigned department managers")

    async def _seed_aop_projects(self, session: AsyncSession):
        """Create demo AOP projects."""
        print("\n5️⃣  Creating AOP projects...")

        projects_data = [
            {
                "department": "Engineering",
                "name": "Manufacturing Equipment Upgrade",
                "wbs": "ENG-2025-001",
                "budget": 5000000
            },
            {
                "department": "Manufacturing",
                "name": "Production Line Automation",
                "wbs": "MFG-2025-001",
                "budget": 8000000
            },
            {
                "department": "IT & Technology",
                "name": "ERP System Modernization",
                "wbs": "IT-2025-001",
                "budget": 3000000
            },
            {
                "department": "Operations",
                "name": "Warehouse Management System",
                "wbs": "OPS-2025-001",
                "budget": 4000000
            },
            {
                "department": "R&D",
                "name": "Research Laboratory Equipment",
                "wbs": "RND-2025-001",
                "budget": 6000000
            }
        ]

        for proj_data in projects_data:
            # Find department
            dept_id = None
            for dept in self.departments:
                if dept.name == proj_data["department"]:
                    dept_id = dept.id
                    break

            if not dept_id:
                continue

            result = await session.execute(
                select(AOPProject).where(
                    AOPProject.account_id == self.account_id,
                    AOPProject.wbs == proj_data["wbs"]
                )
            )
            project = result.scalar_one_or_none()

            if project:
                print(f"   ⏭️  AOP project '{proj_data['name']}' already exists")
                self.aop_projects.append(project)
            else:
                project = AOPProject(
                    id=uuid4(),
                    account_id=self.account_id,
                    workspace_id=self.workspace_id,
                    department_id=dept_id,
                    name=proj_data["name"],
                    wbs=proj_data["wbs"],
                    project_type="capex",
                    priority="high",
                    currency="INR"
                )
                session.add(project)
                await session.flush()

                # Add project year data
                project_year = AOPProjectYear(
                    id=uuid4(),
                    aop_project_id=project.id,
                    fiscal_year=2025,
                    planned_amount=Decimal(proj_data["budget"]),
                    actuals=Decimal(0),
                    estimate=Decimal(proj_data["budget"]),
                    likely=Decimal(proj_data["budget"] * 0.9),
                    approved_amount=Decimal(proj_data["budget"]),
                    currency="INR"
                )
                session.add(project_year)

                await session.flush()
                self.aop_projects.append(project)
                print(f"   ✅ Created AOP project: {proj_data['name']}")

    async def _seed_proposals(self, session: AsyncSession):
        """Create demo proposals in various states."""
        print("\n6️⃣  Creating proposals...")

        if not self.users or not self.aop_projects:
            print("   ⚠️  Skipping proposals (no users or AOP projects)")
            return

        proposals_data = [
            {
                "title": "CNC Machining Center - DMG MORI",
                "amount": 2500000,
                "status": "approved",
                "category": "budgeted",
                "priority": "high",
                "aop_index": 0,
                "days_ago": 30
            },
            {
                "title": "Robotic Welding System",
                "amount": 1800000,
                "status": "approved",
                "category": "budgeted",
                "priority": "medium",
                "aop_index": 1,
                "days_ago": 25
            },
            {
                "title": "Quality Testing Equipment",
                "amount": 950000,
                "status": "pending_approval",
                "category": "budgeted",
                "priority": "high",
                "aop_index": 0,
                "days_ago": 3
            },
            {
                "title": "3D Printer for Prototyping",
                "amount": 450000,
                "status": "pending_approval",
                "category": "unbudgeted",
                "priority": "medium",
                "aop_index": None,
                "days_ago": 5
            },
            {
                "title": "Server Infrastructure Upgrade",
                "amount": 1200000,
                "status": "pending_approval",
                "category": "budgeted",
                "priority": "critical",
                "aop_index": 2,
                "days_ago": 2
            },
            {
                "title": "Warehouse Automation Equipment",
                "amount": 3200000,
                "status": "on_hold",
                "category": "budgeted",
                "priority": "medium",
                "aop_index": 3,
                "days_ago": 15
            },
            {
                "title": "Emergency Generator Replacement",
                "amount": 850000,
                "status": "rejected",
                "category": "unbudgeted",
                "priority": "medium",
                "aop_index": None,
                "days_ago": 20
            },
            {
                "title": "Laboratory Analysis Equipment",
                "amount": 2100000,
                "status": "draft",
                "category": "budgeted",
                "priority": "high",
                "aop_index": 4,
                "days_ago": 1
            }
        ]

        for idx, prop_data in enumerate(proposals_data, start=1):
            # Generate proposal number
            created_date = datetime.now() - timedelta(days=prop_data["days_ago"])
            proposal_no = f"CPX-{created_date.year}-{created_date.month:02d}-{1000 + idx}"

            # Check if exists
            result = await session.execute(
                select(CapExProposal).where(
                    CapExProposal.account_id == self.account_id,
                    CapExProposal.proposal_no == proposal_no
                )
            )
            existing = result.scalar_one_or_none()

            if existing:
                print(f"   ⏭️  Proposal '{proposal_no}' already exists")
                self.proposals.append(existing)
                continue

            # Get AOP project if budgeted
            aop_project_id = None
            department_id = None
            if prop_data["category"] == "budgeted" and prop_data["aop_index"] is not None:
                if prop_data["aop_index"] < len(self.aop_projects):
                    aop_project_id = self.aop_projects[prop_data["aop_index"]].id
                    department_id = self.aop_projects[prop_data["aop_index"]].department_id

            # Random user as creator
            created_by = self.users[0].id if self.users else None

            proposal = CapExProposal(
                id=uuid4(),
                account_id=self.account_id,
                workspace_id=self.workspace_id,
                proposal_no=proposal_no,
                title=prop_data["title"],
                description=f"Capital expenditure proposal for {prop_data['title']}. This investment will improve operational efficiency and production capacity.",
                category=prop_data["category"],
                priority=prop_data["priority"],
                status=prop_data["status"],
                amount=Decimal(prop_data["amount"]),
                currency="INR",
                fiscal_year="2025",
                aop_project_id=aop_project_id,
                department_id=department_id,
                created_by=created_by,
                created_at=created_date,
                updated_at=created_date,
                submitted_at=created_date if prop_data["status"] != "draft" else None,
                is_locked=prop_data["status"] in ["pending_approval", "approved", "on_hold"]
            )

            session.add(proposal)
            await session.flush()
            self.proposals.append(proposal)
            print(f"   ✅ Created proposal: {proposal_no} - {prop_data['status']}")

    async def _seed_approval_history(self, session: AsyncSession):
        """Create approval history for approved/rejected proposals."""
        print("\n7️⃣  Creating approval history...")

        if not self.proposals or len(self.users) < 2:
            print("   ⚠️  Skipping approval history (insufficient data)")
            return

        count = 0
        for proposal in self.proposals:
            if proposal.status in ["approved", "rejected"]:
                # Create 2-3 approval steps
                approver = self.users[1] if len(self.users) > 1 else self.users[0]

                # Step 1: Department approval
                approval1 = CapExApprovalHistory(
                    id=uuid4(),
                    proposal_id=proposal.id,
                    step_number=1,
                    action="approved",
                    action_by=approver.id,
                    action_by_role="Department Head",
                    approval_notes={
                        "type": "structured",
                        "approved_amount": float(proposal.amount),
                        "conditions": ["Budget availability confirmed", "Technical specifications verified"]
                    },
                    action_at=proposal.created_at + timedelta(days=2)
                )
                session.add(approval1)

                # Step 2: Final approval/rejection
                final_approver = self.users[2] if len(self.users) > 2 else self.users[1]
                approval2 = CapExApprovalHistory(
                    id=uuid4(),
                    proposal_id=proposal.id,
                    step_number=2,
                    action=proposal.status.replace("_", " "),
                    action_by=final_approver.id,
                    action_by_role="CFO",
                    approval_notes={
                        "type": "structured",
                        "approved_amount": float(proposal.amount),
                        "reason": "Approved - Strategic priority" if proposal.status == "approved" else "Rejected - Budget constraints"
                    },
                    action_at=proposal.created_at + timedelta(days=5)
                )
                session.add(approval2)
                count += 2

        await session.flush()
        print(f"   ✅ Created {count} approval records")


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Seed demo data for CapEx system")
    parser.add_argument(
        "--account-name",
        default="Demo Corporation",
        help="Name of the demo account to create"
    )
    args = parser.parse_args()

    seeder = DemoDataSeeder(account_name=args.account_name)

    async with get_async_session() as session:
        try:
            await seeder.seed_all(session)
            await session.commit()
        except Exception as e:
            print(f"\n❌ Error seeding data: {e}")
            await session.rollback()
            raise


if __name__ == "__main__":
    asyncio.run(main())
