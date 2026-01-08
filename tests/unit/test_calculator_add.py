"""Unit tests for the Calculator add function."""

import math
import pytest
from src.services.calculator import Calculator, add


class TestCalculatorAdd:
    """Test suite for Calculator.add method."""

    def setup_method(self):
        """Set up test fixtures."""
        self.calc = Calculator()

    # Basic functionality tests
    def test_add_two_positive_integers(self):
        """Test adding two positive integers."""
        assert self.calc.add(2, 3) == 5

    def test_add_two_negative_integers(self):
        """Test adding two negative integers."""
        assert self.calc.add(-2, -3) == -5

    def test_add_positive_and_negative_integers(self):
        """Test adding positive and negative integers."""
        assert self.calc.add(5, -3) == 2
        assert self.calc.add(-5, 3) == -2

    def test_add_with_zero(self):
        """Test adding with zero."""
        assert self.calc.add(5, 0) == 5
        assert self.calc.add(0, 5) == 5
        assert self.calc.add(0, 0) == 0

    # Floating point tests
    def test_add_two_floats(self):
        """Test adding two floating point numbers."""
        result = self.calc.add(1.5, 2.5)
        assert result == 4.0

    def test_add_float_and_integer(self):
        """Test adding a float and an integer."""
        assert self.calc.add(1.5, 2) == 3.5
        assert self.calc.add(2, 1.5) == 3.5

    def test_add_small_floats(self):
        """Test adding small floating point numbers."""
        result = self.calc.add(0.1, 0.2)
        assert abs(result - 0.3) < 1e-10  # Account for floating point precision

    def test_add_negative_floats(self):
        """Test adding negative floating point numbers."""
        assert self.calc.add(-1.5, -2.5) == -4.0

    def test_add_large_floats(self):
        """Test adding large floating point numbers."""
        result = self.calc.add(1e100, 2e100)
        assert abs(result - 3e100) < 1e90  # Account for floating point precision

    # Edge case tests
    def test_add_very_small_numbers(self):
        """Test adding very small numbers."""
        result = self.calc.add(1e-100, 2e-100)
        assert result == 3e-100

    # Error handling tests
    def test_add_with_nan_raises_value_error(self):
        """Test that NaN input raises ValueError."""
        with pytest.raises(ValueError, match="cannot be NaN or infinite"):
            self.calc.add(float('nan'), 1)
        with pytest.raises(ValueError, match="cannot be NaN or infinite"):
            self.calc.add(1, float('nan'))

    def test_add_with_infinity_raises_value_error(self):
        """Test that infinite input raises ValueError."""
        with pytest.raises(ValueError, match="cannot be NaN or infinite"):
            self.calc.add(float('inf'), 1)
        with pytest.raises(ValueError, match="cannot be NaN or infinite"):
            self.calc.add(1, float('-inf'))

    def test_add_with_non_numeric_raises_type_error(self):
        """Test that non-numeric input raises TypeError."""
        with pytest.raises(TypeError, match="must be numeric"):
            self.calc.add("1", 2)
        with pytest.raises(TypeError, match="must be numeric"):
            self.calc.add(1, "2")
        with pytest.raises(TypeError, match="must be numeric"):
            self.calc.add(None, 1)
        with pytest.raises(TypeError, match="must be numeric"):
            self.calc.add([1], 2)


class TestModuleLevelAdd:
    """Test suite for module-level add function."""

    def test_module_add_two_integers(self):
        """Test module-level add with integers."""
        assert add(2, 3) == 5

    def test_module_add_two_floats(self):
        """Test module-level add with floats."""
        assert add(1.5, 2.5) == 4.0

    def test_module_add_with_zero(self):
        """Test module-level add with zero."""
        assert add(0, 0) == 0
        assert add(5, 0) == 5

    def test_module_add_error_handling(self):
        """Test module-level add error handling."""
        with pytest.raises(TypeError):
            add("1", 2)
