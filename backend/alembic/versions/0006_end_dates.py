"""laws passed for a limited time

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-26 07:10:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

BigInt = sa.BigInteger().with_variant(sa.Integer(), 'sqlite')


def upgrade() -> None:
    op.create_table('validity',
    sa.Column('id', BigInt, nullable=False),
    sa.Column('decision_id', BigInt, nullable=False),
    sa.Column('scope', sa.Enum('whole', 'part', 'none', name='scope', native_enum=False, length=16), nullable=False),
    sa.Column('valid_until', sa.Date(), nullable=True),
    sa.Column('quote', sa.Text(), nullable=True),
    sa.Column('extended_by_id', BigInt, nullable=True),
    sa.Column('extended_until', sa.Date(), nullable=True),
    sa.Column('basis', sa.Enum('ai', 'person', name='basis', native_enum=False, length=16), nullable=False),
    sa.Column('confirmed_by', sa.String(length=64), nullable=True),
    sa.Column('confirmed_on', sa.Date(), nullable=True),
    sa.CheckConstraint("(basis = 'person') = (confirmed_by IS NOT NULL AND confirmed_on IS NOT NULL)", name='person_confirmed'),
    sa.CheckConstraint("scope <> 'none' OR (valid_until IS NULL AND extended_by_id IS NULL)", name='only_temporary_ends'),
    sa.CheckConstraint('valid_until IS NULL OR quote IS NOT NULL', name='date_is_quoted'),
    sa.CheckConstraint('extended_until IS NULL OR extended_by_id IS NOT NULL', name='extension_has_a_law'),
    sa.ForeignKeyConstraint(['decision_id'], ['decisions.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['extended_by_id'], ['decisions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('decision_id')
    )
    op.create_index(op.f('ix_validity_extended_by_id'), 'validity', ['extended_by_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_validity_extended_by_id'), table_name='validity')
    op.drop_table('validity')
