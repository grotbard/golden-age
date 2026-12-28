"""people without their gender, which nothing reads or shows

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-28 21:10:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column('people', 'gender')


def downgrade() -> None:
    # Only the column. What it had is in the backup.
    op.add_column('people', sa.Column('gender', sa.String(16)))
