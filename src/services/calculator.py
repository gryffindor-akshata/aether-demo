"""
Calculator Module

Provides basic arithmetic operations: add, subtract, multiply, and divide.
Each function accepts two numeric parameters and returns the result.
"""

import math
from typing import Union


# Type alias for numeric types
Number = Union[int, float]

# Module exports
__all__ = [
    "Calculator",
    "CalculatorError",
    "Number",
    "add",
    "subtract",
    "multiply",
    "divide",
]


class CalculatorError(Exception):
    """Custom exception for calculator-related errors."""

    pass


class Calculator:
    """
    A calculator class providing basic arithmetic operations.

    Methods:
        add(a, b): Add two numbers (not yet implemented)
        subtract(a, b): Subtract two numbers (not yet implemented)
        multiply(a, b): Multiply two numbers (not yet implemented)
        divide(a, b): Divide two numbers
    """

    def add(self, a: Number, b: Number) -> Number:
        """
        Add two numbers.

        Args:
            a: The first number.
            b: The second number.

        Returns:
            The sum of a and b.

        Raises:
            TypeError: If either argument is not numeric.
            ValueError: If either argument is NaN or infinite.
        """
        # Type validation
        if not isinstance(a, (int, float)):
            raise TypeError("Both arguments must be numeric")
        if not isinstance(b, (int, float)):
            raise TypeError("Both arguments must be numeric")

        # Check for NaN and infinity
        if isinstance(a, float) and (math.isnan(a) or math.isinf(a)):
            raise ValueError("Input 'a' cannot be NaN or infinite")
        if isinstance(b, float) and (math.isnan(b) or math.isinf(b)):
            raise ValueError("Input 'b' cannot be NaN or infinite")

        return a + b

    def subtract(self, a: Number, b: Number) -> Number:
        """
        Subtract two numbers.

        Args:
            a: The first number (minuend).
            b: The second number (subtrahend).

        Returns:
            The difference of a and b (a - b).

        Raises:
            TypeError: If either argument is not numeric.
            ValueError: If either argument is NaN or infinite.
        """
        # Type validation
        if not isinstance(a, (int, float)):
            raise TypeError("Both arguments must be numeric")
        if not isinstance(b, (int, float)):
            raise TypeError("Both arguments must be numeric")

        # Check for NaN and infinity
        if isinstance(a, float) and (math.isnan(a) or math.isinf(a)):
            raise ValueError("Input 'a' cannot be NaN or infinite")
        if isinstance(b, float) and (math.isnan(b) or math.isinf(b)):
            raise ValueError("Input 'b' cannot be NaN or infinite")

        return a - b

    def multiply(self, a: Number, b: Number) -> Number:
        """
        Multiply two numbers.

        Args:
            a: The first number.
            b: The second number.

        Returns:
            The product of a and b.

        Raises:
            TypeError: If either argument is not numeric.
            ValueError: If either argument is NaN or infinite.
        """
        # Type validation
        if not isinstance(a, (int, float)):
            raise TypeError("Both arguments must be numeric")
        if not isinstance(b, (int, float)):
            raise TypeError("Both arguments must be numeric")

        # Check for NaN and infinity
        if isinstance(a, float) and (math.isnan(a) or math.isinf(a)):
            raise ValueError("Input 'a' cannot be NaN or infinite")
        if isinstance(b, float) and (math.isnan(b) or math.isinf(b)):
            raise ValueError("Input 'b' cannot be NaN or infinite")

        return a * b

    def divide(self, a: Number, b: Number) -> float:
        """
        Divide two numbers.

        Args:
            a: The dividend (number to be divided).
            b: The divisor (number to divide by).

        Returns:
            The quotient of a divided by b as a float.

        Raises:
            TypeError: If either argument is not numeric.
            ValueError: If either argument is NaN, infinite, or if dividing by zero.
        """
        # Type validation
        if not isinstance(a, (int, float)):
            raise TypeError("Both arguments must be numeric")
        if not isinstance(b, (int, float)):
            raise TypeError("Both arguments must be numeric")

        # Check for NaN and infinity
        if isinstance(a, float) and (math.isnan(a) or math.isinf(a)):
            raise ValueError("Input 'a' cannot be NaN or infinite")
        if isinstance(b, float) and (math.isnan(b) or math.isinf(b)):
            raise ValueError("Input 'b' cannot be NaN or infinite")

        # Division by zero check
        if b == 0:
            raise ValueError("Cannot divide by zero")

        return float(a) / float(b)


# Module-level convenience functions
_calculator = Calculator()


def add(a: Number, b: Number) -> Number:
    """
    Add two numbers.

    This is a convenience function that uses a shared Calculator instance.

    Args:
        a: The first number.
        b: The second number.

    Returns:
        The sum of a and b.

    Raises:
        TypeError: If either argument is not numeric.
        ValueError: If either argument is NaN or infinite.
    """
    return _calculator.add(a, b)


def subtract(a: Number, b: Number) -> Number:
    """
    Subtract two numbers.

    This is a convenience function that uses a shared Calculator instance.

    Args:
        a: The first number (minuend).
        b: The second number (subtrahend).

    Returns:
        The difference of a and b (a - b).

    Raises:
        TypeError: If either argument is not numeric.
        ValueError: If either argument is NaN or infinite.
    """
    return _calculator.subtract(a, b)


def multiply(a: Number, b: Number) -> Number:
    """
    Multiply two numbers.

    This is a convenience function that uses a shared Calculator instance.

    Args:
        a: The first number.
        b: The second number.

    Returns:
        The product of a and b.

    Raises:
        TypeError: If either argument is not numeric.
        ValueError: If either argument is NaN or infinite.
    """
    return _calculator.multiply(a, b)


def divide(a: Number, b: Number) -> float:
    """
    Divide two numbers.

    This is a convenience function that uses a shared Calculator instance.

    Args:
        a: The dividend (number to be divided).
        b: The divisor (number to divide by).

    Returns:
        The quotient of a divided by b as a float.

    Raises:
        TypeError: If either argument is not numeric.
        ValueError: If either argument is NaN, infinite, or if dividing by zero.
    """
    return _calculator.divide(a, b)
