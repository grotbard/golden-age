"""members of the Knessets before the 25th: their factions, and no row of theirs without an end

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-28 21:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Null in the rows that are there, until the older roles are read again.
    op.add_column('earlier_service', sa.Column('term', sa.SmallInteger()))
    op.create_table(
        'earlier_factions',
        sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column('person_id', sa.BigInteger(), sa.ForeignKey('people.id', ondelete='CASCADE'), nullable=False),
        sa.Column('term', sa.SmallInteger(), nullable=False),
        sa.Column('faction_id', sa.Integer(), nullable=False),
        sa.Column('faction_name', sa.Text(), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
    )
    op.create_index('ix_earlier_factions_person_id', 'earlier_factions', ['person_id'])
    # What still runs is stored as date.max, which PostgreSQL calls infinity. It is later than any day.
    op.create_check_constraint('it_ended', 'earlier_service', "end_date < '9999-12-31'")
    op.create_check_constraint('it_ended', 'earlier_factions', "end_date < '9999-12-31'")
    op.create_check_constraint('earlier_ones_ended', 'roles', "term >= 25 OR end_date < '9999-12-31'")
    # As in migration 0019.
    op.execute("""
        CREATE TRIGGER data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON earlier_factions
        FOR EACH STATEMENT EXECUTE FUNCTION data_changed()
    """)


def downgrade() -> None:
    op.drop_constraint('earlier_ones_ended', 'roles')
    op.drop_table('earlier_factions')
    op.drop_constraint('it_ended', 'earlier_service')
    op.drop_column('earlier_service', 'term')
