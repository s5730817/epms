import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
SECRET_KEY_FILE = Path(__file__).resolve().parents[1] / "instance" / ".secret_key"
load_dotenv(dotenv_path=ENV_FILE, override=True)


def load_secret_key() -> str:
    configured_key = os.getenv("SECRET_KEY")
    if configured_key:
        return configured_key

    try:
        persisted_key = SECRET_KEY_FILE.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        SECRET_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        generated_key = secrets.token_hex(32)
        try:
            with SECRET_KEY_FILE.open("x", encoding="ascii") as secret_file:
                secret_file.write(generated_key)
            return generated_key
        except FileExistsError:
            return SECRET_KEY_FILE.read_text(encoding="ascii").strip()

    if not persisted_key:
        raise RuntimeError(f"Secret key file is empty: {SECRET_KEY_FILE}")
    return persisted_key


class BaseConfig:
    SQLALCHEMY_DATABASE_URI = "sqlite:///event_database.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = True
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