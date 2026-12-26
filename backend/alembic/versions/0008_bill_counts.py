"""counts of private bills

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-26 14:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('bill_counts',
    sa.Column('term', sa.Integer(), autoincrement=False, nullable=False),
    sa.Column('submitted', sa.Integer(), nullable=False),
    sa.Column('passed', sa.Integer(), nullable=False),
    sa.Column('merged', sa.Integer(), nullable=False),
    sa.Column('merged_into_passed', sa.Integer(), nullable=False),
    sa.Column('source_url', sa.Text(), nullable=False),
    sa.Column('checked_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('term')
    )


def downgrade() -> None:
    op.drop_table('bill_counts')
