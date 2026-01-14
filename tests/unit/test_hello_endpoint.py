"""Unit tests for the /hello endpoint."""

import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI

from src.api.routes import router


@pytest.fixture
def client():
    """Create a test client with the API router."""
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


class TestHelloEndpoint:
    """Tests for the GET /hello endpoint."""

    def test_hello_returns_200(self, client):
        """Test that /hello returns a 200 status code."""
        response = client.get("/hello")
        assert response.status_code == 200

    def test_hello_returns_correct_message(self, client):
        """Test that /hello returns the expected message."""
        response = client.get("/hello")
        data = response.json()
        assert data == {"message": "Hello, World!"}

    def test_hello_returns_json_content_type(self, client):
        """Test that /hello returns JSON content type."""
        response = client.get("/hello")
        assert response.headers["content-type"] == "application/json"

    def test_hello_message_key_exists(self, client):
        """Test that the response contains a 'message' key."""
        response = client.get("/hello")
        data = response.json()
        assert "message" in data

    def test_hello_message_is_string(self, client):
        """Test that the message value is a string."""
        response = client.get("/hello")
        data = response.json()
        assert isinstance(data["message"], str)
