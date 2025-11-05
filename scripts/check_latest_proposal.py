#!/usr/bin/env python3
"""
Quick script to check latest proposal and workflow run
"""
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, select, desc
from sqlalchemy.orm import sessionmaker, selectinload

from core_platform.entities.finance.capex import CapExProposal
from core_platform.entities.workflow import WorkflowRun, StepRun
from core_platform.config import settings


def check_latest_proposal():
    """Check the latest proposal and its workflow"""

    # Create sync engine
    sync_url = settings.DATABASE_URL.replace('+asyncpg', '')  # Remove async driver
    engine = create_engine(sync_url, echo=False)

    Session = sessionmaker(bind=engine, expire_on_commit=False)

    with Session() as session:
        # Get latest proposal
        result = session.execute(
            select(CapExProposal)
            .order_by(desc(CapExProposal.created_at))
            .limit(1)
        )
        proposal = result.scalar_one_or_none()

        if not proposal:
            print("❌ No proposals found")
            return

        print("=" * 80)
        print("📋 LATEST PROPOSAL")
        print("=" * 80)
        print(f"ID: {proposal.id}")
        print(f"Proposal No: {proposal.proposal_no}")
        print(f"Name: {proposal.name}")
        print(f"Amount: ₹{proposal.amount} {proposal.currency}")
        print(f"Status: {proposal.status}")
        print(f"Category: {proposal.category}")
        print(f"Is Locked: {proposal.is_locked}")
        print(f"Lock Timeout: {proposal.lock_timeout}")
        print(f"Workflow Run ID: {proposal.workflow_run_id}")
        print(f"Created At: {proposal.created_at}")
        print(f"Submitted At: {proposal.submitted_at}")
        print()

        # Get workflow run if exists
        if proposal.workflow_run_id:
            result = session.execute(
                select(WorkflowRun)
                .where(WorkflowRun.id == proposal.workflow_run_id)
                .options(selectinload(WorkflowRun.steps))
            )
            workflow_run = result.scalar_one_or_none()

            if workflow_run:
                print("=" * 80)
                print("🔄 WORKFLOW RUN")
                print("=" * 80)
                print(f"ID: {workflow_run.id}")
                print(f"Workflow Definition ID: {workflow_run.workflow_definition_id}")
                print(f"Status: {workflow_run.status}")
                print(f"Started At: {workflow_run.started_at}")
                print(f"Completed At: {workflow_run.completed_at}")
                print(f"Temporal Workflow ID: {workflow_run.temporal_workflow_id}")
                print()

                # Get step runs
                result = session.execute(
                    select(StepRun)
                    .where(StepRun.workflow_run_id == workflow_run.id)
                    .order_by(StepRun.sequence)
                )
                step_runs = result.scalars().all()

                if step_runs:
                    print("=" * 80)
                    print(f"📊 STEP RUNS ({len(step_runs)} total)")
                    print("=" * 80)
                    for i, step in enumerate(step_runs, 1):
                        print(f"\n{i}. {step.step_name}")
                        print(f"   ID: {step.step_id}")
                        print(f"   Type: {step.step_type}")
                        print(f"   Status: {step.status}")
                        print(f"   Sequence: {step.sequence}")
                        print(f"   Actor ID: {step.actor_id}")
                        print(f"   Started At: {step.started_at}")
                        print(f"   Completed At: {step.completed_at}")
                        if step.context:
                            print(f"   Context Keys: {list(step.context.keys())}")
                else:
                    print("❌ No step runs found")
            else:
                print("❌ Workflow run not found")
        else:
            print("ℹ️  No workflow run associated with this proposal")

    engine.dispose()


if __name__ == "__main__":
    check_latest_proposal()

