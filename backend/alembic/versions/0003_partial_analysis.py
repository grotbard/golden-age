"""record rejected tags

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('decisions', sa.Column('analysis_partial', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('decision_analyses', sa.Column(
        'rejected_tags', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'),
        server_default='[]', nullable=False))


def downgrade() -> None:
    op.drop_column('decision_analyses', 'rejected_tags')
    op.drop_column('decisions', 'analysis_partial')
