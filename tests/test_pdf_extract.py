import pytest

from pdfminer.pdfparser import PDFSyntaxError
from pypdf.errors import PdfReadError

from epms.modules import pdf_extract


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
