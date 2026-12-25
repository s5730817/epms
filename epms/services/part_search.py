import sqlite3
from threading import Lock

from epms.extensions import db
from epms.models import Part


class PartSearchCache:
    def __init__(self):
        self._lock = Lock()
        self._connection = None

    def close(self):
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    def search(self, query):
        with self._lock:
            if self._connection is None:
                parts = db.session.execute(
                    db.select(Part.id, Part.name).order_by(Part.id)
                ).all()
                connection = sqlite3.connect(":memory:", check_same_thread=False)
                try:
                    connection.execute(
                        "CREATE TABLE parts (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
                    )
                    connection.executemany(
                        "INSERT INTO parts (id, name) VALUES (?, ?)", parts
                    )
                    connection.commit()
                except sqlite3.Error:
                    connection.close()
                    raise
                self._connection = connection

            return self._connection.execute(
                "SELECT id, name FROM parts WHERE lower(name) LIKE ? LIMIT 5",
                (f"%{query}%",),
            ).fetchall()

    def add(self, part_id, name):
        with self._lock:
            if self._connection is not None:
                try:
                    with self._connection:
                        self._connection.execute(
                            "INSERT INTO parts (id, name) VALUES (?, ?)",
                            (part_id, name),
                        )
                except sqlite3.Error:
                    self._connection.close()
                    self._connection = None
                    raise
