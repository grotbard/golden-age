"""laws that the High Court ruled on, and repeals of laws that had not started

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-27 09:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'rulings',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('decision_id', sa.BigInteger(), sa.ForeignKey('decisions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('case_number', sa.String(32), nullable=False),
        sa.Column('ruled_on', sa.Date(), nullable=False),
        sa.Column('effect', sa.String(16), nullable=False),
        sa.Column('effective_on', sa.Date()),
        sa.Column('void_part', sa.Text()),
        sa.Column('checked_on', sa.Date()),
        sa.Column('quote', sa.Text(), nullable=False),
        sa.Column('source_url', sa.Text(), nullable=False),
        sa.Column('basis', sa.String(16), nullable=False),
        sa.Column('confirmed_by', sa.String(64)),
        sa.Column('confirmed_on', sa.Date()),
        sa.UniqueConstraint('decision_id', 'case_number'),
        sa.CheckConstraint("effect IN ('void', 'partly_void', 'postponed', 'frozen')", name='known_effect'),
        sa.CheckConstraint("effect <> 'partly_void' OR void_part IS NOT NULL", name='part_is_named'),
        sa.CheckConstraint("effect <> 'postponed' OR effective_on IS NOT NULL", name='postponed_until'),
        sa.CheckConstraint("effect <> 'frozen' OR checked_on IS NOT NULL", name='frozen_when_checked'),
        sa.CheckConstraint(
            "(basis = 'person') = (confirmed_by IS NOT NULL AND confirmed_on IS NOT NULL)", name='person_confirmed'),
    )
    op.add_column('repeals', sa.Column('before_start', sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    op.drop_column('repeals', 'before_start')
    op.drop_table('rulings')
