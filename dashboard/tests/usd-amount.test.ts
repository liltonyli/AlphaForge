import assert from 'node:assert/strict';
import { test } from 'node:test';
import { formatUsd } from '../src/components/UsdAmount.js';

test('USD grouping and cents preserve large values and carry across dollars', () => {
  const cases = [
    ['12345678901234567890.125', '12,345,678,901,234,567,890.13', true],
    ['999999999999999999999.995', '1,000,000,000,000,000,000,000.00', true],
    ['-1234.5', '-1,234.50', false],
    ['42.120000', '42.12', false],
    ['12345E+2', '1,234,500.00', false],
    ['1234500e-4', '123.45', false],
    ['0', '0.00', false],
    ['-0.000e-999', '0.00', false],
  ] as const;
  for (const [value, text, rounded] of cases) {
    assert.deepEqual(formatUsd(value), { text, rounded }, value);
  }
});

test('USD rounding uses exact halfway boundaries, including sub-cent amounts', () => {
  const cases = [
    ['1.00499999999999999999999999999', '1.00'],
    ['1.005', '1.01'],
    ['1.00500000000000000000000000001', '1.01'],
    ['-1.00499999999999999999999999999', '-1.00'],
    ['-1.005', '-1.01'],
    ['-1.00500000000000000000000000001', '-1.01'],
    ['5e-3', '0.01'],
    ['-5e-3', '-0.01'],
    ['1e-999', '0.00'],
    ['-1e-999', '-0.00'],
    [`1.00${'0'.repeat(123)}1`, '1.00'],
  ] as const;
  for (const [value, text] of cases) {
    assert.deepEqual(formatUsd(value), { text, rounded: true }, value);
  }
});
