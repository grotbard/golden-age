"""the daily sync: its runs, and what is still open about a law

Laws that are already here don't become "new": found_at stays empty for them.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-27 01:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    moment = sa.DateTime(timezone=True)
    json = postgresql.JSONB()
    op.create_table(
        'sync_runs',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('started_at', moment, nullable=False),
        sa.Column('finished_at', moment),
        sa.Column('outcome', sa.String(16), nullable=False),
        sa.Column('laws_checked_at', moment),
        sa.Column('failed', json, nullable=False),
        sa.Column('new', sa.Integer()),
        sa.Column('changed', sa.Integer()),
        sa.Column('missing', sa.Integer()),
        sa.Column('feed_count', sa.Integer()),
        sa.Column('our_count', sa.Integer()),
        sa.Column('retried', sa.Integer()),
        sa.Column('report', json),
    )
    op.add_column('decisions', sa.Column('found_at', moment))
    op.add_column('decisions', sa.Column('awaiting_check', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.alter_column('decisions', 'awaiting_check', server_default=None)
    op.add_column('decisions', sa.Column('missing_since', moment))
    op.add_column('decisions', sa.Column('maybe_repealed_by_id', sa.BigInteger()))
    op.create_foreign_key('decisions_maybe_repealed_by_id_fkey', 'decisions', 'decisions',
                          ['maybe_repealed_by_id'], ['id'], ondelete='SET NULL')
    op.add_column('validity', sa.Column('summary_changed', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.alter_column('validity', 'summary_changed', server_default=None)
    op.add_column('final_votes', sa.Column('feed_updated_at', moment))


def downgrade() -> None:
    op.drop_column('final_votes', 'feed_updated_at')
    op.drop_column('validity', 'summary_changed')
    op.drop_constraint('decisions_maybe_repealed_by_id_fkey', 'decisions', type_='foreignkey')
    for column in ('maybe_repealed_by_id', 'missing_since', 'awaiting_check', 'found_at'):
        op.drop_column('decisions', column)
    op.drop_table('sync_runs')
