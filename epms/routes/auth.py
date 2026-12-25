import hmac
import re
from functools import wraps

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash
from epms.extensions import login_manager, db
from epms.models import User
from epms.routes.validation import MAX_SQLITE_INTEGER

auth = Blueprint("auth", __name__)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
DUMMY_PASSWORD_HASH = generate_password_hash("invalid-login-password")


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped_view


@login_manager.user_loader
def load_user(user_id):
    try:
        raw_id, _ = user_id.split(":", 1)
        numeric_id = int(raw_id)
    except (AttributeError, TypeError, ValueError):
        return None
    if not 1 <= numeric_id <= MAX_SQLITE_INTEGER:
        return None
    user = db.session.get(User, numeric_id)
    if user is None or not hmac.compare_digest(user.get_id(), user_id):
        return None
    return user


@auth.route("/login")
def login():
    return render_template("login.html")

@auth.route("/")
def start():
    return redirect(url_for("auth.login"))

@auth.route("/login", methods=["POST"])
def login_post():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    remember = True if request.form.get("remember") else False
    user = User.query.filter(db.func.lower(User.email) == email).first()
    password_hash = user.password_hash if user and user.password_hash else DUMMY_PASSWORD_HASH
    password_valid = check_password_hash(password_hash, password)

    if not user or not password_valid:
        flash("Invalid login credentials")
        return render_template("login.html", email=email), 401

    login_user(user, remember=remember)
    return redirect(url_for("main.category_list"))


@auth.route("/signup", methods=["GET"])
def signup():
    return render_template("signup.html")


def validate_password(password):
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
    if len(password) > MAX_PASSWORD_LENGTH:
        return f"Password must be no more than {MAX_PASSWORD_LENGTH} characters long."
    if not any(character.islower() for character in password):
        return "Password must include a lowercase letter."
    if not any(character.isupper() for character in password):
        return "Password must include an uppercase letter."
    if not any(character.isdigit() for character in password):
        return "Password must include a number."
    if not any(not character.isalnum() and not character.isspace() for character in password):
        return "Password must include a symbol."
    return None


@auth.route("/signup", methods=["POST"])
def signup_post():
    email = request.form.get("email", "").strip().lower()
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")

    error = None
    if not EMAIL_PATTERN.fullmatch(email) or len(email) > 128:
        error = "Enter a valid email address."
    elif not username or len(username) > 128:
        error = "Username must be between 1 and 128 characters long."
    elif not hmac.compare_digest(
        password.encode("utf-8"),
        password_confirm.encode("utf-8"),
    ):
        error = "Passwords do not match."
    else:
        error = validate_password(password)

    if error:
        flash(error)
        return render_template("signup.html", email=email, username=username), 400

    user = User.query.filter(db.func.lower(User.email) == email).first()
    if user:
        flash("Account with this email already exists")
        return render_template("signup.html", email=email, username=username), 409

    new_user = User(
        username=username,
        email=email,
        password_hash=generate_password_hash(password),
    )
    db.session.add(new_user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Account with this email already exists")
        return render_template("signup.html", email=email, username=username), 409

    flash("Account created. You can now log in.")
    return redirect(url_for("auth.login"))


@auth.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@auth.route("/account")
@login_required
def account():
    users = []
    if current_user.is_admin:
        users = db.session.execute(
            db.select(User).where(User.id != current_user.id).order_by(User.username, User.id)
        ).scalars().all()
    return render_template("account.html", users=users)


@auth.route("/account/delete", methods=["POST"])
@login_required
def delete_account():
    user = current_user._get_current_object()
    db.session.delete(user)
    db.session.commit()
    logout_user()
    flash("Your account and stock have been deleted.")
    return redirect(url_for("auth.login"))


@auth.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    if not 1 <= user_id <= MAX_SQLITE_INTEGER:
        abort(404)
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    deleting_self = user.id == current_user.id
    db.session.delete(user)
    db.session.commit()
    if deleting_self:
        logout_user()
        flash("Your account and stock have been deleted.")
        return redirect(url_for("auth.login"))
    flash("User and stock have been deleted.")
    return redirect(url_for("auth.account"))
