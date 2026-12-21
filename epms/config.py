import os
import secrets
from pathlib import Path

from dotenv import load_dotenv


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)


class BaseConfig:
    SQLALCHEMY_DATABASE_URI = "sqlite:///event_database.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = True
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)

    GOOGLE_CLIENT_ID = "GOOGLE_CLIENT_ID"
    MS_CLIENT_ID = "MS_CLIENT_ID"