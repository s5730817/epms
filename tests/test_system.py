import pytest
from sqlalchemy import event
from werkzeug.security import generate_password_hash

from epms.extensions import db
from epms.models import Category, Part, User, UserStock


def add_category(name="Resistors"):
    category = Category(name=name)
    db.session.add(category)
    db.session.commit()
    return category


def add_part(category, name="R100", quantity=None, user_id=None):
    part = Part(name=name, cat_id=category.id, doc_link="")
    db.session.add(part)
    db.session.flush()
    if quantity is not None:
        db.session.add(
            UserStock(user_id=user_id, part_id=part.id, quantity=quantity)
        )
    db.session.commit()
    return part


class StubCollection:
    def __init__(self, document=None):
        self.document = document

    def find_one(self, query):
        return self.document


def test_anonymous_navigation_uses_public_links(client):
    response = client.get("/login")

    assert response.status_code == 200
    assert b'href="/login">Login</a>' in response.data
    assert b'href="/signup">Sign up</a>' in response.data
    assert b'href="/categories"' not in response.data
    assert b'href="/add_part"' not in response.data
    assert b'Log out' not in response.data
    assert b'class="brand" href="/login"' in response.data


def test_authenticated_navigation_uses_inventory_links(logged_in_client):
    response = logged_in_client.get("/categories")

    assert response.status_code == 200
    assert b'class="brand" href="/categories"' in response.data
    assert b'href="/categories">Categories</a>' in response.data
    assert b'href="/parts/new">Add part</a>' in response.data
    assert b'action="/logout"' in response.data
    assert b'name="csrf_token"' in response.data
    assert b'href="/signup"' not in response.data


def test_flash_messages_are_rendered_as_alerts(client):
    response = client.post(
        "/login",
        data={"email": "missing@example.com", "password": "invalid-password"},
    )

    assert response.status_code == 401
    assert b'<div class="notice" role="alert">Invalid login credentials</div>' in response.data


@pytest.mark.parametrize(
    "path,method",
    [
        ("/categories", "get"),
        ("/add_part", "get"),
        ("/update_part_qtt?part_id=1", "post"),
        ("/api/suggest?q=part", "get"),
    ],
)
def test_inventory_routes_require_authentication(client, path, method):
    response = getattr(client, method)(path)

    assert response.status_code == 302
    assert "/login?next=" in response.headers["Location"]


def test_categories_page_lists_categories(logged_in_client, app):
    with app.app_context():
        db.session.add_all([Category(name="Resistors"), Category(name="Capacitors")])
        db.session.commit()

    response = logged_in_client.get("/categories")

    assert response.status_code == 200
    assert b"Resistors" in response.data
    assert b"Capacitors" in response.data


def test_categories_page_has_labelled_search_results(logged_in_client):
    response = logged_in_client.get("/categories")

    assert b'<label for="search">Search parts</label>' in response.data
    assert b'<ul id="suggestions" class="search-suggestions"></ul>' in response.data


def test_category_inventory_is_scoped_to_current_user(
    logged_in_client, app, registered_user
):
    with app.app_context():
        category = add_category()
        owned_part = add_part(category, name="Owned resistor", quantity=7, user_id=registered_user)
        other_user = User(
            email="other@example.com",
            username="other-user",
            password_hash=generate_password_hash("Strong-Password1"),
        )
        db.session.add(other_user)
        db.session.flush()
        db.session.add(
            UserStock(user_id=other_user.id, part_id=owned_part.id, quantity=99)
        )
        private_part = add_part(
            category, name="Other resistor", quantity=3, user_id=other_user.id
        )
        category_id = category.id
        owned_part_id = owned_part.id
        private_part_id = private_part.id

    response = logged_in_client.get(f"/categories/{category_id}")

    assert response.status_code == 200
    assert b"Owned resistor" in response.data
    assert b">7<" in response.data
    assert b"Other resistor" not in response.data
    assert f'/parts/{owned_part_id}'.encode() in response.data
    assert f'/parts/{private_part_id}'.encode() not in response.data


@pytest.mark.parametrize("quantity,low_stock", [(0, True), (1, True), (9, True), (10, False), (11, False)])
def test_low_stock_warning_on_inventory_and_part(
    logged_in_client, app, registered_user, monkeypatch, quantity, low_stock
):
    with app.app_context():
        category = add_category()
        part = add_part(category, quantity=quantity, user_id=registered_user)
        category_id, part_id = category.id, part.id

    monkeypatch.setattr("epms.routes.parts.part_collection", lambda: StubCollection())
    warning = b'<span class="stock-warning">Low stock</span>'
    for path in (f"/categories/{category_id}", f"/parts/{part_id}"):
        response = logged_in_client.get(path)
        assert response.status_code == 200
        assert (warning in response.data) is low_stock


def test_part_without_stock_has_no_low_stock_warning(logged_in_client, app, monkeypatch):
    with app.app_context():
        part = add_part(add_category())
        part_id = part.id

    monkeypatch.setattr("epms.routes.parts.part_collection", lambda: StubCollection())
    response = logged_in_client.get(f"/parts/{part_id}")

    assert response.status_code == 200
    assert b"Not in stock" in response.data
    assert b"Low stock" not in response.data


