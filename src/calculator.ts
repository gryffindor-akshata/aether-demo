/**
 * Calculator Module
 * Provides basic arithmetic operations with proper TypeScript types.
 */

/**
 * Represents the result of a calculation operation.
 */
export interface CalculationResult {
  /** The computed value */
  value: number;
  /** The operation performed */
  operation: 'add' | 'subtract' | 'multiply' | 'divide';
  /** The operands used in the calculation */
  operands: number[];
}

/**
 * Custom error class for calculator-related errors.
 */
export class CalculatorError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'CalculatorError';
    Object.setPrototypeOf(this, CalculatorError.prototype);
  }
}

/**
 * Adds two numbers together.
 * @param a - First operand
 * @param b - Second operand
 * @returns CalculationResult containing the sum
 * @throws CalculatorError if either operand is NaN or if adding Infinity and -Infinity
 */
export function add(a: number, b: number): CalculationResult {
  if (Number.isNaN(a) || Number.isNaN(b)) {
    throw new CalculatorError('Cannot perform addition with NaN values');
  }

  const sum = a + b;

  // Handle Infinity edge cases: Infinity + (-Infinity) results in NaN
  if (!Number.isFinite(a) || !Number.isFinite(b)) {
    if (Number.isNaN(sum)) {
      throw new CalculatorError('Cannot add Infinity and -Infinity');
    }
  }

  return {
    value: sum,
    operation: 'add',
    operands: [a, b],
  };
}

/**
 * Subtracts the second number from the first.
 * @param a - First operand (minuend)
 * @param b - Second operand (subtrahend)
 * @returns CalculationResult containing the difference
 * @throws CalculatorError if either operand is NaN
 */
export function subtract(a: number, b: number): CalculationResult {
  if (Number.isNaN(a) || Number.isNaN(b)) {
    throw new CalculatorError('Cannot perform subtraction with NaN values');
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
 * @returns CalculationResult containing the product
 * @throws CalculatorError if either operand is NaN or if multiplying zero by Infinity
 */
export function multiply(a: number, b: number): CalculationResult {
  if (Number.isNaN(a) || Number.isNaN(b)) {
    throw new CalculatorError('Cannot perform multiplication with NaN values');
  }
  // Handle 0 * Infinity edge case which results in NaN
  if ((a === 0 && !Number.isFinite(b)) || (b === 0 && !Number.isFinite(a))) {
    throw new CalculatorError('Cannot multiply zero by Infinity');
  }
  return {
    value: a * b,
    operation: 'multiply',
    operands: [a, b],
  };
}

/**
 * Divides the first number by the second.
 * @param a - Dividend
 * @param b - Divisor
 * @returns CalculationResult containing the quotient
 * @throws CalculatorError if divisor is zero, either operand is NaN, or either operand is Infinity
 */
export function divide(a: number, b: number): CalculationResult {
  if (Number.isNaN(a) || Number.isNaN(b)) {
    throw new CalculatorError('Cannot perform division with NaN values');
  }
  if (!Number.isFinite(a) || !Number.isFinite(b)) {
    throw new CalculatorError('Cannot perform division with Infinity values');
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
 * A stateful calculator class supporting method chaining.
 */
export class Calculator {
  private currentValue: number;

  /**
   * Creates a new Calculator instance.
   * @param initialValue - The starting value (defaults to 0)
   */
  constructor(initialValue: number = 0) {
    this.currentValue = initialValue;
  }

  /**
   * Gets the current value of the calculator.
   * @returns The current value
   */
  getValue(): number {
    return this.currentValue;
  }

  /**
   * Resets the calculator to a specified value.
   * @param value - The value to reset to (defaults to 0)
   * @returns this for method chaining
   */
  reset(value: number = 0): this {
    this.currentValue = value;
    return this;
  }

  /**
   * Adds a number to the current value.
   * @param value - The number to add
   * @returns this for method chaining
   * @throws CalculatorError if adding NaN or if adding Infinity and -Infinity
   */
  add(value: number): this {
    if (Number.isNaN(value) || Number.isNaN(this.currentValue)) {
      throw new CalculatorError('Cannot perform addition with NaN values');
    }

    const sum = this.currentValue + value;

    // Handle Infinity edge cases: Infinity + (-Infinity) results in NaN
    if (!Number.isFinite(this.currentValue) || !Number.isFinite(value)) {
      if (Number.isNaN(sum)) {
        throw new CalculatorError('Cannot add Infinity and -Infinity');
      }
    }

    this.currentValue = sum;
    return this;
  }

  /**
   * Subtracts a number from the current value.
   * @param value - The number to subtract
   * @returns this for method chaining
   */
  subtract(value: number): this {
    this.currentValue -= value;
    return this;
  }

  /**
   * Multiplies the current value by a number.
   * @param value - The number to multiply by
   * @returns this for method chaining
   * @throws CalculatorError if multiplying by NaN or if multiplying zero by Infinity
   */
  multiply(value: number): this {
    if (Number.isNaN(value) || Number.isNaN(this.currentValue)) {
      throw new CalculatorError('Cannot perform multiplication with NaN values');
    }
    // Handle 0 * Infinity edge case which results in NaN
    if (
      (this.currentValue === 0 && !Number.isFinite(value)) ||
      (value === 0 && !Number.isFinite(this.currentValue))
    ) {
      throw new CalculatorError('Cannot multiply zero by Infinity');
    }
    this.currentValue *= value;
    return this;
  }

  /**
   * Divides the current value by a number.
   * @param value - The number to divide by
   * @returns this for method chaining
   * @throws CalculatorError if dividing by zero, NaN, or Infinity
   */
  divide(value: number): this {
    if (Number.isNaN(value) || Number.isNaN(this.currentValue)) {
      throw new CalculatorError('Cannot perform division with NaN values');
    }
    if (!Number.isFinite(value) || !Number.isFinite(this.currentValue)) {
      throw new CalculatorError('Cannot perform division with Infinity values');
    }
    if (value === 0) {
      throw new CalculatorError('Division by zero is not allowed');
    }
    this.currentValue /= value;
    return this;
  }
}
