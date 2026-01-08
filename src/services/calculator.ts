/**
 * Calculator Module
 * Provides basic arithmetic operations with proper error handling
 */

/**
 * Supported calculator operations
 */
export type Operation = 'add' | 'subtract' | 'multiply' | 'divide';

/**
 * Result of a calculation
 */
export interface CalculationResult {
  operation: Operation;
  operands: [number, number];
  result: number;
  timestamp: Date;
}

/**
 * Error thrown when a calculation fails
 */
export class CalculatorError extends Error {
  constructor(
    message: string,
    public readonly operation: Operation,
    public readonly operands: [number, number]
  ) {
    super(message);
    this.name = 'CalculatorError';
  }
}

/**
 * Validates that the provided values are finite numbers
 */
function validateOperands(a: number, b: number): void {
  if (!Number.isFinite(a) || !Number.isFinite(b)) {
    throw new Error('Operands must be finite numbers');
  }
}

/**
 * Adds two numbers with optional precision handling for floating point arithmetic
 * @param a - First operand
 * @param b - Second operand
 * @param precision - Optional decimal precision (0-15). When provided, result is rounded to this many decimal places.
 * @returns The sum of a and b
 */
export function add(a: number, b: number, precision?: number): number {
  validateOperands(a, b);
  const sum = a + b;

  if (precision !== undefined) {
    if (!Number.isInteger(precision) || precision < 0 || precision > 15) {
      throw new Error('Precision must be an integer between 0 and 15');
    }
    const factor = Math.pow(10, precision);
    return Math.round(sum * factor) / factor;
  }

  return sum;
}

/**
 * Subtracts the second number from the first
 * @param a - First operand (minuend)
 * @param b - Second operand (subtrahend)
 * @returns The difference of a and b
 */
export function subtract(a: number, b: number): number {
  validateOperands(a, b);
  return a - b;
}

/**
 * Multiplies two numbers
 * @param a - First operand
 * @param b - Second operand
 * @returns The product of a and b
 */
export function multiply(a: number, b: number): number {
  validateOperands(a, b);
  return a * b;
}

/**
 * Divides the first number by the second
 * @param a - First operand (dividend)
 * @param b - Second operand (divisor)
 * @returns The quotient of a divided by b
 * @throws CalculatorError if divisor is zero
 */
export function divide(a: number, b: number): number {
  validateOperands(a, b);
  if (b === 0) {
    throw new CalculatorError('Division by zero is not allowed', 'divide', [a, b]);
  }
  return a / b;
}

/**
 * Performs a calculation and returns a detailed result object
 * @param operation - The operation to perform
 * @param a - First operand
 * @param b - Second operand
 * @returns A CalculationResult object with operation details
 */
export function calculate(operation: Operation, a: number, b: number): CalculationResult {
  let result: number;

  switch (operation) {
    case 'add':
      result = add(a, b);
      break;
    case 'subtract':
      result = subtract(a, b);
      break;
    case 'multiply':
      result = multiply(a, b);
      break;
    case 'divide':
      result = divide(a, b);
      break;
    default:
      throw new Error(`Unknown operation: ${operation}`);
  }

  return {
    operation,
    operands: [a, b],
    result,
    timestamp: new Date(),
  };
}

/**
 * Calculator class for stateful calculations with history
 */
export class Calculator {
  private history: CalculationResult[] = [];

  /**
   * Performs a calculation and stores it in history
   */
  calculate(operation: Operation, a: number, b: number): CalculationResult {
    const result = calculate(operation, a, b);
    this.history.push(result);
    return result;
  }

  /**
   * Returns the calculation history
   */
  getHistory(): readonly CalculationResult[] {
    return [...this.history];
  }

  /**
   * Clears the calculation history
   */
  clearHistory(): void {
    this.history = [];
  }

  /**
   * Returns the last calculation result, or undefined if no calculations have been made
   */
  getLastResult(): CalculationResult | undefined {
    return this.history[this.history.length - 1];
  }
}

// Default export for convenience
export default Calculator;
