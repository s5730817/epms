from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from pymongo import MongoClient
from pymongo.errors import ConfigurationError, InvalidURI
from pymongo.uri_parser import parse_uri
from weakref import finalize

login_manager = LoginManager()

db = SQLAlchemy()
csrf = CSRFProtect()

def init_mongo(app):
    mongo_url = app.config["MONGO_URL"]
    if (
        not mongo_url.startswith(("mongodb://", "mongodb+srv://"))
        or any(character.isspace() for character in mongo_url)
    ):
        raise RuntimeError("mongo_url must be a valid MongoDB connection URI")
    try:
        parse_uri(mongo_url.replace("mongodb+srv://", "mongodb://", 1))
        client = MongoClient(mongo_url, connect=False)
    except (ConfigurationError, InvalidURI, ValueError):
        raise RuntimeError("mongo_url must be a valid MongoDB connection URI") from None
    app.extensions["mongo_client"] = client
    finalize(app, client.close)