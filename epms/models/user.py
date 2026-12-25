import hashlib
import hmac

from flask import current_app
from epms.extensions import db
from flask_login import UserMixin


class User(db.Model, UserMixin):
    tablename = "__users__"
    is_admin = db.Column(db.Boolean, nullable=False, default=False)
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(128), nullable=False)
    email = db.Column(db.String(128), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    stock_entries = db.relationship("UserStock", back_populates="user", cascade="all, delete-orphan")

    def get_id(self):
        secret = current_app.secret_key
        if isinstance(secret, str):
            secret = secret.encode("utf-8")
        identity = f"{self.id}:{self.password_hash}".encode("utf-8")
        signature = hmac.new(secret, identity, hashlib.sha256).hexdigest()
        return f"{self.id}:{signature}"
