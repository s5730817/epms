from epms.extensions import db
from flask_login import UserMixin


class User(db.Model, UserMixin):
    tablename = "__users__"
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(128), nullable=False)
    email = db.Column(db.String(128), unique=True, nullable=False)
    password_hash = db.Column(db.String(100), nullable=True)
    stock_entries = db.relationship("UserStock", back_populates="user", cascade="all, delete-orphan")

    # Oauth ids
    google_id = db.Column(db.String(128), unique=True)
    microsoft_id = db.Column(db.String(128), unique=True)