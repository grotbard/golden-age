"""citizens, their encrypted answers, what they agreed to, and what was deleted lately

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-28 16:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def _refuse_if(query: str, why: str) -> None:
    if count := op.get_bind().scalar(sa.text(query)):
        raise SystemExit(f"Nothing was changed: {count} {why}")


# Every name begins with "citizen", so that a load can leave all of them out by one pattern
# (scripts/load.py). They don't have the trigger of 0019: nothing that is kept shows them.
def upgrade() -> None:
    # A load empties the search path, and the function has to find data_version all the same.
    op.execute("ALTER FUNCTION data_changed() SET search_path = public")
    _refuse_if("SELECT count(*) FROM political_profiles",
               "saved views are not encrypted, and a migration has no key to encrypt them with.")
    op.drop_table('political_profiles')
    op.rename_table('users', 'citizens')
    op.execute("ALTER SEQUENCE users_id_seq RENAME TO citizens_id_seq")
    op.execute("ALTER TABLE citizens RENAME CONSTRAINT users_pkey TO citizens_pkey")
    op.execute("ALTER TABLE citizens RENAME CONSTRAINT users_google_sub_key TO citizens_google_sub_key")
    op.alter_column('citizens', 'email', nullable=True)
    op.alter_column('citizens', 'google_sub', nullable=True)
    op.add_column('citizens', sa.Column('phone', sa.String(20), unique=True))
    op.create_check_constraint('a_way_in', 'citizens', 'google_sub IS NOT NULL OR phone IS NOT NULL')
    op.create_table(
        'citizen_answers',
        sa.Column('citizen_id', sa.BigInteger(), sa.ForeignKey('citizens.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('sealed', sa.Text(), nullable=False),
        sa.Column('revision', sa.Uuid(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        'citizen_consents',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('citizen_id', sa.BigInteger(), sa.ForeignKey('citizens.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('kind', sa.String(32), nullable=False),
        sa.Column('version', sa.String(32), nullable=False),
        sa.Column('given_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('withdrawn_at', sa.DateTime(timezone=True)),
    )
    op.create_table(
        'citizen_deletions',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        # Without a link: the citizen may be gone.
        sa.Column('citizen_id', sa.BigInteger(), nullable=False),
        sa.Column('what', sa.String(16), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        'citizen_home',
        sa.Column('id', sa.SmallInteger(), primary_key=True, autoincrement=False),
        sa.Column('home', sa.String(32)),
        sa.Column('emptied_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint('id = 1', name='one_home'),
    )
    op.execute("INSERT INTO citizen_home (id) VALUES (1)")


def downgrade() -> None:
    _refuse_if("SELECT count(*) FROM citizen_answers", "saved answers would be lost.")
    _refuse_if("SELECT count(*) FROM citizens WHERE google_sub IS NULL OR email IS NULL",
               "accounts have no Google sign-in or no email, which the older version needs.")
    op.execute("ALTER FUNCTION data_changed() RESET search_path")
    op.drop_table('citizen_home')
    op.drop_table('citizen_deletions')
    op.drop_table('citizen_consents')
    op.drop_table('citizen_answers')
    op.drop_constraint('a_way_in', 'citizens')
    op.drop_column('citizens', 'phone')
    op.alter_column('citizens', 'google_sub', nullable=False)
    op.alter_column('citizens', 'email', nullable=False)
    op.execute("ALTER TABLE citizens RENAME CONSTRAINT citizens_google_sub_key TO users_google_sub_key")
    op.execute("ALTER TABLE citizens RENAME CONSTRAINT citizens_pkey TO users_pkey")
    op.execute("ALTER SEQUENCE citizens_id_seq RENAME TO users_id_seq")
    op.rename_table('citizens', 'users')
    op.create_table(
        'political_profiles',
        sa.Column('user_id', sa.BigInteger(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('positions', postgresql.JSONB(), nullable=False),
        sa.Column('origin', sa.String(32), nullable=False),
        sa.Column('consented_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
