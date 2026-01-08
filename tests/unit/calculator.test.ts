import {
  add,
  subtract,
  multiply,
  divide,
  calculate,
  Calculator,
  CalculatorError,
} from '../../src/services/calculator';

describe('Calculator Module', () => {
  describe('add', () => {
    it('should add two positive numbers', () => {
      expect(add(2, 3)).toBe(5);
    });

    it('should add negative numbers', () => {
      expect(add(-2, -3)).toBe(-5);
    });

    it('should add mixed positive and negative numbers', () => {
      expect(add(-2, 5)).toBe(3);
    });

    it('should throw for non-finite numbers', () => {
      expect(() => add(Infinity, 1)).toThrow('Operands must be finite numbers');
      expect(() => add(1, NaN)).toThrow('Operands must be finite numbers');
    });

    it('should handle floating point precision when precision parameter is provided', () => {
      expect(add(0.1, 0.2, 1)).toBe(0.3);
      expect(add(0.1, 0.2, 2)).toBe(0.3);
      expect(add(1.234, 2.345, 2)).toBe(3.58);
      expect(add(1.234, 2.345, 0)).toBe(4);
    });

    it('should work without precision parameter for backward compatibility', () => {
      expect(add(1, 2)).toBe(3);
      expect(add(0.1, 0.2)).toBeCloseTo(0.3);
    });

    it('should throw for invalid precision values', () => {
      expect(() => add(1, 2, -1)).toThrow('Precision must be an integer between 0 and 15');
      expect(() => add(1, 2, 16)).toThrow('Precision must be an integer between 0 and 15');
      expect(() => add(1, 2, 1.5)).toThrow('Precision must be an integer between 0 and 15');
    });
  });

  describe('subtract', () => {
    it('should subtract two numbers', () => {
      expect(subtract(5, 3)).toBe(2);
    });

    it('should handle negative results', () => {
      expect(subtract(3, 5)).toBe(-2);
    });
  });

  describe('multiply', () => {
    it('should multiply two numbers', () => {
      expect(multiply(4, 3)).toBe(12);
    });

    it('should handle multiplication by zero', () => {
      expect(multiply(5, 0)).toBe(0);
    });

    it('should handle negative numbers', () => {
      expect(multiply(-4, 3)).toBe(-12);
      expect(multiply(-4, -3)).toBe(12);
    });
  });

  describe('divide', () => {
    it('should divide two numbers', () => {
      expect(divide(10, 2)).toBe(5);
    });

    it('should handle decimal results', () => {
      expect(divide(7, 2)).toBe(3.5);
    });

    it('should throw CalculatorError for division by zero', () => {
      expect(() => divide(10, 0)).toThrow(CalculatorError);
      expect(() => divide(10, 0)).toThrow('Division by zero is not allowed');
    });
  });

  describe('calculate', () => {
    it('should return a CalculationResult object', () => {
      const result = calculate('add', 2, 3);
      expect(result.operation).toBe('add');
      expect(result.operands).toEqual([2, 3]);
      expect(result.result).toBe(5);
      expect(result.timestamp).toBeInstanceOf(Date);
    });

    it('should handle all operations', () => {
      expect(calculate('add', 2, 3).result).toBe(5);
      expect(calculate('subtract', 5, 3).result).toBe(2);
      expect(calculate('multiply', 4, 3).result).toBe(12);
      expect(calculate('divide', 10, 2).result).toBe(5);
    });
  });

  describe('Calculator class', () => {
    let calculator: Calculator;

    beforeEach(() => {
      calculator = new Calculator();
    });

    it('should perform calculations and store history', () => {
      calculator.calculate('add', 2, 3);
      calculator.calculate('multiply', 4, 5);

      const history = calculator.getHistory();
      expect(history).toHaveLength(2);
      expect(history[0].result).toBe(5);
      expect(history[1].result).toBe(20);
    });

    it('should return the last result', () => {
      calculator.calculate('add', 2, 3);
      calculator.calculate('subtract', 10, 4);

      const lastResult = calculator.getLastResult();
      expect(lastResult?.result).toBe(6);
    });

    it('should return undefined for last result when no calculations made', () => {
      expect(calculator.getLastResult()).toBeUndefined();
    });

    it('should clear history', () => {
      calculator.calculate('add', 2, 3);
      calculator.calculate('multiply', 4, 5);
      calculator.clearHistory();

      expect(calculator.getHistory()).toHaveLength(0);
    });

    it('should return a copy of history to prevent external modification', () => {
      calculator.calculate('add', 2, 3);
      const history = calculator.getHistory();
      expect(history).toHaveLength(1);

      // The returned array should be a copy
      expect(calculator.getHistory()).not.toBe(history);
    });
  });
});
