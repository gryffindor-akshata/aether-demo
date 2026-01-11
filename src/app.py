"""Flask application factory."""
import logging
import os

from flask import Flask

from src.api.hello import hello_bp


def create_app(config_name=None):
    """Create and configure the Flask application.

    Args:
        config_name: Optional configuration name (development, testing, production).
                    Defaults to FLASK_ENV environment variable or 'development'.

    Returns:
        Configured Flask application instance.
    """
    app = Flask(__name__)

    # Determine configuration
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    # Configure logging
    logging.basicConfig(
        level=logging.INFO if config_name != "production" else logging.WARNING,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    logger = logging.getLogger(__name__)

    # Register blueprints with /api prefix
    app.register_blueprint(hello_bp, url_prefix="/api")
    logger.info("Registered hello_bp blueprint with /api prefix")

    logger.info("Application created with %s configuration", config_name)

    return app
