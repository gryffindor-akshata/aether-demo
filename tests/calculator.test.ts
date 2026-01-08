/**
 * Comprehensive unit tests for the Calculator module.
 * Tests cover all functions: add, subtract, multiply, divide
 * as well as the Calculator class with stateful operations.
 */

import {
  add,
  subtract,
  multiply,
  divide,
  Calculator,
  CalculatorError,
  CalculationResult,
} from '../src/calculator';

describe('Calculator Module - Standalone Functions', () => {
  describe('add()', () => {
    it('should add two positive numbers', () => {
      const result = add(2, 3);
      expect(result.value).toBe(5);
      expect(result.operation).toBe('add');
      expect(result.operands).toEqual([2, 3]);
    });

    it('should add two negative numbers', () => {
      const result = add(-5, -3);
      expect(result.value).toBe(-8);
      expect(result.operation).toBe('add');
      expect(result.operands).toEqual([-5, -3]);
    });

    it('should add a positive and negative number', () => {
      const result = add(10, -4);
      expect(result.value).toBe(6);
    });

    it('should return zero when adding zero to zero', () => {
      const result = add(0, 0);
      expect(result.value).toBe(0);
    });

    it('should handle adding zero to a number', () => {
      const result = add(42, 0);
      expect(result.value).toBe(42);
    });

    it('should handle decimal numbers', () => {
      const result = add(1.5, 2.5);
      expect(result.value).toBe(4);
    });

    it('should handle very large numbers', () => {
      const result = add(Number.MAX_SAFE_INTEGER - 1, 1);
      expect(result.value).toBe(Number.MAX_SAFE_INTEGER);
    });

    it('should handle very small numbers', () => {
      const result = add(Number.MIN_SAFE_INTEGER + 1, -1);
      expect(result.value).toBe(Number.MIN_SAFE_INTEGER);
    });

    it('should return correct CalculationResult structure', () => {
      const result = add(1, 2);
      expect(result).toHaveProperty('value');
      expect(result).toHaveProperty('operation');
      expect(result).toHaveProperty('operands');
      expect(typeof result.value).toBe('number');
      expect(typeof result.operation).toBe('string');
      expect(Array.isArray(result.operands)).toBe(true);
    });
  });

  describe('subtract()', () => {
    it('should subtract two positive numbers', () => {
      const result = subtract(10, 4);
      expect(result.value).toBe(6);
      expect(result.operation).toBe('subtract');
      expect(result.operands).toEqual([10, 4]);
    });

    it('should handle subtraction resulting in negative number', () => {
      const result = subtract(3, 8);
      expect(result.value).toBe(-5);
    });

    it('should subtract two negative numbers', () => {
      const result = subtract(-5, -3);
      expect(result.value).toBe(-2);
    });

    it('should handle subtraction with zero', () => {
      const result = subtract(5, 0);
      expect(result.value).toBe(5);
    });

    it('should handle subtracting from zero', () => {
      const result = subtract(0, 7);
      expect(result.value).toBe(-7);
    });

    it('should return zero when subtracting same numbers', () => {
      const result = subtract(42, 42);
      expect(result.value).toBe(0);
    });

    it('should handle decimal numbers', () => {
      const result = subtract(5.5, 2.3);
      expect(result.value).toBeCloseTo(3.2);
    });

    it('should return correct CalculationResult structure', () => {
      const result = subtract(10, 5);
      expect(result).toHaveProperty('value');
      expect(result).toHaveProperty('operation');
      expect(result).toHaveProperty('operands');
    });

    it('should throw CalculatorError when minuend is NaN', () => {
      expect(() => subtract(NaN, 5)).toThrow(CalculatorError);
      expect(() => subtract(NaN, 5)).toThrow('Cannot perform subtraction with NaN values');
    });

    it('should throw CalculatorError when subtrahend is NaN', () => {
      expect(() => subtract(10, NaN)).toThrow(CalculatorError);
      expect(() => subtract(10, NaN)).toThrow('Cannot perform subtraction with NaN values');
    });

    it('should throw CalculatorError when both operands are NaN', () => {
      expect(() => subtract(NaN, NaN)).toThrow(CalculatorError);
    });

    it('should handle Infinity in subtraction', () => {
      const result = subtract(Infinity, 1);
      expect(result.value).toBe(Infinity);
    });

    it('should handle negative Infinity in subtraction', () => {
      const result = subtract(-Infinity, 1);
      expect(result.value).toBe(-Infinity);
    });

    it('should handle subtracting Infinity', () => {
      const result = subtract(10, Infinity);
      expect(result.value).toBe(-Infinity);
    });

    it('should return NaN when subtracting Infinity from Infinity', () => {
      const result = subtract(Infinity, Infinity);
      expect(result.value).toBeNaN();
    });
  });

  describe('multiply()', () => {
    it('should multiply two positive numbers', () => {
      const result = multiply(4, 5);
      expect(result.value).toBe(20);
      expect(result.operation).toBe('multiply');
      expect(result.operands).toEqual([4, 5]);
    });

    it('should multiply two negative numbers', () => {
      const result = multiply(-3, -4);
      expect(result.value).toBe(12);
    });

    it('should multiply a positive and negative number', () => {
      const result = multiply(6, -2);
      expect(result.value).toBe(-12);
    });

    it('should return zero when multiplying by zero', () => {
      const result = multiply(100, 0);
      expect(result.value).toBe(0);
    });

    it('should return same number when multiplying by one', () => {
      const result = multiply(42, 1);
      expect(result.value).toBe(42);
    });

    it('should handle decimal numbers', () => {
      const result = multiply(2.5, 4);
      expect(result.value).toBe(10);
    });

    it('should handle very small decimals', () => {
      const result = multiply(0.1, 0.2);
      expect(result.value).toBeCloseTo(0.02);
    });

    it('should return correct CalculationResult structure', () => {
      const result = multiply(3, 4);
      expect(result).toHaveProperty('value');
      expect(result).toHaveProperty('operation');
      expect(result).toHaveProperty('operands');
    });
  });

  describe('divide()', () => {
    it('should divide two positive numbers', () => {
      const result = divide(20, 4);
      expect(result.value).toBe(5);
      expect(result.operation).toBe('divide');
      expect(result.operands).toEqual([20, 4]);
    });

    it('should handle division resulting in decimal', () => {
      const result = divide(10, 4);
      expect(result.value).toBe(2.5);
    });

    it('should divide two negative numbers', () => {
      const result = divide(-20, -4);
      expect(result.value).toBe(5);
    });

    it('should divide a positive by negative number', () => {
      const result = divide(15, -3);
      expect(result.value).toBe(-5);
    });

    it('should handle dividing zero by a number', () => {
      const result = divide(0, 5);
      expect(result.value).toBe(0);
    });

    it('should return same number when dividing by one', () => {
      const result = divide(42, 1);
      expect(result.value).toBe(42);
    });

    it('should handle decimal numbers', () => {
      const result = divide(7.5, 2.5);
      expect(result.value).toBe(3);
    });

    it('should throw CalculatorError when dividing by zero', () => {
      expect(() => divide(10, 0)).toThrow(CalculatorError);
      expect(() => divide(10, 0)).toThrow('Division by zero is not allowed');
    });

    it('should throw CalculatorError when dividend is NaN', () => {
      expect(() => divide(NaN, 5)).toThrow(CalculatorError);
      expect(() => divide(NaN, 5)).toThrow('Cannot perform division with NaN values');
    });

    it('should throw CalculatorError when divisor is NaN', () => {
      expect(() => divide(10, NaN)).toThrow(CalculatorError);
      expect(() => divide(10, NaN)).toThrow('Cannot perform division with NaN values');
    });

    it('should throw CalculatorError when both operands are NaN', () => {
      expect(() => divide(NaN, NaN)).toThrow(CalculatorError);
    });

    it('should return correct CalculationResult structure', () => {
      const result = divide(10, 2);
      expect(result).toHaveProperty('value');
      expect(result).toHaveProperty('operation');
      expect(result).toHaveProperty('operands');
    });

    it('should handle division resulting in infinity (large dividend, small divisor)', () => {
      const result = divide(Number.MAX_VALUE, 0.1);
      expect(result.value).toBe(Infinity);
    });

    it('should throw CalculatorError when dividend is Infinity', () => {
      expect(() => divide(Infinity, 5)).toThrow(CalculatorError);
      expect(() => divide(Infinity, 5)).toThrow('Cannot perform division with Infinity values');
    });

    it('should throw CalculatorError when divisor is Infinity', () => {
      expect(() => divide(10, Infinity)).toThrow(CalculatorError);
      expect(() => divide(10, Infinity)).toThrow('Cannot perform division with Infinity values');
    });

    it('should throw CalculatorError when dividend is negative Infinity', () => {
      expect(() => divide(-Infinity, 5)).toThrow(CalculatorError);
      expect(() => divide(-Infinity, 5)).toThrow('Cannot perform division with Infinity values');
    });

    it('should throw CalculatorError when divisor is negative Infinity', () => {
      expect(() => divide(10, -Infinity)).toThrow(CalculatorError);
      expect(() => divide(10, -Infinity)).toThrow('Cannot perform division with Infinity values');
    });

    it('should throw CalculatorError when both operands are Infinity', () => {
      expect(() => divide(Infinity, Infinity)).toThrow(CalculatorError);
      expect(() => divide(Infinity, Infinity)).toThrow('Cannot perform division with Infinity values');
    });
  });
});

