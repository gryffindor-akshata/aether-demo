"""
Unit Tests for Calculator Module

Comprehensive test coverage for src/services/calculator.py
"""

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

    def setup_method(self):
        """Set up test fixtures."""
        self.calc = Calculator()

    # --- Basic Addition Tests ---

    def test_add_integers(self):
        """Test addition of two integers."""
        result = self.calc.add(2, 3)
        assert result == 5
        assert isinstance(result, int)

    def test_add_floats(self):
        """Test addition of two floats."""
        result = self.calc.add(2.5, 3.5)
        assert result == pytest.approx(6.0)

    def test_add_integer_and_float(self):
        """Test addition of integer and float."""
        result = self.calc.add(2, 3.5)
        assert result == pytest.approx(5.5)

    def test_add_negative_numbers(self):
        """Test addition with negative numbers."""
        assert self.calc.add(-2, 3) == 1
        assert self.calc.add(2, -3) == -1
        assert self.calc.add(-2, -3) == -5

    def test_add_zero(self):
        """Test addition with zero."""
        assert self.calc.add(0, 5) == 5
        assert self.calc.add(5, 0) == 5
        assert self.calc.add(0, 0) == 0

    def test_add_large_numbers(self):
        """Test addition with large numbers."""
        result = self.calc.add(1e10, 1e10)
        assert result == pytest.approx(2e10)

    def test_add_small_numbers(self):
        """Test addition with small numbers."""
        result = self.calc.add(0.001, 0.002)
        assert result == pytest.approx(0.003)

    # --- Type Validation Tests ---

    def test_add_string_first_arg(self):
        """Test that string as first argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.add("2", 3)

    def test_add_string_second_arg(self):
        """Test that string as second argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.add(2, "3")

    def test_add_none_first_arg(self):
        """Test that None as first argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.add(None, 3)

    def test_add_none_second_arg(self):
        """Test that None as second argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.add(2, None)

    def test_add_list_arg(self):
        """Test that list as argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.add([2], 3)

    def test_add_dict_arg(self):
        """Test that dict as argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.add(2, {"value": 3})

    # --- Special Float Values Tests ---

    def test_add_nan_first_arg(self):
        """Test that NaN as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.add(float('nan'), 2)

    def test_add_nan_second_arg(self):
        """Test that NaN as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.add(2, float('nan'))

    def test_add_inf_first_arg(self):
        """Test that infinity as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.add(float('inf'), 2)

    def test_add_inf_second_arg(self):
        """Test that infinity as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.add(2, float('inf'))

    def test_add_negative_inf(self):
        """Test that negative infinity raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.add(float('-inf'), 2)


class TestAddConvenienceFunction:
    """Test module-level add() convenience function."""

    def test_add_function_basic(self):
        """Test basic addition with convenience function."""
        result = add(2, 3)
        assert result == 5

    def test_add_function_floats(self):
        """Test float addition with convenience function."""
        result = add(2.5, 3.5)
        assert result == pytest.approx(6.0)

    def test_add_function_type_error(self):
        """Test type error with convenience function."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            add("2", 3)

    def test_add_function_nan_error(self):
        """Test NaN error with convenience function."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            add(float('nan'), 2)


class TestCalculatorSubtract:
    """Test Calculator.subtract() method."""

    def setup_method(self):
        """Set up test fixtures."""
        self.calc = Calculator()

    # --- Basic Subtraction Tests ---

    def test_subtract_integers(self):
        """Test subtraction of two integers."""
        result = self.calc.subtract(5, 3)
        assert result == 2
        assert isinstance(result, int)

    def test_subtract_floats(self):
        """Test subtraction of two floats."""
        result = self.calc.subtract(5.5, 2.5)
        assert result == pytest.approx(3.0)

    def test_subtract_integer_and_float(self):
        """Test subtraction of integer and float."""
        result = self.calc.subtract(5, 2.5)
        assert result == pytest.approx(2.5)

    def test_subtract_negative_numbers(self):
        """Test subtraction with negative numbers."""
        assert self.calc.subtract(-5, 3) == -8
        assert self.calc.subtract(5, -3) == 8
        assert self.calc.subtract(-5, -3) == -2

    def test_subtract_zero(self):
        """Test subtraction with zero."""
        assert self.calc.subtract(0, 5) == -5
        assert self.calc.subtract(5, 0) == 5
        assert self.calc.subtract(0, 0) == 0

    def test_subtract_same_number(self):
        """Test subtracting a number from itself."""
        result = self.calc.subtract(42, 42)
        assert result == 0

    def test_subtract_large_numbers(self):
        """Test subtraction with large numbers."""
        result = self.calc.subtract(2e10, 1e10)
        assert result == pytest.approx(1e10)

    def test_subtract_small_numbers(self):
        """Test subtraction with small numbers."""
        result = self.calc.subtract(0.003, 0.001)
        assert result == pytest.approx(0.002)

    # --- Type Validation Tests ---

    def test_subtract_string_first_arg(self):
        """Test that string as first argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.subtract("5", 3)

    def test_subtract_string_second_arg(self):
        """Test that string as second argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.subtract(5, "3")

    def test_subtract_none_first_arg(self):
        """Test that None as first argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.subtract(None, 3)

    def test_subtract_none_second_arg(self):
        """Test that None as second argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.subtract(5, None)

    def test_subtract_list_arg(self):
        """Test that list as argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.subtract([5], 3)

    def test_subtract_dict_arg(self):
        """Test that dict as argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.subtract(5, {"value": 3})

    # --- Special Float Values Tests ---

    def test_subtract_nan_first_arg(self):
        """Test that NaN as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.subtract(float('nan'), 2)

    def test_subtract_nan_second_arg(self):
        """Test that NaN as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.subtract(5, float('nan'))

    def test_subtract_inf_first_arg(self):
        """Test that infinity as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.subtract(float('inf'), 2)

    def test_subtract_inf_second_arg(self):
        """Test that infinity as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.subtract(5, float('inf'))

    def test_subtract_negative_inf(self):
        """Test that negative infinity raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.subtract(float('-inf'), 2)


