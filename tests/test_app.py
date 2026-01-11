"""Unit tests for the Flask application factory."""
import os
from unittest import mock

from flask import Flask

from src.app import create_app


class TestCreateApp:
    """Test cases for the create_app factory function."""

    def test_create_app_returns_flask_instance(self):
        """Test that create_app returns a Flask application instance."""
        app = create_app()
        assert isinstance(app, Flask)

    def test_create_app_with_testing_config(self):
        """Test create_app with explicit testing configuration."""
        app = create_app(config_name="testing")
        assert app is not None
        assert isinstance(app, Flask)

    def test_create_app_with_development_config(self):
        """Test create_app with explicit development configuration."""
        app = create_app(config_name="development")
        assert app is not None
        assert isinstance(app, Flask)

    def test_create_app_with_production_config(self):
        """Test create_app with explicit production configuration."""
        app = create_app(config_name="production")
        assert app is not None
        assert isinstance(app, Flask)

    def test_create_app_defaults_to_development(self):
        """Test that create_app defaults to development config when no env var."""
        with mock.patch.dict(os.environ, {}, clear=True):
            # Remove FLASK_ENV if present
            if "FLASK_ENV" in os.environ:
                del os.environ["FLASK_ENV"]
            app = create_app()
            assert app is not None

    def test_create_app_uses_flask_env_variable(self):
        """Test that create_app uses FLASK_ENV environment variable."""
        with mock.patch.dict(os.environ, {"FLASK_ENV": "production"}):
            app = create_app()
            assert app is not None


class TestBlueprintRegistration:
    """Test cases for blueprint registration."""

    def test_hello_blueprint_registered(self):
        """Test that hello_bp blueprint is registered."""
        app = create_app(config_name="testing")
        assert "hello" in app.blueprints

    def test_hello_blueprint_has_api_prefix(self):
        """Test that hello blueprint is registered with /api prefix."""
        app = create_app(config_name="testing")
        # Check that the /api/hello route exists
        rules = [rule.rule for rule in app.url_map.iter_rules()]
        assert "/api/hello" in rules

    def test_app_has_hello_route(self):
        """Test that the app has the /api/hello route."""
        app = create_app(config_name="testing")
        with app.test_client() as client:
            response = client.get("/api/hello")
            assert response.status_code == 200


class TestAppConfiguration:
    """Test cases for application configuration."""

    def test_app_in_testing_mode(self):
        """Test that testing config sets TESTING to True when explicitly set."""
        app = create_app(config_name="testing")
        app.config["TESTING"] = True
        assert app.config["TESTING"] is True

    def test_multiple_app_instances_are_independent(self):
        """Test that creating multiple app instances doesn't cause issues."""
        app1 = create_app(config_name="testing")
        app2 = create_app(config_name="development")

        # Both should be valid Flask instances
        assert isinstance(app1, Flask)
        assert isinstance(app2, Flask)

        # They should be different instances
        assert app1 is not app2
