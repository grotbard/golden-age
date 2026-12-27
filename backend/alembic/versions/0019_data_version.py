"""data_version, which changes with the data, for the answers that are kept ready

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-27 14:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0019'
down_revision = '0018'
branch_labels = None
depends_on = None

# A later migration that adds a table must watch it too. A test goes over all of them.
TABLES = [
    'bill_counts', 'committees', 'decision_analyses', 'decision_domains', 'decision_subjects', 'decision_tags',
    'decisions', 'earlier_service', 'faction_memberships', 'final_votes', 'knesset_sessions', 'ministries',
    'ministry_ids', 'older_reads', 'people', 'repeal_reviews', 'repeals', 'role_reads', 'roles', 'rulings',
    'service_periods', 'subject_reads', 'sync_runs', 'validity', 'vote_records',
]


def upgrade() -> None:
    op.create_table(
        'data_version',
        sa.Column('writer', sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column('value', sa.Uuid(), nullable=False),
    )
    # A row for each connection that writes, so that no writer waits for another one. Once in a
    # transaction is enough, since nobody else sees the data before it ends.
    op.execute("""
        CREATE FUNCTION data_changed() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF current_setting('golden.changed_in', true) IS DISTINCT FROM pg_current_xact_id()::text THEN
                INSERT INTO data_version VALUES (pg_backend_pid(), gen_random_uuid())
                    ON CONFLICT (writer) DO UPDATE SET value = excluded.value;
                PERFORM set_config('golden.changed_in', pg_current_xact_id()::text, true);
            END IF;
            RETURN NULL;
        END $$
    """)
    for table in TABLES:
        op.execute(f"""
            CREATE TRIGGER data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {table}
            FOR EACH STATEMENT EXECUTE FUNCTION data_changed()
        """)
    op.execute("INSERT INTO data_version VALUES (0, gen_random_uuid())")


def downgrade() -> None:
    op.execute("DROP FUNCTION data_changed CASCADE")
    op.drop_table('data_version')
