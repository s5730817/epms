import io
import subprocess
import sys
from pathlib import Path

import pytest

from epms.extensions import db
from epms.models import Category, DatasheetJob, Part, User
from epms.services import datasheet_queue, pdf_extract


class Collection:
    def __init__(self):
        self.documents = []

    def find_one(self, query):
        return next(
            (document for document in self.documents
             if all(document.get(key) == value for key, value in query.items())),
            None,
        )

    def insert_one(self, document):
        self.documents.append(document)

    def update_one(self, query, update):
        self.find_one(query).update(update["$set"])


class Mongo:
    def __init__(self):
        self.collection = Collection()

    def __getitem__(self, key):
        return self.collection if key == "parts" else self

    def close(self):
        pass


@pytest.fixture
def queue_setup(app, logged_in_client, registered_user, monkeypatch, tmp_path):
    mongo = Mongo()
    monkeypatch.setitem(app.extensions, "mongo_client", mongo)
    monkeypatch.setattr(
        pdf_extract, "__file__", str(tmp_path / "epms" / "services" / "pdf_extract.py")
    )
    monkeypatch.setattr(datasheet_queue.datasheets.llm_client, "is_alive", lambda: True)
    monkeypatch.setattr(datasheet_queue.datasheets, "get_data_from_pdf", lambda path: {"part": "data"})
    with app.app_context():
        db.session.get(User, registered_user).is_admin = True
        category = Category(name="Parts")
        db.session.add(category)
        db.session.flush()
        part = Part(name="Part", cat_id=category.id)
        db.session.add(part)
        db.session.commit()
        part_id = part.id
    return logged_in_client, part_id, mongo


def upload(client, part_id, content=b"%PDF-first", keep=False):
    data = {"part_datasheet": (io.BytesIO(content), "datasheet.pdf")}
    if keep:
        data["file_keep"] = "on"
    return client.post(f"/parts/{part_id}/datasheet", data=data)


@pytest.mark.parametrize(
    ("status", "message"),
    [("queued", b"Queued for parsing."), ("running", b"Parsing in progress.")],
)
def test_active_job_indicator_on_part_page(app, queue_setup, status, message):
    client, part_id, _ = queue_setup
    with app.app_context():
        upload(client, part_id)
        db.session.get(DatasheetJob, part_id).status = status
        db.session.commit()
    with app.app_context():
        page = client.get(f"/parts/{part_id}")
        assert b'class="datasheet-status" role="status"' in page.data
        assert f'data-status="{status}"'.encode() in page.data
        assert page.data.index(message) < page.data.index(b"No data extracted yet.")
        assert b"js/datasheet_status.js" in page.data


def test_queued_upload_survives_logout_and_completes(app, queue_setup):
    client, part_id, mongo = queue_setup
    with app.app_context():
        response = upload(client, part_id)
        assert response.status_code == 302
        job = db.session.get(DatasheetJob, part_id)
        path = Path(job.filepath)
        assert job.status == "queued" and path.exists()
    with app.app_context():
        page = client.get(f"/parts/{part_id}")
        assert b"Queued for parsing." in page.data
        assert b"js/datasheet_status.js" in page.data
        response = client.get(f"/parts/{part_id}/datasheet/status")
        assert response.get_json() == {"status": "queued"}
        assert response.headers["Cache-Control"] == "no-store"
    with app.app_context():
        assert client.post("/logout").status_code == 302
    with app.app_context():
        assert datasheet_queue.process_next()
        db.session.expire_all()
        job = db.session.get(DatasheetJob, part_id)
        assert job.status == "complete"
        assert not path.exists()
        assert mongo.collection.documents[0]["data"] == {"part": "data"}
    with app.app_context():
        assert client.get(f"/parts/{part_id}/datasheet/status").status_code == 302
        assert client.post("/login", data={
            "email": "user@example.com", "password": "Strong-Password1"
        }).status_code == 302
    with app.app_context():
        assert b"Parsing complete." in client.get(f"/parts/{part_id}").data


def test_duplicate_queued_upload_is_rejected_and_cleaned(app, queue_setup):
    client, part_id, _ = queue_setup
    with app.app_context():
        upload(client, part_id)
        original = Path(db.session.get(DatasheetJob, part_id).filepath)
        upload(client, part_id, b"%PDF-second")
        assert db.session.get(DatasheetJob, part_id).filepath == str(original)
        assert list(original.parent.iterdir()) == [original]
    with client.session_transaction() as session:
        assert "already queued" in session["_flashes"][-1][1]


def test_queue_table_is_created_for_existing_database(app, queue_setup):
    client, part_id, _ = queue_setup
    with app.app_context():
        DatasheetJob.__table__.drop(db.engine)
        assert upload(client, part_id).status_code == 302
        assert db.session.get(DatasheetJob, part_id).status == "queued"


@pytest.mark.parametrize("keep", [False, True])
def test_worker_respects_success_retention(app, queue_setup, keep):
    client, part_id, _ = queue_setup
    with app.app_context():
        upload(client, part_id, keep=keep)
        path = Path(db.session.get(DatasheetJob, part_id).filepath)
        assert datasheet_queue.process_next()
        assert db.session.get(DatasheetJob, part_id).status == "complete"
        assert path.exists() is keep


