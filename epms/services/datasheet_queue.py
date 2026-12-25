import errno
import logging
import os
import time
from contextlib import contextmanager
from pathlib import Path

from flask import current_app
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.schema import CreateTable

from epms.extensions import db
from epms.models import DatasheetJob
from epms.services import datasheets

logger = logging.getLogger(__name__)

ERRORS = {
    "unavailable": "The parsing server is unavailable. Upload the datasheet again after starting it.",
    "invalid": "The uploaded file is not a readable text-based PDF.",
    "failed": "The datasheet could not be parsed. Check the server logs.",
}


def ensure_queue_table():
    if db.engine.dialect.name != "sqlite":
        raise RuntimeError("The datasheet queue requires SQLite.")
    with db.engine.begin() as connection:
        connection.execute(CreateTable(DatasheetJob.__table__, if_not_exists=True))


def enqueue(part_id, file, keep_file):
    ensure_queue_table()
    filepath = datasheets.save_file(file)
    if filepath is None:
        return "missing"

    saved = False
    try:
        values = {
            "part_id": part_id,
            "status": "queued",
            "filepath": filepath,
            "file_hash": datasheets.get_hash(filepath),
            "keep_file": keep_file,
            "queued_at": time.time_ns(),
            "duplicate_part_id": None,
            "error": None,
        }
        statement = insert(DatasheetJob).values(**values).on_conflict_do_update(
            index_elements=[DatasheetJob.part_id],
            set_={key: value for key, value in values.items() if key != "part_id"},
            where=DatasheetJob.status.in_(("complete", "failed", "duplicate")),
        )
        result = db.session.execute(statement)
        db.session.commit()
        saved = result.rowcount == 1
        return "queued" if saved else "active"
    finally:
        if not saved:
            datasheets.remove_file(filepath)


@contextmanager
def worker_lock(path):
    with open(path, "a+b") as lockfile:
        if os.name == "nt":
            import msvcrt

            lockfile.seek(0)
            try:
                msvcrt.locking(lockfile.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLOCK):
                    raise RuntimeError("A datasheet worker is already running.") from error
                raise
        else:
            import fcntl

            try:
                fcntl.flock(lockfile.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise RuntimeError("A datasheet worker is already running.") from error
        try:
            yield
        finally:
            if os.name == "nt":
                lockfile.seek(0)
                msvcrt.locking(lockfile.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lockfile.fileno(), fcntl.LOCK_UN)


def recover_interrupted():
    db.session.execute(
        update(DatasheetJob).where(DatasheetJob.status == "running").values(status="queued")
    )
    db.session.commit()


def process_next():
    job = db.session.execute(
        select(DatasheetJob).where(DatasheetJob.status == "queued")
        .order_by(DatasheetJob.queued_at, DatasheetJob.part_id).limit(1)
    ).scalar_one_or_none()
    if job is None:
        return False

    job.status = "running"
    db.session.commit()
    collection = current_app.extensions["mongo_client"]["epms"]["parts"]
    try:
        if not os.path.isfile(job.filepath):
            existing = collection.find_one({"part_id": job.part_id, "file_hash": job.file_hash})
            if existing is None:
                raise FileNotFoundError("Queued datasheet is missing")
            status, duplicate_id = "success", None
        else:
            status, duplicate_id = datasheets.process_file(collection, job.part_id, job.filepath)
            if status == "duplicate" and duplicate_id == job.part_id:
                status, duplicate_id = "success", None
    except Exception:
        logger.exception("Datasheet job failed for part ID %s", job.part_id)
        status, duplicate_id = "failed", None

    if status != "success" or not job.keep_file:
        try:
            os.remove(job.filepath)
        except FileNotFoundError:
            pass
        except OSError:
            logger.exception("Could not remove queued datasheet for part ID %s", job.part_id)
            job.error = "Unable to remove the uploaded file. Check the server logs."
            job.status = "failed"
            db.session.commit()
            return True
        job.filepath = None

    job.status = "complete" if status == "success" else "duplicate" if status == "duplicate" else "failed"
    job.duplicate_part_id = duplicate_id
    job.error = ERRORS.get(status)
    db.session.commit()
    return True


def run_worker():
    ensure_queue_table()
    database = db.engine.url.database
    if not database or database == ":memory:":
        raise RuntimeError("The datasheet worker requires a file-based SQLite database.")
    lock_path = Path(database + ".datasheet-worker.lock")
    with worker_lock(lock_path):
        recover_interrupted()
        logger.info("Datasheet worker started")
        while True:
            if not process_next():
                db.session.remove()
                time.sleep(2)
