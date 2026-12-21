from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_user, logout_user, login_required, current_user
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from epms.extensions import login_manager, db
from epms.models import User
from ..modules.oauth_register import oauth

auth = Blueprint("auth", __name__)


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
        user_id = int(user_id)
    except (TypeError, ValueError):
        return None
    return db.session.get(User, user_id)


@auth.route("/login")
def login():
    return render_template("login.html")

@auth.route("/")
def start():
    return redirect(url_for("auth.login"))

@auth.route("/login", methods=["POST"])
def login_post():
    email = request.form.get("email")
    password = request.form.get("password")
    remember = True if request.form.get("remember") else False
    user = User.query.filter_by(email=email).first()
    print(user)
    if not user or not check_password_hash(user.password_hash, password):
        flash("Invalid login credentials")
        return redirect(url_for("auth.login"))
    login_user(user, remember=remember)
    return redirect(url_for("main.get_categories"))

@auth.route("/signup", methods=["GET"])
def signup():
    return render_template("signup.html")

@auth.route("/signup", methods=["POST"])
def signup_post():
    email = request.form.get("email")
    username = request.form.get("username")
    password = request.form.get("password")
    print(password)
    user = User.query.filter_by(email=email).first()
    if user:
        print("Account with this email already exists")
        flash("Account with this email already exists")
        return redirect(url_for("auth.login"))

    new_user = User(username=username, email=email, password_hash=generate_password_hash(password=password))
    print("Account created")
    print(new_user)
    db.session.add(new_user)
    db.session.commit()

    return redirect(url_for("auth.login"))

@auth.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))

@auth.route("/auth/<provider>/callback")
def oauth_callback(provider):
    token = getattr(auth, provider).authorize_access_token()
    claims = getattr(oauth, provider).parse_id_token(token)

    email = claims["email"]
    sub = claims["sub"]

    col = getattr(User, f"{provider}_id")
    user = User.query.filter(col == sub).first()

    if not user:
        user = User.query.filter(email = email).first()
        if not user:
            user = User(email=email)
            db.session.add(user)
        setattr(user, f"{provider}_id", sub)

    db.session.commit()
    login_user(user, remember=True)
    return redirect(url_for("main.get_categories"))