"""Unit tests for the Flask application factory."""

import pytest
from unittest.mock import patch
from flask import Flask
from src.api.app import create_app


class TestCreateApp:
    """Test cases for the create_app factory function."""

    def test_create_app_returns_flask_instance(self):
        """Test that create_app returns a Flask application."""
        app = create_app()
        assert isinstance(app, Flask)

    def test_create_app_registers_hello_blueprint(self):
        """Test that the hello blueprint is registered."""
        app = create_app()
        assert 'hello' in app.blueprints

    def test_create_app_multiple_calls_return_different_instances(self):
        """Test that multiple calls create different app instances."""
        app1 = create_app()
        app2 = create_app()
        assert app1 is not app2


class TestErrorHandlers:
    """Test cases for application error handlers."""

    @pytest.fixture
    def app(self):
        """Create a Flask application for testing."""
        app = create_app()
        app.config['TESTING'] = True
        return app

    @pytest.fixture
    def client(self, app):
        """Create a test client."""
        with app.test_client() as client:
            yield client

    def test_404_handler_returns_json(self, client):
        """Test that 404 errors return JSON response."""
        response = client.get('/this-does-not-exist')
        assert response.status_code == 404
        assert response.content_type == 'application/json'
        data = response.get_json()
        assert data == {"error": "Not found"}

    def test_405_handler_returns_json(self, client):
        """Test that 405 errors return JSON response."""
        response = client.post('/hello')
        assert response.status_code == 405
        assert response.content_type == 'application/json'
        data = response.get_json()
        assert data == {"error": "Method not allowed"}

    def test_404_for_various_paths(self, client):
        """Test 404 handling for various non-existent paths."""
        paths = ['/foo', '/bar/baz', '/api/unknown', '/hello/world']
        for path in paths:
            response = client.get(path)
            assert response.status_code == 404, f"Expected 404 for {path}"

    def test_multiple_method_types_return_405(self, client):
        """Test that all non-GET methods return 405 for /hello."""
        methods = ['post', 'put', 'delete', 'patch']
        for method in methods:
            response = getattr(client, method)('/hello')
            assert response.status_code == 405, f"Expected 405 for {method.upper()} /hello"


class TestAppConfiguration:
    """Test cases for application configuration."""

    def test_app_can_be_configured_for_testing(self):
        """Test that the app accepts testing configuration."""
        app = create_app()
        app.config['TESTING'] = True
        assert app.config['TESTING'] is True

    def test_app_debug_mode_can_be_set(self):
        """Test that debug mode can be configured."""
        app = create_app()
        app.config['DEBUG'] = True
        assert app.config['DEBUG'] is True

    def test_app_default_name(self):
        """Test that the app has the correct name."""
        app = create_app()
        assert app.name == 'src.api.app'


class TestExceptionHandlers:
    """Test cases for exception handling."""

    def test_unhandled_exception_returns_500(self):
        """Test that unhandled exceptions return 500 with JSON error."""
        app = create_app()
        app.config['TESTING'] = False  # Disable testing to trigger error handler

        # Add a route that raises an exception
        @app.route('/error-test')
        def error_route():
            raise RuntimeError("Test exception")

        with app.test_client() as client:
            response = client.get('/error-test')
            assert response.status_code == 500
            assert response.content_type == 'application/json'
            data = response.get_json()
            assert data == {"error": "Internal server error"}
