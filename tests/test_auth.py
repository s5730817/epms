import re

import pytest
from werkzeug.security import check_password_hash, generate_password_hash

from epms.extensions import db
from epms.models import Category, Part, User, UserStock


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


def test_search_script_loads_on_part_search_pages(client):
    assert b"js/search.js" not in client.get("/login").data

    signup(client)
    client.post(
        "/login",
        data={"email": "new@example.com", "password": "Strong-Password1"},
    )

    assert b"js/search.js" in client.get("/categories").data
    assert b"js/search.js" in client.get("/add_part").data


def test_oauth_callback_route_is_removed(app):
    assert all(
        "oauth_callback" not in str(rule.endpoint)
        for rule in app.url_map.iter_rules()
    )


def test_grant_admin_command_promotes_existing_user(app, logged_in_client, registered_user):
    runner = app.test_cli_runner()

    response = runner.invoke(args=["grant-admin", " USER@EXAMPLE.COM "])
    assert response.exit_code == 0
    assert "Administrator access granted to user@example.com." in response.output
    with app.app_context():
        assert db.session.get(User, registered_user).is_admin
    assert b'id="user-search"' in logged_in_client.get("/account").data

    repeated = runner.invoke(args=["grant-admin", "user@example.com"])
    assert repeated.exit_code == 0
    assert "already an administrator" in repeated.output


def test_grant_admin_command_rejects_missing_account(app, registered_user):
    response = app.test_cli_runner().invoke(args=["grant-admin", "missing@example.com"])

    assert response.exit_code != 0
    assert "No account found" in response.output
    with app.app_context():
        assert not db.session.get(User, registered_user).is_admin


def test_grant_admin_command_rejects_ambiguous_email(app, registered_user):
    with app.app_context():
        db.session.add(User(
            email="USER@example.com", username="duplicate", password_hash="unused"
        ))
        db.session.commit()

    response = app.test_cli_runner().invoke(args=["grant-admin", "user@example.com"])

    assert response.exit_code != 0
    assert "Multiple accounts match" in response.output
    with app.app_context():
        assert all(not user.is_admin for user in db.session.execute(db.select(User)).scalars())


def test_revoke_admin_command_removes_access(app, logged_in_client, registered_user):
    with app.app_context():
        db.session.get(User, registered_user).is_admin = True
        db.session.commit()
    with app.app_context():
        assert b'id="user-search"' in logged_in_client.get("/account").data

    runner = app.test_cli_runner()
    with app.app_context():
        response = runner.invoke(args=["revoke-admin", " USER@EXAMPLE.COM "])

    assert response.exit_code == 0
    assert "Administrator access revoked from user@example.com." in response.output
    with app.app_context():
        assert not db.session.get(User, registered_user).is_admin
    with app.app_context():
        assert b'id="user-search"' not in logged_in_client.get("/account").data
    with app.app_context():
        assert logged_in_client.post(f"/users/{registered_user}/delete").status_code == 403

    with app.app_context():
        repeated = runner.invoke(args=["revoke-admin", "user@example.com"])
    assert repeated.exit_code == 0
    assert "is not an administrator" in repeated.output


def test_revoke_admin_command_rejects_missing_account(app, registered_user):
    with app.app_context():
        db.session.get(User, registered_user).is_admin = True
        db.session.commit()

    response = app.test_cli_runner().invoke(args=["revoke-admin", "missing@example.com"])

    assert response.exit_code != 0
    assert "No account found" in response.output
    with app.app_context():
        assert db.session.get(User, registered_user).is_admin


def test_revoke_admin_command_rejects_ambiguous_email(app, registered_user):
    with app.app_context():
        db.session.get(User, registered_user).is_admin = True
        db.session.add(User(
            email="USER@example.com", username="duplicate", password_hash="unused", is_admin=True
        ))
        db.session.commit()

    response = app.test_cli_runner().invoke(args=["revoke-admin", "user@example.com"])

    assert response.exit_code != 0
    assert "Multiple accounts match" in response.output
    with app.app_context():
        assert all(user.is_admin for user in db.session.execute(db.select(User)).scalars())


def test_delete_own_account_removes_stock_and_logs_out(
    logged_in_client, app, registered_user
):
    with app.app_context():
        category = Category(name="Resistors")
        db.session.add(category)
        db.session.flush()
        parts = [Part(name="First", cat_id=category.id), Part(name="Second", cat_id=category.id)]
        other = User(email="other@example.com", username="other", password_hash="unused")
        db.session.add_all(parts + [other])
        db.session.flush()
        db.session.add_all([
            UserStock(user_id=registered_user, part_id=part.id, quantity=1) for part in parts
        ] + [UserStock(user_id=other.id, part_id=parts[0].id, quantity=5)])
        db.session.commit()
        part_ids, other_id = [part.id for part in parts], other.id

    page = logged_in_client.get("/account")
    assert b'action="/account/delete"' in page.data
    assert b"<h2 class=\"section-title\">Users</h2>" not in page.data
    assert b'id="user-search"' not in page.data
    assert b"js/user_search.js" not in page.data
    response = logged_in_client.post("/account/delete")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert "/login?next=" in logged_in_client.get("/categories").headers["Location"]
    with app.app_context():
        assert db.session.get(User, registered_user) is None
        assert all(db.session.get(UserStock, (registered_user, part_id)) is None for part_id in part_ids)
        assert all(db.session.get(Part, part_id) is not None for part_id in part_ids)
        assert db.session.get(UserStock, (other_id, part_ids[0])).quantity == 5


