from epms.extensions import db
from epms.models import Part

MAX_SQLITE_INTEGER = (2**63) - 1


def parse_quantity(value):
    try:
        quantity = int(value)
    except (TypeError, ValueError):
        raise ValueError("Quantity must be a whole number.") from None
    if quantity < 0:
        raise ValueError("Quantity cannot be negative.")
    if quantity > MAX_SQLITE_INTEGER:
        raise ValueError(f"Quantity cannot exceed {MAX_SQLITE_INTEGER}.")
    return quantity


def get_part_if_valid(part_id):
    if part_id is None or not 1 <= part_id <= MAX_SQLITE_INTEGER:
        return None
    return db.session.get(Part, part_id)
