import logging

from flask import Blueprint, current_app, render_template, request, redirect, url_for, jsonify, flash
from epms.models import *
from epms.extensions import db, mongo_client
from flask_login import current_user, login_required
from epms.modules import llm_client
from epms.modules.pdf_extract import save_file, get_hash, get_data_from_pdf, remove_file
from epms.routes.auth import admin_required
from markupsafe import Markup, escape
from werkzeug.exceptions import RequestEntityTooLarge
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)
main_bp = Blueprint("main", __name__)
mongo_db = mongo_client["epms"]
collection = mongo_db["parts"]
MAX_QUANTITY = (2**63) - 1

def parse_quantity(value):
    try:
        quantity = int(value)
    except (TypeError, ValueError):
        raise ValueError("Quantity must be a whole number.") from None

    if quantity < 0:
        raise ValueError("Quantity cannot be negative.")
    if quantity > MAX_QUANTITY:
        raise ValueError(f"Quantity cannot exceed {MAX_QUANTITY}.")
    return quantity


def get_part_if_valid(part_id):
    if part_id is None or not 1 <= part_id <= MAX_QUANTITY:
        return None
    return db.session.get(Part, part_id)


@main_bp.route("/categories")
@login_required
def get_categories():
    cats = Category.query.all()
    return render_template("categories.html", categories=cats)


@main_bp.route("/categories/<int:cat_id>")
@login_required
def get_category(cat_id):
    if not 1 <= cat_id <= MAX_QUANTITY or db.session.get(Category, cat_id) is None:
        flash("That category does not exist.")
        return redirect(url_for("main.get_categories"))

    user = User.query.get_or_404(current_user.id)
    user_category_parts_query = (
        db.select(Part, UserStock.quantity)
        .join(UserStock, UserStock.part_id == Part.id)
        .where(UserStock.user_id == current_user.id, Part.cat_id == cat_id)
    )

    user_category_parts = db.session.execute(user_category_parts_query).all()    
    return render_template("display_user.html", user=user, user_category_parts=user_category_parts)
    

@main_bp.route("/categories/part/<int:part_id>")
@login_required
def get_item(part_id):
    if get_part_if_valid(part_id) is None:
        flash("That part does not exist.")
        return redirect(url_for("main.get_categories"))

    part_query = (
    db.select(Part.id, Part.name, Part.doc_link, UserStock.quantity)
    .outerjoin(UserStock, (UserStock.part_id == Part.id) 
               & 
               (UserStock.user_id == current_user.id),
               )
    .where(Part.id == part_id))

    part = db.session.execute(part_query).first()   
    part = part if part else db.session.get(Part, part_id)
    part_data_file = collection.find_one({"part_id": {"$eq": part_id}})
    part_data = part_data_file["data"] if part_data_file is not None else None
    part_data_json = part_data if part_data else None
    
    return render_template("part.html", part=part, part_data=part_data_json, is_admin=current_user.is_admin)


@main_bp.route("/update_part_qtt", methods=["POST"])
@login_required
def update_part_qtt():
    part_id = request.args.get("part_id", type=int)
    if get_part_if_valid(part_id) is None:
        flash("Please select an existing part.")
        return redirect(url_for("main.get_categories"))

    try:
        new_qtt = parse_quantity(request.form.get("new_qtt"))
    except ValueError as error:
        flash(str(error))
        return redirect(url_for("main.get_item", part_id=part_id))

    entry = db.session.get(UserStock, (current_user.id, part_id))
    if not entry:
        entry = UserStock(
            user_id=current_user.id, 
            part_id=part_id
        )
        db.session.add(entry)
    entry.quantity = new_qtt
    db.session.commit()
    return redirect(url_for("main.get_item", part_id=part_id))


# Function to validate if the doc link is legit
def is_valid_link(link):
    try:
        parts = urlsplit(link)
        if len(link.split()) > 1:
            return False
        return parts.scheme in ("http", "https") and parts.netloc
    except ValueError:
        return False


@main_bp.route("/update_part_link", methods=["POST"])
@admin_required
def update_part_link():
    part_id = request.args.get("part_id", type=int)
    entry = get_part_if_valid(part_id)
    if entry is None:
        flash("Please select an existing part.")
        return redirect(url_for("main.get_categories"))

    new_link = request.form.get("new_link")
    if not new_link or not is_valid_link(new_link):
        flash("Not a valid url, try again")
        return redirect(url_for("main.get_item", part_id=part_id))
    logger.debug("Part link validation completed: valid=%s", is_valid_link(new_link))
    entry.doc_link = new_link
    db.session.commit()
    logger.info("Part link updated")
    return redirect(url_for("main.get_item", part_id=part_id, is_admin=current_user.is_admin))


