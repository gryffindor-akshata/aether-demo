"""Unit tests for the hello endpoint."""

import pytest
from src.api.app import create_app


@pytest.fixture
def client():
    """Create a test client for the Flask application."""
    app = create_app()
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client


def test_hello_returns_200(client):
    """Test that GET /hello returns HTTP 200 status code."""
    response = client.get('/hello')
    assert response.status_code == 200


def test_hello_returns_json(client):
    """Test that GET /hello returns JSON content type."""
    response = client.get('/hello')
    assert response.content_type == 'application/json'


def test_hello_returns_correct_message(client):
    """Test that GET /hello returns the expected message."""
    response = client.get('/hello')
    data = response.get_json()
    assert data == {"message": "Hello, World!"}


def test_hello_post_not_allowed(client):
    """Test that POST /hello returns 405 Method Not Allowed."""
    response = client.post('/hello')
    assert response.status_code == 405