def test_new_part_page_includes_existing_part_search(logged_in_client):
    response = logged_in_client.get("/parts/new")

    assert response.status_code == 200
    assert b"data-part-search" in response.data
    assert b'id="suggestions-status"' in response.data
    assert b'<ul id="suggestions" class="search-suggestions"></ul>' in response.data


def test_add_part_creates_part_and_initial_stock(
    logged_in_client, app, registered_user
):
    with app.app_context():
        category = add_category()
        category_id = category.id

    response = logged_in_client.post(
        "/add_part",
        data={
            "name": "10k resistor",
            "quantity": "25",
            "doc-link": "https://example.com/resistor.pdf",
            "category": str(category_id),
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/categories")
    with app.app_context():
        part = db.session.query(Part).filter_by(name="10k resistor").one()
        stock = db.session.get(UserStock, (registered_user, part.id))
        assert part.cat_id == category_id
        assert part.doc_link == "https://example.com/resistor.pdf"
        assert stock.quantity == 25


def test_update_quantity_creates_then_updates_stock(
    logged_in_client, app, registered_user
):
    with app.app_context():
        category = add_category()
        part = add_part(category)
        part_id = part.id

    first_response = logged_in_client.post(
        f"/update_part_qtt?part_id={part_id}", data={"new_qtt": "4"}
    )
    second_response = logged_in_client.post(
        f"/parts/{part_id}/quantity", data={"new_qtt": "9"}
    )

    assert first_response.status_code == 302
    assert second_response.status_code == 302
    with app.app_context():
        stock = db.session.query(UserStock).filter_by(
            user_id=registered_user, part_id=part_id
        ).one()
        assert stock.quantity == 9


def test_remove_part_only_deletes_current_users_stock(
    logged_in_client, app, registered_user, monkeypatch
):
    with app.app_context():
        category = add_category()
        part = add_part(category, quantity=0, user_id=registered_user)
        other = User(email="other@example.com", username="other", password_hash="unused")
        db.session.add(other)
        db.session.flush()
        db.session.add(UserStock(user_id=other.id, part_id=part.id, quantity=12))
        db.session.commit()
        category_id, part_id, other_id = category.id, part.id, other.id

    monkeypatch.setattr("epms.routes.parts.part_collection", lambda: StubCollection())
    page = logged_in_client.get(f"/parts/{part_id}")
    assert f'action="/parts/{part_id}/delete"'.encode() in page.data

    response = logged_in_client.post(f"/parts/{part_id}/delete")
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/categories/{category_id}")
    with app.app_context():
        assert db.session.get(UserStock, (registered_user, part_id)) is None
        assert db.session.get(UserStock, (other_id, part_id)).quantity == 12
        assert db.session.get(Part, part_id) is not None

    assert b"R100" not in logged_in_client.get(f"/categories/{category_id}").data
    page = logged_in_client.get(f"/parts/{part_id}")
    assert b"Not in stock" in page.data
    assert b"Remove from my stock" not in page.data
    assert logged_in_client.post(
        f"/parts/{part_id}/quantity", data={"new_qtt": "2"}
    ).status_code == 302
    with app.app_context():
        assert db.session.get(UserStock, (registered_user, part_id)).quantity == 2


def test_remove_part_handles_missing_stock_and_invalid_part(logged_in_client, app):
    with app.app_context():
        part_id = add_part(add_category()).id
    response = logged_in_client.post(f"/parts/{part_id}/delete")
    assert response.headers["Location"].endswith(f"/parts/{part_id}")
    with logged_in_client.session_transaction() as session:
        assert session["_flashes"][-1][1] == "That part is not in your stock."
    for invalid_id in ("999999", str(2**63)):
        response = logged_in_client.post(f"/parts/{invalid_id}/delete")
        assert response.headers["Location"].endswith("/categories")


def test_remove_part_requires_login_and_csrf(client, logged_in_client, app, registered_user):
    with app.app_context():
        part_id = add_part(add_category(), quantity=3, user_id=registered_user).id
    anonymous = app.test_client()
    with app.app_context():
        assert anonymous.post(f"/parts/{part_id}/delete").status_code == 302
    with app.app_context():
        assert logged_in_client.get(f"/parts/{part_id}/delete").status_code == 405
        app.config["WTF_CSRF_ENABLED"] = True
        assert logged_in_client.post(f"/parts/{part_id}/delete").status_code == 400
    with app.app_context():
        assert db.session.get(UserStock, (registered_user, part_id)).quantity == 3


def test_part_page_shows_stock_and_hides_admin_controls(
    logged_in_client, app, registered_user, monkeypatch
):
    with app.app_context():
        category = add_category()
        part = add_part(category, quantity=6, user_id=registered_user)
        part_id = part.id

    monkeypatch.setattr(
        "epms.routes.parts.part_collection",
        lambda: StubCollection({"data": {"Resistance": "100 ohm"}}),
    )
    response = logged_in_client.get(f"/categories/part/{part_id}")

    assert response.status_code == 200
    assert b"Currently available" in response.data
    assert b"<strong>6</strong>" in response.data
    assert b"Resistance" in response.data
    assert b"100 ohm" in response.data
    assert b"Update datasheet" not in response.data
    assert b'action="/update_part_link' not in response.data
    assert b'name="part_datasheet"' not in response.data
    assert logged_in_client.get(f"/parts/{part_id}").status_code == 200


def test_non_admin_cannot_change_documentation_link(
    logged_in_client, app
):
    with app.app_context():
        category = add_category()
        part = add_part(category)
        part_id = part.id

    response = logged_in_client.post(
        f"/update_part_link?part_id={part_id}",
        data={"new_link": "https://example.com/new.pdf"},
    )

    assert response.status_code == 403
    with app.app_context():
        assert db.session.get(Part, part_id).doc_link == ""


def test_admin_can_change_documentation_link(client, app):
    with app.app_context():
        admin = User(
            email="admin@example.com",
            username="admin",
            password_hash=generate_password_hash("Strong-Password1"),
            is_admin=True,
        )
        db.session.add(admin)
        category = add_category()
        part = add_part(category)
        part_id = part.id

    response = client.post(
        "/login",
        data={"email": "admin@example.com", "password": "Strong-Password1"},
    )
    assert response.status_code == 302

    response = client.post(
        f"/update_part_link?part_id={part_id}",
        data={"new_link": "https://example.com/updated.pdf"},
    )

    assert response.status_code == 302
    with app.app_context():
        assert (
            db.session.get(Part, part_id).doc_link
            == "https://example.com/updated.pdf"
        )


def test_duplicate_datasheet_links_to_existing_part(
    client, app, registered_user, monkeypatch
):
    from epms.models import DatasheetJob

    with app.app_context():
        db.session.get(User, registered_user).is_admin = True
        category = add_category()
        original = add_part(category, name="Original")
        target = add_part(category, name="Target")
        original_id, target_id = original.id, target.id
        db.session.add(DatasheetJob(
            part_id=target_id, status="duplicate", duplicate_part_id=original_id,
            file_hash="test", queued_at=1, keep_file=False,
        ))
        db.session.commit()

    assert client.post(
        "/login",
        data={"email": "user@example.com", "password": "Strong-Password1"},
    ).status_code == 302
    monkeypatch.setattr("epms.routes.parts.part_collection", lambda: StubCollection())
    response = client.get(f"/parts/{target_id}")
    assert response.status_code == 200
    assert f'href="/parts/{original_id}"'.encode() in response.data


def test_suggestions_require_two_characters_and_are_case_insensitive(
    logged_in_client, app
):
    with app.app_context():
        category = add_category()
        for name in [
            "R100-1",
            "R100-2",
            "r100-3",
            "R100-4",
            "R100-5",
            "R100-6",
            "Capacitor",
        ]:
            add_part(category, name=name)

    assert logged_in_client.get("/api/suggest?q=r").get_json() == []
    assert logged_in_client.get("/api/suggest").get_json() == []

    response = logged_in_client.get("/api/suggest?q=R1")

    assert response.status_code == 200
    assert [item["name"] for item in response.get_json()] == [
        "R100-1",
        "R100-2",
        "r100-3",
        "R100-4",
        "R100-5",
    ]
    assert logged_in_client.get("/api/parts/suggestions?q=R1").get_json() == response.get_json()


def test_suggestions_load_names_once_and_search_cached_data(logged_in_client, app):
    with app.app_context():
        category = add_category()
        part = add_part(category, name="R100-1")
        part_id = part.id
        engine = db.engine

    part_selects = []

    def record_select(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT") and "FROM parts" in statement:
            part_selects.append(statement)

    event.listen(engine, "before_cursor_execute", record_select)
    try:
        expected = [{"name": "R100-1", "part_id": part_id}]
        assert logged_in_client.get("/api/suggest?q=R1").get_json() == expected
        assert logged_in_client.get("/api/suggest?q=100").get_json() == expected
        assert logged_in_client.get("/api/suggest?q=R_00").get_json() == expected
        assert len(part_selects) == 1
    finally:
        event.remove(engine, "before_cursor_execute", record_select)


def test_added_part_is_searchable_after_cache_is_warmed(logged_in_client, app):
    with app.app_context():
        category_id = add_category().id

    assert logged_in_client.get("/api/suggest?q=new").get_json() == []
    response = logged_in_client.post(
        "/add_part",
        data={"name": "New resistor", "quantity": "3", "category": str(category_id)},
    )
    assert response.status_code == 302
    with app.app_context():
        part_id = db.session.execute(
            db.select(Part.id).where(Part.name == "New resistor")
        ).scalar_one()

    assert logged_in_client.get("/api/suggest?q=NEW").get_json() == [
        {"name": "New resistor", "part_id": part_id}
    ]
