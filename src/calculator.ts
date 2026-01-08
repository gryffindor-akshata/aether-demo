/**
 * Calculator module providing basic arithmetic operations.
 */

/**
 * Error thrown when a calculation cannot be performed.
 */
export class CalculatorError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'CalculatorError';
  }
}

/**
 * Result of a calculation operation.
 */
export interface CalculationResult {
  value: number;
  operation: string;
  operands: number[];
}

/**
 * Adds two numbers together.
 * @param a - First operand
 * @param b - Second operand
 * @returns The result of the addition
 * @throws CalculatorError if either operand is NaN
 */
export function add(a: number, b: number): CalculationResult {
  if (Number.isNaN(a) || Number.isNaN(b)) {
    throw new CalculatorError('Cannot perform addition with NaN values');
  }
  return {
    value: a + b,
    operation: 'add',
    operands: [a, b],
  };
}

/**
 * Subtracts the second number from the first.
 * @param a - First operand (minuend)
 * @param b - Second operand (subtrahend)
 * @returns The result of the subtraction
 * @throws CalculatorError if either operand is NaN
 */
export function subtract(a: number, b: number): CalculationResult {
  if (Number.isNaN(a) || Number.isNaN(b)) {
    throw new CalculatorError('Cannot subtract with NaN values');
  }
  return {
    value: a - b,
    operation: 'subtract',
    operands: [a, b],
  };
}

/**
 * Multiplies two numbers together.
 * @param a - First operand
 * @param b - Second operand
 * @returns The result of the multiplication
 * @throws CalculatorError if either operand is NaN or if the result overflows
 */
export function multiply(a: number, b: number): CalculationResult {
  if (Number.isNaN(a) || Number.isNaN(b)) {
    throw new CalculatorError('Cannot multiply with NaN values');
  }

  const result = a * b;

  if (!Number.isFinite(result) && Number.isFinite(a) && Number.isFinite(b)) {
    throw new CalculatorError('Multiplication result overflows');
  }

  return {
    value: result,
    operation: 'multiply',
    operands: [a, b],
  };
}

/**
 * Divides the first number by the second.
 * @param a - First operand (dividend)
 * @param b - Second operand (divisor)
 * @returns The result of the division
 * @throws CalculatorError if attempting to divide by zero or if inputs are NaN
 */
export function divide(a: number, b: number): CalculationResult {
  if (Number.isNaN(a) || Number.isNaN(b)) {
    throw new CalculatorError('Cannot perform division with NaN values');
  }
  if (b === 0) {
    throw new CalculatorError('Division by zero is not allowed');
  }
  return {
    value: a / b,
    operation: 'divide',
    operands: [a, b],
  };
}

/**
 * Calculator class providing stateful arithmetic operations.
 */
export class Calculator {
  private currentValue: number;

  constructor(initialValue: number = 0) {
    this.currentValue = initialValue;
  }

  /**
   * Gets the current value of the calculator.
   */
  getValue(): number {
    return this.currentValue;
  }

  /**
   * Resets the calculator to zero or a specified value.
   */
  reset(value: number = 0): this {
    this.currentValue = value;
    return this;
  }

  /**
   * Adds a value to the current value.
   * @throws CalculatorError if value is NaN
   */
  add(value: number): this {
    if (Number.isNaN(value)) {
      throw new CalculatorError('Cannot perform addition with NaN values');
    }
    this.currentValue += value;
    return this;
  }

  /**
   * Subtracts a value from the current value.
   * @throws CalculatorError if value is NaN
   */
  subtract(value: number): this {
    if (Number.isNaN(value)) {
      throw new CalculatorError('Cannot subtract with NaN values');
    }
    this.currentValue -= value;
    return this;
  }

  /**
   * Multiplies the current value by a given value.
   * @throws CalculatorError if value is NaN or if the result overflows
   */
  multiply(value: number): this {
    if (Number.isNaN(value)) {
      throw new CalculatorError('Cannot multiply with NaN values');
    }

    const result = this.currentValue * value;

    if (!Number.isFinite(result) && Number.isFinite(this.currentValue) && Number.isFinite(value)) {
      throw new CalculatorError('Multiplication result overflows');
    }

    this.currentValue = result;
    return this;
  }

  /**
   * Divides the current value by a given value.
   * @throws CalculatorError if attempting to divide by zero
   */
  divide(value: number): this {
    if (value === 0) {
      throw new CalculatorError('Division by zero is not allowed');
    }
    this.currentValue /= value;
    return this;
  }
}

// Default export for convenience
export default Calculator;
