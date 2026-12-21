from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from pymongo import MongoClient
from dotenv import load_dotenv
import os
import atexit
import signal
import sys
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=True)

login_manager = LoginManager()

db = SQLAlchemy()
csrf = CSRFProtect()

mongo_url = os.getenv("mongo_url")
if not mongo_url:
    raise RuntimeError(f"mongo_url is not configured in {ENV_FILE}")

mongo_client = MongoClient(mongo_url)

def mongo_connection_shutdown():
    mongo_client.close()

atexit.register(mongo_connection_shutdown)

for sig in (signal.SIGINT, signal.SIGTERM):
    signal.signal(sig, lambda s, f: (mongo_connection_shutdown(), sys.exit(0)))