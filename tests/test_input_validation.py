import pytest

from epms.extensions import db
from epms.models import Category, Part, UserStock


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

    assert response.status_code == 400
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

    assert response.status_code == 400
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

    assert response.status_code == 400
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

    assert response.status_code == 400


def test_unknown_part_page_returns_not_found(logged_in_client, app, monkeypatch):
    app.config["PROPAGATE_EXCEPTIONS"] = False
    monkeypatch.setattr(
        "epms.routes.main.collection",
        type("Collection", (), {"find_one": lambda self, query: None})(),
    )

    response = logged_in_client.get("/categories/part/999999")

    assert response.status_code == 404


def test_quantity_update_rejects_unknown_part(
    logged_in_client, app, registered_user
):
    response = logged_in_client.post(
        "/update_part_qtt?part_id=999999",
        data={"new_qtt": "1"},
    )

    assert response.status_code == 404
    with app.app_context():
        assert (
            db.session.get(UserStock, (registered_user, 999999))
            is None
        )


def test_add_part_rejects_unknown_category(logged_in_client, app):
    app.config["PROPAGATE_EXCEPTIONS"] = False

    response = logged_in_client.post(
        "/add_part",
        data={
            "name": "Orphaned part",
            "quantity": "1",
            "category": "999999",
        },
    )

    assert response.status_code == 400
    with app.app_context():
        assert db.session.query(Part).filter_by(name="Orphaned part").count() == 0
