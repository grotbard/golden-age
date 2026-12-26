"""a session version, emails that two accounts may share, and no pictures

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-26 23:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('session_version', sa.Integer(), server_default='0', nullable=False))
    op.alter_column('users', 'session_version', server_default=None)
    op.drop_constraint('users_email_key', 'users', type_='unique')
    op.drop_column('users', 'picture_url')


def downgrade() -> None:
    shared = op.get_bind().scalar(sa.text(
        'SELECT count(*) FROM (SELECT email FROM users GROUP BY email HAVING count(*) > 1) AS shared'))
    if shared:
        raise RuntimeError(
            f'{shared} email(s) belong to more than one account, which revision 0010 does not allow. '
            'Nothing was changed. No account is deleted to make this possible.')
    op.add_column('users', sa.Column('picture_url', sa.Text(), nullable=True))
    op.create_unique_constraint('users_email_key', 'users', ['email'])
    op.drop_column('users', 'session_version')
