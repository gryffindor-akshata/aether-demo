"""Integration tests for API endpoints."""

import pytest

from src.app import create_app


class TestAPIIntegration:
    """Integration tests for the complete API."""

    @pytest.fixture
    def app(self):
        """Create test application fixture."""
        return create_app("testing")

    @pytest.fixture
    def client(self, app):
        """Create test client fixture."""
        with app.test_client() as client:
            yield client

    def test_api_health_full_request_response_cycle(self, client):
        """Test complete request/response cycle for health endpoint."""
        response = client.get("/api/health")

        # Verify response status
        assert response.status_code == 200

        # Verify response headers
        assert response.content_type == "application/json"

        # Verify response body
        data = response.get_json()
        assert data == {"status": "healthy", "service": "aether-demo"}

    def test_api_health_with_various_http_methods(self, client):
        """Test health endpoint responds correctly to various HTTP methods."""
        # GET should work
        get_response = client.get("/api/health")
        assert get_response.status_code == 200

        # Other methods should return 405 Method Not Allowed
        for method in [client.post, client.put, client.delete, client.patch]:
            response = method("/api/health")
            assert response.status_code == 405

    def test_api_404_response_format(self, client):
        """Test 404 responses have consistent format."""
        response = client.get("/api/nonexistent")

        assert response.status_code == 404
        assert response.content_type == "application/json"

        data = response.get_json()
        assert "error" in data
        assert data["error"] == "Not found"
        assert "message" in data


class TestHelloAPIIntegration:
    """Integration tests for the hello API endpoint."""

    @pytest.fixture
    def app(self):
        """Create test application fixture."""
        return create_app("testing")

    @pytest.fixture
    def client(self, app):
        """Create test client fixture."""
        with app.test_client() as client:
            yield client

    def test_api_hello_full_request_response_cycle(self, client):
        """Test complete request/response cycle for hello endpoint."""
        response = client.get("/api/hello")

        # Verify response status
        assert response.status_code == 200

        # Verify response headers
        assert response.content_type == "application/json"

        # Verify response body
        data = response.get_json()
        assert data == {"message": "Hello, World!"}

    def test_api_hello_with_various_http_methods(self, client):
        """Test hello endpoint responds correctly to various HTTP methods."""
        # GET should work
        get_response = client.get("/api/hello")
        assert get_response.status_code == 200

        # Other methods should return 405 Method Not Allowed
        for method in [client.post, client.put, client.delete, client.patch]:
            response = method("/api/hello")
            assert response.status_code == 405


class TestApplicationStartup:
    """Integration tests for application startup."""

    def test_app_starts_in_testing_mode(self):
        """Test app starts properly in testing mode."""
        app = create_app("testing")
        assert app is not None
        assert app.testing is True

    def test_app_starts_in_development_mode(self):
        """Test app starts properly in development mode."""
        app = create_app("development")
        assert app is not None
        assert app.debug is True

    def test_all_required_routes_registered(self):
        """Test all required routes are registered at startup."""
        app = create_app("testing")
        routes = [rule.rule for rule in app.url_map.iter_rules()]

        required_routes = ["/api/health", "/api/hello"]
        for route in required_routes:
            assert route in routes, f"Required route {route} not found"

    def test_blueprints_registered(self):
        """Test all required blueprints are registered."""
        app = create_app("testing")

        required_blueprints = ["health", "hello"]
        for bp_name in required_blueprints:
            assert bp_name in app.blueprints, f"Blueprint {bp_name} not registered"


class TestConcurrentRequests:
    """Tests for handling concurrent requests."""

    def test_multiple_sequential_requests(self):
        """Test handling multiple sequential requests."""
        app = create_app("testing")
        with app.test_client() as client:
            for i in range(10):
                response = client.get("/api/health")
                assert response.status_code == 200
                data = response.get_json()
                assert data["status"] == "healthy"


class TestRequestHeaders:
    """Tests for request header handling."""

    @pytest.fixture
    def client(self):
        """Create test client fixture."""
        app = create_app("testing")
        with app.test_client() as client:
            yield client

    def test_health_with_accept_json_header(self, client):
        """Test health endpoint with Accept: application/json header."""
        response = client.get("/api/health", headers={"Accept": "application/json"})
        assert response.status_code == 200
        assert response.content_type == "application/json"

    def test_health_with_custom_user_agent(self, client):
        """Test health endpoint accepts custom User-Agent."""
        response = client.get(
            "/api/health", headers={"User-Agent": "TestClient/1.0"}
        )
        assert response.status_code == 200

    def test_health_with_x_request_id(self, client):
        """Test health endpoint accepts X-Request-ID header."""
        response = client.get(
            "/api/health", headers={"X-Request-ID": "test-123"}
        )
        assert response.status_code == 200
