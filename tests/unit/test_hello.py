"""Unit tests for the hello endpoint."""

import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI

from src.api.hello import router


@pytest.fixture
def test_app():
    """Create a test FastAPI app with the hello router."""
    app = FastAPI()
    app.include_router(router)
    return app


@pytest.fixture
def client(test_app):
    """Create a test client for the app."""
    return TestClient(test_app)


class TestHelloEndpoint:
    """Tests for GET /hello endpoint."""

    def test_hello_returns_200(self, client):
        """Test that GET /hello returns HTTP 200 status code."""
        response = client.get("/hello")
        assert response.status_code == 200

    def test_hello_returns_json(self, client):
        """Test that GET /hello returns JSON content type."""
        response = client.get("/hello")
        assert response.headers["content-type"] == "application/json"

    def test_hello_returns_correct_message(self, client):
        """Test that GET /hello returns the correct message."""
        response = client.get("/hello")
        data = response.json()
        assert data == {"message": "Hello, World!"}

    def test_hello_message_key_exists(self, client):
        """Test that response contains 'message' key."""
        response = client.get("/hello")
        data = response.json()
        assert "message" in data

    def test_hello_message_value(self, client):
        """Test that message value is exactly 'Hello, World!'."""
        response = client.get("/hello")
        data = response.json()
        assert data["message"] == "Hello, World!"
