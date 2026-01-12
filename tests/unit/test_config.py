"""Unit tests for the configuration module."""

import pytest

from src.config import (
    Config,
    DevelopmentConfig,
    TestingConfig,
    ProductionConfig,
    get_config,
)


class TestConfig:
    """Tests for the base Config class."""

    def test_default_debug_is_false(self):
        """Base config should have DEBUG set to False."""
        assert Config.DEBUG is False

    def test_default_testing_is_false(self):
        """Base config should have TESTING set to False."""
        assert Config.TESTING is False

    def test_sqlalchemy_track_modifications_is_false(self):
        """SQLAlchemy track modifications should be disabled by default."""
        assert Config.SQLALCHEMY_TRACK_MODIFICATIONS is False

    def test_session_cookie_secure_is_true(self):
        """Session cookie should be secure by default."""
        assert Config.SESSION_COOKIE_SECURE is True


class TestDevelopmentConfig:
    """Tests for DevelopmentConfig."""

    def test_debug_is_true(self):
        """Development config should have DEBUG enabled."""
        assert DevelopmentConfig.DEBUG is True

    def test_testing_is_false(self):
        """Development config should not have TESTING enabled."""
        assert DevelopmentConfig.TESTING is False

    def test_sqlalchemy_echo_is_true(self):
        """Development config should echo SQL queries."""
        assert DevelopmentConfig.SQLALCHEMY_ECHO is True

    def test_session_cookie_secure_is_false(self):
        """Development config should not require secure cookies."""
        assert DevelopmentConfig.SESSION_COOKIE_SECURE is False


class TestTestingConfig:
    """Tests for TestingConfig."""

    def test_debug_is_true(self):
        """Testing config should have DEBUG enabled."""
        assert TestingConfig.DEBUG is True

    def test_testing_is_true(self):
        """Testing config should have TESTING enabled."""
        assert TestingConfig.TESTING is True

    def test_uses_in_memory_database(self):
        """Testing config should use in-memory SQLite by default."""
        assert TestingConfig.SQLALCHEMY_DATABASE_URI == 'sqlite:///:memory:'

    def test_csrf_disabled(self):
        """Testing config should have CSRF disabled."""
        assert TestingConfig.WTF_CSRF_ENABLED is False


class TestProductionConfig:
    """Tests for ProductionConfig."""

    def test_debug_is_false(self):
        """Production config should have DEBUG disabled."""
        assert ProductionConfig.DEBUG is False

    def test_testing_is_false(self):
        """Production config should have TESTING disabled."""
        assert ProductionConfig.TESTING is False

    def test_validate_raises_without_secret_key(self, monkeypatch):
        """Validation should fail without SECRET_KEY."""
        monkeypatch.setenv('SECRET_KEY', '')
        monkeypatch.setenv('DATABASE_URL', 'postgresql://localhost/db')

        with pytest.raises(ValueError, match='SECRET_KEY'):
            ProductionConfig.validate()

    def test_validate_raises_without_database_url(self, monkeypatch):
        """Validation should fail without DATABASE_URL."""
        monkeypatch.setenv('SECRET_KEY', 'test-secret')
        monkeypatch.setenv('DATABASE_URL', '')

        with pytest.raises(ValueError, match='DATABASE_URL'):
            ProductionConfig.validate()

    def test_validate_passes_with_required_env_vars(self, monkeypatch):
        """Validation should pass with all required environment variables."""
        monkeypatch.setenv('SECRET_KEY', 'test-secret')
        monkeypatch.setenv('DATABASE_URL', 'postgresql://localhost/db')

        # Should not raise
        ProductionConfig.validate()


class TestGetConfig:
    """Tests for the get_config function."""

    def test_get_development_config(self):
        """Should return DevelopmentConfig for 'development'."""
        config = get_config('development')
        assert config is DevelopmentConfig

    def test_get_testing_config(self):
        """Should return TestingConfig for 'testing'."""
        config = get_config('testing')
        assert config is TestingConfig

    def test_get_production_config(self):
        """Should return ProductionConfig for 'production'."""
        config = get_config('production')
        assert config is ProductionConfig

    def test_get_default_config(self):
        """Should return DevelopmentConfig for 'default'."""
        config = get_config('default')
        assert config is DevelopmentConfig

    def test_case_insensitive(self):
        """Config name lookup should be case-insensitive."""
        assert get_config('DEVELOPMENT') is DevelopmentConfig
        assert get_config('Development') is DevelopmentConfig
        assert get_config('TESTING') is TestingConfig

    def test_invalid_config_raises_value_error(self):
        """Should raise ValueError for unknown config name."""
        with pytest.raises(ValueError, match="Unknown configuration: 'invalid'"):
            get_config('invalid')

    def test_none_uses_flask_env(self, monkeypatch):
        """Should use FLASK_ENV environment variable when config_name is None."""
        monkeypatch.setenv('FLASK_ENV', 'testing')
        config = get_config(None)
        assert config is TestingConfig

    def test_none_defaults_to_development(self, monkeypatch):
        """Should default to development when FLASK_ENV is not set."""
        monkeypatch.delenv('FLASK_ENV', raising=False)
        config = get_config(None)
        assert config is DevelopmentConfig
