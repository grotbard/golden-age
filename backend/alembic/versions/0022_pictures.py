"""photos of members and logos of parties

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-28 20:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0022'
down_revision = '0021'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'picture_files',
        sa.Column('tag', sa.String(32), primary_key=True),
        sa.Column('body', sa.LargeBinary(), nullable=False),
        sa.Column('logo', sa.Boolean(), nullable=False),
    )
    # A WebP doesn't get smaller, so the database needn't try at every write.
    op.execute("ALTER TABLE picture_files ALTER COLUMN body SET STORAGE EXTERNAL")
    op.create_table(
        'pictures',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('person_id', sa.BigInteger(), unique=True),
        sa.Column('party', sa.String(32)),
        sa.Column('place', sa.SmallInteger(), nullable=False),
        sa.Column('tag', sa.String(32), sa.ForeignKey('picture_files.tag'), nullable=False),
        sa.Column('small_tag', sa.String(32), sa.ForeignKey('picture_files.tag')),
        sa.Column('width', sa.Integer(), nullable=False),
        sa.Column('height', sa.Integer(), nullable=False),
        sa.Column('author', sa.String(255), nullable=False),
        sa.Column('year', sa.String(32)),
        sa.Column('licence', sa.String(32), nullable=False),
        sa.Column('page', sa.BigInteger(), nullable=False),
        sa.Column('source_sha256', sa.String(64), nullable=False),
        sa.Column('read_on', sa.Date(), nullable=False),
        sa.CheckConstraint('(person_id IS NULL) <> (party IS NULL)', name='a_person_or_a_party'),
        sa.UniqueConstraint('party', 'place'),
    )
    # The list of members shows the addresses (migration 0019).
    for table in ('picture_files', 'pictures'):
        op.execute(f"""
            CREATE TRIGGER data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {table}
            FOR EACH STATEMENT EXECUTE FUNCTION data_changed()
        """)


def downgrade() -> None:
    op.drop_table('pictures')
    op.drop_table('picture_files')
