import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)


def required_setting(value, name):
    if not value or not value.strip():
        raise RuntimeError(f"{name} must be set to a non-empty value in the environment or {ENV_FILE}")
    return value


def load_inference_url(value):
    value = required_setting(value, "local_inference_url")
    try:
        parsed = urlsplit(value)
        valid = (
            parsed.scheme in {"http", "https"}
            and bool(parsed.hostname)
            and parsed.port != 0
            and not parsed.query
            and not parsed.fragment
            and not any(character.isspace() or character == "\\" for character in value)
        )
    except ValueError:
        valid = False
    if not valid:
        raise RuntimeError("local_inference_url must be a valid HTTP(S) base URL without a query or fragment")
    return value.rstrip("/")


class BaseConfig:
    MAX_CONTENT_LENGTH = 5*1000*1000 # 5 MB upload size
    SQLALCHEMY_DATABASE_URI = "sqlite:///event_database.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    DUMMY_PARSING = os.getenv("EPMS_DUMMY_PARSING", "").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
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


def configure_app(app):
    app.config["SECRET_KEY"] = required_setting(
        app.config.get("SECRET_KEY") or os.getenv("SECRET_KEY"), "SECRET_KEY"
    )
    app.config["MONGO_URL"] = required_setting(
        app.config.get("MONGO_URL") or os.getenv("mongo_url"), "mongo_url"
    )
    if not app.config["DUMMY_PARSING"]:
        app.config["LOCAL_INFERENCE_URL"] = load_inference_url(
            app.config.get("LOCAL_INFERENCE_URL") or os.getenv("local_inference_url")
        )
        app.config["INFERENCE_API_KEY"] = required_setting(
            app.config.get("INFERENCE_API_KEY") or os.getenv("inference_api_key"),
            "inference_api_key",
        )