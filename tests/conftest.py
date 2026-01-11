"""Pytest fixtures for Flask application testing."""
import pytest

from src.app import create_app


@pytest.fixture
def app():
    """Create application for testing.

    Returns:
        Flask application configured for testing.
    """
    app = create_app(config_name="testing")
    app.config.update({
        "TESTING": True,
    })
    yield app


@pytest.fixture
def client(app):
    """Create test client.

    Args:
        app: Flask application fixture.

    Returns:
        Flask test client.
    """
    return app.test_client()


@pytest.fixture
def runner(app):
    """Create test CLI runner.

    Args:
        app: Flask application fixture.

    Returns:
        Flask test CLI runner.
    """
    return app.test_cli_runner()
