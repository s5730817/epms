import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)


def load_secret_key() -> str:
    configured_key = os.getenv("SECRET_KEY")
    if not configured_key:
        raise RuntimeError(f"SECRET_KEY is not configured in {ENV_FILE}")
    return configured_key


class BaseConfig:
    MAX_CONTENT_LENGTH = 5*1000*1000 # 5 MB upload size
    SQLALCHEMY_DATABASE_URI = "sqlite:///event_database.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = load_secret_key()
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("EPMS_COOKIE_SECURE", "").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE
    REMEMBER_COOKIE_DURATION = timedelta(days=7)