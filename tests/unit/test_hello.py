"""Unit tests for the hello endpoint."""

import pytest
from fastapi.testclient import TestClient

from src.api.hello import router
from fastapi import FastAPI


@pytest.fixture
def client():
    """Create a test client with the hello router."""
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_hello_returns_200(client):
    """Test that GET /hello returns HTTP 200 status code."""
    response = client.get("/hello")
    assert response.status_code == 200


def test_hello_returns_json_message(client):
    """Test that GET /hello returns JSON with correct message."""
    response = client.get("/hello")
    data = response.json()
    assert data == {"message": "Hello, World!"}


def test_hello_content_type(client):
    """Test that GET /hello returns application/json content type."""
    response = client.get("/hello")
    assert response.headers["content-type"] == "application/json"
