"""Which tables are of citizens, by their names and by what the database itself links to them."""

from .models import Base

PREFIX = "citizen"
KNOWN = sorted(name for name in Base.metadata.tables if name.startswith(PREFIX))

# Also what links to them through another table, whatever it is called.
FIND = f"""
    WITH RECURSIVE account(id) AS (
        SELECT oid FROM pg_catalog.pg_class
        WHERE relkind IN ('r', 'p') AND relnamespace = 'public'::regnamespace AND relname LIKE '{PREFIX}%'
        UNION SELECT conrelid FROM pg_catalog.pg_constraint JOIN account ON confrelid = id WHERE contype = 'f'
    ) SELECT relname FROM account JOIN pg_catalog.pg_class ON oid = id ORDER BY relname
"""
