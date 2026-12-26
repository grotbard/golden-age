"""ends that can come before their date

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-26 22:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('validity', sa.Column('at_latest', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.alter_column('validity', 'at_latest', server_default=None)


def downgrade() -> None:
    op.drop_column('validity', 'at_latest')
