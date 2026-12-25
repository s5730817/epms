from flask import flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from epms.extensions import db
from epms.models import Category, Part, User, UserStock
from epms.routes import main_bp
from epms.routes.validation import MAX_SQLITE_INTEGER


@main_bp.route("/categories")
@login_required
def category_list():
    cats = Category.query.all()
    return render_template("categories.html", categories=cats)


@main_bp.route("/categories/<int:cat_id>")
@login_required
def category_detail(cat_id):
    if not 1 <= cat_id <= MAX_SQLITE_INTEGER or db.session.get(Category, cat_id) is None:
        flash("That category does not exist.")
        return redirect(url_for("main.category_list"))

    user = User.query.get_or_404(current_user.id)
    query = (
        db.select(Part, UserStock.quantity)
        .join(UserStock, UserStock.part_id == Part.id)
        .where(UserStock.user_id == current_user.id, Part.cat_id == cat_id)
    )
    parts = db.session.execute(query).all()
    return render_template("category_inventory.html", user=user, user_category_parts=parts)
