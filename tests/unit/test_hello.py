"""Unit tests for the hello endpoint."""

import pytest
from fastapi.testclient import TestClient

from src.api.hello import router
from fastapi import FastAPI


@pytest.fixture
def client():
    """Create a test client for the hello router."""
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_hello_endpoint_returns_200(client):
    """Test that GET /hello returns a 200 status code."""
    response = client.get("/hello")
    assert response.status_code == 200


def test_hello_endpoint_returns_correct_message(client):
    """Test that GET /hello returns the expected message."""
    response = client.get("/hello")
    assert response.json() == {"message": "Hello, World!"}


def test_hello_endpoint_content_type(client):
    """Test that GET /hello returns application/json content type."""
    response = client.get("/hello")
    assert response.headers["content-type"] == "application/json"
