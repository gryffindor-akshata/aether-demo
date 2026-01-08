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
 */
export function add(a: number, b: number): CalculationResult {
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
 */
export function subtract(a: number, b: number): CalculationResult {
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
 */
export function multiply(a: number, b: number): CalculationResult {
  return {
    value: a * b,
    operation: 'multiply',
    operands: [a, b],
  };
}

/**
 * Divides the first number by the second.
 * @param a - First operand (dividend)
 * @param b - Second operand (divisor)
 * @returns The result of the division
 * @throws CalculatorError if attempting to divide by zero
 */
export function divide(a: number, b: number): CalculationResult {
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
   */
  add(value: number): this {
    this.currentValue += value;
    return this;
  }

  /**
   * Subtracts a value from the current value.
   */
  subtract(value: number): this {
    this.currentValue -= value;
    return this;
  }

  /**
   * Multiplies the current value by a given value.
   */
  multiply(value: number): this {
    this.currentValue *= value;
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
