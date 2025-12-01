#!/usr/bin/env python3
"""
Script to fix child step sequences in an existing workflow run
Updates child steps to use same sequence as parent (relying on parent_group_id ordering)
"""
import sys
import json
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, text
from core_platform.config import settings


def fix_child_step_sequences(workflow_run_id: str):
    """Fix child step sequences to match parent sequence"""

    # Create sync engine
    sync_url = settings.DATABASE_URL.replace('+asyncpg', '')  # Remove async driver
    engine = create_engine(sync_url, echo=False)

    with engine.connect() as conn:
        # Start transaction
        trans = conn.begin()

        try:
            # Get all step runs for this workflow
            query = text("""
                SELECT
                    id,
                    step_definition_id,
                    step_name,
                    sequence,
                    parent_group_id
                FROM step_runs
                WHERE workflow_run_id = :workflow_run_id
                ORDER BY sequence, parent_group_id NULLS FIRST, created_at
            """)
            result = conn.execute(query, {"workflow_run_id": workflow_run_id})
            step_runs = result.fetchall()

            if not step_runs:
                print(f"❌ No step runs found for workflow {workflow_run_id}")
                trans.rollback()
                return

            print("=" * 80)
            print(f"📊 STEP RUNS BEFORE FIX ({len(step_runs)} total)")
            print("=" * 80)

            # Find parent sequences
            parent_sequences = {}
            child_steps_to_fix = []

            for step in step_runs:
                step_id, step_def_id, step_name, sequence, parent_group_id = step
                parent_info = f" | Parent: {parent_group_id}" if parent_group_id else " | Top-level"
                print(f"  {step_name} - Sequence: {sequence}{parent_info}")

                # Store parent sequences
                if not parent_group_id:
                    # This is a top-level step - check if it's an approval_chain
                    if 'approval_chain' in step_def_id or 'approval_chain' in step_name.lower():
                        parent_sequences[step_def_id] = sequence
                else:
                    # This is a child step - need to fix
                    child_steps_to_fix.append((step_id, step_def_id, step_name, sequence, parent_group_id))

            if not child_steps_to_fix:
                print("\n✅ No child steps found - nothing to fix")
                trans.rollback()
                return

            print("\n" + "=" * 80)
            print(f"🔧 FIXING {len(child_steps_to_fix)} CHILD STEP(S)")
            print("=" * 80)

            # Update each child step to use parent's sequence
            for child_id, child_def_id, child_name, old_sequence, parent_group_id in child_steps_to_fix:
                # Find parent step to get its sequence
                parent_query = text("""
                    SELECT sequence
                    FROM step_runs
                    WHERE step_definition_id = :parent_group_id
                      AND workflow_run_id = :workflow_run_id
                      AND parent_group_id IS NULL
                    LIMIT 1
                """)
                parent_result = conn.execute(
                    parent_query,
                    {"parent_group_id": parent_group_id, "workflow_run_id": workflow_run_id}
                )
                parent_row = parent_result.fetchone()

                if not parent_row:
                    print(f"  ⚠️  Could not find parent for child: {child_name}")
                    continue

                parent_sequence = parent_row[0]

                # Update child sequence to match parent
                update_query = text("""
                    UPDATE step_runs
                    SET sequence = :parent_sequence
                    WHERE id = :child_id
                """)
                conn.execute(update_query, {"parent_sequence": parent_sequence, "child_id": child_id})

                print(f"  ✅ Fixed: {child_name}")
                print(f"     Old sequence: {old_sequence} → New sequence: {parent_sequence}")

            # Commit transaction
            trans.commit()
            print("\n" + "=" * 80)
            print("✅ SUCCESS: Child step sequences updated")
            print("=" * 80)

            # Show updated ordering
            print("\n📊 STEP RUNS AFTER FIX (ordered by sequence, parent_group_id):")
            result = conn.execute(query, {"workflow_run_id": workflow_run_id})
            updated_steps = result.fetchall()

            for i, step in enumerate(updated_steps, 1):
                step_id, step_def_id, step_name, sequence, parent_group_id = step
                parent_info = f" | Parent: {parent_group_id}" if parent_group_id else " | Top-level"
                print(f"  {i}. {step_name} - Sequence: {sequence}{parent_info}")

        except Exception as e:
            trans.rollback()
            print(f"\n❌ ERROR: {e}")
            raise

    engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python fix_child_step_sequences.py <workflow_run_id>")
        sys.exit(1)

    workflow_run_id = sys.argv[1]
    print(f"🔧 Fixing child step sequences for workflow: {workflow_run_id}\n")
    fix_child_step_sequences(workflow_run_id)

