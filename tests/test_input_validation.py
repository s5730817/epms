import pytest

from epms.extensions import db
from epms.models import Category, Part, User, UserStock


def add_category():
    category = Category(name="Resistors")
    db.session.add(category)
    db.session.commit()
    return category


def add_part(category):
    part = Part(name="R100", cat_id=category.id, doc_link="")
    db.session.add(part)
    db.session.commit()
    return part


@pytest.mark.parametrize("quantity", ["-1", "not-a-number", "", "1.5"])
def test_add_part_rejects_invalid_quantity(
    logged_in_client, app, registered_user, quantity
):
    with app.app_context():
        category = add_category()
        category_id = category.id

    response = logged_in_client.post(
        "/add_part",
        data={
            "name": "Invalid stock",
            "quantity": quantity,
            "category": str(category_id),
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/parts/new")
    with app.app_context():
        assert db.session.query(Part).filter_by(name="Invalid stock").count() == 0
        assert db.session.query(UserStock).filter_by(user_id=registered_user).count() == 0


def test_add_part_rejects_quantity_above_sqlite_integer_max(
    logged_in_client, app, registered_user
):
    with app.app_context():
        category = add_category()
        category_id = category.id

    response = logged_in_client.post(
        "/add_part",
        data={
            "name": "Overflow quantity",
            "quantity": str((2**63)),
            "category": str(category_id),
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/parts/new")
    with app.app_context():
        assert db.session.query(Part).filter_by(name="Overflow quantity").count() == 0
        assert db.session.query(UserStock).filter_by(user_id=registered_user).count() == 0


def test_quantity_update_rejects_negative_value(
    logged_in_client, app, registered_user
):
    with app.app_context():
        category = add_category()
        part = add_part(category)
        db.session.add(
            UserStock(user_id=registered_user, part_id=part.id, quantity=5)
        )
        db.session.commit()
        part_id = part.id

    response = logged_in_client.post(
        f"/update_part_qtt?part_id={part_id}",
        data={"new_qtt": "-1"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/parts/{part_id}")
    with app.app_context():
        assert db.session.get(UserStock, (registered_user, part_id)).quantity == 5


def test_quantity_update_handles_non_numeric_value(logged_in_client, app):
    app.config["PROPAGATE_EXCEPTIONS"] = False
    with app.app_context():
        category = add_category()
        part = add_part(category)
        part_id = part.id

    response = logged_in_client.post(
        f"/update_part_qtt?part_id={part_id}",
        data={"new_qtt": "not-a-number"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/parts/{part_id}")


def test_unknown_part_page_redirects_with_message(logged_in_client, app, monkeypatch):
    app.config["PROPAGATE_EXCEPTIONS"] = False
    monkeypatch.setattr(
        "epms.routes.parts.part_collection",
        lambda: type("Collection", (), {"find_one": lambda self, query: None})(),
    )

    response = logged_in_client.get("/categories/part/999999", follow_redirects=True)

    assert response.status_code == 200
    assert b"That part does not exist." in response.data


def test_quantity_update_rejects_unknown_part(
    logged_in_client, app, registered_user
):
    response = logged_in_client.post(
        "/update_part_qtt?part_id=999999",
        data={"new_qtt": "1"},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/categories")
    with app.app_context():
        assert (
            db.session.get(UserStock, (registered_user, 999999))
            is None
        )


@pytest.mark.parametrize("category_id", ["invalid", "0", str(2**63), "999999"])
def test_add_part_rejects_unknown_category(logged_in_client, app, category_id):
    app.config["PROPAGATE_EXCEPTIONS"] = False

    response = logged_in_client.post(
        "/add_part",
        data={
            "name": "Orphaned part",
            "quantity": "1",
            "category": category_id,
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Please select an existing category." in response.data
    with app.app_context():
        assert db.session.query(Part).filter_by(name="Orphaned part").count() == 0


@pytest.mark.parametrize("endpoint", ["update_part_qtt", "update_part_link", "update_datasheet"])
@pytest.mark.parametrize("part_id", [None, "invalid", "0", str(2**63), "999999"])
def test_invalid_part_ids_redirect_before_updates(
    client, app, registered_user, monkeypatch, endpoint, part_id
):
    with app.app_context():
        db.session.get(User, registered_user).is_admin = True
        db.session.commit()
    login_response = client.post(
        "/login",
        data={"email": "user@example.com", "password": "Strong-Password1"},
    )
    assert login_response.status_code == 302

    def unexpected_save(file):
        pytest.fail("Invalid part IDs must be rejected before saving files")

    monkeypatch.setattr("epms.services.datasheets.save_file", unexpected_save)
    path = f"/{endpoint}"
    if part_id is not None:
        path += f"?part_id={part_id}"

    response = client.post(
        path,
        data={"new_qtt": "1", "new_link": "https://example.com"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Please select an existing part." in response.data


def test_invalid_quantity_flashes_message_on_part_page(
    logged_in_client, app, monkeypatch
):
    with app.app_context():
        part = add_part(add_category())
        part_id = part.id

    monkeypatch.setattr(
        "epms.routes.parts.part_collection",
        lambda: type("Collection", (), {"find_one": lambda self, query: None})(),
    )
    response = logged_in_client.post(
        f"/update_part_qtt?part_id={part_id}",
        data={"new_qtt": "-1"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Quantity cannot be negative." in response.data


def test_unknown_category_redirects_with_message(logged_in_client):
    response = logged_in_client.get("/categories/999999", follow_redirects=True)

    assert response.status_code == 200
    assert b"That category does not exist." in response.data


def test_valid_datasheet_part_reaches_upload_handling(client, app, registered_user, monkeypatch):
    with app.app_context():
        db.session.get(User, registered_user).is_admin = True
        part = add_part(add_category())
        part_id = part.id
        db.session.commit()
    assert client.post(
        "/login",
        data={"email": "user@example.com", "password": "Strong-Password1"},
    ).status_code == 302
    saved_files = []
    monkeypatch.setattr("epms.services.datasheets.save_file", lambda file: saved_files.append(file))

    response = client.post(f"/update_datasheet?part_id={part_id}")

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/parts/{part_id}")
    assert saved_files == [None]
