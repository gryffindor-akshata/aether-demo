"""Comprehensive unit tests for configuration classes."""

import logging
import os

import pytest

from src.config import Config, DevelopmentConfig, ProductionConfig, TestingConfig


class TestBaseConfig:
    """Tests for the base Config class."""

    def test_config_has_secret_key(self):
        """Test base config has SECRET_KEY attribute."""
        assert hasattr(Config, "SECRET_KEY")

    def test_config_default_secret_key(self):
        """Test default SECRET_KEY value."""
        # Clear any environment variable
        original = os.environ.get("SECRET_KEY")
        if "SECRET_KEY" in os.environ:
            del os.environ["SECRET_KEY"]
        try:
            # Reload to get fresh value
            assert Config.SECRET_KEY == "dev-secret-key-change-in-production"
        finally:
            if original:
                os.environ["SECRET_KEY"] = original

    def test_config_debug_is_false(self):
        """Test DEBUG is False in base config."""
        assert Config.DEBUG is False

    def test_config_testing_is_false(self):
        """Test TESTING is False in base config."""
        assert Config.TESTING is False

    def test_config_has_log_level(self):
        """Test base config has LOG_LEVEL attribute."""
        assert hasattr(Config, "LOG_LEVEL")

    def test_config_default_log_level(self):
        """Test default LOG_LEVEL is INFO."""
        assert Config.LOG_LEVEL == logging.INFO

    def test_config_has_app_name(self):
        """Test base config has APP_NAME attribute."""
        assert hasattr(Config, "APP_NAME")

    def test_config_app_name_value(self):
        """Test APP_NAME is 'aether-demo'."""
        assert Config.APP_NAME == "aether-demo"


class TestDevelopmentConfig:
    """Tests for the DevelopmentConfig class."""

    def test_development_inherits_from_config(self):
        """Test DevelopmentConfig inherits from Config."""
        assert issubclass(DevelopmentConfig, Config)

    def test_development_debug_is_true(self):
        """Test DEBUG is True in development."""
        assert DevelopmentConfig.DEBUG is True

    def test_development_testing_is_false(self):
        """Test TESTING is False in development (inherited)."""
        assert DevelopmentConfig.TESTING is False

    def test_development_log_level_is_debug(self):
        """Test LOG_LEVEL is DEBUG in development."""
        assert DevelopmentConfig.LOG_LEVEL == logging.DEBUG

    def test_development_has_app_name(self):
        """Test APP_NAME is inherited."""
        assert DevelopmentConfig.APP_NAME == "aether-demo"


class TestTestingConfig:
    """Tests for the TestingConfig class."""

    def test_testing_inherits_from_config(self):
        """Test TestingConfig inherits from Config."""
        assert issubclass(TestingConfig, Config)

    def test_testing_is_true(self):
        """Test TESTING is True in testing config."""
        assert TestingConfig.TESTING is True

    def test_testing_debug_is_true(self):
        """Test DEBUG is True in testing config."""
        assert TestingConfig.DEBUG is True

    def test_testing_log_level_is_debug(self):
        """Test LOG_LEVEL is DEBUG in testing."""
        assert TestingConfig.LOG_LEVEL == logging.DEBUG

    def test_testing_has_app_name(self):
        """Test APP_NAME is inherited."""
        assert TestingConfig.APP_NAME == "aether-demo"


class TestProductionConfig:
    """Tests for the ProductionConfig class."""

    def test_production_inherits_from_config(self):
        """Test ProductionConfig inherits from Config."""
        assert issubclass(ProductionConfig, Config)

    def test_production_debug_is_false(self):
        """Test DEBUG is False in production."""
        assert ProductionConfig.DEBUG is False

    def test_production_testing_is_false(self):
        """Test TESTING is False in production (inherited)."""
        assert ProductionConfig.TESTING is False

    def test_production_log_level_is_warning(self):
        """Test LOG_LEVEL is WARNING in production."""
        assert ProductionConfig.LOG_LEVEL == logging.WARNING

    def test_production_has_app_name(self):
        """Test APP_NAME is inherited."""
        assert ProductionConfig.APP_NAME == "aether-demo"


class TestConfigHierarchy:
    """Tests for configuration class hierarchy and relationships."""

    def test_all_configs_have_required_attributes(self):
        """Test all config classes have required attributes."""
        required_attrs = ["SECRET_KEY", "DEBUG", "TESTING", "LOG_LEVEL", "APP_NAME"]
        configs = [Config, DevelopmentConfig, TestingConfig, ProductionConfig]

        for config in configs:
            for attr in required_attrs:
                assert hasattr(config, attr), f"{config.__name__} missing {attr}"

    def test_development_different_from_production(self):
        """Test development config differs from production."""
        assert DevelopmentConfig.DEBUG != ProductionConfig.DEBUG
        assert DevelopmentConfig.LOG_LEVEL != ProductionConfig.LOG_LEVEL

    def test_testing_different_from_production(self):
        """Test testing config differs from production."""
        assert TestingConfig.TESTING != ProductionConfig.TESTING
        assert TestingConfig.DEBUG != ProductionConfig.DEBUG

    def test_config_values_are_correct_types(self):
        """Test configuration values are of correct types."""
        configs = [Config, DevelopmentConfig, TestingConfig, ProductionConfig]

        for config in configs:
            assert isinstance(config.DEBUG, bool)
            assert isinstance(config.TESTING, bool)
            assert isinstance(config.LOG_LEVEL, int)
            assert isinstance(config.APP_NAME, str)
            assert isinstance(config.SECRET_KEY, str)
