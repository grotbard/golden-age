"""Fields of the feed that the archive never keeps, by table and name.

They aren't asked for, and what was stored before a field came onto this list is removed from the
rows and from their earlier versions at the next command. The report says what is left out.
"""

LEFT_OUT: dict[str, frozenset[str]] = {}
