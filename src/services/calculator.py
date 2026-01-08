"""
Calculator Module

This module provides basic mathematical operations for the application.
It serves as the foundation for all math-related functionality.
"""

import logging
from typing import Union

# Configure module logger
logger = logging.getLogger(__name__)

# Type alias for numeric values
Number = Union[int, float]


class CalculatorError(Exception):
    """Base exception for calculator-related errors."""
    pass


class Calculator:
    """
    Calculator class providing basic arithmetic operations.

    This class serves as the main entry point for mathematical operations
    and can be extended with additional functionality as needed.
    """

    def __init__(self) -> None:
        """Initialize the Calculator instance."""
        logger.debug("Calculator instance created")

    def add(self, a: Number, b: Number) -> Number:
        """
        Add two numbers together.

        Args:
            a: First number
            b: Second number

        Returns:
            The sum of a and b

        Raises:
            TypeError: If inputs are not numeric types
            ValueError: If inputs are NaN or infinite
        """
        # Validate input types
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            logger.error("Invalid input types: a=%s, b=%s", type(a), type(b))
            raise TypeError("Both arguments must be numeric (int or float)")

        # Handle special float values
        import math
        if isinstance(a, float) and (math.isnan(a) or math.isinf(a)):
            logger.error("Invalid float value for a: %s", a)
            raise ValueError("Input 'a' cannot be NaN or infinite")
        if isinstance(b, float) and (math.isnan(b) or math.isinf(b)):
            logger.error("Invalid float value for b: %s", b)
            raise ValueError("Input 'b' cannot be NaN or infinite")

        result = a + b

        # Check for overflow (result becoming infinite)
        if isinstance(result, float) and math.isinf(result):
            logger.error("Overflow occurred: %s + %s = %s", a, b, result)
            raise OverflowError("Addition result is too large")

        logger.debug("add(%s, %s) = %s", a, b, result)
        return result

    def subtract(self, a: Number, b: Number) -> Number:
        """
        Subtract b from a.

        Args:
            a: Number to subtract from
            b: Number to subtract

        Returns:
            The difference of a and b (handles negative results and floating point)

        Raises:
            TypeError: If inputs are not numeric types
            ValueError: If inputs are NaN or infinite
        """
        # Validate input types
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            logger.error("Invalid input types: a=%s, b=%s", type(a), type(b))
            raise TypeError("Both arguments must be numeric (int or float)")

        # Handle special float values
        import math
        if isinstance(a, float) and (math.isnan(a) or math.isinf(a)):
            logger.error("Invalid float value for a: %s", a)
            raise ValueError("Input 'a' cannot be NaN or infinite")
        if isinstance(b, float) and (math.isnan(b) or math.isinf(b)):
            logger.error("Invalid float value for b: %s", b)
            raise ValueError("Input 'b' cannot be NaN or infinite")

        result = a - b

        # Check for overflow (result becoming infinite)
        if isinstance(result, float) and math.isinf(result):
            logger.error("Overflow occurred: %s - %s = %s", a, b, result)
            raise OverflowError("Subtraction result is too large")

        logger.debug("subtract(%s, %s) = %s", a, b, result)
        return result

    def multiply(self, a: Number, b: Number) -> Number:
        """
        Multiply two numbers together.

        Args:
            a: First number
            b: Second number

        Returns:
            The product of a and b

        Raises:
            TypeError: If inputs are not numeric types
            ValueError: If inputs are NaN or infinite
            OverflowError: If the result is too large
        """
        # Validate input types
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            logger.error("Invalid input types: a=%s, b=%s", type(a), type(b))
            raise TypeError("Both arguments must be numeric (int or float)")

        # Handle special float values
        import math
        if isinstance(a, float) and (math.isnan(a) or math.isinf(a)):
            logger.error("Invalid float value for a: %s", a)
            raise ValueError("Input 'a' cannot be NaN or infinite")
        if isinstance(b, float) and (math.isnan(b) or math.isinf(b)):
            logger.error("Invalid float value for b: %s", b)
            raise ValueError("Input 'b' cannot be NaN or infinite")

        # Handle multiplication by zero - return integer 0 for consistency
        if a == 0 or b == 0:
            logger.debug("multiply(%s, %s) = 0 (multiplication by zero)", a, b)
            return 0

        result = a * b

        # Check for overflow (result becoming infinite)
        if isinstance(result, float) and math.isinf(result):
            logger.error("Overflow occurred: %s * %s = %s", a, b, result)
            raise OverflowError("Multiplication result is too large")

        # Handle floating point precision issues
        # Round to 10 decimal places to avoid floating point artifacts
        if isinstance(result, float):
            result = round(result, 10)

        logger.debug("multiply(%s, %s) = %s", a, b, result)
        return result

    def divide(self, a: Number, b: Number) -> float:
        """
        Divide a by b.

        Args:
            a: Dividend
            b: Divisor

        Returns:
            The quotient of a divided by b (always returns float for precision)

        Raises:
            TypeError: If inputs are not numeric types
            ValueError: If inputs are NaN or infinite
            CalculatorError: If b is zero
        """
        import math

        # Validate input types
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            logger.error("Invalid input types: a=%s, b=%s", type(a), type(b))
            raise TypeError("Both arguments must be numeric (int or float)")

        # Handle special float values
        if isinstance(a, float) and (math.isnan(a) or math.isinf(a)):
            logger.error("Invalid float value for a: %s", a)
            raise ValueError("Input 'a' cannot be NaN or infinite")
        if isinstance(b, float) and (math.isnan(b) or math.isinf(b)):
            logger.error("Invalid float value for b: %s", b)
            raise ValueError("Input 'b' cannot be NaN or infinite")

        # Check for division by zero
        if b == 0:
            logger.error("Division by zero attempted: %s / %s", a, b)
            raise CalculatorError("Cannot divide by zero")

        result = a / b
        logger.debug("divide(%s, %s) = %s", a, b, result)
        return result


# Module-level convenience functions
def add(a: Number, b: Number) -> Number:
    """Add two numbers together."""
    return Calculator().add(a, b)


def subtract(a: Number, b: Number) -> Number:
    """Subtract b from a."""
    return Calculator().subtract(a, b)


def multiply(a: Number, b: Number) -> Number:
    """Multiply two numbers together."""
    return Calculator().multiply(a, b)


def divide(a: Number, b: Number) -> Number:
    """Divide a by b."""
    return Calculator().divide(a, b)


# Public API exports
__all__ = [
    "Calculator",
    "CalculatorError",
    "Number",
    "add",
    "subtract",
    "multiply",
    "divide",
]