@main_bp.route("/add_part", methods=["GET"])
@login_required
def add_part():
    categories = db.session.execute(db.select(Category).order_by(Category.name)).scalars()
    # This is to check if part with same name already exists
    """parts = db.session.execute(db.select(Part.name)).scalars()"""
    return render_template("add_part.html", categories=categories)


@main_bp.route("/add_part", methods=["POST"])
@login_required
def add_part_post():
    name = request.form.get("name", "")

    if len(name) < 3:
        flash("Part name is too short")
        return redirect(url_for("main.add_part"))
    
    if len(name) > 128:
        flash("Part name is too long")
        return redirect(url_for("main.add_part"))
    
    try:
        quantity = parse_quantity(request.form.get("quantity"))
    except ValueError as error:
        flash(str(error))
        return redirect(url_for("main.add_part"))
    doc_link = request.form.get("doc-link")
    cat_id = request.form.get("category", type=int)
    if cat_id is None or not 1 <= cat_id <= MAX_QUANTITY or db.session.get(Category, cat_id) is None:
        flash("Please select an existing category.")
        return redirect(url_for("main.add_part"))

    part = Part(
        name=name,
        doc_link=doc_link,
        cat_id=cat_id
    )

    db.session.add(part)
    db.session.flush()
    part_id = part.id

    stock_entry = UserStock(
        user_id=current_user.id, 
        part_id=part.id, 
        quantity=quantity
    )
    logger.info("Part added by an authenticated user")
    db.session.add(stock_entry)
    db.session.commit()
    current_app.extensions["part_search_cache"].add(part_id, name)
    return redirect(url_for("main.get_categories"))


@main_bp.errorhandler(RequestEntityTooLarge)
def too_large(e):
    flash("The uploaded file is too large.")
    part_id = request.args.get("part_id", type=int)
    if get_part_if_valid(part_id) is not None:
        return redirect(url_for("main.get_item", part_id=part_id))
    return redirect(url_for("main.get_categories"))

@main_bp.route("/update_datasheet", methods=["POST"])
@admin_required
def upload_datasheet():
    part_id = request.args.get("part_id", type=int)
    if get_part_if_valid(part_id) is None:
        flash("Please select an existing part.")
        return redirect(url_for("main.get_categories"))

    file = request.files.get("part_datasheet")
    filepath = save_file(file)
    if filepath is None:
        flash("File couldn't be saved on server, try again...")
        return redirect(url_for("main.get_item", part_id=part_id))
    keep_file = bool(request.form.get("file_keep"))
    completed = False
    try:
        file_hash = get_hash(filepath)
        query_hash_result = collection.find_one({"file_hash": file_hash})
        if query_hash_result is not None:
            existing_part_id = query_hash_result["part_id"]
            part_name_query = db.select(Part.name).where(Part.id == existing_part_id)
            existing_part_name = db.session.execute(part_name_query).scalar_one()
            flash(Markup(
                f'Data already exists for part '
                f'<a href="{url_for("main.get_item", part_id=existing_part_id)}">'
                f'{escape(existing_part_name)}</a>'
            ))
            return redirect(url_for("main.get_item", part_id=part_id))

        if not llm_client.is_alive():
            flash("Error loading parsing model")
            return redirect(url_for("main.get_item", part_id=part_id))

        part_data = get_data_from_pdf(filepath, file_keep=keep_file)
        if part_data is None:
            return redirect(url_for("main.get_item", part_id=part_id))

        existing_record = collection.find_one({"part_id": part_id})
        if existing_record is None:
            data_record = {"part_id": part_id, "data": part_data, "file_hash": file_hash}
            collection.insert_one(data_record)
        else:
            query_filter = {"part_id": part_id}
            update_operation = {"$set": {"data": part_data, "file_hash": file_hash}}
            collection.update_one(query_filter, update_operation)

        completed = True
        return redirect(url_for("main.get_item", part_id=part_id))
    finally:
        if not keep_file or not completed:
            remove_file(filepath)

@main_bp.route("/api/suggest")
@login_required
def suggest():
    q = request.args.get("q", "").lower()
    if len(q) < 2:
        return jsonify([])

    results = current_app.extensions["part_search_cache"].search(q)
    logger.debug("Part suggestion query returned %d results", len(results))
    return jsonify([{"name": name, "part_id": part_id} for part_id, name in results])


