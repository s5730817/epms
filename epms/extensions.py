from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from pymongo import MongoClient
from pymongo.errors import ConfigurationError, InvalidURI
from pymongo.uri_parser import parse_uri
from epms.config import BaseConfig
import atexit
import signal
import sys

login_manager = LoginManager()

db = SQLAlchemy()
csrf = CSRFProtect()

if (
    not BaseConfig.MONGO_URL.startswith(("mongodb://", "mongodb+srv://"))
    or any(character.isspace() for character in BaseConfig.MONGO_URL)
):
    raise RuntimeError("mongo_url must be a valid MongoDB connection URI")
try:
    # Validate SRV options without triggering a DNS lookup during startup.
    parse_uri(BaseConfig.MONGO_URL.replace("mongodb+srv://", "mongodb://", 1))
    mongo_client = MongoClient(BaseConfig.MONGO_URL, connect=False)
except (ConfigurationError, InvalidURI, ValueError):
    raise RuntimeError("mongo_url must be a valid MongoDB connection URI") from None

def mongo_connection_shutdown():
    mongo_client.close()

atexit.register(mongo_connection_shutdown)

for sig in (signal.SIGINT, signal.SIGTERM):
    signal.signal(sig, lambda s, f: (mongo_connection_shutdown(), sys.exit(0)))