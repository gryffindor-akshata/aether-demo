"""Flask application factory module.

This module provides the create_app() factory function for creating
Flask application instances with different configurations.

Usage:
    from src import create_app

    # Create app with default (development) config
    app = create_app()

    # Create app with specific config
    app = create_app('production')
    app = create_app('testing')
"""

from __future__ import annotations

import logging
from typing import Optional, Type, Union

from flask import Flask

from src.config import Config, ProductionConfig, get_config


def create_app(config_name: Optional[Union[str, Type[Config]]] = None) -> Flask:
    """Create and configure a Flask application instance.

    This factory function creates a Flask application with the specified
    configuration. It supports configuration selection by name string
    or by passing a configuration class directly.

    Args:
        config_name: Configuration to use. Can be:
            - A string: 'development', 'testing', 'production'
            - A Config class or subclass
            - None: Uses FLASK_ENV environment variable or defaults to 'development'

    Returns:
        Configured Flask application instance.

    Raises:
        ValueError: If config_name string is not recognized.

    Examples:
        >>> app = create_app()  # Uses default/FLASK_ENV
        >>> app = create_app('development')
        >>> app = create_app('testing')
        >>> app = create_app('production')
    """
    app = Flask(__name__)

    # Determine configuration class
    if config_name is None or isinstance(config_name, str):
        config_class = get_config(config_name)
    else:
        config_class = config_name

    # Validate production configuration
    if config_class is ProductionConfig:
        ProductionConfig.validate()

    # Load configuration
    app.config.from_object(config_class)

    # Configure logging
    _configure_logging(app)

    # Register error handlers
    _register_error_handlers(app)

    app.logger.info(
        'Application created with %s configuration',
        config_class.__name__
    )

    return app


def _configure_logging(app: Flask) -> None:
    """Configure application logging.

    Args:
        app: Flask application instance.
    """
    log_level = logging.DEBUG if app.config.get('DEBUG') else logging.INFO

    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )


def _register_error_handlers(app: Flask) -> None:
    """Register application error handlers.

    Args:
        app: Flask application instance.
    """
    @app.errorhandler(404)
    def not_found_error(error):
        return {'error': 'Not found', 'status': 404}, 404

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.error('Internal server error: %s', error)
        return {'error': 'Internal server error', 'status': 500}, 500
