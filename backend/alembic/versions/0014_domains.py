"""laws added by hand, and what a law is about

Every law that is already here came from the feed, so it is confirmed. None gets a tag.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-26 20:00:00
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None

DOMAINS = ('finance', 'commerce', 'social', 'health', 'education', 'justice', 'security', 'interior')


def upgrade() -> None:
    op.add_column('decisions', sa.Column('confirmed', sa.Boolean(), server_default=sa.true(), nullable=False))
    op.alter_column('decisions', 'confirmed', server_default=None)
    op.create_table(
        'decision_domains',
        sa.Column('decision_id', sa.BigInteger(), sa.ForeignKey('decisions.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('domain', sa.String(16), primary_key=True),
        # Who set it: 'person' or 'ai'.
        sa.Column('basis', sa.String(16), nullable=False),
        sa.CheckConstraint(f"domain IN ({', '.join(repr(d) for d in DOMAINS)})", name='known_domain'),
    )


def downgrade() -> None:
    # Without the column nothing would hide them from visitors.
    if not context.is_offline_mode():
        # No new one can arrive between the check and the end.
        op.execute("LOCK TABLE decisions IN ACCESS EXCLUSIVE MODE")
        waiting = op.get_bind().scalar(sa.text("SELECT count(*) FROM decisions WHERE NOT confirmed"))
        if waiting:
            raise RuntimeError(
                f"Nothing was changed: {waiting} laws were added by hand and the Knesset's feed doesn't have them yet. "
                "Going back would show them on the site. Remove them first with DELETE /api/laws/by-bill/{bill}."
            )
    op.drop_table('decision_domains')
    op.drop_column('decisions', 'confirmed')