describe('CalculatorError', () => {
  it('should be an instance of Error', () => {
    const error = new CalculatorError('test error');
    expect(error).toBeInstanceOf(Error);
    expect(error).toBeInstanceOf(CalculatorError);
  });

  it('should have correct name property', () => {
    const error = new CalculatorError('test error');
    expect(error.name).toBe('CalculatorError');
  });

  it('should have correct message property', () => {
    const error = new CalculatorError('custom error message');
    expect(error.message).toBe('custom error message');
  });
});

describe('Calculator Class', () => {
  describe('Constructor', () => {
    it('should initialize with zero by default', () => {
      const calc = new Calculator();
      expect(calc.getValue()).toBe(0);
    });

    it('should initialize with provided value', () => {
      const calc = new Calculator(10);
      expect(calc.getValue()).toBe(10);
    });

    it('should initialize with negative value', () => {
      const calc = new Calculator(-5);
      expect(calc.getValue()).toBe(-5);
    });

    it('should initialize with decimal value', () => {
      const calc = new Calculator(3.14);
      expect(calc.getValue()).toBe(3.14);
    });
  });

  describe('getValue()', () => {
    it('should return current value', () => {
      const calc = new Calculator(42);
      expect(calc.getValue()).toBe(42);
    });
  });

  describe('reset()', () => {
    it('should reset to zero by default', () => {
      const calc = new Calculator(100);
      calc.reset();
      expect(calc.getValue()).toBe(0);
    });

    it('should reset to specified value', () => {
      const calc = new Calculator(100);
      calc.reset(50);
      expect(calc.getValue()).toBe(50);
    });

    it('should return this for chaining', () => {
      const calc = new Calculator(100);
      const result = calc.reset(10);
      expect(result).toBe(calc);
    });
  });

  describe('add()', () => {
    it('should add value to current value', () => {
      const calc = new Calculator(10);
      calc.add(5);
      expect(calc.getValue()).toBe(15);
    });

    it('should handle adding negative numbers', () => {
      const calc = new Calculator(10);
      calc.add(-3);
      expect(calc.getValue()).toBe(7);
    });

    it('should return this for chaining', () => {
      const calc = new Calculator(0);
      const result = calc.add(5);
      expect(result).toBe(calc);
    });

    it('should support method chaining', () => {
      const calc = new Calculator(0);
      calc.add(5).add(3).add(2);
      expect(calc.getValue()).toBe(10);
    });
  });

  describe('subtract()', () => {
    it('should subtract value from current value', () => {
      const calc = new Calculator(10);
      calc.subtract(3);
      expect(calc.getValue()).toBe(7);
    });

    it('should handle subtracting negative numbers', () => {
      const calc = new Calculator(10);
      calc.subtract(-5);
      expect(calc.getValue()).toBe(15);
    });

    it('should handle result going negative', () => {
      const calc = new Calculator(5);
      calc.subtract(10);
      expect(calc.getValue()).toBe(-5);
    });

    it('should return this for chaining', () => {
      const calc = new Calculator(10);
      const result = calc.subtract(5);
      expect(result).toBe(calc);
    });

    it('should support method chaining', () => {
      const calc = new Calculator(20);
      calc.subtract(5).subtract(3).subtract(2);
      expect(calc.getValue()).toBe(10);
    });
  });

  describe('multiply()', () => {
    it('should multiply current value', () => {
      const calc = new Calculator(5);
      calc.multiply(4);
      expect(calc.getValue()).toBe(20);
    });

    it('should handle multiplying by zero', () => {
      const calc = new Calculator(100);
      calc.multiply(0);
      expect(calc.getValue()).toBe(0);
    });

    it('should handle multiplying by negative numbers', () => {
      const calc = new Calculator(5);
      calc.multiply(-3);
      expect(calc.getValue()).toBe(-15);
    });

    it('should return this for chaining', () => {
      const calc = new Calculator(2);
      const result = calc.multiply(3);
      expect(result).toBe(calc);
    });

    it('should support method chaining', () => {
      const calc = new Calculator(2);
      calc.multiply(3).multiply(4);
      expect(calc.getValue()).toBe(24);
    });
  });

  describe('divide()', () => {
    it('should divide current value', () => {
      const calc = new Calculator(20);
      calc.divide(4);
      expect(calc.getValue()).toBe(5);
    });

    it('should handle division resulting in decimal', () => {
      const calc = new Calculator(10);
      calc.divide(4);
      expect(calc.getValue()).toBe(2.5);
    });

    it('should handle dividing by negative numbers', () => {
      const calc = new Calculator(15);
      calc.divide(-3);
      expect(calc.getValue()).toBe(-5);
    });

    it('should throw CalculatorError when dividing by zero', () => {
      const calc = new Calculator(10);
      expect(() => calc.divide(0)).toThrow(CalculatorError);
      expect(() => calc.divide(0)).toThrow('Division by zero is not allowed');
    });

    it('should throw CalculatorError when dividing by NaN', () => {
      const calc = new Calculator(10);
      expect(() => calc.divide(NaN)).toThrow(CalculatorError);
      expect(() => calc.divide(NaN)).toThrow('Cannot perform division with NaN values');
    });

    it('should throw CalculatorError when dividing by Infinity', () => {
      const calc = new Calculator(10);
      expect(() => calc.divide(Infinity)).toThrow(CalculatorError);
      expect(() => calc.divide(Infinity)).toThrow('Cannot perform division with Infinity values');
    });

    it('should throw CalculatorError when dividing by negative Infinity', () => {
      const calc = new Calculator(10);
      expect(() => calc.divide(-Infinity)).toThrow(CalculatorError);
      expect(() => calc.divide(-Infinity)).toThrow('Cannot perform division with Infinity values');
    });

    it('should throw CalculatorError when current value is Infinity', () => {
      const calc = new Calculator(Infinity);
      expect(() => calc.divide(5)).toThrow(CalculatorError);
      expect(() => calc.divide(5)).toThrow('Cannot perform division with Infinity values');
    });

    it('should return this for chaining', () => {
      const calc = new Calculator(20);
      const result = calc.divide(2);
      expect(result).toBe(calc);
    });

    it('should support method chaining', () => {
      const calc = new Calculator(100);
      calc.divide(2).divide(5);
      expect(calc.getValue()).toBe(10);
    });
  });

  describe('Mixed Operations (Chaining)', () => {
    it('should support complex chained operations', () => {
      const calc = new Calculator(10);
      calc.add(5).multiply(2).subtract(10).divide(2);
      expect(calc.getValue()).toBe(10);
    });

    it('should support reset in chain', () => {
      const calc = new Calculator(100);
      calc.add(50).reset(10).multiply(5);
      expect(calc.getValue()).toBe(50);
    });

    it('should handle a complex sequence of operations', () => {
      const calc = new Calculator(0);
      calc
        .add(100)
        .subtract(25)
        .multiply(2)
        .divide(5)
        .add(10);
      expect(calc.getValue()).toBe(40);
    });
  });
});

