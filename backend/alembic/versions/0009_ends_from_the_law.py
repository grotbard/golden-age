"""ends read in the published law, and what came after a temporary law

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-26 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None

BigInt = sa.BigInteger().with_variant(sa.Integer(), 'sqlite')
STEPS = ('extended', 'permanent', 'permanent_changed', 'permanent_identical', 'renewed', 'replaced')
ONLY_TEMPORARY = "scope <> 'none' OR (valid_until IS NULL AND extended_by_id IS NULL{})"


def upgrade() -> None:
    step = sa.Enum(*STEPS, name='step', native_enum=False, length=32)
    op.add_column('validity', sa.Column('law_url', sa.Text(), nullable=True))
    op.add_column('validity', sa.Column('summary_until', sa.Date(), nullable=True))
    op.add_column('validity', sa.Column('followed_by_id', BigInt, nullable=True))
    op.add_column('validity', sa.Column('outcome', step, nullable=True))
    op.add_column('validity', sa.Column('followed_until', sa.Date(), nullable=True))
    op.add_column('validity', sa.Column('followed_at_latest', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.alter_column('validity', 'followed_at_latest', server_default=None)
    op.add_column('validity', sa.Column('next_id', BigInt, nullable=True))
    op.add_column('validity', sa.Column('next_step', step, nullable=True))
    for column in ('followed_by_id', 'next_id'):
        op.create_foreign_key(f'validity_{column}_fkey', 'validity', 'decisions', [column], ['id'], ondelete='CASCADE')
        op.create_index(f'ix_validity_{column}', 'validity', [column], unique=False)
    op.create_check_constraint(
        'outcome_has_a_law', 'validity',
        "(followed_by_id IS NULL) = (outcome IS NULL) AND (next_id IS NULL) = (next_step IS NULL)"
        " AND (outcome IS NULL OR outcome <> 'extended')"
        " AND (followed_until IS NULL OR outcome IN ('renewed', 'replaced'))",
    )
    op.drop_constraint('only_temporary_ends', 'validity', type_='check')
    op.create_check_constraint(
        'only_temporary_ends', 'validity',
        ONLY_TEMPORARY.format(' AND next_id IS NULL AND followed_by_id IS NULL'),
    )


def downgrade() -> None:
    op.drop_constraint('only_temporary_ends', 'validity', type_='check')
    op.create_check_constraint('only_temporary_ends', 'validity', ONLY_TEMPORARY.format(''))
    op.drop_constraint('outcome_has_a_law', 'validity', type_='check')
    for column in ('next_step', 'next_id', 'followed_at_latest', 'followed_until', 'outcome', 'followed_by_id',
                   'summary_until', 'law_url'):
        op.drop_column('validity', column)
