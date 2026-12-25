import logging
from urllib.parse import urlsplit

from flask import current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from werkzeug.exceptions import RequestEntityTooLarge

from epms.extensions import db
from epms.models import Category, DatasheetJob, Part, UserStock
from epms.services import datasheet_queue
from epms.routes import main_bp
from epms.routes.auth import admin_required
from epms.routes.validation import MAX_SQLITE_INTEGER, get_part_if_valid, parse_quantity

logger = logging.getLogger(__name__)
def part_collection():
    return current_app.extensions["mongo_client"]["epms"]["parts"]


def is_valid_link(link):
    try:
        parts = urlsplit(link)
        if len(link.split()) > 1:
            return False
        return parts.scheme in ("http", "https") and parts.netloc
    except ValueError:
        return False


@main_bp.route("/categories/part/<int:part_id>")
@main_bp.route("/parts/<int:part_id>")
@login_required
def part_detail(part_id):
    if get_part_if_valid(part_id) is None:
        flash("That part does not exist.")
        return redirect(url_for("main.category_list"))
    query = (
        db.select(Part.id, Part.name, Part.doc_link, UserStock.quantity)
        .outerjoin(
            UserStock,
            (UserStock.part_id == Part.id) & (UserStock.user_id == current_user.id),
        )
        .where(Part.id == part_id)
    )
    part = db.session.execute(query).first()
    document = part_collection().find_one({"part_id": {"$eq": part_id}})
    part_data = document["data"] if document is not None else None
    job = None
    if current_user.is_admin:
        datasheet_queue.ensure_queue_table()
        job = db.session.get(DatasheetJob, part_id)
    return render_template(
        "part.html", part=part, part_data=part_data if part_data else None,
        is_admin=current_user.is_admin, job=job,
    )


@main_bp.route("/update_part_qtt", methods=["POST"])
@main_bp.route("/parts/<int:part_id>/quantity", methods=["POST"])
@login_required
def update_quantity(part_id=None):
    if part_id is None:
        part_id = request.args.get("part_id", type=int)
    if get_part_if_valid(part_id) is None:
        flash("Please select an existing part.")
        return redirect(url_for("main.category_list"))
    try:
        quantity = parse_quantity(request.form.get("new_qtt"))
    except ValueError as error:
        flash(str(error))
        return redirect(url_for("main.part_detail", part_id=part_id))
    entry = db.session.get(UserStock, (current_user.id, part_id))
    if not entry:
        entry = UserStock(user_id=current_user.id, part_id=part_id)
        db.session.add(entry)
    entry.quantity = quantity
    db.session.commit()
    return redirect(url_for("main.part_detail", part_id=part_id))


@main_bp.route("/parts/<int:part_id>/delete", methods=["POST"])
@login_required
def delete_part_stock(part_id):
    part = get_part_if_valid(part_id)
    if part is None:
        flash("Please select an existing part.")
        return redirect(url_for("main.category_list"))
    entry = db.session.get(UserStock, (current_user.id, part_id))
    if entry is None:
        flash("That part is not in your stock.")
        return redirect(url_for("main.part_detail", part_id=part_id))
    category_id = part.cat_id
    db.session.delete(entry)
    db.session.commit()
    flash("Part removed from your stock.")
    return redirect(url_for("main.category_detail", cat_id=category_id))


@main_bp.route("/update_part_link", methods=["POST"])
@main_bp.route("/parts/<int:part_id>/documentation", methods=["POST"])
@admin_required
def update_documentation(part_id=None):
    if part_id is None:
        part_id = request.args.get("part_id", type=int)
    entry = get_part_if_valid(part_id)
    if entry is None:
        flash("Please select an existing part.")
        return redirect(url_for("main.category_list"))
    new_link = request.form.get("new_link")
    if not new_link or not is_valid_link(new_link):
        flash("Not a valid url, try again")
        return redirect(url_for("main.part_detail", part_id=part_id))
    entry.doc_link = new_link
    db.session.commit()
    logger.info("Part link updated")
    return redirect(url_for("main.part_detail", part_id=part_id))


@main_bp.route("/add_part", methods=["GET"])
@main_bp.route("/parts/new", methods=["GET"])
@login_required
def new_part():
    categories = db.session.execute(db.select(Category).order_by(Category.name)).scalars()
    return render_template("add_part.html", categories=categories)


@main_bp.route("/add_part", methods=["POST"])
@main_bp.route("/parts/new", methods=["POST"])
@login_required
def create_part():
    name = request.form.get("name", "")
    if len(name) < 3:
        flash("Part name is too short")
        return redirect(url_for("main.new_part"))
    if len(name) > 128:
        flash("Part name is too long")
        return redirect(url_for("main.new_part"))
    try:
        quantity = parse_quantity(request.form.get("quantity"))
    except ValueError as error:
        flash(str(error))
        return redirect(url_for("main.new_part"))
    cat_id = request.form.get("category", type=int)
    if cat_id is None or not 1 <= cat_id <= MAX_SQLITE_INTEGER or db.session.get(Category, cat_id) is None:
        flash("Please select an existing category.")
        return redirect(url_for("main.new_part"))
    part = Part(name=name, doc_link=request.form.get("doc-link"), cat_id=cat_id)
    db.session.add(part)
    db.session.flush()
    db.session.add(UserStock(user_id=current_user.id, part_id=part.id, quantity=quantity))
    db.session.commit()
    current_app.extensions["part_search_cache"].add(part.id, name)
    logger.info("Part added by an authenticated user")
    return redirect(url_for("main.category_list"))


@main_bp.errorhandler(RequestEntityTooLarge)
def too_large(error):
    flash("The uploaded file is too large.")
    part_id = request.view_args.get("part_id") if request.view_args else None
    if part_id is None:
        part_id = request.args.get("part_id", type=int)
    if get_part_if_valid(part_id) is not None:
        return redirect(url_for("main.part_detail", part_id=part_id))
    return redirect(url_for("main.category_list"))


@main_bp.route("/update_datasheet", methods=["POST"])
@main_bp.route("/parts/<int:part_id>/datasheet", methods=["POST"])
@admin_required
def upload_datasheet(part_id=None):
    if part_id is None:
        part_id = request.args.get("part_id", type=int)
    if get_part_if_valid(part_id) is None:
        flash("Please select an existing part.")
        return redirect(url_for("main.category_list"))
    status = datasheet_queue.enqueue(
        part_id, request.files.get("part_datasheet"),
        bool(request.form.get("file_keep")),
    )
    if status == "queued":
        flash("Datasheet queued for parsing.")
    elif status == "active":
        flash("A datasheet for this part is already queued or being parsed.")
    elif status == "missing":
        flash("File couldn't be saved on server, try again...")
    return redirect(url_for("main.part_detail", part_id=part_id))


@main_bp.route("/parts/<int:part_id>/datasheet/status")
@admin_required
def datasheet_status(part_id):
    if get_part_if_valid(part_id) is None:
        return jsonify(error="Part not found."), 404
    datasheet_queue.ensure_queue_table()
    job = db.session.get(DatasheetJob, part_id)
    if job is None:
        return jsonify(error="No datasheet job found."), 404
    response = jsonify(status=job.status)
    response.headers["Cache-Control"] = "no-store"
    return response
