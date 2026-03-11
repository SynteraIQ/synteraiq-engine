#!/usr/bin/env python3
"""
One-time fix for alembic_version when it has duplicate/legacy audit revisions.

Use this if you see:
  - "Can't locate revision identified by '20250310_aop_audit_cols'"
  - "Requested revision 20250310_budget_audit overlaps with ... 20250310_aop_audit_cols"

This removes the obsolete 20250310_aop_audit_cols row so only one revision is recorded.
Requires DATABASE_URL in the environment (same as the app).
"""
import os
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

# Use sync engine for one-off script
from sqlalchemy import create_engine, text

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/synteraiq_engine")
# Use sync driver for this script (postgresql:// defaults to psycopg2)
if "+asyncpg" in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.replace("+asyncpg", "", 1)

def main():
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        result = conn.execute(text("SELECT version_num FROM alembic_version ORDER BY version_num"))
        rows = result.fetchall()
        versions = [r[0] for r in rows]

        if not versions:
            print("alembic_version is empty. Run: alembic upgrade head")
            return 0

        target_remove = "20250310_aop_audit_cols"
        if target_remove not in versions:
            print(f"✅ No row '{target_remove}' in alembic_version. Current: {versions}")
            return 0

        conn.execute(text("DELETE FROM alembic_version WHERE version_num = :v"), {"v": target_remove})
        conn.commit()
        print(f"✅ Removed '{target_remove}' from alembic_version.")
        print("   Run: alembic upgrade head")
    return 0

if __name__ == "__main__":
    sys.exit(main())
