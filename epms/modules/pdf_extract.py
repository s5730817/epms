import logging
import hashlib
import os
import tempfile

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError
from pypdf.errors import PdfReadError
from .llm_client import parse_document
from werkzeug.utils import secure_filename
from flask import flash

OCR_MIN_CHARS = 50
logger = logging.getLogger(__name__)

def save_file(file):
    if file is None or not file.filename:
        return None
    safe_filename = secure_filename(file.filename)
    if not safe_filename:
        return None

    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../uploads")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    extension = os.path.splitext(safe_filename)[1]
    file_descriptor, filepath = tempfile.mkstemp(
        prefix="datasheet-",
        suffix=extension,
        dir=UPLOAD_FOLDER,
    )
    os.close(file_descriptor)
    try:
        file.save(filepath)
        return filepath
    except Exception:
        remove_file(filepath)
        raise


def get_hash(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(1024 * 1024):  # 1 MB chunks
            h.update(chunk)
    return h.hexdigest()


def remove_file(filepath):
    try:
        os.remove(filepath)
        logger.info("Uploaded file deleted successfully")
    except FileNotFoundError:
        logger.debug("Uploaded file was already absent")
    except OSError as e:
        logger.warning("Unable to delete uploaded file (%s)", type(e).__name__)


def is_digital_pdf(filepath):
    pdf_type = None
    try:
        with open(filepath, "rb") as file:
            if file.read(5) != b"%PDF-":
                return False
        with pdfplumber.open(filepath) as file:
            for page in file.pages[:5]:
                text = (page.extract_text() or "").strip()
                if len(text) >= OCR_MIN_CHARS:
                    pdf_type = "digital"
        return pdf_type == "digital"
    except (OSError, PDFSyntaxError, PdfReadError):
        return False


def extract_text(filepath):
    part_data = {}
    has_meaningful_text = False
    with pdfplumber.open(filepath) as pdf:
        # Parsed page by page, as the model's context window is small (2048 tokens)
        for page in pdf.pages:
            text = (page.extract_text() or "").strip()
            if not text:
                continue
            if len(text) >= OCR_MIN_CHARS:
                has_meaningful_text = True
            page_data = parse_document(text)
            if not isinstance(page_data, dict):
                return None
            for key, value in page_data.items():
                part_data.setdefault(key, value)
    return part_data if has_meaningful_text else None


def get_data_from_pdf(filepath, file_keep):
    parsed_successfully = False
    try:
        if not is_digital_pdf(filepath):
            flash("Something is wrong with the file...")
            return None
        part_data = extract_text(filepath)
        if part_data is None:
            return None
        parsed_successfully = True
        return part_data
    finally:
        if not file_keep or not parsed_successfully:
            remove_file(filepath)
