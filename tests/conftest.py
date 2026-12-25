import pytest
from werkzeug.security import generate_password_hash

from epms import create_app
from epms.extensions import db
from epms.models import User


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = False
    MONGO_URL = "mongodb://localhost:27017"
    DUMMY_PARSING = True


@pytest.fixture()
def app():
    app = create_app(TestConfig)

    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()
        app.extensions["mongo_client"].close()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def registered_user(app):
    with app.app_context():
        user = User(
            email="user@example.com",
            username="test-user",
            password_hash=generate_password_hash("Strong-Password1"),
        )
        db.session.add(user)
        db.session.commit()
        return user.id


@pytest.fixture()
def logged_in_client(client, registered_user):
    response = client.post(
        "/login",
        data={"email": "user@example.com", "password": "Strong-Password1"},
    )
    assert response.status_code == 302
    return client
