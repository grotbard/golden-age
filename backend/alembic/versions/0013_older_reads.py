"""when the laws of each older Knesset were last read

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-26 15:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'older_reads',
        sa.Column('term', sa.SmallInteger(), primary_key=True, autoincrement=False),
        sa.Column('read_at', sa.DateTime(timezone=True)),
        sa.Column('failing_since', sa.DateTime(timezone=True)),
        sa.Column('error', sa.Text()),
    )


def downgrade() -> None:
    op.drop_table('older_reads')
