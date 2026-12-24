import logging
import hashlib
import os

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError
from pypdf.errors import PdfReadError
from .llm_client import parse_document
from werkzeug.utils import secure_filename
from flask import flash

OCR_MIN_CHARS = 50
logger = logging.getLogger(__name__)

def save_file(file):
    if file is None:
        return None
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../uploads")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    if not file and file.filename:
        return None
    filepath = os.path.join(UPLOAD_FOLDER, secure_filename(file.filename))
    file.save(filepath)
    get_hash(filepath)
    return filepath  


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
    if not is_digital_pdf(filepath):
        flash("Something is wrong with the file...")
        remove_file(filepath)
        return None
    part_data = extract_text(filepath)
    if not file_keep:
        remove_file(filepath)
    return part_data
