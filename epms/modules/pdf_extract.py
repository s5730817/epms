import pdfplumber
from .llm_client import parse_document
import os
from werkzeug.utils import secure_filename
import hashlib

OCR_MIN_CHARS = 50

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
        print(f"File '{filepath}' deleted successfully.")
    except FileNotFoundError:
        print(f"File '{filepath}' does not exist.")
    except OSError as e:
        print(f"Error deleting file: {e}")


def is_pdf(filepath):
    with open(filepath, "rb") as file:
        return file.read(5) == b"%PDF-"


# Checks whether the file is scanned or digital
def check_pdf_type(file):
    # Also need to check for magic bytes
    for page in file.pages[:5]:
        text = (page.extract_text() or '').strip()
        if len(text) >= OCR_MIN_CHARS:
            return "digital"
    return "scanned"


def extract_text(filepath):
    part_data = {}
    with pdfplumber.open(filepath) as pdf:
        # Parsed page by page, as the model's context window is small (2048 tokens)
        for page in pdf.pages:
            text = (page.extract_text() or "").strip()
            if not text:
                continue
            page_data = parse_document(text)
            if not isinstance(page_data, dict):
                return None
            for key, value in page_data.items():
                part_data.setdefault(key, value)
    return part_data


def get_data_from_pdf(filepath, file_keep):
    if not is_pdf(filepath):
        remove_file(filepath)
        return None
    part_data = extract_text(filepath)
    if not file_keep:
        remove_file(filepath)
    return part_data
