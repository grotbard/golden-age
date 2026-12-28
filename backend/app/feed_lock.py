"""Shows on this computer that the site is asking the Knesset's feed, so that the archive waits.

The archive (../../archive) has no right to read the site's database, where a run is recorded. The
system lets go of the lock when the process ends, however it ends.
"""

import fcntl
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager

log = logging.getLogger(__name__)

# archive/feed.py has the same one.
FEED_LOCK = "/tmp/golden-age-feed.lock"


@contextmanager
def asking_the_feed() -> Iterator[None]:
    """Several can hold it at once. Without it the site asks all the same: the archive is only a guest."""
    file = None
    try:
        file = os.open(FEED_LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        fcntl.flock(file, fcntl.LOCK_SH)
    except OSError as exc:
        log.warning("The feed's lock file can't be used: %s", exc)
    try:
        yield
    finally:
        if file is not None:
            os.close(file)
