"""Flask application factory."""

import logging
import os

from flask import Flask

from src.api.hello import hello_bp


def create_app(config_name=None):
    """Create and configure the Flask application.

    Args:
        config_name: Configuration environment name (development, testing, production).

    Returns:
        Configured Flask application instance.
    """
    app = Flask(__name__)

    # Set configuration based on environment
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    if config_name == "testing":
        app.config["TESTING"] = True
        app.config["DEBUG"] = False
    elif config_name == "production":
        app.config["TESTING"] = False
        app.config["DEBUG"] = False
    else:  # development
        app.config["TESTING"] = False
        app.config["DEBUG"] = True

    # Configure logging
    logging.basicConfig(
        level=logging.DEBUG if app.config.get("DEBUG") else logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Register blueprints
    app.register_blueprint(hello_bp, url_prefix="/api")

    return app
