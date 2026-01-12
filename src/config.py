"""Application configuration module.

This module provides configuration classes for different environments:
- DevelopmentConfig: Local development settings
- TestingConfig: Test environment settings
- ProductionConfig: Production environment settings

Usage:
    from src.config import get_config
    config = get_config('development')
"""

from __future__ import annotations

import os
from typing import Dict, Optional, Type


class Config:
    """Base configuration class with default settings."""

    # Flask settings
    SECRET_KEY: str = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    DEBUG: bool = False
    TESTING: bool = False

    # Application settings
    APP_NAME: str = os.environ.get('APP_NAME', 'Flask Application')

    # Database settings
    SQLALCHEMY_DATABASE_URI: str = os.environ.get(
        'DATABASE_URL', 'sqlite:///app.db'
    )
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    SQLALCHEMY_ECHO: bool = False

    # JSON settings
    JSON_SORT_KEYS: bool = False

    # Session settings
    SESSION_COOKIE_SECURE: bool = True
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = 'Lax'


class DevelopmentConfig(Config):
    """Development environment configuration."""

    DEBUG: bool = True
    SQLALCHEMY_ECHO: bool = True
    SESSION_COOKIE_SECURE: bool = False

    # Use in-memory SQLite for quick development if no DATABASE_URL is set
    SQLALCHEMY_DATABASE_URI: str = os.environ.get(
        'DATABASE_URL', 'sqlite:///dev.db'
    )


class TestingConfig(Config):
    """Testing environment configuration."""

    DEBUG: bool = True
    TESTING: bool = True
    SESSION_COOKIE_SECURE: bool = False

    # Use in-memory SQLite for tests
    SQLALCHEMY_DATABASE_URI: str = os.environ.get(
        'TEST_DATABASE_URL', 'sqlite:///:memory:'
    )

    # Disable CSRF for testing
    WTF_CSRF_ENABLED: bool = False


class ProductionConfig(Config):
    """Production environment configuration."""

    DEBUG: bool = False
    TESTING: bool = False

    # In production, SECRET_KEY must be set via environment variable
    SECRET_KEY: str = os.environ.get('SECRET_KEY', '')

    # Production database URL must be set via environment variable
    SQLALCHEMY_DATABASE_URI: str = os.environ.get('DATABASE_URL', '')

    @classmethod
    def validate(cls) -> None:
        """Validate production configuration.

        Checks environment variables at runtime to ensure required
        configuration is present.

        Raises:
            ValueError: If required configuration is missing.
        """
        secret_key = os.environ.get('SECRET_KEY', '')
        database_url = os.environ.get('DATABASE_URL', '')

        if not secret_key:
            raise ValueError('SECRET_KEY environment variable must be set in production')
        if not database_url:
            raise ValueError('DATABASE_URL environment variable must be set in production')


# Configuration registry mapping names to config classes
_config_registry: Dict[str, Type[Config]] = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig,
}


def get_config(config_name: Optional[str] = None) -> Type[Config]:
    """Get configuration class by name.

    Args:
        config_name: Name of the configuration ('development', 'testing', 'production').
                    If None, uses FLASK_ENV environment variable or defaults to 'development'.

    Returns:
        Configuration class for the specified environment.

    Raises:
        ValueError: If config_name is not recognized.
    """
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'development')

    config_name = config_name.lower()

    if config_name not in _config_registry:
        raise ValueError(
            f"Unknown configuration: '{config_name}'. "
            f"Available options: {', '.join(_config_registry.keys())}"
        )

    return _config_registry[config_name]
