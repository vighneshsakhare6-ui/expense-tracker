import os

# MUST be set BEFORE importing app so tests NEVER touch instance/expenses.db
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

import pytest
from app import app, db
from models import Expense


@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.config["WTF_CSRF_ENABLED"] = False

    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def register_and_login(client):
    client.post(
        "/register",
        data={
            "username": "testuser",
            "email": "test@example.com",
            "password": "password123",
            "confirm_password": "password123",
        },
        follow_redirects=True,
    )
    return client.post(
        "/login",
        data={"email": "test@example.com", "password": "password123"},
        follow_redirects=True,
    )


def test_dashboard_requires_login(client):
    response = client.get("/dashboard", follow_redirects=False)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_register_and_login(client):
    response = register_and_login(client)
    assert response.status_code == 200
    assert b"Total Spending" in response.data


def test_add_and_view_expense(client):
    register_and_login(client)
    client.post(
        "/dashboard",
        data={
            "title": "Metro Ticket",
            "amount": "60",
            "category": "Travel",
            "date": "2026-12-24",
        },
        follow_redirects=True,
    )
    response = client.get("/expenses")
    assert b"Metro Ticket" in response.data
    assert b"60.00" in response.data


def test_delete_expense(client):
    register_and_login(client)
    client.post(
        "/dashboard",
        data={
            "title": "Coffee",
            "amount": "150",
            "category": "Food",
            "date": "2026-12-24",
        },
        follow_redirects=True,
    )
    with app.app_context():
        expense = Expense.query.filter_by(title="Coffee").first()
        expense_id = expense.id

    response = client.post(f"/delete/{expense_id}", follow_redirects=True)
    assert response.status_code == 200
    assert b"Coffee" not in response.data