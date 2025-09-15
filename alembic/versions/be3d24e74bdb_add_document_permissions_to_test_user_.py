"""Add document permissions to test user roles

Revision ID: be3d24e74bdb
Revises: b6bf75b1eeb9
Create Date: 2025-09-12 23:42:35.338573

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'be3d24e74bdb'
down_revision: Union[str, None] = 'b6bf75b1eeb9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add document and chat permissions to super-admin and finance-manager roles"""
    
    # Get the account ID for example-corp
    account_id = op.get_bind().execute(
        sa.text("SELECT id FROM accounts WHERE slug = 'example-corp'")
    ).scalar()
    
    if not account_id:
        print("Example Corporation account not found, skipping permission setup")
        return
    
    # First, ensure the permissions exist for this account
    op.execute(f"""
        INSERT INTO permissions (id, key, description, account_id, created_at, updated_at)
        VALUES 
            (gen_random_uuid(), 'doc.create', 'Create documents', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'doc.read', 'Read documents', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'doc.update', 'Update documents', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'doc.delete', 'Delete documents', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'doc.ingest', 'Ingest documents', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'doc.publish', 'Publish documents', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'chat.ask', 'Ask questions in chat', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'search.query', 'Perform search queries', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'review.approve', 'Approve reviews', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'admin.train', 'Train models', '{account_id}', NOW(), NOW()),
            (gen_random_uuid(), 'model.manage', 'Manage models', '{account_id}', NOW(), NOW())
        ON CONFLICT (key, account_id) DO NOTHING;
    """)
    
    # Add permissions to super-admin role for the test account
    op.execute("""
        INSERT INTO role_permissions (role_id, permission_id, created_at)
        SELECT 
            r.id,
            p.id,
            NOW()
        FROM roles r
        CROSS JOIN permissions p
        WHERE r.slug = 'super-admin' 
        AND r.account_id = (SELECT id FROM accounts WHERE slug = 'example-corp')
        AND p.key IN (
            'doc.create', 'doc.read', 'doc.update', 'doc.delete', 
            'doc.ingest', 'doc.publish', 'chat.ask', 'search.query',
            'review.approve', 'admin.train', 'model.manage'
        )
        AND NOT EXISTS (
            SELECT 1 FROM role_permissions rp 
            WHERE rp.role_id = r.id AND rp.permission_id = p.id
        );
    """)
    
    # Add document permissions to finance-manager role for the test account
    op.execute("""
        INSERT INTO role_permissions (role_id, permission_id, created_at)
        SELECT 
            r.id,
            p.id,
            NOW()
        FROM roles r
        CROSS JOIN permissions p
        WHERE r.slug = 'finance-manager' 
        AND r.account_id = (SELECT id FROM accounts WHERE slug = 'example-corp')
        AND p.key IN (
            'doc.create', 'doc.read', 'doc.update', 
            'doc.ingest', 'chat.ask', 'search.query'
        )
        AND NOT EXISTS (
            SELECT 1 FROM role_permissions rp 
            WHERE rp.role_id = r.id AND rp.permission_id = p.id
        );
    """)
    
    # Add document permissions to account-admin role for the test account
    op.execute("""
        INSERT INTO role_permissions (role_id, permission_id, created_at)
        SELECT 
            r.id,
            p.id,
            NOW()
        FROM roles r
        CROSS JOIN permissions p
        WHERE r.slug = 'account-admin' 
        AND r.account_id = (SELECT id FROM accounts WHERE slug = 'example-corp')
        AND p.key IN (
            'doc.create', 'doc.read', 'doc.update', 'doc.delete',
            'doc.ingest', 'doc.publish', 'chat.ask', 'search.query'
        )
        AND NOT EXISTS (
            SELECT 1 FROM role_permissions rp 
            WHERE rp.role_id = r.id AND rp.permission_id = p.id
        );
    """)


def downgrade() -> None:
    """Remove document and chat permissions from roles"""
    
    # Remove permissions from all roles for the test account
    op.execute("""
        DELETE FROM role_permissions
        WHERE role_id IN (
            SELECT id FROM roles 
            WHERE account_id = (SELECT id FROM accounts WHERE slug = 'example-corp')
        )
        AND permission_id IN (
            SELECT id FROM permissions 
            WHERE key IN (
                'doc.create', 'doc.read', 'doc.update', 'doc.delete',
                'doc.ingest', 'doc.publish', 'chat.ask', 'search.query',
                'review.approve', 'admin.train', 'model.manage'
            )
            AND account_id = (SELECT id FROM accounts WHERE slug = 'example-corp')
        )
    """)
    
    # Optionally delete the permissions themselves for this account
    op.execute("""
        DELETE FROM permissions 
        WHERE key IN (
            'doc.create', 'doc.read', 'doc.update', 'doc.delete',
            'doc.ingest', 'doc.publish', 'chat.ask', 'search.query',
            'review:approve', 'admin:train', 'model:manage'
        )
        AND account_id = (SELECT id FROM accounts WHERE slug = 'example-corp');
    """)
