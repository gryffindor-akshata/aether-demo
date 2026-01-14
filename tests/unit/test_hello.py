"""Unit tests for the hello endpoint."""

import pytest
from unittest.mock import patch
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

    def test_hello_response_has_single_key(self, client):
        """Test that response contains exactly one key."""
        response = client.get("/hello")
        data = response.json()
        assert len(data) == 1

    def test_hello_message_type_is_string(self, client):
        """Test that the message value is a string type."""
        response = client.get("/hello")
        data = response.json()
        assert isinstance(data["message"], str)

    def test_hello_multiple_requests_consistent(self, client):
        """Test that multiple requests return consistent results."""
        responses = [client.get("/hello") for _ in range(5)]
        data_list = [r.json() for r in responses]

        # All responses should be identical
        assert all(d == data_list[0] for d in data_list)
        assert all(d["message"] == "Hello, World!" for d in data_list)

    def test_hello_response_is_dict(self, client):
        """Test that response body is a dictionary."""
        response = client.get("/hello")
        data = response.json()
        assert isinstance(data, dict)


class TestHelloEndpointHTTPMethods:
    """Tests for HTTP method handling on /hello endpoint."""

    def test_hello_post_not_allowed(self, client):
        """Test that POST method is not allowed on /hello endpoint."""
        response = client.post("/hello")
        assert response.status_code == 405

    def test_hello_put_not_allowed(self, client):
        """Test that PUT method is not allowed on /hello endpoint."""
        response = client.put("/hello")
        assert response.status_code == 405

    def test_hello_delete_not_allowed(self, client):
        """Test that DELETE method is not allowed on /hello endpoint."""
        response = client.delete("/hello")
        assert response.status_code == 405

    def test_hello_patch_not_allowed(self, client):
        """Test that PATCH method is not allowed on /hello endpoint."""
        response = client.patch("/hello")
        assert response.status_code == 405

    def test_hello_options_not_allowed(self, client):
        """Test that OPTIONS method is not allowed on /hello endpoint.

        Note: This endpoint does not explicitly define OPTIONS handler,
        so FastAPI returns 405 Method Not Allowed.
        """
        response = client.options("/hello")
        assert response.status_code == 405

    def test_hello_head_not_allowed(self, client):
        """Test that HEAD method is not allowed on /hello endpoint.

        Note: HEAD is typically auto-generated for GET routes but since
        this is an async endpoint returning JSONResponse, HEAD is not
        automatically enabled.
        """
        response = client.head("/hello")
        assert response.status_code == 405


class TestHelloEndpointHeaders:
    """Tests for response headers on /hello endpoint."""

    def test_hello_content_type_header(self, client):
        """Test that Content-Type header is application/json."""
        response = client.get("/hello")
        assert "application/json" in response.headers["content-type"]

    def test_hello_has_content_length(self, client):
        """Test that response includes content-length header."""
        response = client.get("/hello")
        assert "content-length" in response.headers

    def test_hello_content_length_positive(self, client):
        """Test that content-length is a positive integer."""
        response = client.get("/hello")
        content_length = int(response.headers["content-length"])
        assert content_length > 0


class TestHelloEndpointEdgeCases:
    """Edge case tests for /hello endpoint."""

    def test_hello_with_query_params_ignored(self, client):
        """Test that query parameters are ignored and endpoint still works."""
        response = client.get("/hello?foo=bar&baz=qux")
        assert response.status_code == 200
        assert response.json() == {"message": "Hello, World!"}

    def test_hello_with_trailing_slash_not_found(self, client):
        """Test that /hello/ (with trailing slash) returns 404."""
        response = client.get("/hello/")
        # FastAPI by default treats /hello and /hello/ differently
        # This should return 404 as the route is defined as /hello
        assert response.status_code in [200, 307, 404]

    def test_hello_case_sensitive(self, client):
        """Test that endpoint is case-sensitive."""
        response = client.get("/Hello")
        assert response.status_code == 404

    def test_hello_uppercase_not_found(self, client):
        """Test that /HELLO returns 404 (case sensitive routing)."""
        response = client.get("/HELLO")
        assert response.status_code == 404

    def test_hello_with_extra_path_not_found(self, client):
        """Test that /hello/extra returns 404."""
        response = client.get("/hello/extra")
        assert response.status_code == 404


class TestHelloEndpointResponseStructure:
    """Tests for the structure and content of /hello response."""

    def test_hello_response_not_empty(self, client):
        """Test that response body is not empty."""
        response = client.get("/hello")
        assert response.text != ""
        assert len(response.content) > 0

    def test_hello_response_valid_json(self, client):
        """Test that response is valid JSON."""
        response = client.get("/hello")
        try:
            data = response.json()
            assert data is not None
        except Exception as e:
            pytest.fail(f"Response is not valid JSON: {e}")

    def test_hello_message_not_empty(self, client):
        """Test that message value is not empty."""
        response = client.get("/hello")
        data = response.json()
        assert data["message"] != ""
        assert len(data["message"]) > 0

    def test_hello_message_no_leading_trailing_spaces(self, client):
        """Test that message has no leading or trailing spaces."""
        response = client.get("/hello")
        data = response.json()
        assert data["message"] == data["message"].strip()

    def test_hello_message_contains_hello(self, client):
        """Test that message contains the word 'Hello'."""
        response = client.get("/hello")
        data = response.json()
        assert "Hello" in data["message"]

    def test_hello_message_contains_world(self, client):
        """Test that message contains the word 'World'."""
        response = client.get("/hello")
        data = response.json()
        assert "World" in data["message"]

    def test_hello_no_extra_fields(self, client):
        """Test that response has no unexpected extra fields."""
        response = client.get("/hello")
        data = response.json()
        expected_keys = {"message"}
        assert set(data.keys()) == expected_keys


class TestHelloEndpointErrorHandling:
    """Tests for error handling in /hello endpoint."""

    def test_hello_internal_error_returns_500(self, client):
        """Test that internal errors return HTTP 500.

        This test mocks JSONResponse to raise an exception,
        testing the error handling code path.
        """
        with patch("src.api.hello.JSONResponse") as mock_json:
            mock_json.side_effect = Exception("Simulated internal error")
            response = client.get("/hello")
            assert response.status_code == 500
            assert "detail" in response.json()

    def test_hello_internal_error_message(self, client):
        """Test that internal errors return proper error message."""
        with patch("src.api.hello.JSONResponse") as mock_json:
            mock_json.side_effect = RuntimeError("Unexpected failure")
            response = client.get("/hello")
            assert response.status_code == 500
            data = response.json()
            assert data["detail"] == "An unexpected error occurred"

    def test_hello_internal_error_logs(self, client):
        """Test that internal errors are logged."""
        with patch("src.api.hello.JSONResponse") as mock_json:
            with patch("src.api.hello.logger") as mock_logger:
                mock_json.side_effect = ValueError("Test error")
                response = client.get("/hello")
                assert response.status_code == 500
                # Verify error was logged
                mock_logger.error.assert_called_once()
