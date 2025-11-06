"""add_approved_rejected_to_step_run_status

Revision ID: 87d025e584f3
Revises: 20251106_rename_step_id
Create Date: 2025-11-06 13:47:26.220686

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '87d025e584f3'
down_revision: Union[str, None] = '20251106_rename_step_id'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add 'approved' and 'rejected' statuses to step_runs check constraint"""
    import logging
    logger = logging.getLogger('alembic.runtime.migration')

    logger.info("=" * 80)
    logger.info("MIGRATION: Adding 'approved' and 'rejected' to step_runs status constraint")
    logger.info("=" * 80)

    # Drop the old constraint
    # Note: There are two possible constraint names depending on migration history
    constraint_dropped = False
    try:
        logger.info("Attempting to drop constraint 'ck_step_run_status_valid'...")
        op.drop_constraint('ck_step_run_status_valid', 'step_runs', type_='check')
        logger.info("✓ Successfully dropped 'ck_step_run_status_valid'")
        constraint_dropped = True
    except Exception as e:
        logger.info(f"✗ Failed to drop 'ck_step_run_status_valid': {e}")
        try:
            logger.info("Attempting to drop constraint 'ck_step_runs_ck_step_run_status_valid'...")
            op.drop_constraint('ck_step_runs_ck_step_run_status_valid', 'step_runs', type_='check')
            logger.info("✓ Successfully dropped 'ck_step_runs_ck_step_run_status_valid'")
            constraint_dropped = True
        except Exception as e2:
            logger.warning(f"✗ Failed to drop 'ck_step_runs_ck_step_run_status_valid': {e2}")
            logger.warning("No existing constraint found - will create new one")

    # Add the new constraint with 'approved' and 'rejected' included
    logger.info("Creating new constraint with approved/rejected statuses...")
    logger.info("Valid statuses: pending, running, completed, failed, skipped, cancelled, paused, not_started, waiting, success, error, expired, approved, rejected")

    op.create_check_constraint(
        'ck_step_run_status_valid',
        'step_runs',
        "status IN ('pending', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'paused', 'not_started', 'waiting', 'success', 'error', 'expired', 'approved', 'rejected')"
    )

    logger.info("✓ Successfully created constraint 'ck_step_run_status_valid'")
    logger.info("✓ Migration completed successfully")
    logger.info("=" * 80)


def downgrade() -> None:
    """Remove 'approved' and 'rejected' statuses from step_runs check constraint"""
    import logging
    logger = logging.getLogger('alembic.runtime.migration')

    logger.info("=" * 80)
    logger.info("MIGRATION ROLLBACK: Removing 'approved' and 'rejected' from step_runs status constraint")
    logger.info("=" * 80)

    # Drop the new constraint
    logger.info("Dropping constraint 'ck_step_run_status_valid'...")
    op.drop_constraint('ck_step_run_status_valid', 'step_runs', type_='check')
    logger.info("✓ Successfully dropped constraint")

    # Restore the old constraint without 'approved' and 'rejected'
    logger.info("Restoring old constraint (without approved/rejected)...")
    logger.info("Valid statuses: pending, running, completed, failed, skipped, cancelled, paused, not_started, waiting, success, error, expired")

    op.create_check_constraint(
        'ck_step_run_status_valid',
        'step_runs',
        "status IN ('pending', 'running', 'completed', 'failed', 'skipped', 'cancelled', 'paused', 'not_started', 'waiting', 'success', 'error', 'expired')"
    )

    logger.info("✓ Successfully restored old constraint")
    logger.info("✓ Rollback completed successfully")
    logger.info("=" * 80)
