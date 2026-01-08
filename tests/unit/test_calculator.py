"""
Unit Tests for Calculator Module

Comprehensive test coverage for src/services/calculator.py
"""

import math
import pytest
from src.services.calculator import (
    Calculator,
    CalculatorError,
    add,
    subtract,
    multiply,
    divide,
)


class TestCalculatorInstantiation:
    """Test Calculator class instantiation."""

    def test_calculator_instantiation(self):
        """Test that Calculator can be instantiated."""
        calc = Calculator()
        assert isinstance(calc, Calculator)

    def test_multiple_instances_independent(self):
        """Test that multiple Calculator instances are independent."""
        calc1 = Calculator()
        calc2 = Calculator()
        assert calc1 is not calc2


class TestCalculatorAdd:
    """Test Calculator.add() method."""

    def test_add_not_implemented(self):
        """Test that add raises NotImplementedError."""
        calc = Calculator()
        with pytest.raises(NotImplementedError, match="add operation not yet implemented"):
            calc.add(1, 2)

    def test_add_convenience_function_not_implemented(self):
        """Test that module-level add function raises NotImplementedError."""
        with pytest.raises(NotImplementedError, match="add operation not yet implemented"):
            add(1, 2)


class TestCalculatorSubtract:
    """Test Calculator.subtract() method."""

    def test_subtract_not_implemented(self):
        """Test that subtract raises NotImplementedError."""
        calc = Calculator()
        with pytest.raises(NotImplementedError, match="subtract operation not yet implemented"):
            calc.subtract(5, 3)

    def test_subtract_convenience_function_not_implemented(self):
        """Test that module-level subtract function raises NotImplementedError."""
        with pytest.raises(NotImplementedError, match="subtract operation not yet implemented"):
            subtract(5, 3)


class TestCalculatorMultiply:
    """Test Calculator.multiply() method."""

    def test_multiply_not_implemented(self):
        """Test that multiply raises NotImplementedError."""
        calc = Calculator()
        with pytest.raises(NotImplementedError, match="multiply operation not yet implemented"):
            calc.multiply(3, 4)

    def test_multiply_convenience_function_not_implemented(self):
        """Test that module-level multiply function raises NotImplementedError."""
        with pytest.raises(NotImplementedError, match="multiply operation not yet implemented"):
            multiply(3, 4)


class TestCalculatorDivide:
    """Test Calculator.divide() method - comprehensive coverage."""

    def setup_method(self):
        """Set up test fixtures."""
        self.calc = Calculator()

    # --- Basic Division Tests ---

    def test_divide_integers(self):
        """Test division of two integers."""
        result = self.calc.divide(10, 2)
        assert result == 5.0
        assert isinstance(result, float)

    def test_divide_floats(self):
        """Test division of two floats."""
        result = self.calc.divide(10.5, 2.5)
        assert result == pytest.approx(4.2)

    def test_divide_integer_by_float(self):
        """Test division of integer by float."""
        result = self.calc.divide(10, 2.5)
        assert result == pytest.approx(4.0)

    def test_divide_float_by_integer(self):
        """Test division of float by integer."""
        result = self.calc.divide(10.5, 3)
        assert result == pytest.approx(3.5)

    def test_divide_negative_numbers(self):
        """Test division with negative numbers."""
        assert self.calc.divide(-10, 2) == -5.0
        assert self.calc.divide(10, -2) == -5.0
        assert self.calc.divide(-10, -2) == 5.0

    def test_divide_zero_by_number(self):
        """Test dividing zero by a non-zero number."""
        result = self.calc.divide(0, 5)
        assert result == 0.0

    def test_divide_returns_float(self):
        """Test that divide always returns a float."""
        result = self.calc.divide(6, 2)
        assert isinstance(result, float)
        assert result == 3.0

    def test_divide_small_numbers(self):
        """Test division with small numbers."""
        result = self.calc.divide(0.001, 0.001)
        assert result == pytest.approx(1.0)

    def test_divide_large_numbers(self):
        """Test division with large numbers."""
        result = self.calc.divide(1e10, 1e5)
        assert result == pytest.approx(1e5)

    # --- Division by Zero Tests ---

    def test_divide_by_zero_integer(self):
        """Test that dividing by integer zero raises CalculatorError."""
        with pytest.raises(CalculatorError, match="Cannot divide by zero"):
            self.calc.divide(10, 0)

    def test_divide_by_zero_float(self):
        """Test that dividing by float zero raises CalculatorError."""
        with pytest.raises(CalculatorError, match="Cannot divide by zero"):
            self.calc.divide(10, 0.0)

    def test_divide_zero_by_zero(self):
        """Test that dividing zero by zero raises CalculatorError."""
        with pytest.raises(CalculatorError, match="Cannot divide by zero"):
            self.calc.divide(0, 0)

    # --- Type Validation Tests ---

    def test_divide_string_first_arg(self):
        """Test that string as first argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.divide("10", 2)

    def test_divide_string_second_arg(self):
        """Test that string as second argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.divide(10, "2")

    def test_divide_none_first_arg(self):
        """Test that None as first argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.divide(None, 2)

    def test_divide_none_second_arg(self):
        """Test that None as second argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.divide(10, None)

    def test_divide_list_arg(self):
        """Test that list as argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.divide([10], 2)

    def test_divide_dict_arg(self):
        """Test that dict as argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.divide(10, {"value": 2})

    def test_divide_boolean_treated_as_numeric(self):
        """Test that booleans are treated as numeric (True=1, False=0)."""
        # Note: In Python, bool is a subclass of int
        result = self.calc.divide(10, True)
        assert result == 10.0

        with pytest.raises(CalculatorError, match="Cannot divide by zero"):
            self.calc.divide(10, False)

    # --- Special Float Values Tests ---

    def test_divide_nan_first_arg(self):
        """Test that NaN as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.divide(float('nan'), 2)

    def test_divide_nan_second_arg(self):
        """Test that NaN as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.divide(10, float('nan'))

    def test_divide_inf_first_arg(self):
        """Test that infinity as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.divide(float('inf'), 2)

    def test_divide_negative_inf_first_arg(self):
        """Test that negative infinity as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.divide(float('-inf'), 2)

    def test_divide_inf_second_arg(self):
        """Test that infinity as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.divide(10, float('inf'))

    def test_divide_negative_inf_second_arg(self):
        """Test that negative infinity as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.divide(10, float('-inf'))

    # --- Edge Cases ---

    def test_divide_same_number(self):
        """Test dividing a number by itself."""
        result = self.calc.divide(42, 42)
        assert result == 1.0

    def test_divide_one_as_divisor(self):
        """Test division by one."""
        result = self.calc.divide(42, 1)
        assert result == 42.0

    def test_divide_negative_one_as_divisor(self):
        """Test division by negative one."""
        result = self.calc.divide(42, -1)
        assert result == -42.0

    def test_divide_precision(self):
        """Test division precision for repeating decimals."""
        result = self.calc.divide(1, 3)
        assert result == pytest.approx(0.333333333333, rel=1e-10)


