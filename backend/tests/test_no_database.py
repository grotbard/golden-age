import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).parent.parent
SCRIPTS = sorted(p.stem for p in (BACKEND / "scripts").glob("*.py") if p.stem not in {"__init__", "target"})
ALEMBIC = ["-m", "alembic", "-c", str(BACKEND / "alembic.ini")]


@pytest.mark.parametrize("address", [None, "", " "])
@pytest.mark.parametrize("command", [
    # Every script, those that only read too, and any added later.
    *(["-m", f"scripts.{name}"] for name in SCRIPTS),
    [*ALEMBIC, "upgrade", "head"],
    [*ALEMBIC, "current"],
    [*ALEMBIC, "check"],
    ["-m", "uvicorn", "app.main:app", "--port", "0"],
], ids=lambda c: " ".join(a for a in c if "/" not in a))
def test_nothing_runs_without_an_address(tmp_path, command, address):
    env = {k: v for k, v in os.environ.items() if k not in {"GOLDEN_DB__URL", "DATABASE_URL"}}
    if address is not None:
        env["GOLDEN_DB__URL"] = address
    # Outside backend/, so a developer's own .env is not found.
    (tmp_path / "alembic").symlink_to(BACKEND / "alembic")
    run = subprocess.run([sys.executable, *command], cwd=tmp_path, capture_output=True, text=True, timeout=30,
                         env=env | {"PYTHONPATH": str(BACKEND)})
    assert run.returncode != 0
    assert "No database address, so nothing was run. Set GOLDEN_DB__URL" in run.stderr
    assert "Traceback" not in run.stderr
