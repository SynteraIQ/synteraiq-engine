#!/usr/bin/env python3
"""
Script to check step sequences in a workflow run
"""
import sys
import json
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, text
from core_platform.config import settings


def check_workflow_sequences(workflow_run_id: str):
    """Check step sequences in a workflow run"""

    # Create sync engine
    sync_url = settings.DATABASE_URL.replace('+asyncpg', '')  # Remove async driver
    engine = create_engine(sync_url, echo=False)

    with engine.connect() as conn:
        # Get workflow run info
        workflow_query = text("""
            SELECT id, status, created_at
            FROM workflow_runs
            WHERE id::text = :workflow_run_id
        """)
        result = conn.execute(workflow_query, {"workflow_run_id": workflow_run_id})
        workflow_run = result.fetchone()

        if not workflow_run:
            # Try to find recent workflow runs
            recent_query = text("""
                SELECT id, status, created_at
                FROM workflow_runs
                ORDER BY created_at DESC
                LIMIT 5
            """)
            recent_result = conn.execute(recent_query)
            recent_runs = recent_result.fetchall()

            print(f"❌ Workflow run {workflow_run_id} not found")
            if recent_runs:
                print("\n📋 Recent workflow runs:")
                for run in recent_runs:
                    print(f"   - {run[0]} | {run[1]} | {run[2]}")
            return

        print("=" * 80)
        print(f"🔄 WORKFLOW RUN: {workflow_run_id}")
        print("=" * 80)
        print(f"Status: {workflow_run[1]}")
        print(f"Created At: {workflow_run[2]}")
        print()

        # Get step runs ordered by sequence
        query = text("""
            SELECT
                id,
                step_definition_id,
                step_name,
                step_type,
                status,
                sequence,
                parent_group_id,
                created_at,
                context
            FROM step_runs
            WHERE workflow_run_id = :workflow_run_id
            ORDER BY sequence, parent_group_id NULLS FIRST, created_at
        """)
        result = conn.execute(query, {"workflow_run_id": workflow_run_id})
        step_runs = result.fetchall()

        if not step_runs:
            print("❌ No step runs found")
            return

        print("=" * 80)
        print(f"📊 STEP RUNS ({len(step_runs)} total) - Ordered by sequence, parent_group_id, created_at")
        print("=" * 80)

        for i, step in enumerate(step_runs, 1):
            step_id, step_def_id, step_name, step_type, status, sequence, parent_group_id, created_at, context = step
            parent_info = f" | Parent: {parent_group_id}" if parent_group_id else " | Top-level"
            print(f"\n{i}. {step_name}")
            print(f"   Step Definition ID: {step_def_id}")
            print(f"   Type: {step_type}")
            print(f"   Status: {status}")
            print(f"   Sequence: {sequence}{parent_info}")
            print(f"   Created At: {created_at}")

            # Show resolver if it's a cross-util step
            if context:
                try:
                    context_dict = json.loads(context) if isinstance(context, str) else context
                    metadata = context_dict.get('metadata', {})
                    if metadata.get('is_cross_util_step'):
                        print(f"   Resolver: {metadata.get('resolver')}")
                        print(f"   Department ID: {metadata.get('department_id')}")
                except:
                    pass

    engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python check_workflow_sequences.py <workflow_run_id>")
        sys.exit(1)

    check_workflow_sequences(sys.argv[1])
