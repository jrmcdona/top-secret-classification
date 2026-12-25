import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "evals/api")]


@pytest.fixture
def url():
    import run
    u = run.test_database()
    run.reset(u)
    return u
