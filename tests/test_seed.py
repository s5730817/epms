import pytest

from epms.seed import seed_db


def test_seed_cancellation_does_not_reset_database(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda: "n")

    class Database:
        def drop_all(self):
            pytest.fail("database must not be reset")

    seed_db(Database())


def test_seed_accepts_yes_before_reset(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda: "YES")

    class Database:
        def drop_all(self):
            raise RuntimeError("reset reached")

    with pytest.raises(RuntimeError, match="reset reached"):
        seed_db(Database())
