from flask import Blueprint, render_template, request, redirect, url_for, jsonify, flash
from epms.models import *
from epms.extensions import db, mongo_client
from epms.modules.pdf_extract import extract_text
import pdfplumber
from epms.modules.llm_client import parse_document
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename
import os
import json

main_bp = Blueprint("main", __name__)
mongo_db = mongo_client["epms"]
collection = mongo_db["parts"]

"""
@main_bp.route("/")
@login_required
def hello():
    return render_template("base.html")
"""

@main_bp.route("/categories")
@login_required
def get_categories():
    cats = Category.query.all()
    return render_template("categories.html", categories=cats)


@main_bp.route("/categories/<int:cat_id>")
@login_required
def get_category(cat_id):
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

    part_query = (
            db.select(Part.id, Part.name, Part.doc_link, UserStock.quantity)
            .join(UserStock, UserStock.part_id == Part.id)
            .where(UserStock.user_id == current_user.id, Part.id == part_id)
        )
    part = db.session.execute(part_query).first()
    part = part if part else db.session.get(Part, part_id)

    part_data_file = collection.find_one({"part_id": {"$eq": part_id}})
    part_data = part_data_file["data"] if part_data_file is not None else None
    part_data_json = part_data if part_data else None
    
    return render_template("part.html", part=part, part_data=part_data_json, is_admin=current_user.is_admin)


@main_bp.route("/update_part_qtt", methods=["POST"])
@login_required
def update_part_qtt():
    new_qtt = int(request.form.get("new_qtt"))
    part_id = int(request.args.get("part_id"))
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
def validate_link(link):
    return not link==""


@main_bp.route("/update_part_link", methods=["POST"])
@login_required
def update_part_link():
    new_link = request.form.get("new_link")
    part_id = int(request.args.get("part_id"))
    print(validate_link(new_link))
    entry = db.session.get(Part, part_id)
    entry.doc_link = new_link
    db.session.commit()
    print("Link updated")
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
    name = request.form.get("name")
    quantity = request.form.get("quantity")
    doc_link = request.form.get("doc-link")
    cat_id = request.form.get("category")
    part = Part(
        name=name,
        doc_link=doc_link,
        cat_id=cat_id
    )

    db.session.add(part)
    db.session.flush()

    stock_entry = UserStock(
        user_id=current_user.id, 
        part_id=part.id, 
        quantity=quantity
    )
    print(f"Part {part.id} added by user {current_user.id}, quantity: {stock_entry.quantity}")
    db.session.add(stock_entry)
    db.session.commit()
    return redirect(url_for("main.get_categories"))


def compile_part_data(filepath):
    with pdfplumber.open(filepath) as pdf:
        text = extract_text(pdf)
        data = ""
        for page in text:
            data += page["text"]
        part_data = parse_document(data)

        return part_data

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


def get_data_from_request(request):
    file = request.files.get("part_datasheet")
    part_id = int(request.args.get("part_id", None))
    if not file.filename:
        return None
    filepath = save_file(file)
    part_data = compile_part_data(filepath)
    return {"filepath": filepath, "part_id": part_id, "part_data": part_data}


@main_bp.route("/update_datasheet", methods=["POST"])
@login_required
def upload_datasheet():
    file_data = get_data_from_request(request)
    if file_data is None:
        return redirect(url_for("main.get_item", part_id=part_id))
    part_data = json.loads(file_data["part_data"])
    filepath = file_data["filepath"]
    part_id = file_data["part_id"]
    print(f"Part data: {part_data}, type: {type(part_data)}")

    print(f"Part data req: {request.args.get('part_data')}")
    if request.args.get("part_data") is None:
        data_record = {"part_id": part_id, "data": part_data}
        collection.insert_one(data_record)
    else:
        query_filter = {"part_id": part_id}
        update_operation = {"$set": {"data": part_data}}
        collection.update_one(query_filter, update_operation)
 
    print(type(request.form.get("file_keep")))
    if not request.form.get("file_keep"):
        remove_file(filepath)

    return redirect(url_for("main.get_item", part_id=part_id))

@main_bp.route("/api/suggest")
@login_required
def suggest():
    q = request.args.get("q", "").lower()
    if len(q) < 2:
        return jsonify([])

    results = (
        Part.query
        .filter(Part.name.ilike(f"%{q}%"))
        .limit(5)
        .all()
    )
    print([{"name":p.name, "part_id":p.id} for p in results])
    return jsonify([{"name":p.name, "part_id":p.id} for p in results])


