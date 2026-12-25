from pathlib import Path

import pytest

from pdfminer.pdfparser import PDFSyntaxError
from pypdf.errors import PdfReadError

from epms.services import pdf_extract
from epms.services import datasheets


class FakePdf:
    def __init__(self, pages):
        self.pages = pages

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


class FakePage:
    def __init__(self, text):
        self.text = text

    def extract_text(self):
        return self.text


def test_is_digital_pdf_rejects_pages_without_meaningful_text(tmp_path, monkeypatch):
    filepath = tmp_path / "blank.pdf"
    filepath.write_bytes(b"%PDF-blank")
    monkeypatch.setattr(
        pdf_extract.pdfplumber,
        "open",
        lambda path: FakePdf([FakePage("Not enough text")]),
    )

    assert pdf_extract.is_digital_pdf(filepath) is False


@pytest.mark.parametrize(
    "error", [OSError("read failed"), PDFSyntaxError("bad PDF"), PdfReadError("bad PDF")]
)
def test_is_digital_pdf_handles_expected_reader_errors(
    tmp_path, monkeypatch, error
):
    filepath = tmp_path / "broken.pdf"
    filepath.write_bytes(b"%PDF-broken")

    def raise_error(path):
        raise error

    monkeypatch.setattr(pdf_extract.pdfplumber, "open", raise_error)

    assert pdf_extract.is_digital_pdf(filepath) is False


def test_is_digital_pdf_does_not_hide_unexpected_errors(tmp_path, monkeypatch):
    filepath = tmp_path / "broken.pdf"
    filepath.write_bytes(b"%PDF-broken")

    def raise_error(path):
        raise ValueError("unexpected")

    monkeypatch.setattr(pdf_extract.pdfplumber, "open", raise_error)

    with pytest.raises(ValueError, match="unexpected"):
        pdf_extract.is_digital_pdf(filepath)


def test_extract_text_rejects_pdf_without_meaningful_text(monkeypatch):
    monkeypatch.setattr(
        pdf_extract.pdfplumber,
        "open",
        lambda path: FakePdf([FakePage("Short text")]),
    )
    monkeypatch.setattr(
        pdf_extract,
        "parse_document",
        lambda text: {"description": text},
    )

    assert pdf_extract.extract_text("short.pdf") is None


def test_save_file_uses_a_unique_path_for_repeated_filenames(tmp_path, monkeypatch):
    monkeypatch.setattr(
        pdf_extract,
        "__file__",
        str(tmp_path / "epms" / "modules" / "pdf_extract.py"),
    )

    def save_bytes(content):
        return lambda self, path: Path(path).write_bytes(content)

    first = pdf_extract.save_file(
        type("Upload", (), {"filename": "datasheet.pdf", "save": save_bytes(b"first")})()
    )
    second = pdf_extract.save_file(
        type("Upload", (), {"filename": "datasheet.pdf", "save": save_bytes(b"second")})()
    )

    assert first != second
    assert Path(first).read_bytes() == b"first"
    assert Path(second).read_bytes() == b"second"


@pytest.mark.parametrize("filename", ["", None, "../"])
def test_save_file_rejects_empty_or_unsafe_filename(tmp_path, monkeypatch, filename):
    monkeypatch.setattr(
        pdf_extract,
        "__file__",
        str(tmp_path / "epms" / "modules" / "pdf_extract.py"),
    )
    upload = type("Upload", (), {"filename": filename})()

    assert pdf_extract.save_file(upload) is None


def test_save_file_removes_partial_upload_when_saving_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(
        pdf_extract,
        "__file__",
        str(tmp_path / "epms" / "modules" / "pdf_extract.py"),
    )

    def fail_save(self, path):
        with open(path, "wb") as uploaded_file:
            uploaded_file.write(b"partial")
        raise OSError("upload failed")

    upload = type("Upload", (), {"filename": "datasheet.pdf", "save": fail_save})()

    with pytest.raises(OSError, match="upload failed"):
        pdf_extract.save_file(upload)

    upload_dir = tmp_path / "uploads"
    assert list(upload_dir.iterdir()) == []


@pytest.mark.parametrize("file_keep", [False, True])
def test_upload_removes_file_when_parsing_fails(
    tmp_path, monkeypatch, file_keep
):
    filepath = tmp_path / "datasheet.pdf"
    filepath.write_bytes(b"%PDF-")
    monkeypatch.setattr(pdf_extract, "is_digital_pdf", lambda path: True)
    monkeypatch.setattr(pdf_extract, "extract_text", lambda path: None)
    monkeypatch.setattr(datasheets, "save_file", lambda file: filepath)
    monkeypatch.setattr(datasheets.llm_client, "is_alive", lambda: True)
    collection = type("Collection", (), {"find_one": lambda self, query: None})()

    assert datasheets.process_upload(collection, 1, None, file_keep) == ("failed", None)
    assert not filepath.exists()


@pytest.mark.parametrize("file_keep", [False, True])
def test_upload_keeps_file_only_after_success_when_requested(
    tmp_path, monkeypatch, file_keep
):
    filepath = tmp_path / "datasheet.pdf"
    filepath.write_bytes(b"%PDF-")
    monkeypatch.setattr(pdf_extract, "is_digital_pdf", lambda path: True)
    monkeypatch.setattr(pdf_extract, "extract_text", lambda path: {"part": "data"})
    monkeypatch.setattr(datasheets, "save_file", lambda file: filepath)
    monkeypatch.setattr(datasheets.llm_client, "is_alive", lambda: True)
    collection = type(
        "Collection", (),
        {"find_one": lambda self, query: None, "insert_one": lambda self, document: None},
    )()

    assert datasheets.process_upload(collection, 1, None, file_keep) == ("success", None)
    assert filepath.exists() is file_keep


def test_upload_removes_duplicate_even_when_file_should_be_kept(tmp_path, monkeypatch):
    filepath = tmp_path / "datasheet.pdf"
    filepath.write_bytes(b"%PDF-")
    monkeypatch.setattr(datasheets, "save_file", lambda file: filepath)
    collection = type(
        "Collection", (), {"find_one": lambda self, query: {"part_id": 42}}
    )()

    assert datasheets.process_upload(collection, 1, None, True) == ("duplicate", 42)
    assert not filepath.exists()


def test_upload_updates_existing_part_data(tmp_path, monkeypatch):
    filepath = tmp_path / "datasheet.pdf"
    filepath.write_bytes(b"%PDF-")
    monkeypatch.setattr(datasheets, "save_file", lambda file: filepath)
    monkeypatch.setattr(datasheets.llm_client, "is_alive", lambda: True)
    monkeypatch.setattr(datasheets, "get_data_from_pdf", lambda path: {"voltage": "5V"})

    class Collection:
        def find_one(self, query):
            return {"part_id": 1} if "part_id" in query else None

        def update_one(self, query, update):
            self.query = query
            self.update = update

    collection = Collection()
    assert datasheets.process_upload(collection, 1, None, True) == ("success", None)
    assert collection.query == {"part_id": 1}
    assert collection.update["$set"]["data"] == {"voltage": "5V"}
    assert collection.update["$set"]["file_hash"] == pdf_extract.get_hash(filepath)
    assert filepath.exists()