def test_worker_duplicate_and_failure_statuses(app, queue_setup, monkeypatch):
    client, part_id, mongo = queue_setup
    with app.app_context():
        upload(client, part_id, keep=True)
        job = db.session.get(DatasheetJob, part_id)
        path = Path(job.filepath)
        mongo.collection.documents.append({"part_id": 99, "file_hash": job.file_hash})
        assert datasheet_queue.process_next()
        assert job.status == "duplicate" and job.duplicate_part_id == 99
        assert not path.exists()
        upload(client, part_id, b"%PDF-new", keep=True)
        db.session.expire_all()
        job = db.session.get(DatasheetJob, part_id)
        path = Path(job.filepath)
        monkeypatch.setattr(datasheet_queue.datasheets.llm_client, "is_alive", lambda: False)
        assert datasheet_queue.process_next()
        assert job.status == "failed"
        assert "unavailable" in job.error
        assert not path.exists()


def test_worker_reports_unexpected_error_and_cleans_file(app, queue_setup, monkeypatch):
    client, part_id, _ = queue_setup
    with app.app_context():
        upload(client, part_id, keep=True)
        path = Path(db.session.get(DatasheetJob, part_id).filepath)

        def fail(*args):
            raise RuntimeError("unexpected failure")

        monkeypatch.setattr(datasheet_queue.datasheets, "process_file", fail)
        assert datasheet_queue.process_next()
        job = db.session.get(DatasheetJob, part_id)
        assert job.status == "failed"
        assert "could not be parsed" in job.error
        assert not path.exists()


def test_interrupted_job_recovers_after_file_was_saved(app, queue_setup):
    client, part_id, mongo = queue_setup
    with app.app_context():
        upload(client, part_id)
        job = db.session.get(DatasheetJob, part_id)
        path = Path(job.filepath)
        job.status = "running"
        mongo.collection.documents.append({"part_id": part_id, "file_hash": job.file_hash})
        db.session.commit()
        path.unlink()
        datasheet_queue.recover_interrupted()
        assert datasheet_queue.process_next()
        db.session.expire_all()
        assert db.session.get(DatasheetJob, part_id).status == "complete"


def test_worker_runs_queued_jobs_in_order(app, queue_setup):
    client, first_id, mongo = queue_setup
    with app.app_context():
        first = db.session.get(Part, first_id)
        second = Part(name="Second", cat_id=first.cat_id)
        db.session.add(second)
        db.session.commit()
        second_id = second.id
        upload(client, first_id)
        upload(client, second_id, b"%PDF-second")
        assert datasheet_queue.process_next()
        assert db.session.get(DatasheetJob, first_id).status == "complete"
        assert db.session.get(DatasheetJob, second_id).status == "queued"
        assert datasheet_queue.process_next()
        assert [doc["part_id"] for doc in mongo.collection.documents] == [first_id, second_id]
        assert not datasheet_queue.process_next()


def test_worker_process_reads_job_from_file_database(tmp_path, monkeypatch):
    from epms import create_app

    database = tmp_path / "jobs.db"

    class Config:
        TESTING = True
        SECRET_KEY = "test-secret"
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{database.as_posix()}"
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        WTF_CSRF_ENABLED = False
        MONGO_URL = "mongodb://localhost:27017"
        DUMMY_PARSING = True

    app = create_app(Config)
    monkeypatch.setattr(
        pdf_extract, "__file__", str(tmp_path / "epms" / "services" / "pdf_extract.py")
    )
    try:
        with app.app_context():
            db.create_all()
            file = type("Upload", (), {
                "filename": "test.pdf",
                "save": lambda self, path: Path(path).write_bytes(b"%PDF-test"),
            })()
            assert datasheet_queue.enqueue(42, file, False) == "queued"

        code = """
import sys
from epms import create_app
from epms.services import datasheet_queue
class Config:
    SECRET_KEY = 'test-secret'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///' + sys.argv[1]
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MONGO_URL = 'mongodb://localhost:27017'
    DUMMY_PARSING = True
app = create_app(Config)
class Mongo:
    def __getitem__(self, key): return self
app.extensions['mongo_client'] = Mongo()
datasheet_queue.datasheets.process_file = lambda *args: ('success', None)
with app.app_context():
    assert datasheet_queue.process_next()
"""
        result = subprocess.run(
            [sys.executable, "-c", code, database.as_posix()],
            capture_output=True, text=True, timeout=30,
        )
        assert result.returncode == 0, result.stderr
        with app.app_context():
            assert db.session.get(DatasheetJob, 42).status == "complete"
    finally:
        app.extensions["mongo_client"].close()


def test_status_and_upload_require_admin(app, logged_in_client, registered_user):
    with app.app_context():
        category = Category(name="Parts")
        db.session.add(category)
        db.session.flush()
        part = Part(name="Part", cat_id=category.id)
        db.session.add(part)
        db.session.commit()
        part_id = part.id
    with app.app_context():
        assert upload(logged_in_client, part_id).status_code == 403
    with app.app_context():
        assert logged_in_client.get(f"/parts/{part_id}/datasheet/status").status_code == 403


def test_worker_lock_prevents_second_process(tmp_path):
    lock = tmp_path / "queue.lock"
    code = (
        "import sys; from epms.services.datasheet_queue import worker_lock; "
        "lock=worker_lock(sys.argv[1]); lock.__enter__()"
    )
    with datasheet_queue.worker_lock(lock):
        result = subprocess.run([sys.executable, "-c", code, str(lock)],
                                capture_output=True, text=True, timeout=30)
        assert result.returncode != 0
        assert "already running" in result.stderr
    with datasheet_queue.worker_lock(lock):
        pass
