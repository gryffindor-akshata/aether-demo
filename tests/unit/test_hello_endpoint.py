"""Comprehensive unit tests for Hello API endpoint."""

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
    """Comprehensive tests for the /api/hello endpoint."""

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

    def test_hello_response_structure(self, client):
        """Test complete hello response structure."""
        response = client.get("/api/hello")
        data = response.get_json()
        expected = {"message": "Hello, World!"}
        assert data == expected

    def test_hello_only_accepts_get(self, client):
        """Test hello endpoint only accepts GET method."""
        # POST should fail
        response = client.post("/api/hello")
        assert response.status_code == 405

        # PUT should fail
        response = client.put("/api/hello")
        assert response.status_code == 405

        # DELETE should fail
        response = client.delete("/api/hello")
        assert response.status_code == 405

        # PATCH should fail
        response = client.patch("/api/hello")
        assert response.status_code == 405

    def test_hello_with_query_params_ignored(self, client):
        """Test hello endpoint ignores query parameters."""
        response = client.get("/api/hello?foo=bar&baz=123")
        assert response.status_code == 200
        data = response.get_json()
        assert data["message"] == "Hello, World!"

    def test_hello_with_headers(self, client):
        """Test hello endpoint works with custom headers."""
        response = client.get(
            "/api/hello",
            headers={"Accept": "application/json", "X-Custom-Header": "test"},
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["message"] == "Hello, World!"


class TestHelloEndpointEdgeCases:
    """Edge case tests for hello endpoint."""

    @pytest.fixture
    def app(self):
        """Create app fixture."""
        return create_app("testing")

    def test_hello_multiple_requests(self, app):
        """Test hello endpoint handles multiple sequential requests."""
        with app.test_client() as client:
            for _ in range(10):
                response = client.get("/api/hello")
                assert response.status_code == 200
                assert response.get_json()["message"] == "Hello, World!"

    def test_hello_in_different_environments(self):
        """Test hello endpoint works in different app configurations."""
        for config in ["development", "testing"]:
            app = create_app(config)
            with app.test_client() as client:
                response = client.get("/api/hello")
                assert response.status_code == 200
                data = response.get_json()
                assert data["message"] == "Hello, World!"
