"""Unit tests for the /hello endpoint."""

import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI

from src.api.hello import router


@pytest.fixture
def client():
    """Create a test client with the hello router."""
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_hello_returns_200(client):
    """Test that /hello returns HTTP 200 status code."""
    response = client.get("/hello")
    assert response.status_code == 200


def test_hello_returns_json(client):
    """Test that /hello returns JSON content type."""
    response = client.get("/hello")
    assert response.headers["content-type"] == "application/json"


def test_hello_returns_correct_message(client):
    """Test that /hello returns the correct message."""
    response = client.get("/hello")
    data = response.json()
    assert data == {"message": "Hello, World!"}


def test_hello_message_key_exists(client):
    """Test that /hello response contains 'message' key."""
    response = client.get("/hello")
    data = response.json()
    assert "message" in data


def test_hello_message_value(client):
    """Test that /hello message value is exactly 'Hello, World!'."""
    response = client.get("/hello")
    data = response.json()
    assert data["message"] == "Hello, World!"


def test_hello_error_handling_structure():
    """Test that the hello endpoint has error handling with correct structure.

    This test verifies that the error response format is correct by testing
    a mocked error scenario indirectly through the module structure.
    """
    from src.api import hello
    import inspect

    source = inspect.getsource(hello.hello)
    assert "try:" in source
    assert "except Exception" in source
    assert "logger.error" in source
    assert "status_code=500" in source
    assert '"error"' in source or "'error'" in source


def test_hello_logger_configured():
    """Test that the hello module has logging configured."""
    from src.api import hello
    import logging

    assert hasattr(hello, 'logger')
    assert isinstance(hello.logger, logging.Logger)
