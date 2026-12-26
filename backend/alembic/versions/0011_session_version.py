"""the version every open session of an account must have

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


def downgrade() -> None:
    op.drop_column('users', 'session_version')
