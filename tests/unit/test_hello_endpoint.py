"""Unit tests for Hello API endpoint."""

import pytest

from src.api.hello import hello_bp
from src.app import create_app


class TestHelloBlueprint:
    """Tests for the hello blueprint registration and configuration."""

    def test_hello_blueprint_exists(self):
        """Test that hello blueprint is properly defined."""
        assert hello_bp is not None
        assert hello_bp.name == "hello"

    def test_hello_blueprint_has_route(self):
        """Test that hello blueprint has the hello route registered."""
        app = create_app("testing")
        routes = [rule.rule for rule in app.url_map.iter_rules()]
        assert "/api/hello" in routes


class TestHelloEndpoint:
    """Tests for the /api/hello endpoint."""

    @pytest.fixture
    def client(self):
        """Create test client fixture."""
        app = create_app("testing")
        with app.test_client() as client:
            yield client

    def test_hello_returns_200_status(self, client):
        """Test hello endpoint returns 200 OK status."""
        response = client.get("/api/hello")
        assert response.status_code == 200

    def test_hello_returns_json_content_type(self, client):
        """Test hello endpoint returns JSON content type."""
        response = client.get("/api/hello")
        assert response.content_type == "application/json"

    def test_hello_response_contains_message(self, client):
        """Test hello response contains 'message' field."""
        response = client.get("/api/hello")
        data = response.get_json()
        assert "message" in data

    def test_hello_message_is_correct(self, client):
        """Test hello message value is 'Hello, World!'."""
        response = client.get("/api/hello")
        data = response.get_json()
        assert data["message"] == "Hello, World!"

    def test_hello_only_accepts_get(self, client):
        """Test hello endpoint only accepts GET method."""
        response = client.post("/api/hello")
        assert response.status_code == 405

        response = client.put("/api/hello")
        assert response.status_code == 405

        response = client.delete("/api/hello")
        assert response.status_code == 405
