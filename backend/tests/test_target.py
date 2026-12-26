import os
import subprocess
import sys

import pytest

from app.configuration import settings
from scripts.target import confirm_target

URL = "postgresql+asyncpg://golden:s3cret@localhost:1/golden_age"  # nothing listens on port 1


@pytest.fixture
def database(monkeypatch):
    monkeypatch.setattr(settings.database, "url", URL)


@pytest.mark.parametrize("name,message", [(None, "add: --db golden_age"), ("golden_age_test", "point to golden_age")])
def test_stops_unless_the_database_is_named(database, capsys, name, message):
    with pytest.raises(SystemExit, match=message):
        confirm_target(name)
    printed = capsys.readouterr().out
    assert "localhost:1/golden_age" in printed and "s3cret" not in printed


def test_goes_on_when_the_name_matches(database):
    confirm_target("golden_age")


@pytest.mark.parametrize("command", [
    ["-m", "scripts.ingest"],
    ["-m", "scripts.sync"],
    ["-m", "scripts.votes"],
    ["-m", "scripts.sessions"],
    ["-m", "scripts.bills"],
    ["-m", "scripts.tag", "--limit", "1"],
    ["-m", "alembic", "upgrade", "head"],
    ["-m", "alembic", "downgrade", "base"],
    ["-m", "alembic", "stamp", "head"],
])
def test_every_command_that_writes_asks(command):
    run = subprocess.run([sys.executable, *command], capture_output=True, text=True,
                         env=os.environ | {"GOLDEN_DB__URL": URL})
    assert run.returncode != 0
    assert "Nothing was written" in run.stderr
    assert "s3cret" not in run.stdout + run.stderr