describe('Edge Cases and Boundary Tests', () => {
  describe('Floating Point Precision', () => {
    it('should handle floating point addition correctly', () => {
      const result = add(0.1, 0.2);
      expect(result.value).toBeCloseTo(0.3);
    });

    it('should handle floating point in Calculator class', () => {
      const calc = new Calculator(0.1);
      calc.add(0.2);
      expect(calc.getValue()).toBeCloseTo(0.3);
    });
  });

  describe('Large Numbers', () => {
    it('should handle operations with MAX_SAFE_INTEGER', () => {
      const result = add(Number.MAX_SAFE_INTEGER, 0);
      expect(result.value).toBe(Number.MAX_SAFE_INTEGER);
    });

    it('should handle operations with MIN_SAFE_INTEGER', () => {
      const result = subtract(Number.MIN_SAFE_INTEGER, 0);
      expect(result.value).toBe(Number.MIN_SAFE_INTEGER);
    });
  });

  describe('Special Number Values', () => {
    it('should handle Infinity in addition', () => {
      const result = add(Infinity, 1);
      expect(result.value).toBe(Infinity);
    });

    it('should handle negative Infinity', () => {
      const result = add(-Infinity, 1);
      expect(result.value).toBe(-Infinity);
    });

    it('should handle multiplication by Infinity', () => {
      const result = multiply(Infinity, 2);
      expect(result.value).toBe(Infinity);
    });
  });
});

describe('Type Safety Tests', () => {
  it('should return CalculationResult with correct types for add', () => {
    const result: CalculationResult = add(1, 2);
    expect(typeof result.value).toBe('number');
    expect(typeof result.operation).toBe('string');
    expect(Array.isArray(result.operands)).toBe(true);
    expect(result.operands.length).toBe(2);
  });

  it('should return CalculationResult with correct types for subtract', () => {
    const result: CalculationResult = subtract(5, 3);
    expect(typeof result.value).toBe('number');
    expect(typeof result.operation).toBe('string');
    expect(Array.isArray(result.operands)).toBe(true);
  });

  it('should return CalculationResult with correct types for multiply', () => {
    const result: CalculationResult = multiply(4, 5);
    expect(typeof result.value).toBe('number');
    expect(typeof result.operation).toBe('string');
    expect(Array.isArray(result.operands)).toBe(true);
  });

  it('should return CalculationResult with correct types for divide', () => {
    const result: CalculationResult = divide(10, 2);
    expect(typeof result.value).toBe('number');
    expect(typeof result.operation).toBe('string');
    expect(Array.isArray(result.operands)).toBe(true);
  });
});
