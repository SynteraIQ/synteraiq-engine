"""add playbook_id to existing entities

Revision ID: d2e5f8a9b3c4
Revises: c9a4b5e3f2d1
Create Date: 2025-01-15 14:50:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'd2e5f8a9b3c4'
down_revision = 'c9a4b5e3f2d1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # =====================================================
    # CORE ENTITIES - playbook_id OPTIONAL (nullable=True)
    # =====================================================

    # Accounts - No playbook_id (accounts own playbooks)
    # Workspaces - No playbook_id (workspaces are cross-playbook)
    # Departments - No playbook_id (departments are cross-playbook)
    # Users - No playbook_id (users are cross-playbook)

    # ======================================================
    # DOMAIN/BUSINESS ENTITIES - playbook_id OPTIONAL initially
    # Will be made MANDATORY after backfill
    # ======================================================

    # Add playbook_id to capex_proposals (nullable for now)
    op.add_column('capex_proposals', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_capex_proposals_playbook_id',
        'capex_proposals',
        'playbooks',
        ['playbook_id'],
        ['id'],
        ondelete='CASCADE'
    )
    op.create_index('ix_capex_proposals_playbook_id', 'capex_proposals', ['playbook_id'])

    # Add playbook_id to aop_projects (nullable for now)
    op.add_column('aop_projects', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_aop_projects_playbook_id',
        'aop_projects',
        'playbooks',
        ['playbook_id'],
        ['id'],
        ondelete='CASCADE'
    )
    op.create_index('ix_aop_projects_playbook_id', 'aop_projects', ['playbook_id'])

    # Add playbook_id to approval_thresholds (nullable - thresholds can be global)
    op.add_column('approval_thresholds', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_approval_thresholds_playbook_id',
        'approval_thresholds',
        'playbooks',
        ['playbook_id'],
        ['id'],
        ondelete='CASCADE'
    )
    op.create_index('ix_approval_thresholds_playbook_id', 'approval_thresholds', ['playbook_id'])

    # Add playbook_id to capex_attachments (nullable for now)
    op.add_column('capex_attachments', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_capex_attachments_playbook_id',
        'capex_attachments',
        'playbooks',
        ['playbook_id'],
        ['id'],
        ondelete='CASCADE'
    )
    op.create_index('ix_capex_attachments_playbook_id', 'capex_attachments', ['playbook_id'])

    # Add playbook_id to capex_approval_history (nullable for now)
    op.add_column('capex_approval_history', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_capex_approval_history_playbook_id',
        'capex_approval_history',
        'playbooks',
        ['playbook_id'],
        ['id'],
        ondelete='CASCADE'
    )
    op.create_index('ix_capex_approval_history_playbook_id', 'capex_approval_history', ['playbook_id'])

    # Add playbook_id to aop_upload_history (nullable for now)
    op.add_column('aop_upload_history', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_aop_upload_history_playbook_id',
        'aop_upload_history',
        'playbooks',
        ['playbook_id'],
        ['id'],
        ondelete='CASCADE'
    )
    op.create_index('ix_aop_upload_history_playbook_id', 'aop_upload_history', ['playbook_id'])

    # =====================================================
    # OPTIONAL PLAYBOOK_ID - Knowledge & Workflow Entities
    # =====================================================

    # Add playbook_id to kb_items (nullable - knowledge can be global)
    op.add_column('kb_items', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_kb_items_playbook_id',
        'kb_items',
        'playbooks',
        ['playbook_id'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_index('ix_kb_items_playbook_id', 'kb_items', ['playbook_id'])

    # Add playbook_id to workflow_templates (nullable - templates can be global)
    op.add_column('workflow_templates', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        'fk_workflow_templates_playbook_id',
        'workflow_templates',
        'playbooks',
        ['playbook_id'],
        ['id'],
        ondelete='SET NULL'
    )
    op.create_index('ix_workflow_templates_playbook_id', 'workflow_templates', ['playbook_id'])

    # Note: workflow_definitions already has playbook_id (made nullable)

    # =====================================================
    # AUDIT TABLES - Add playbook_id (optional, denormalized)
    # NOTE: These tables may not exist yet - skip if missing
    # =====================================================

    # Check and add playbook_id to audit tables if they exist
    conn = op.get_bind()

    # capex_proposal_audits (if exists)
    if conn.dialect.has_table(conn, 'capex_proposal_audits'):
        op.add_column('capex_proposal_audits', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key(
            'fk_capex_proposal_audits_playbook_id',
            'capex_proposal_audits',
            'playbooks',
            ['playbook_id'],
            ['id'],
            ondelete='SET NULL'
        )
        op.create_index('ix_capex_proposal_audits_playbook_id', 'capex_proposal_audits', ['playbook_id'])

    # aop_project_audit_logs (if exists)
    if conn.dialect.has_table(conn, 'aop_project_audit_logs'):
        op.add_column('aop_project_audit_logs', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key(
            'fk_aop_project_audit_logs_playbook_id',
            'aop_project_audit_logs',
            'playbooks',
            ['playbook_id'],
            ['id'],
            ondelete='SET NULL'
        )
        op.create_index('ix_aop_project_audit_logs_playbook_id', 'aop_project_audit_logs', ['playbook_id'])

    # approval_threshold_audits (if exists)
    if conn.dialect.has_table(conn, 'approval_threshold_audits'):
        op.add_column('approval_threshold_audits', sa.Column('playbook_id', postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key(
            'fk_approval_threshold_audits_playbook_id',
            'approval_threshold_audits',
            'playbooks',
            ['playbook_id'],
            ['id'],
            ondelete='SET NULL'
        )
        op.create_index('ix_approval_threshold_audits_playbook_id', 'approval_threshold_audits', ['playbook_id'])

    # ======================================================
    # BACKFILL DATA - Set playbook_id for CapEx entities
    # ======================================================

    # Create CapEx playbook if it doesn't exist
    op.execute("""
        INSERT INTO playbooks (id, account_id, name, code, domain, description, is_custom, status, manifest, created_at, updated_at)
        SELECT
            gen_random_uuid(),
            a.id,
            'Capital Expenditure',
            'CAPEX',
            'finance',
            'Capital Expenditure Planning and Approval Playbook',
            false,
            'active',
            '{}'::jsonb,
            now(),
            now()
        FROM accounts a
        WHERE NOT EXISTS (
            SELECT 1 FROM playbooks WHERE code = 'CAPEX' AND account_id = a.id
        )
    """)

    # Backfill capex_proposals
    op.execute("""
        UPDATE capex_proposals cp
        SET playbook_id = p.id
        FROM playbooks p
        WHERE p.code = 'CAPEX'
        AND p.account_id = cp.account_id
        AND cp.playbook_id IS NULL
    """)

    # Backfill aop_projects
    op.execute("""
        UPDATE aop_projects ap
        SET playbook_id = p.id
        FROM playbooks p
        WHERE p.code = 'CAPEX'
        AND p.account_id = ap.account_id
        AND ap.playbook_id IS NULL
    """)

    # Backfill approval_thresholds
    op.execute("""
        UPDATE approval_thresholds at
        SET playbook_id = p.id
        FROM playbooks p
        WHERE p.code = 'CAPEX'
        AND p.account_id = at.account_id
        AND at.playbook_id IS NULL
    """)

    # Backfill capex_attachments (from their proposal's playbook)
    op.execute("""
        UPDATE capex_attachments ca
        SET playbook_id = cp.playbook_id
        FROM capex_proposals cp
        WHERE cp.id = ca.proposal_id
        AND ca.playbook_id IS NULL
    """)

    # Backfill capex_approval_history (from their proposal's playbook)
    op.execute("""
        UPDATE capex_approval_history cah
        SET playbook_id = cp.playbook_id
        FROM capex_proposals cp
        WHERE cp.id = cah.proposal_id
        AND cah.playbook_id IS NULL
    """)

    # Backfill aop_upload_history (set to CAPEX playbook)
    op.execute("""
        UPDATE aop_upload_history auh
        SET playbook_id = p.id
        FROM playbooks p
        WHERE p.code = 'CAPEX'
        AND p.account_id = auh.account_id
        AND auh.playbook_id IS NULL
    """)

    # Backfill audit tables (from their entities) - only if tables exist
    if conn.dialect.has_table(conn, 'capex_proposal_audits'):
        op.execute("""
            UPDATE capex_proposal_audits cpa
            SET playbook_id = cp.playbook_id
            FROM capex_proposals cp
            WHERE cp.id = cpa.proposal_id
            AND cpa.playbook_id IS NULL
        """)

    if conn.dialect.has_table(conn, 'aop_project_audit_logs'):
        op.execute("""
            UPDATE aop_project_audit_logs apal
            SET playbook_id = ap.playbook_id
            FROM aop_projects ap
            WHERE ap.id = apal.entity_id
            AND apal.playbook_id IS NULL
        """)

    if conn.dialect.has_table(conn, 'approval_threshold_audits'):
        op.execute("""
            UPDATE approval_threshold_audits ata
            SET playbook_id = at.playbook_id
            FROM approval_thresholds at
            WHERE at.id = ata.threshold_id
            AND ata.playbook_id IS NULL
        """)

    # ======================================================
    # MAKE MANDATORY for domain entities
    # ======================================================

    # Now that data is backfilled, make playbook_id NOT NULL for domain entities
    op.alter_column('capex_proposals', 'playbook_id', nullable=False)
    op.alter_column('aop_projects', 'playbook_id', nullable=False)
    op.alter_column('capex_attachments', 'playbook_id', nullable=False)
    op.alter_column('capex_approval_history', 'playbook_id', nullable=False)
    op.alter_column('aop_upload_history', 'playbook_id', nullable=False)
    # Keep approval_thresholds nullable (can be global)


def downgrade() -> None:
    conn = op.get_bind()

    # Remove NOT NULL constraint first (for entities that have it)
    op.alter_column('aop_upload_history', 'playbook_id', nullable=True)
    op.alter_column('capex_approval_history', 'playbook_id', nullable=True)
    op.alter_column('capex_attachments', 'playbook_id', nullable=True)
    op.alter_column('aop_projects', 'playbook_id', nullable=True)
    op.alter_column('capex_proposals', 'playbook_id', nullable=True)

    # Drop indexes from audit tables (if they exist)
    if conn.dialect.has_table(conn, 'approval_threshold_audits'):
        op.drop_index('ix_approval_threshold_audits_playbook_id', table_name='approval_threshold_audits')
    if conn.dialect.has_table(conn, 'aop_project_audit_logs'):
        op.drop_index('ix_aop_project_audit_logs_playbook_id', table_name='aop_project_audit_logs')
    if conn.dialect.has_table(conn, 'capex_proposal_audits'):
        op.drop_index('ix_capex_proposal_audits_playbook_id', table_name='capex_proposal_audits')
    op.drop_index('ix_workflow_templates_playbook_id', table_name='workflow_templates')
    op.drop_index('ix_kb_items_playbook_id', table_name='kb_items')
    op.drop_index('ix_aop_upload_history_playbook_id', table_name='aop_upload_history')
    op.drop_index('ix_capex_approval_history_playbook_id', table_name='capex_approval_history')
    op.drop_index('ix_capex_attachments_playbook_id', table_name='capex_attachments')
    op.drop_index('ix_approval_thresholds_playbook_id', table_name='approval_thresholds')
    op.drop_index('ix_aop_projects_playbook_id', table_name='aop_projects')
    op.drop_index('ix_capex_proposals_playbook_id', table_name='capex_proposals')

    # Drop foreign keys from audit tables (if they exist)
    if conn.dialect.has_table(conn, 'approval_threshold_audits'):
        op.drop_constraint('fk_approval_threshold_audits_playbook_id', 'approval_threshold_audits', type_='foreignkey')
    if conn.dialect.has_table(conn, 'aop_project_audit_logs'):
        op.drop_constraint('fk_aop_project_audit_logs_playbook_id', 'aop_project_audit_logs', type_='foreignkey')
    if conn.dialect.has_table(conn, 'capex_proposal_audits'):
        op.drop_constraint('fk_capex_proposal_audits_playbook_id', 'capex_proposal_audits', type_='foreignkey')
    op.drop_constraint('fk_workflow_templates_playbook_id', 'workflow_templates', type_='foreignkey')
    op.drop_constraint('fk_kb_items_playbook_id', 'kb_items', type_='foreignkey')
    op.drop_constraint('fk_aop_upload_history_playbook_id', 'aop_upload_history', type_='foreignkey')
    op.drop_constraint('fk_capex_approval_history_playbook_id', 'capex_approval_history', type_='foreignkey')
    op.drop_constraint('fk_capex_attachments_playbook_id', 'capex_attachments', type_='foreignkey')
    op.drop_constraint('fk_approval_thresholds_playbook_id', 'approval_thresholds', type_='foreignkey')
    op.drop_constraint('fk_aop_projects_playbook_id', 'aop_projects', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_playbook_id', 'capex_proposals', type_='foreignkey')

    # Drop columns from audit tables (if they exist)
    if conn.dialect.has_table(conn, 'approval_threshold_audits'):
        op.drop_column('approval_threshold_audits', 'playbook_id')
    if conn.dialect.has_table(conn, 'aop_project_audit_logs'):
        op.drop_column('aop_project_audit_logs', 'playbook_id')
    if conn.dialect.has_table(conn, 'capex_proposal_audits'):
        op.drop_column('capex_proposal_audits', 'playbook_id')
    op.drop_column('workflow_templates', 'playbook_id')
    op.drop_column('kb_items', 'playbook_id')
    op.drop_column('aop_upload_history', 'playbook_id')
    op.drop_column('capex_approval_history', 'playbook_id')
    op.drop_column('capex_attachments', 'playbook_id')
    op.drop_column('approval_thresholds', 'playbook_id')
    op.drop_column('aop_projects', 'playbook_id')
    op.drop_column('capex_proposals', 'playbook_id')

