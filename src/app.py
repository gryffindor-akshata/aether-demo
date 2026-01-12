"""Flask application factory."""

import logging

from flask import Flask

logger = logging.getLogger(__name__)


def create_app(config: dict | None = None) -> Flask:
    """Create and configure the Flask application.

    Args:
        config: Optional configuration dictionary to override defaults.

    Returns:
        Configured Flask application instance.
    """
    app = Flask(__name__)

    # Apply any custom configuration
    if config:
        app.config.update(config)

    # Register blueprints
    _register_blueprints(app)

    logger.info("Application created successfully")
    return app


def _register_blueprints(app: Flask) -> None:
    """Register all blueprints with the application.

    Args:
        app: Flask application instance.
    """
    from src.api.hello import hello_bp

    app.register_blueprint(hello_bp, url_prefix="/api")
    logger.debug("Registered hello blueprint with url_prefix='/api'")
