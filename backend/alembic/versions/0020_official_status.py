"""what the Knesset's list of laws says became of each

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-28 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0020'
down_revision = '0019'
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
    # So the answers that are kept ready notice a change (migration 0019).
    for table in ('official_statuses', 'status_reads'):
        op.execute(f"""
            CREATE TRIGGER data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {table}
            FOR EACH STATEMENT EXECUTE FUNCTION data_changed()
        """)


def downgrade() -> None:
    op.drop_table('status_reads')
    op.drop_table('official_statuses')
