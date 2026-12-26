"""the roles that members held before the 25th Knesset

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-27 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('role_reads', sa.Column('older', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('role_reads', 'older', server_default=None)
    op.add_column('roles', sa.Column('faction_name', sa.Text()))
    op.create_table(
        'earlier_service',
        sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column('person_id', sa.BigInteger(), sa.ForeignKey('people.id', ondelete='CASCADE'), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
    )
    op.create_index('ix_earlier_service_person_id', 'earlier_service', ['person_id'])


def downgrade() -> None:
    op.drop_table('earlier_service')
    # The code of 0016 would take them for roles that are gone from the feed, and stop.
    op.execute("DELETE FROM roles WHERE term < 25")
    op.execute("DELETE FROM ministry_ids WHERE id NOT IN (SELECT ministry_id FROM roles WHERE ministry_id IS NOT NULL)")
    op.execute("DELETE FROM ministries WHERE id NOT IN (SELECT ministry_id FROM ministry_ids)")
    op.execute("DELETE FROM committees WHERE term < 25")
    op.execute("DELETE FROM role_reads WHERE older")
    op.drop_column('roles', 'faction_name')
    op.drop_column('role_reads', 'older')
