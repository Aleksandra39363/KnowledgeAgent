"""Fixtures: one real server per test module (see tests/harness.py)."""
import pytest

from tests.harness import logged_in, start_server


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    db = tmp_path_factory.mktemp("kgp") / "test.sqlite3"
    try:
        base, stop = start_server(str(db))
    except RuntimeError as e:             # Llama mode without Ollama running
        pytest.skip(str(e))
    yield {"base": base, "db": str(db)}
    stop()


@pytest.fixture
def client(server):
    return lambda email=None: logged_in(server["base"], email)
