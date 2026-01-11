"""Flask application factory module."""

import logging
import os
from typing import Optional

from flask import Flask

from src.config import DevelopmentConfig, ProductionConfig, TestingConfig


def create_app(config_name: Optional[str] = None) -> Flask:
    """Create and configure the Flask application.

    Args:
        config_name: The configuration environment name.
            Options: 'development', 'testing', 'production'.
            Defaults to FLASK_ENV environment variable or 'development'.

    Returns:
        Flask: The configured Flask application instance.
    """
    app = Flask(__name__)

    # Determine configuration
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    config_mapping = {
        "development": DevelopmentConfig,
        "testing": TestingConfig,
        "production": ProductionConfig,
    }

    config_class = config_mapping.get(config_name, DevelopmentConfig)
    app.config.from_object(config_class)

    # Configure logging
    _configure_logging(app)

    # Register blueprints
    _register_blueprints(app)

    # Register error handlers
    _register_error_handlers(app)

    app.logger.info("Application created with %s configuration", config_name)

    return app


def _configure_logging(app: Flask) -> None:
    """Configure application logging.

    Args:
        app: The Flask application instance.
    """
    log_level = app.config.get("LOG_LEVEL", logging.INFO)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def _register_blueprints(app: Flask) -> None:
    """Register Flask blueprints.

    Args:
        app: The Flask application instance.
    """
    from src.api.health import health_bp
    from src.api.hello import hello_bp

    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(hello_bp, url_prefix="/api")


def _register_error_handlers(app: Flask) -> None:
    """Register error handlers.

    Args:
        app: The Flask application instance.
    """

    @app.errorhandler(404)
    def not_found_error(error):
        return {"error": "Not found", "message": str(error)}, 404

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.error("Internal server error: %s", error)
        return {"error": "Internal server error"}, 500
