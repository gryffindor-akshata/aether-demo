"""Comprehensive unit tests for Health API endpoint."""

import pytest
from flask import Flask

from src.api.health import health_bp
from src.app import create_app


class TestHealthBlueprint:
    """Tests for the health blueprint registration and configuration."""

    def test_health_blueprint_exists(self):
        """Test that health blueprint is properly defined."""
        assert health_bp is not None
        assert health_bp.name == "health"

    def test_health_blueprint_has_route(self):
        """Test that health blueprint has the health route registered."""
        # Blueprint uses deferred registration, so we test via app
        app = create_app("testing")
        routes = [rule.rule for rule in app.url_map.iter_rules()]
        assert "/api/health" in routes


class TestHealthEndpoint:
    """Comprehensive tests for the /api/health endpoint."""

    @pytest.fixture
    def client(self):
        """Create test client fixture."""
        app = create_app("testing")
        with app.test_client() as client:
            yield client

    def test_health_returns_200_status(self, client):
        """Test health endpoint returns 200 OK status."""
        response = client.get("/api/health")
        assert response.status_code == 200

    def test_health_returns_json_content_type(self, client):
        """Test health endpoint returns JSON content type."""
        response = client.get("/api/health")
        assert response.content_type == "application/json"

    def test_health_response_contains_status(self, client):
        """Test health response contains 'status' field."""
        response = client.get("/api/health")
        data = response.get_json()
        assert "status" in data

    def test_health_status_is_healthy(self, client):
        """Test health status value is 'healthy'."""
        response = client.get("/api/health")
        data = response.get_json()
        assert data["status"] == "healthy"

    def test_health_response_contains_service(self, client):
        """Test health response contains 'service' field."""
        response = client.get("/api/health")
        data = response.get_json()
        assert "service" in data

    def test_health_service_name_is_correct(self, client):
        """Test service name is 'aether-demo'."""
        response = client.get("/api/health")
        data = response.get_json()
        assert data["service"] == "aether-demo"

    def test_health_response_structure(self, client):
        """Test complete health response structure."""
        response = client.get("/api/health")
        data = response.get_json()
        expected = {"status": "healthy", "service": "aether-demo"}
        assert data == expected

    def test_health_only_accepts_get(self, client):
        """Test health endpoint only accepts GET method."""
        # POST should fail
        response = client.post("/api/health")
        assert response.status_code == 405

        # PUT should fail
        response = client.put("/api/health")
        assert response.status_code == 405

        # DELETE should fail
        response = client.delete("/api/health")
        assert response.status_code == 405

        # PATCH should fail
        response = client.patch("/api/health")
        assert response.status_code == 405

    def test_health_with_query_params_ignored(self, client):
        """Test health endpoint ignores query parameters."""
        response = client.get("/api/health?foo=bar&baz=123")
        assert response.status_code == 200
        data = response.get_json()
        assert data["status"] == "healthy"

    def test_health_with_headers(self, client):
        """Test health endpoint works with custom headers."""
        response = client.get(
            "/api/health",
            headers={"Accept": "application/json", "X-Custom-Header": "test"},
        )
        assert response.status_code == 200
        data = response.get_json()
        assert data["status"] == "healthy"


class TestHealthEndpointEdgeCases:
    """Edge case tests for health endpoint."""

    @pytest.fixture
    def app(self):
        """Create app fixture."""
        return create_app("testing")

    def test_health_multiple_requests(self, app):
        """Test health endpoint handles multiple sequential requests."""
        with app.test_client() as client:
            for _ in range(10):
                response = client.get("/api/health")
                assert response.status_code == 200
                assert response.get_json()["status"] == "healthy"

    def test_health_in_different_environments(self):
        """Test health endpoint works in different app configurations."""
        for config in ["development", "testing"]:
            app = create_app(config)
            with app.test_client() as client:
                response = client.get("/api/health")
                assert response.status_code == 200
                data = response.get_json()
                assert data["status"] == "healthy"
                assert data["service"] == "aether-demo"