class TestDivideConvenienceFunction:
    """Test module-level divide() convenience function."""

    def test_divide_function_basic(self):
        """Test basic division with convenience function."""
        result = divide(20, 4)
        assert result == 5.0

    def test_divide_function_returns_float(self):
        """Test that convenience function returns float."""
        result = divide(6, 3)
        assert isinstance(result, float)

    def test_divide_function_zero_error(self):
        """Test division by zero with convenience function."""
        with pytest.raises(CalculatorError, match="Cannot divide by zero"):
            divide(10, 0)

    def test_divide_function_type_error(self):
        """Test type error with convenience function."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            divide("10", 2)

    def test_divide_function_nan_error(self):
        """Test NaN error with convenience function."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            divide(float('nan'), 2)


class TestCalculatorError:
    """Test CalculatorError exception class."""

    def test_calculator_error_is_exception(self):
        """Test that CalculatorError is an Exception."""
        assert issubclass(CalculatorError, Exception)

    def test_calculator_error_message(self):
        """Test CalculatorError message."""
        error = CalculatorError("Test error message")
        assert str(error) == "Test error message"

    def test_calculator_error_can_be_raised(self):
        """Test that CalculatorError can be raised and caught."""
        with pytest.raises(CalculatorError):
            raise CalculatorError("Test")


class TestModuleExports:
    """Test module public API exports."""

    def test_calculator_exported(self):
        """Test that Calculator class is exported."""
        from src.services.calculator import Calculator
        assert Calculator is not None

    def test_calculator_error_exported(self):
        """Test that CalculatorError is exported."""
        from src.services.calculator import CalculatorError
        assert CalculatorError is not None

    def test_number_type_exported(self):
        """Test that Number type alias is exported."""
        from src.services.calculator import Number
        assert Number is not None

    def test_convenience_functions_exported(self):
        """Test that convenience functions are exported."""
        from src.services.calculator import add, subtract, multiply, divide
        assert callable(add)
        assert callable(subtract)
        assert callable(multiply)
        assert callable(divide)

    def test_all_exports(self):
        """Test __all__ exports list."""
        from src.services import calculator
        expected_exports = [
            "Calculator",
            "CalculatorError",
            "Number",
            "add",
            "subtract",
            "multiply",
            "divide",
        ]
        assert set(calculator.__all__) == set(expected_exports)
