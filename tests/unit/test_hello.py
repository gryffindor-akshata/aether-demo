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


class TestHelloEndpointBasic:
    """Basic functionality tests for the hello endpoint."""

    def test_hello_endpoint_returns_200(self, client):
        """Test that GET /hello returns a 200 status code."""
        response = client.get("/hello")
        assert response.status_code == 200

    def test_hello_endpoint_returns_correct_message(self, client):
        """Test that GET /hello returns the expected message."""
        response = client.get("/hello")
        assert response.json() == {"message": "Hello, World!"}

    def test_hello_endpoint_content_type(self, client):
        """Test that GET /hello returns application/json content type."""
        response = client.get("/hello")
        assert response.headers["content-type"] == "application/json"


class TestHelloEndpointResponseStructure:
    """Tests for the response structure of the hello endpoint."""

    def test_response_is_dict(self, client):
        """Test that the response body is a dictionary."""
        response = client.get("/hello")
        data = response.json()
        assert isinstance(data, dict)

    def test_response_has_message_key(self, client):
        """Test that the response contains 'message' key."""
        response = client.get("/hello")
        data = response.json()
        assert "message" in data

    def test_message_value_is_string(self, client):
        """Test that the message value is a string."""
        response = client.get("/hello")
        data = response.json()
        assert isinstance(data["message"], str)

    def test_response_has_single_key(self, client):
        """Test that the response contains exactly one key."""
        response = client.get("/hello")
        data = response.json()
        assert len(data) == 1

    def test_message_is_not_empty(self, client):
        """Test that the message is not an empty string."""
        response = client.get("/hello")
        data = response.json()
        assert len(data["message"]) > 0


class TestHelloEndpointHTTPMethods:
    """Tests for HTTP method handling on the hello endpoint."""

    def test_post_method_not_allowed(self, client):
        """Test that POST /hello returns 405 Method Not Allowed."""
        response = client.post("/hello")
        assert response.status_code == 405

    def test_put_method_not_allowed(self, client):
        """Test that PUT /hello returns 405 Method Not Allowed."""
        response = client.put("/hello")
        assert response.status_code == 405

    def test_delete_method_not_allowed(self, client):
        """Test that DELETE /hello returns 405 Method Not Allowed."""
        response = client.delete("/hello")
        assert response.status_code == 405

    def test_patch_method_not_allowed(self, client):
        """Test that PATCH /hello returns 405 Method Not Allowed."""
        response = client.patch("/hello")
        assert response.status_code == 405


class TestHelloEndpointEdgeCases:
    """Edge case tests for the hello endpoint."""

    def test_multiple_requests_consistent(self, client):
        """Test that multiple requests return consistent results."""
        responses = [client.get("/hello") for _ in range(5)]
        messages = [r.json()["message"] for r in responses]
        assert all(msg == "Hello, World!" for msg in messages)

    def test_request_with_query_params_ignored(self, client):
        """Test that query parameters are ignored and response is unchanged."""
        response = client.get("/hello?foo=bar&baz=qux")
        assert response.status_code == 200
        assert response.json() == {"message": "Hello, World!"}

    def test_request_with_headers(self, client):
        """Test that custom headers don't affect the response."""
        response = client.get("/hello", headers={"X-Custom-Header": "test"})
        assert response.status_code == 200
        assert response.json() == {"message": "Hello, World!"}


class TestHelloEndpointNotFound:
    """Tests for non-existent paths."""

    def test_hello_typo_returns_404(self, client):
        """Test that a typo in the path returns 404."""
        response = client.get("/helo")
        assert response.status_code == 404

    def test_hello_with_extra_path_returns_404(self, client):
        """Test that /hello/extra returns 404."""
        response = client.get("/hello/extra")
        assert response.status_code == 404

    def test_hello_uppercase_returns_404(self, client):
        """Test that /HELLO (uppercase) returns 404."""
        response = client.get("/HELLO")
        assert response.status_code == 404


# Keep backward compatibility with existing test function names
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
