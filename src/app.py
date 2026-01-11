"""Flask application factory."""

import logging

from flask import Flask

from src.api.health import health_bp
from src.api.hello import hello_bp

logger = logging.getLogger(__name__)


def create_app(config_name: str = "development") -> Flask:
    """Create and configure the Flask application.

    Args:
        config_name: Configuration environment name (development, testing, production).

    Returns:
        Configured Flask application instance.
    """
    app = Flask(__name__)

    # Configure logging
    logging.basicConfig(
        level=logging.DEBUG if config_name == "development" else logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Set app configuration based on environment
    if config_name == "testing":
        app.config["TESTING"] = True
    elif config_name == "development":
        app.config["DEBUG"] = True

    # Register blueprints
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(hello_bp, url_prefix="/api")

    logger.info("Application created with config: %s", config_name)

    return app
