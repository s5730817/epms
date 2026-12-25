from epms.services import llm_client
from epms.services.pdf_extract import (
    InvalidPDFError,
    get_data_from_pdf,
    get_hash,
    remove_file,
    save_file,
)


def process_upload(collection, part_id, file, keep_file):
    filepath = save_file(file)
    if filepath is None:
        return "missing", None

    completed = False
    try:
        result = process_file(collection, part_id, filepath)
        completed = result[0] == "success"
        return result
    finally:
        if not keep_file or not completed:
            remove_file(filepath)


def process_file(collection, part_id, filepath):
    file_hash = get_hash(filepath)
    duplicate = collection.find_one({"file_hash": file_hash})
    if duplicate is not None:
        return "duplicate", duplicate["part_id"]

    if not llm_client.is_alive():
        return "unavailable", None

    try:
        part_data = get_data_from_pdf(filepath)
    except InvalidPDFError:
        return "invalid", None
    if part_data is None:
        return "failed", None

    existing = collection.find_one({"part_id": part_id})
    if existing is None:
        collection.insert_one({"part_id": part_id, "data": part_data, "file_hash": file_hash})
    else:
        collection.update_one(
            {"part_id": part_id}, {"$set": {"data": part_data, "file_hash": file_hash}}
        )
    return "success", None
