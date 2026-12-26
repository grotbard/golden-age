"""end dates read in the published law

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-26 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('validity', sa.Column('law_url', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('validity', 'law_url')
