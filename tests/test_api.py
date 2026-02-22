"""Basic API tests for KOC Docs System"""
import pytest
from fastapi.testclient import TestClient

# Skip if api not importable
try:
    from api import app
    client = TestClient(app)
except ImportError:
    client = None
    app = None


@pytest.mark.skipif(client is None, reason="api not available")
def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data.get("ok") is True


@pytest.mark.skipif(client is None, reason="api not available")
def test_status():
    r = client.get("/api/status")
    assert r.status_code == 200
    data = r.json()
    assert "documents" in data


@pytest.mark.skipif(client is None, reason="api not available")
def test_documents_list():
    r = client.get("/api/documents?limit=5")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.skipif(client is None, reason="api not available")
def test_stats():
    r = client.get("/api/stats")
    assert r.status_code == 200
    data = r.json()
    assert "total_documents" in data
    assert "by_type" in data


@pytest.mark.skipif(client is None, reason="api not available")
def test_login_invalid():
    r = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert r.status_code in (400, 401)


@pytest.mark.skipif(client is None, reason="api not available")
def test_login_valid():
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
    assert r.status_code == 200
    data = r.json()
    assert "token" in data


@pytest.mark.skipif(client is None, reason="api not available")
def test_me_requires_auth():
    r = client.get("/api/auth/me")
    assert r.status_code == 401


@pytest.mark.skipif(client is None, reason="api not available")
def test_documents_count_total():
    r = client.get("/api/documents?limit=5&count_total=1")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert isinstance(data["items"], list)


@pytest.mark.skipif(client is None, reason="api not available")
def test_graph_returns_metadata():
    r = client.get("/api/graph?limit=10")
    assert r.status_code == 200
    data = r.json()
    assert "nodes" in data
    assert "links" in data
    assert "total_links" in data
    assert "truncated" in data