def test_admin_can_delete_another_user_and_their_stock(client, app, registered_user):
    with app.app_context():
        admin = User(
            email="admin@example.com", username="admin",
            password_hash=generate_password_hash("Strong-Password1"), is_admin=True,
        )
        category = Category(name="Resistors")
        db.session.add_all([admin, category])
        db.session.flush()
        part = Part(name="Shared", cat_id=category.id)
        db.session.add(part)
        db.session.flush()
        db.session.add_all([
            UserStock(user_id=admin.id, part_id=part.id, quantity=8),
            UserStock(user_id=registered_user, part_id=part.id, quantity=4),
        ])
        db.session.commit()
        admin_id, part_id = admin.id, part.id

    with app.app_context():
        assert client.post(
            "/login", data={"email": "admin@example.com", "password": "Strong-Password1"}
        ).status_code == 302
    other_client = app.test_client()
    with app.app_context():
        assert other_client.post(
            "/login", data={"email": "user@example.com", "password": "Strong-Password1"}
        ).status_code == 302
    with app.app_context():
        app.config["WTF_CSRF_ENABLED"] = True
        page = client.get("/account")
        assert f'action="/users/{registered_user}/delete"'.encode() in page.data
        assert b'id="user-search"' in page.data
        assert b'data-username="test-user"' in page.data
        assert b"js/user_search.js" in page.data
        token = re.search(rb'name="csrf_token" value="([^"]+)"', page.data).group(1).decode()
        assert client.post(f"/users/{registered_user}/delete").status_code == 400
        response = client.post(f"/users/{registered_user}/delete", data={"csrf_token": token})
        assert client.post(f"/users/{registered_user}/delete", data={"csrf_token": token}).status_code == 404
        assert client.post(f"/users/{2**63}/delete", data={"csrf_token": token}).status_code == 404
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/account")
    with app.app_context():
        assert "/login?next=" in other_client.get("/categories").headers["Location"]
    with app.app_context():
        assert db.session.get(User, registered_user) is None
        assert db.session.get(UserStock, (registered_user, part_id)) is None
        assert db.session.get(UserStock, (admin_id, part_id)).quantity == 8
        assert db.session.get(Part, part_id) is not None


def test_user_deletion_requires_authorization_post_and_csrf(
    client, logged_in_client, app, registered_user
):
    anonymous = app.test_client()
    with app.app_context():
        assert anonymous.post("/account/delete").status_code == 302
        assert anonymous.post(f"/users/{registered_user}/delete").status_code == 302
    with app.app_context():
        assert logged_in_client.get("/account/delete").status_code == 405
        assert logged_in_client.post(f"/users/{registered_user}/delete").status_code == 403
        app.config["WTF_CSRF_ENABLED"] = True
        assert logged_in_client.post("/account/delete").status_code == 400
    with app.app_context():
        assert db.session.get(User, registered_user) is not None


def test_admin_deleting_own_user_id_logs_out(logged_in_client, app, registered_user):
    with app.app_context():
        db.session.get(User, registered_user).is_admin = True
        db.session.commit()
    with app.app_context():
        response = logged_in_client.post(f"/users/{registered_user}/delete")
    assert response.headers["Location"].endswith("/login")
    with app.app_context():
        assert "/login?next=" in logged_in_client.get("/categories").headers["Location"]


def test_deleted_users_session_cannot_access_reused_user_id(client, app, registered_user):
    with app.app_context():
        assert client.post(
            "/login", data={
                "email": "user@example.com", "password": "Strong-Password1", "remember": "on"
            },
        ).status_code == 302
    admin = app.test_client()
    with app.app_context():
        user = db.session.get(User, registered_user)
        user.is_admin = True
        db.session.commit()
        assert admin.post(
            "/login", data={"email": "user@example.com", "password": "Strong-Password1"}
        ).status_code == 302
        assert admin.post("/account/delete").status_code == 302
    with app.app_context():
        assert signup(client, email="replacement@example.com").status_code == 302
        replacement = db.session.execute(db.select(User)).scalar_one()
        assert replacement.id == registered_user
    with app.app_context():
        response = client.get("/categories")
        assert "/login?next=" in response.headers["Location"]
    client.delete_cookie(app.config["SESSION_COOKIE_NAME"])
    with app.app_context():
        response = client.get("/categories")
        assert "/login?next=" in response.headers["Location"]
