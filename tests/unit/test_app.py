"""Unit tests for Flask application factory."""

from src.app import create_app


class TestAppFactory:
    """Tests for the application factory."""

    def test_create_app_development(self):
        """Test creating app with development config."""
        app = create_app("development")
        assert app is not None
        assert app.config["DEBUG"] is True
        assert app.config["TESTING"] is False

    def test_create_app_testing(self):
        """Test creating app with testing config."""
        app = create_app("testing")
        assert app is not None
        assert app.config["TESTING"] is True
        assert app.config["DEBUG"] is True

    def test_create_app_default(self):
        """Test creating app with default config."""
        app = create_app()
        assert app is not None

    def test_health_endpoint(self):
        """Test health check endpoint returns correct response."""
        app = create_app("testing")
        with app.test_client() as client:
            response = client.get("/api/health")
            assert response.status_code == 200
            data = response.get_json()
            assert data["status"] == "healthy"
            assert data["service"] == "aether-demo"

    def test_404_error_handler(self):
        """Test 404 error handler returns JSON response."""
        app = create_app("testing")
        with app.test_client() as client:
            response = client.get("/nonexistent")
            assert response.status_code == 404
            data = response.get_json()
            assert "error" in data
            assert data["error"] == "Not found"
