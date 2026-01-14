"""Unit tests for the hello endpoint."""

import logging
from unittest.mock import patch, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.hello import router, hello


@pytest.fixture
def client():
    """Create a test client with the hello router."""
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


class TestHelloEndpoint:
    """Tests for the GET /hello endpoint."""

    def test_hello_returns_200(self, client):
        """Test that GET /hello returns HTTP 200 status code."""
        response = client.get("/hello")
        assert response.status_code == 200

    def test_hello_returns_json_message(self, client):
        """Test that GET /hello returns JSON with correct message."""
        response = client.get("/hello")
        data = response.json()
        assert data == {"message": "Hello, World!"}

    def test_hello_content_type(self, client):
        """Test that GET /hello returns application/json content type."""
        response = client.get("/hello")
        assert response.headers["content-type"] == "application/json"

    def test_hello_response_structure(self, client):
        """Test that GET /hello response has expected structure."""
        response = client.get("/hello")
        data = response.json()
        assert "message" in data
        assert isinstance(data["message"], str)

    def test_hello_message_content(self, client):
        """Test that the message contains expected greeting."""
        response = client.get("/hello")
        data = response.json()
        assert data["message"] == "Hello, World!"


class TestHelloEndpointHTTPMethods:
    """Tests for HTTP method handling on /hello endpoint."""

    def test_hello_post_not_allowed(self, client):
        """Test that POST /hello returns 405 Method Not Allowed."""
        response = client.post("/hello")
        assert response.status_code == 405

    def test_hello_put_not_allowed(self, client):
        """Test that PUT /hello returns 405 Method Not Allowed."""
        response = client.put("/hello")
        assert response.status_code == 405

    def test_hello_delete_not_allowed(self, client):
        """Test that DELETE /hello returns 405 Method Not Allowed."""
        response = client.delete("/hello")
        assert response.status_code == 405

    def test_hello_patch_not_allowed(self, client):
        """Test that PATCH /hello returns 405 Method Not Allowed."""
        response = client.patch("/hello")
        assert response.status_code == 405


class TestHelloEndpointErrorHandling:
    """Tests for error handling in the hello endpoint."""

    def test_hello_exception_returns_500(self, client):
        """Test that unexpected exceptions return HTTP 500."""
        with patch("src.api.hello.JSONResponse") as mock_json_response:
            mock_json_response.side_effect = Exception("Simulated error")
            response = client.get("/hello")
            assert response.status_code == 500

    def test_hello_exception_returns_error_detail(self, client):
        """Test that exception response contains error detail."""
        with patch("src.api.hello.JSONResponse") as mock_json_response:
            mock_json_response.side_effect = Exception("Simulated error")
            response = client.get("/hello")
            data = response.json()
            assert "detail" in data
            assert "error" in data["detail"]
            assert data["detail"]["error"] == "Internal server error"

    def test_hello_exception_includes_message(self, client):
        """Test that exception response includes error message."""
        with patch("src.api.hello.JSONResponse") as mock_json_response:
            mock_json_response.side_effect = Exception("Simulated error")
            response = client.get("/hello")
            data = response.json()
            assert "message" in data["detail"]
            assert "Simulated error" in data["detail"]["message"]

    def test_hello_exception_logs_error(self, client):
        """Test that exceptions are logged with error level."""
        with patch("src.api.hello.JSONResponse") as mock_json_response:
            mock_json_response.side_effect = Exception("Simulated error")
            with patch("src.api.hello.logger") as mock_logger:
                response = client.get("/hello")
                mock_logger.error.assert_called_once()
                call_args = mock_logger.error.call_args[0]
                assert "Unexpected error" in call_args[0]


class TestRouterConfiguration:
    """Tests for the router configuration."""

    def test_router_has_hello_route(self):
        """Test that router has the /hello route configured."""
        routes = [route.path for route in router.routes]
        assert "/hello" in routes

    def test_router_hello_route_is_get(self):
        """Test that /hello route is configured for GET method."""
        for route in router.routes:
            if route.path == "/hello":
                assert "GET" in route.methods

    def test_router_is_api_router(self):
        """Test that router is an instance of APIRouter."""
        from fastapi import APIRouter
        assert isinstance(router, APIRouter)


class TestHelloFunctionDirectly:
    """Tests for the hello function called directly."""

    @pytest.mark.asyncio
    async def test_hello_function_returns_json_response(self):
        """Test that hello() returns a JSONResponse."""
        from fastapi.responses import JSONResponse
        result = await hello()
        assert isinstance(result, JSONResponse)

    @pytest.mark.asyncio
    async def test_hello_function_response_body(self):
        """Test that hello() response body contains correct message."""
        result = await hello()
        assert result.body == b'{"message":"Hello, World!"}'

    @pytest.mark.asyncio
    async def test_hello_function_status_code(self):
        """Test that hello() returns status code 200."""
        result = await hello()
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_hello_function_media_type(self):
        """Test that hello() returns application/json media type."""
        result = await hello()
        assert result.media_type == "application/json"
