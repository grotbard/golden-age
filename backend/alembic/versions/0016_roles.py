"""the roles that people held in the Knesset and the government

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-27 12:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.rename_table('legislators', 'people')
    op.add_column('people', sa.Column('gender', sa.String(16)))
    op.create_table(
        'committees',
        sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('term', sa.SmallInteger(), nullable=False),
        sa.Column('kind', sa.String(64), nullable=False),
        sa.Column('parent_id', sa.BigInteger(), sa.ForeignKey('committees.id')),
    )
    op.create_table(
        'ministries',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('name', sa.Text(), nullable=False),
    )
    op.create_table(
        'ministry_ids',
        sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column('ministry_id', sa.BigInteger(), sa.ForeignKey('ministries.id'), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
    )
    op.create_index('ix_ministry_ids_ministry_id', 'ministry_ids', ['ministry_id'])
    op.create_table(
        'roles',
        sa.Column('id', sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column('person_id', sa.BigInteger(), sa.ForeignKey('people.id'), nullable=False),
        sa.Column('kind', sa.String(32), nullable=False),
        sa.Column('title', sa.Text(), nullable=False),
        sa.Column('term', sa.SmallInteger(), nullable=False),
        sa.Column('government', sa.SmallInteger()),
        sa.Column('committee_id', sa.BigInteger(), sa.ForeignKey('committees.id')),
        sa.Column('ministry_id', sa.BigInteger(), sa.ForeignKey('ministry_ids.id')),
        sa.Column('acting', sa.Boolean(), nullable=False),
        sa.Column('faction_id', sa.Integer()),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('prime_minister', 'alternate_prime_minister', 'acting_prime_minister', 'deputy_prime_minister',"
            " 'minister', 'deputy_minister', 'speaker', 'acting_speaker', 'deputy_speaker', 'opposition_head',"
            " 'coalition_chair', 'faction_chair', 'committee_chair', 'committee_member', 'committee_substitute',"
            " 'committee_observer')", name='known_kind'),
        sa.CheckConstraint('start_date <= end_date', name='in_order'),
        sa.CheckConstraint("(kind LIKE 'committee_%') = (committee_id IS NOT NULL)", name='committee_of_its_roles'),
        sa.CheckConstraint(
            "ministry_id IS NULL OR kind IN ('minister', 'deputy_minister') OR kind LIKE '%prime_minister'",
            name='ministry_of_its_roles'),
        sa.CheckConstraint(
            "NOT (kind IN ('minister', 'deputy_minister') OR kind LIKE '%prime_minister')"
            " OR ministry_id IS NOT NULL OR title LIKE '%בלי תיק%'", name='minister_has_ministry'),
        sa.CheckConstraint("faction_id IS NULL OR kind = 'faction_chair'", name='faction_of_its_chair'),
    )
    for column in ('person_id', 'committee_id', 'ministry_id'):
        op.create_index(f'ix_roles_{column}', 'roles', [column])
    op.add_column('sync_runs', sa.Column('roles_checked_at', sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column('sync_runs', 'roles_checked_at')
    for table in ('roles', 'ministry_ids', 'ministries', 'committees'):
        op.drop_table(table)
    # Ministers who were never members are here only for their roles.
    op.execute("DELETE FROM people WHERE id NOT IN (SELECT legislator_id FROM service_periods)")
    op.drop_column('people', 'gender')
    op.rename_table('people', 'legislators')