class TestSubtractConvenienceFunction:
    """Test module-level subtract() convenience function."""

    def test_subtract_function_basic(self):
        """Test basic subtraction with convenience function."""
        result = subtract(5, 3)
        assert result == 2

    def test_subtract_function_floats(self):
        """Test float subtraction with convenience function."""
        result = subtract(5.5, 2.5)
        assert result == pytest.approx(3.0)

    def test_subtract_function_type_error(self):
        """Test type error with convenience function."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            subtract("5", 3)

    def test_subtract_function_nan_error(self):
        """Test NaN error with convenience function."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            subtract(float('nan'), 2)


class TestCalculatorMultiply:
    """Test Calculator.multiply() method."""

    def setup_method(self):
        """Set up test fixtures."""
        self.calc = Calculator()

    # --- Basic Multiplication Tests ---

    def test_multiply_integers(self):
        """Test multiplication of two integers."""
        result = self.calc.multiply(3, 4)
        assert result == 12
        assert isinstance(result, int)

    def test_multiply_floats(self):
        """Test multiplication of two floats."""
        result = self.calc.multiply(2.5, 4.0)
        assert result == pytest.approx(10.0)

    def test_multiply_integer_and_float(self):
        """Test multiplication of integer and float."""
        result = self.calc.multiply(3, 2.5)
        assert result == pytest.approx(7.5)

    def test_multiply_negative_numbers(self):
        """Test multiplication with negative numbers."""
        assert self.calc.multiply(-3, 4) == -12
        assert self.calc.multiply(3, -4) == -12
        assert self.calc.multiply(-3, -4) == 12

    def test_multiply_by_zero(self):
        """Test multiplication by zero."""
        assert self.calc.multiply(0, 5) == 0
        assert self.calc.multiply(5, 0) == 0
        assert self.calc.multiply(0, 0) == 0

    def test_multiply_by_one(self):
        """Test multiplication by one (identity)."""
        assert self.calc.multiply(42, 1) == 42
        assert self.calc.multiply(1, 42) == 42

    def test_multiply_large_numbers(self):
        """Test multiplication with large numbers."""
        result = self.calc.multiply(1e5, 1e5)
        assert result == pytest.approx(1e10)

    def test_multiply_small_numbers(self):
        """Test multiplication with small numbers."""
        result = self.calc.multiply(0.001, 0.001)
        assert result == pytest.approx(0.000001)

    # --- Type Validation Tests ---

    def test_multiply_string_first_arg(self):
        """Test that string as first argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.multiply("3", 4)

    def test_multiply_string_second_arg(self):
        """Test that string as second argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.multiply(3, "4")

    def test_multiply_none_first_arg(self):
        """Test that None as first argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.multiply(None, 4)

    def test_multiply_none_second_arg(self):
        """Test that None as second argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.multiply(3, None)

    def test_multiply_list_arg(self):
        """Test that list as argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.multiply([3], 4)

    def test_multiply_dict_arg(self):
        """Test that dict as argument raises TypeError."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            self.calc.multiply(3, {"value": 4})

    # --- Special Float Values Tests ---

    def test_multiply_nan_first_arg(self):
        """Test that NaN as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.multiply(float('nan'), 4)

    def test_multiply_nan_second_arg(self):
        """Test that NaN as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.multiply(3, float('nan'))

    def test_multiply_inf_first_arg(self):
        """Test that infinity as first argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.multiply(float('inf'), 4)

    def test_multiply_inf_second_arg(self):
        """Test that infinity as second argument raises ValueError."""
        with pytest.raises(ValueError, match="Input 'b' cannot be NaN or infinite"):
            self.calc.multiply(3, float('inf'))

    def test_multiply_negative_inf(self):
        """Test that negative infinity raises ValueError."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            self.calc.multiply(float('-inf'), 4)


class TestMultiplyConvenienceFunction:
    """Test module-level multiply() convenience function."""

    def test_multiply_function_basic(self):
        """Test basic multiplication with convenience function."""
        result = multiply(3, 4)
        assert result == 12

    def test_multiply_function_floats(self):
        """Test float multiplication with convenience function."""
        result = multiply(2.5, 4.0)
        assert result == pytest.approx(10.0)

    def test_multiply_function_type_error(self):
        """Test type error with convenience function."""
        with pytest.raises(TypeError, match="Both arguments must be numeric"):
            multiply("3", 4)

    def test_multiply_function_nan_error(self):
        """Test NaN error with convenience function."""
        with pytest.raises(ValueError, match="Input 'a' cannot be NaN or infinite"):
            multiply(float('nan'), 4)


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
        """Test that dividing by integer zero raises ValueError."""
        with pytest.raises(ValueError, match="Cannot divide by zero"):
            self.calc.divide(10, 0)

    def test_divide_by_zero_float(self):
        """Test that dividing by float zero raises ValueError."""
        with pytest.raises(ValueError, match="Cannot divide by zero"):
            self.calc.divide(10, 0.0)

    def test_divide_zero_by_zero(self):
        """Test that dividing zero by zero raises ValueError."""
        with pytest.raises(ValueError, match="Cannot divide by zero"):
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

        with pytest.raises(ValueError, match="Cannot divide by zero"):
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
        with pytest.raises(ValueError, match="Cannot divide by zero"):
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
