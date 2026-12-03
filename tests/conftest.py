import pytest

from desk import db, sample


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.ensure_account(c, "acme", "acme (synthetic test account)", "USD")
    yield c
    c.close()


@pytest.fixture(scope="session")
def demo_db_path(tmp_path_factory):
    """The real sample loaded once (with the held-back Meta week) for read-only tests."""
    path = tmp_path_factory.mktemp("demo") / "demo.sqlite3"
    c = db.connect(path)
    sample.load_sample(c)
    c.close()
    return path


@pytest.fixture
def demo(demo_db_path):
    c = db.connect(demo_db_path)
    yield c
    c.close()
