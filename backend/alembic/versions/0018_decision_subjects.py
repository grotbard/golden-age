"""the Knesset's own subjects of each law, for its topics

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-27 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'decision_subjects',
        sa.Column('decision_id', sa.BigInteger(), sa.ForeignKey('decisions.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('subject', sa.String(255), primary_key=True),
    )
    op.create_table('subject_reads', sa.Column('read_at', sa.DateTime(timezone=True), primary_key=True))


def downgrade() -> None:
    op.drop_table('subject_reads')
    op.drop_table('decision_subjects')
