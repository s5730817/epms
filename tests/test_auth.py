import pytest
from werkzeug.security import check_password_hash

from epms.extensions import db
from epms.models import User


def signup(client, password="Strong-Password1", password_confirm="Strong-Password1", email="new@example.com"):
    return client.post(
        "/signup",
        data={
            "email": email,
            "username": "new-user",
            "password": password,
            "password_confirm": password_confirm,
        },
    )


@pytest.mark.parametrize(
    "password",
    [
        "Short-1Aa",
        "no-uppercase1!",
        "NO-LOWERCASE1!",
        "No-Numbers-Here!",
        "NoSymbolsHere123",
    ],
)
def test_signup_rejects_weak_passwords(client, password):
    response = signup(client, password=password, password_confirm=password)

    assert response.status_code == 400
    with client.application.app_context():
        assert db.session.query(User).count() == 0


def test_signup_rejects_password_mismatch(client):
    response = signup(client, password_confirm="Different-Password1")

    assert response.status_code == 400
    assert b"Passwords do not match." in response.data


def test_signup_normalizes_email_and_hashes_password(client):
    response = signup(client, email=" New@Example.COM ")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    with client.application.app_context():
        user = db.session.query(User).one()
        assert user.email == "new@example.com"
        assert user.password_hash != "Strong-Password1"
        assert check_password_hash(user.password_hash, "Strong-Password1")


def test_signup_accepts_non_ascii_passwords(client):
    response = signup(
        client,
        password="Strong-Pässword1!",
        password_confirm="Strong-Pässword1!",
    )

    assert response.status_code == 302


def test_signup_rejects_case_insensitive_duplicate_email(client, app):
    with app.app_context():
        db.session.add(
            User(
                email="new@example.com",
                username="existing",
                password_hash="unused",
            )
        )
        db.session.commit()

    response = signup(client, email="NEW@EXAMPLE.COM")

    assert response.status_code == 409
    assert b"Account with this email already exists" in response.data


def test_login_handles_unknown_account_without_error(client):
    response = client.post(
        "/login",
        data={"email": "missing@example.com", "password": "Wrong-Password1!"},
    )

    assert response.status_code == 401
    assert b"Invalid login credentials" in response.data


def test_login_accepts_registered_account(client):
    signup(client)

    response = client.post(
        "/login",
        data={"email": "new@example.com", "password": "Strong-Password1"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/categories")


def test_search_script_only_loads_on_categories_page(client):
    assert b"js/search.js" not in client.get("/login").data

    signup(client)
    client.post(
        "/login",
        data={"email": "new@example.com", "password": "Strong-Password1"},
    )

    assert b"js/search.js" in client.get("/categories").data
    assert b"js/search.js" not in client.get("/add_part").data


def test_oauth_callback_route_is_removed(app):
    assert all(
        "oauth_callback" not in str(rule.endpoint)
        for rule in app.url_map.iter_rules()
    )
