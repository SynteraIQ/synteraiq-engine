#!/usr/bin/env python3
"""
Script to fix child step sequences in ALL workflow runs with conflicts
Updates all child steps to use same sequence as parent (relying on parent_group_id ordering)
"""
import sys
import json
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import create_engine, text
from core_platform.config import settings


def fix_all_child_step_sequences():
    """Fix child step sequences in all workflow runs with conflicts"""

    # Create sync engine
    sync_url = settings.DATABASE_URL.replace('+asyncpg', '')  # Remove async driver
    engine = create_engine(sync_url, echo=False)

    with engine.connect() as conn:
        # Start transaction
        trans = conn.begin()

        try:
            # Find all workflow runs with sequence conflicts
            find_conflicts_query = text("""
                SELECT DISTINCT sr.workflow_run_id
                FROM step_runs sr
                WHERE sr.parent_group_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1
                      FROM step_runs sr2
                      WHERE sr2.workflow_run_id = sr.workflow_run_id
                        AND sr2.parent_group_id IS NULL
                        AND sr2.sequence = sr.sequence
                        AND sr2.step_definition_id != sr.parent_group_id
                  )
            """)
            result = conn.execute(find_conflicts_query)
            workflow_run_ids = [str(row[0]) for row in result.fetchall()]

            if not workflow_run_ids:
                print("✅ No workflow runs with sequence conflicts found")
                trans.rollback()
                return

            print(f"🔧 Found {len(workflow_run_ids)} workflow run(s) with sequence conflicts")
            print("=" * 80)

            total_fixed = 0

            for workflow_run_id in workflow_run_ids:
                print(f"\n📋 Processing workflow: {workflow_run_id}")

                # Get all child steps for this workflow
                child_steps_query = text("""
                    SELECT
                        id,
                        step_definition_id,
                        step_name,
                        sequence,
                        parent_group_id
                    FROM step_runs
                    WHERE workflow_run_id = :workflow_run_id
                      AND parent_group_id IS NOT NULL
                    ORDER BY sequence, created_at
                """)
                result = conn.execute(child_steps_query, {"workflow_run_id": workflow_run_id})
                child_steps = result.fetchall()

                if not child_steps:
                    print(f"  ⚠️  No child steps found")
                    continue

                fixed_count = 0
                for child_id, child_def_id, child_name, old_sequence, parent_group_id in child_steps:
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

                    # Only update if sequence is different
                    if old_sequence != parent_sequence:
                        # Update child sequence to match parent
                        update_query = text("""
                            UPDATE step_runs
                            SET sequence = :parent_sequence
                            WHERE id = :child_id
                        """)
                        conn.execute(update_query, {"parent_sequence": parent_sequence, "child_id": child_id})
                        fixed_count += 1
                        print(f"  ✅ Fixed: {child_name} (sequence {old_sequence} → {parent_sequence})")

                if fixed_count > 0:
                    total_fixed += fixed_count
                    print(f"  📊 Fixed {fixed_count} child step(s) in this workflow")
                else:
                    print(f"  ℹ️  No fixes needed (sequences already correct)")

            # Commit transaction
            trans.commit()
            print("\n" + "=" * 80)
            print(f"✅ SUCCESS: Fixed {total_fixed} child step sequence(s) across {len(workflow_run_ids)} workflow run(s)")
            print("=" * 80)

        except Exception as e:
            trans.rollback()
            print(f"\n❌ ERROR: {e}")
            raise

    engine.dispose()


if __name__ == "__main__":
    print("🔧 Fixing child step sequences in all workflow runs with conflicts\n")
    fix_all_child_step_sequences()

