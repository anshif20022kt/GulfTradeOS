from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app
from app.security import create_token


class FakeQuery:
    def __init__(self, model, session):
        self.model = model
        self.session = session
        self.filters = {}

    def filter_by(self, **kwargs):
        self.filters = kwargs
        return self

    def one_or_none(self):
        if self.model.__name__ == "Membership":
            if self.filters.get("user_id") == 1 and self.filters.get("company_id") == 1:
                return SimpleNamespace(user_id=1, company_id=1, role="operator")
            return None
        return None


class FakeSession:
    def __init__(self):
        self.user = SimpleNamespace(id=1, email="op@example.com", is_active=True, is_owner=False)
        self.company = SimpleNamespace(
            id=1,
            odoo_company_id=7,
            name="Gulf Cedar Trading LLC",
            currency="AED",
            country="United Arab Emirates",
        )

    def get(self, model, ident):
        if model.__name__ == "User" and ident == 1:
            return self.user
        if model.__name__ == "Company" and ident == 1:
            return self.company
        return None

    def query(self, model):
        return FakeQuery(model, self)

    def close(self):
        return None


def _override_db():
    yield FakeSession()


def test_live_docs_and_health_without_dependencies():
    with TestClient(app) as client:
        assert client.get("/live").status_code == 200
        assert client.get("/docs").status_code == 200
        assert "GulfTradeOS" in client.get("/openapi.json").text
        health = client.get("/health")
        assert health.status_code == 503
        body = health.json()
        assert body["status"] == "degraded"
        assert body["app_database"] is False
        assert body["odoo"] is False


def test_company_routes_require_a_token():
    with TestClient(app) as client:
        response = client.get("/api/companies")
    assert response.status_code == 401


def test_operator_cannot_read_another_company(monkeypatch):
    called = {"count": 0}

    class Ops:
        def list_partners(self, company_id, role=None):
            called["count"] += 1
            called["company_id"] = company_id
            return []

    monkeypatch.setattr("app.routers.trade.get_ops", lambda: Ops())
    app.dependency_overrides[get_db] = _override_db
    token = create_token(1, "op@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    try:
        with TestClient(app) as client:
            denied = client.get("/api/companies/2/partners", headers={**headers, "X-Company-Id": "2"})
            mismatch = client.get("/api/companies/1/partners", headers={**headers, "X-Company-Id": "2"})
            allowed = client.get("/api/companies/1/partners", headers={**headers, "X-Company-Id": "1"})
    finally:
        app.dependency_overrides.clear()

    assert denied.status_code == 403
    assert mismatch.status_code == 403
    assert allowed.status_code == 200
    assert called == {"count": 1, "company_id": 7}
