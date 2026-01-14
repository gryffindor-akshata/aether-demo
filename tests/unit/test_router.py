"""Unit tests for the main API router."""

import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI

from src.api.router import router


@pytest.fixture
def client():
    """Create a test client with the main router."""
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


class TestRouterConfiguration:
    """Tests for router configuration."""

    def test_router_exists(self):
        """Test that the router module exports a router."""
        from src.api.router import router as main_router
        from fastapi import APIRouter

        assert main_router is not None
        assert isinstance(main_router, APIRouter)

    def test_router_is_api_router(self):
        """Test that the router is a FastAPI APIRouter."""
        from src.api.router import router as main_router
        from fastapi import APIRouter

        assert isinstance(main_router, APIRouter)

    def test_router_includes_hello_router(self):
        """Test that the main router includes the hello router."""
        from src.api.router import router as main_router
        from src.api.hello import router as hello_router

        # Verify hello router is included by checking routes
        main_routes = main_router.routes
        hello_routes = hello_router.routes

        # Main router should have at least as many routes as hello router
        assert len(main_routes) >= len(hello_routes)

    def test_router_has_hello_route(self):
        """Test that the main router has the /hello route."""
        from src.api.router import router as main_router

        route_paths = [route.path for route in main_router.routes]
        assert "/hello" in route_paths


class TestRouterEndpoints:
    """Tests for endpoints accessible through the main router."""

    def test_hello_endpoint_accessible(self, client):
        """Test that /hello is accessible through main router."""
        response = client.get("/hello")
        assert response.status_code == 200

    def test_hello_endpoint_returns_correct_message(self, client):
        """Test that /hello returns correct message through main router."""
        response = client.get("/hello")
        data = response.json()
        assert data == {"message": "Hello, World!"}

    def test_nonexistent_endpoint_returns_404(self, client):
        """Test that non-existent endpoints return 404."""
        response = client.get("/nonexistent")
        assert response.status_code == 404

    def test_root_endpoint_returns_404(self, client):
        """Test that root endpoint returns 404 (no handler defined)."""
        response = client.get("/")
        assert response.status_code == 404
