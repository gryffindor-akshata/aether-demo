"""Unit tests for the /hello endpoint.

This module contains comprehensive tests for the GET /hello endpoint,
covering:
- Basic response validation (status code, content type, body)
- HTTP method restrictions
- Response structure validation
- Edge cases and error scenarios
"""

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


class TestHelloEndpointHTTPMethods:
    """Tests for HTTP method restrictions on the /hello endpoint."""

    def test_hello_post_not_allowed(self, client):
        """Test that POST method is not allowed on /hello."""
        response = client.post("/hello")
        assert response.status_code == 405

    def test_hello_put_not_allowed(self, client):
        """Test that PUT method is not allowed on /hello."""
        response = client.put("/hello")
        assert response.status_code == 405

    def test_hello_delete_not_allowed(self, client):
        """Test that DELETE method is not allowed on /hello."""
        response = client.delete("/hello")
        assert response.status_code == 405

    def test_hello_patch_not_allowed(self, client):
        """Test that PATCH method is not allowed on /hello."""
        response = client.patch("/hello")
        assert response.status_code == 405


class TestHelloEndpointResponseStructure:
    """Tests for response structure validation."""

    def test_hello_response_has_exactly_one_key(self, client):
        """Test that the response contains exactly one key."""
        response = client.get("/hello")
        data = response.json()
        assert len(data) == 1

    def test_hello_response_message_not_empty(self, client):
        """Test that the message is not empty."""
        response = client.get("/hello")
        data = response.json()
        assert len(data["message"]) > 0

    def test_hello_response_message_content(self, client):
        """Test the exact content of the message."""
        response = client.get("/hello")
        data = response.json()
        assert data["message"] == "Hello, World!"

    def test_hello_response_is_valid_json(self, client):
        """Test that the response is valid JSON."""
        response = client.get("/hello")
        # This will raise an exception if not valid JSON
        data = response.json()
        assert data is not None


class TestHelloEndpointIdempotency:
    """Tests for endpoint idempotency and consistency."""

    def test_hello_multiple_requests_same_response(self, client):
        """Test that multiple requests return the same response."""
        response1 = client.get("/hello")
        response2 = client.get("/hello")
        response3 = client.get("/hello")

        assert response1.json() == response2.json() == response3.json()

    def test_hello_multiple_requests_same_status(self, client):
        """Test that multiple requests return the same status code."""
        responses = [client.get("/hello") for _ in range(5)]
        status_codes = [r.status_code for r in responses]

        assert all(code == 200 for code in status_codes)


class TestHelloEndpointWithQueryParams:
    """Tests for query parameter handling on /hello endpoint."""

    def test_hello_ignores_query_params(self, client):
        """Test that /hello ignores query parameters."""
        response = client.get("/hello?foo=bar")
        assert response.status_code == 200
        assert response.json() == {"message": "Hello, World!"}

    def test_hello_ignores_multiple_query_params(self, client):
        """Test that /hello ignores multiple query parameters."""
        response = client.get("/hello?foo=bar&baz=qux&num=123")
        assert response.status_code == 200
        assert response.json() == {"message": "Hello, World!"}


class TestHelloEndpointWithHeaders:
    """Tests for custom header handling on /hello endpoint."""

    def test_hello_with_custom_headers(self, client):
        """Test that /hello works with custom headers."""
        headers = {"X-Custom-Header": "test-value"}
        response = client.get("/hello", headers=headers)
        assert response.status_code == 200
        assert response.json() == {"message": "Hello, World!"}

    def test_hello_with_accept_json_header(self, client):
        """Test that /hello works with Accept: application/json header."""
        headers = {"Accept": "application/json"}
        response = client.get("/hello", headers=headers)
        assert response.status_code == 200
        assert "application/json" in response.headers["content-type"]
