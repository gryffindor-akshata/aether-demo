"""Flask application factory."""

import logging

from flask import Flask, jsonify

from src.api.health import health_bp
from src.api.hello import hello_bp
from src.config import DevelopmentConfig, ProductionConfig, TestingConfig

logger = logging.getLogger(__name__)

CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def create_app(config_name: str = "development") -> Flask:
    """Create and configure the Flask application.

    Args:
        config_name: The name of the configuration to use.
            Valid values: 'development', 'testing', 'production'.
            Defaults to 'development'.

    Returns:
        The configured Flask application instance.
    """
    app = Flask(__name__)

    config_class = CONFIG_MAP.get(config_name, DevelopmentConfig)
    app.config.from_object(config_class)

    _configure_logging(app)
    _register_blueprints(app)
    _register_error_handlers(app)

    logger.info("Application created with config: %s", config_name)

    return app


def _configure_logging(app: Flask) -> None:
    """Configure logging for the application.

    Args:
        app: The Flask application instance.
    """
    log_level = app.config.get("LOG_LEVEL", logging.INFO)
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def _register_blueprints(app: Flask) -> None:
    """Register blueprints with the application.

    Args:
        app: The Flask application instance.
    """
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(hello_bp, url_prefix="/api")
    logger.debug("Blueprints registered")


def _register_error_handlers(app: Flask) -> None:
    """Register error handlers for JSON responses.

    Args:
        app: The Flask application instance.
    """

    @app.errorhandler(404)
    def not_found_error(error):
        """Handle 404 Not Found errors."""
        return jsonify({
            "error": "Not found",
            "message": "The requested resource was not found on this server.",
        }), 404

    @app.errorhandler(500)
    def internal_server_error(error):
        """Handle 500 Internal Server errors."""
        logger.error("Internal server error: %s", error)
        return jsonify({
            "error": "Internal server error",
            "message": "An unexpected error occurred.",
        }), 500

    logger.debug("Error handlers registered")
