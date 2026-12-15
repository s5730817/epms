import pdfplumber
from .llm_client import parse_document
import os
from werkzeug.utils import secure_filename

OCR_MIN_CHARS = 50

def save_file(file):
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../uploads")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    if file and file.filename:
        filepath = os.path.join(UPLOAD_FOLDER, secure_filename(file.filename))
        file.save(filepath)
    return filepath  


def remove_file(filepath):
    try:
        os.remove(filepath)
        print(f"File '{filepath}' deleted successfully.")
    except FileNotFoundError:
        print(f"File '{filepath}' does not exist.")
    except OSError as e:
        print(f"Error deleting file: {e}")


# Checks whether the file is scanned or digital
def check_pdf_type(file):

    # Also need to check for magic bytes
    for page in file.pages[:5]:
        text = (page.extract_text() or '').strip()
        if len(text) >= OCR_MIN_CHARS:
            return "digital"
    return "scanned"


def extract_text(filepath):
    with pdfplumber.open(filepath) as pdf:
        text = ""
        for page in pdf.pages:
            print(page.extract_text())
            text += (page.extract_text() or "").strip()
        part_data = parse_document(text)
    return part_data


def get_data_from_pdf(file, file_keep):
    filepath = save_file(file)
    part_data = extract_text(filepath)
    if not file_keep:
        remove_file(filepath)
    return part_data
