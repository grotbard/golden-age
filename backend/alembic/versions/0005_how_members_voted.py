"""how members voted

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26 04:45:46.256346
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('legislators',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), autoincrement=False, nullable=False),
    sa.Column('first_name', sa.String(length=128), nullable=False),
    sa.Column('last_name', sa.String(length=128), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('faction_memberships',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('legislator_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('term', sa.Integer(), nullable=False),
    sa.Column('faction_id', sa.Integer(), nullable=False),
    sa.Column('faction_name', sa.String(length=255), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.ForeignKeyConstraint(['legislator_id'], ['legislators.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_faction_memberships_legislator_id'), 'faction_memberships', ['legislator_id'], unique=False)
    op.create_table('final_votes',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('decision_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('external_id', sa.BigInteger(), nullable=False),
    sa.Column('voted_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('method', sa.Enum('electronic', 'roll_call', 'show_of_hands', name='votemethod', native_enum=False, length=16), nullable=False),
    sa.ForeignKeyConstraint(['decision_id'], ['decisions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('decision_id'),
    sa.UniqueConstraint('external_id')
    )
    op.create_table('service_periods',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('legislator_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.ForeignKeyConstraint(['legislator_id'], ['legislators.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_service_periods_legislator_id'), 'service_periods', ['legislator_id'], unique=False)
    op.create_table('vote_records',
    sa.Column('vote_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('legislator_id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('result', sa.Enum('for', 'against', 'abstained', 'present', name='voteresult', native_enum=False, length=16), nullable=False),
    sa.ForeignKeyConstraint(['legislator_id'], ['legislators.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['vote_id'], ['final_votes.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('vote_id', 'legislator_id')
    )
    op.create_index(op.f('ix_vote_records_legislator_id'), 'vote_records', ['legislator_id'], unique=False)
    op.add_column('decisions', sa.Column('vote_checked_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('decisions', 'vote_checked_at')
    op.drop_index(op.f('ix_vote_records_legislator_id'), table_name='vote_records')
    op.drop_table('vote_records')
    op.drop_index(op.f('ix_service_periods_legislator_id'), table_name='service_periods')
    op.drop_table('service_periods')
    op.drop_table('final_votes')
    op.drop_index(op.f('ix_faction_memberships_legislator_id'), table_name='faction_memberships')
    op.drop_table('faction_memberships')
    op.drop_table('legislators')
