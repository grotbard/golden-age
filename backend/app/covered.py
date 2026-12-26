"""Which Knessets the site follows closely.

The names, dates, summaries and documents of laws are for every Knesset. Everything else is
for the 25th on: votes, sessions, bill counts, repeals, end dates, analyses and the charts.
Nobody has checked whether an older law was changed, repealed or ended since.
"""

from datetime import date

from sqlalchemy import and_

from .models import Decision, DecisionSource

# The browser has the same number: frontend/src/lib/covered.ts.
FIRST_COVERED_TERM = 25
# The day it began.
FIRST_COVERED_DAY = date(2022, 11, 15)


def is_covered(term: int | None) -> bool:
    return term is not None and term >= FIRST_COVERED_TERM


# The same as a condition on `decisions`.
COVERED = and_(Decision.source == DecisionSource.knesset_law, Decision.term >= FIRST_COVERED_TERM)
