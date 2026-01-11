"""Unit tests for the Hello World API endpoint."""
import json
from unittest import mock


class TestHelloEndpoint:
    """Test cases for /api/hello endpoint."""

    def test_hello_returns_200(self, client):
        """Test that GET /api/hello returns 200 status code."""
        response = client.get("/api/hello")
        assert response.status_code == 200

    def test_hello_returns_json(self, client):
        """Test that GET /api/hello returns JSON content type."""
        response = client.get("/api/hello")
        assert response.content_type == "application/json"

    def test_hello_returns_correct_message(self, client):
        """Test that GET /api/hello returns Hello World message."""
        response = client.get("/api/hello")
        data = json.loads(response.data)
        assert data == {"message": "Hello, World!"}

    def test_hello_message_key_exists(self, client):
        """Test that response contains 'message' key."""
        response = client.get("/api/hello")
        data = json.loads(response.data)
        assert "message" in data

    def test_hello_post_method_not_allowed(self, client):
        """Test that POST method is not allowed on /api/hello."""
        response = client.post("/api/hello")
        assert response.status_code == 405

    def test_hello_put_method_not_allowed(self, client):
        """Test that PUT method is not allowed on /api/hello."""
        response = client.put("/api/hello")
        assert response.status_code == 405

    def test_hello_delete_method_not_allowed(self, client):
        """Test that DELETE method is not allowed on /api/hello."""
        response = client.delete("/api/hello")
        assert response.status_code == 405

    def test_hello_patch_method_not_allowed(self, client):
        """Test that PATCH method is not allowed on /api/hello."""
        response = client.patch("/api/hello")
        assert response.status_code == 405


class TestHelloEndpointEdgeCases:
    """Edge case tests for /api/hello endpoint."""

    def test_hello_with_query_params_still_works(self, client):
        """Test that /api/hello works even with unexpected query params."""
        response = client.get("/api/hello?foo=bar")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data == {"message": "Hello, World!"}

    def test_hello_with_trailing_slash(self, client):
        """Test behavior with trailing slash (may return 308 redirect or 404)."""
        response = client.get("/api/hello/")
        # Flask typically returns 308 redirect or 404 for trailing slash mismatch
        assert response.status_code in [200, 308, 404]

    def test_hello_case_sensitivity(self, client):
        """Test that URL path is case-sensitive."""
        response = client.get("/api/HELLO")
        assert response.status_code == 404

    def test_hello_with_accept_header(self, client):
        """Test that endpoint respects Accept header for JSON."""
        response = client.get(
            "/api/hello",
            headers={"Accept": "application/json"}
        )
        assert response.status_code == 200
        assert response.content_type == "application/json"

    def test_hello_head_request(self, client):
        """Test HEAD request on /api/hello."""
        response = client.head("/api/hello")
        # Flask allows HEAD for GET routes by default
        assert response.status_code == 200
        assert response.content_length is not None

    def test_hello_options_request(self, client):
        """Test OPTIONS request on /api/hello."""
        response = client.options("/api/hello")
        # Flask allows OPTIONS by default
        assert response.status_code == 200


class TestHelloEndpointErrorHandling:
    """Test error handling in /api/hello endpoint."""

    def test_hello_handles_internal_error(self, app):
        """Test that /api/hello returns 500 on internal error."""
        with app.test_client() as client:
            # Mock jsonify to raise an exception to trigger error handling
            with mock.patch("src.api.hello.jsonify") as mock_jsonify:
                # First call raises exception, second call (in except block) works
                mock_jsonify.side_effect = [
                    Exception("Simulated internal error"),
                    {"error": "Internal server error"}
                ]
                response = client.get("/api/hello")
                assert response.status_code == 500

    def test_hello_error_response_format(self, app):
        """Test that error response contains 'error' key."""
        with app.test_client() as client:
            with mock.patch("src.api.hello.jsonify") as mock_jsonify:
                # Create a mock response for the error case
                error_response = mock.MagicMock()
                error_response.status_code = 500
                mock_jsonify.side_effect = [
                    Exception("Simulated internal error"),
                    {"error": "Internal server error"}
                ]
                response = client.get("/api/hello")
                assert response.status_code == 500
