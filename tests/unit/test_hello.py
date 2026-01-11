"""Unit tests for the hello endpoint."""

import pytest
from unittest.mock import patch
from src.api.app import create_app


@pytest.fixture
def app():
    """Create a Flask application for testing."""
    app = create_app()
    app.config['TESTING'] = True
    return app


@pytest.fixture
def client(app):
    """Create a test client for the Flask application."""
    with app.test_client() as client:
        yield client


class TestHelloEndpoint:
    """Test cases for GET /hello endpoint."""

    def test_hello_returns_200(self, client):
        """Test that GET /hello returns HTTP 200 status code."""
        response = client.get('/hello')
        assert response.status_code == 200

    def test_hello_returns_json(self, client):
        """Test that GET /hello returns JSON content type."""
        response = client.get('/hello')
        assert response.content_type == 'application/json'

    def test_hello_returns_correct_message(self, client):
        """Test that GET /hello returns the expected message."""
        response = client.get('/hello')
        data = response.get_json()
        assert data == {"message": "Hello, World!"}

    def test_hello_message_key_exists(self, client):
        """Test that the response contains the 'message' key."""
        response = client.get('/hello')
        data = response.get_json()
        assert "message" in data

    def test_hello_message_is_string(self, client):
        """Test that the message value is a string."""
        response = client.get('/hello')
        data = response.get_json()
        assert isinstance(data["message"], str)

    def test_hello_response_not_empty(self, client):
        """Test that the response body is not empty."""
        response = client.get('/hello')
        assert response.data is not None
        assert len(response.data) > 0


class TestHelloEndpointMethods:
    """Test cases for HTTP method handling on /hello endpoint."""

    def test_hello_post_not_allowed(self, client):
        """Test that POST /hello returns 405 Method Not Allowed."""
        response = client.post('/hello')
        assert response.status_code == 405

    def test_hello_put_not_allowed(self, client):
        """Test that PUT /hello returns 405 Method Not Allowed."""
        response = client.put('/hello')
        assert response.status_code == 405

    def test_hello_delete_not_allowed(self, client):
        """Test that DELETE /hello returns 405 Method Not Allowed."""
        response = client.delete('/hello')
        assert response.status_code == 405

    def test_hello_patch_not_allowed(self, client):
        """Test that PATCH /hello returns 405 Method Not Allowed."""
        response = client.patch('/hello')
        assert response.status_code == 405

    def test_method_not_allowed_returns_json(self, client):
        """Test that 405 response returns JSON error message."""
        response = client.post('/hello')
        assert response.content_type == 'application/json'
        data = response.get_json()
        assert "error" in data
        assert data["error"] == "Method not allowed"


class TestNotFoundEndpoint:
    """Test cases for 404 error handling."""

    def test_nonexistent_endpoint_returns_404(self, client):
        """Test that a non-existent endpoint returns 404."""
        response = client.get('/nonexistent')
        assert response.status_code == 404

    def test_not_found_returns_json(self, client):
        """Test that 404 response returns JSON error message."""
        response = client.get('/nonexistent')
        assert response.content_type == 'application/json'
        data = response.get_json()
        assert "error" in data
        assert data["error"] == "Not found"


class TestAppFactory:
    """Test cases for the Flask application factory."""

    def test_create_app_returns_flask_app(self, app):
        """Test that create_app returns a Flask application instance."""
        from flask import Flask
        assert isinstance(app, Flask)

    def test_app_has_testing_config(self, app):
        """Test that the app can be configured for testing."""
        assert app.config['TESTING'] is True

    def test_hello_blueprint_registered(self, app):
        """Test that the hello blueprint is registered."""
        assert 'hello' in app.blueprints

    def test_app_has_error_handlers(self, app):
        """Test that error handlers are registered."""
        # Check that error handlers exist by making requests
        with app.test_client() as client:
            # 404 handler
            response = client.get('/nonexistent')
            assert response.status_code == 404

            # 405 handler
            response = client.post('/hello')
            assert response.status_code == 405


class TestHelloEndpointExceptionHandling:
    """Test cases for exception handling in the hello endpoint."""

    def test_hello_endpoint_handles_jsonify_exception(self):
        """Test that the hello endpoint handles exceptions gracefully."""
        app = create_app()
        app.config['TESTING'] = False  # Disable testing to see error handler

        with patch('src.api.hello.jsonify') as mock_jsonify:
            # First call raises exception, second returns error response
            mock_jsonify.side_effect = [
                RuntimeError("Simulated jsonify error"),
                {"error": "Internal server error"}
            ]

            with app.test_client() as client:
                response = client.get('/hello')
                assert response.status_code == 500
