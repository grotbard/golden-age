"""what the Knesset's list of laws says became of each

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-28 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'official_statuses',
        sa.Column('decision_id', sa.BigInteger(), sa.ForeignKey('decisions.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('entry_id', sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column('status_id', sa.Integer(), nullable=False),
        sa.Column('words', sa.Text(), nullable=False),
        sa.Column('finish_date', sa.Date()),
    )
    op.create_table('status_reads', sa.Column('read_at', sa.DateTime(timezone=True), primary_key=True))


def downgrade() -> None:
    op.drop_table('status_reads')
    op.drop_table('official_statuses')
