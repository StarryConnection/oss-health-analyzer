const SIGN_MASK = 1n << 63n;
const FRACTION_MASK = (1n << 52n) - 1n;
const HIDDEN_BIT = 1n << 52n;
const TWO_TO_53 = 1n << 53n;
const EXPONENT_MASK = 0x7ffn;
const DECIMAL_SCALES = new Map([[2, 100n], [6, 1_000_000n]]);

function bitsOf(value) {
  const view = new DataView(new ArrayBuffer(8));
  view.setFloat64(0, value, false);
  return view.getBigUint64(0, false);
}

function numberOfBits(bits) {
  const view = new DataView(new ArrayBuffer(8));
  view.setBigUint64(0, bits, false);
  return view.getFloat64(0, false);
}

function finiteNumberBits(value, name) {
  if (typeof value !== "number") throw new TypeError(`${name} must be a number`);
  const bits = bitsOf(value);
  if (((bits >> 52n) & EXPONENT_MASK) === EXPONENT_MASK) {
    throw new RangeError(`${name} must be finite`);
  }
  return bits;
}

function bitLength(value) {
  return value.toString(2).length;
}

function roundedQuotient(numerator, denominator) {
  const quotient = numerator / denominator;
  const remainder = numerator % denominator;
  const twiceRemainder = remainder << 1n;
  if (twiceRemainder > denominator || (twiceRemainder === denominator && (quotient & 1n) === 1n)) {
    return quotient + 1n;
  }
  return quotient;
}

function ratioAtLeastPowerOfTwo(numerator, denominator, exponent) {
  if (exponent >= 0) return numerator >= (denominator << BigInt(exponent));
  return (numerator << BigInt(-exponent)) >= denominator;
}

function rationalToBinary64(negative, numerator, denominator) {
  const sign = negative ? SIGN_MASK : 0n;
  if (numerator === 0n) return numberOfBits(sign);

  let exponent = bitLength(numerator) - bitLength(denominator);
  if (!ratioAtLeastPowerOfTwo(numerator, denominator, exponent)) exponent--;

  if (exponent >= -1022) {
    const shift = 52 - exponent;
    const significand = shift >= 0
      ? roundedQuotient(numerator << BigInt(shift), denominator)
      : roundedQuotient(numerator, denominator << BigInt(-shift));
    let roundedSignificand = significand;
    if (roundedSignificand === TWO_TO_53) {
      roundedSignificand >>= 1n;
      exponent++;
    }
    if (exponent > 1023) throw new RangeError("rounded value overflows binary64");
    const encodedExponent = BigInt(exponent + 1023) << 52n;
    return numberOfBits(sign | encodedExponent | (roundedSignificand - HIDDEN_BIT));
  }

  const subnormalSignificand = roundedQuotient(numerator << 1074n, denominator);
  if (subnormalSignificand >= HIDDEN_BIT) return numberOfBits(sign | HIDDEN_BIT);
  return numberOfBits(sign | subnormalSignificand);
}

/** Round finite binary64 values like Python round(value, digits) for candidate precision. */
export function pythonRound(value, digits = 2) {
  if (!DECIMAL_SCALES.has(digits)) throw new RangeError("digits must be 2 or 6");
  const bits = finiteNumberBits(value, "value");
  const exponentBits = Number((bits >> 52n) & EXPONENT_MASK);
  const fraction = bits & FRACTION_MASK;
  const negative = (bits & SIGN_MASK) !== 0n;
  if (exponentBits === 0 && fraction === 0n) return value;

  const significand = exponentBits === 0 ? fraction : HIDDEN_BIT | fraction;
  const binaryExponent = exponentBits === 0 ? -1074 : exponentBits - 1023 - 52;
  const scaledSignificand = significand * DECIMAL_SCALES.get(digits);
  const roundedDecimal = binaryExponent >= 0
    ? scaledSignificand << BigInt(binaryExponent)
    : roundedQuotient(scaledSignificand, 1n << BigInt(-binaryExponent));
  return rationalToBinary64(negative, roundedDecimal, DECIMAL_SCALES.get(digits));
}

function dyadicIntegerToBinary64(signedUnits) {
  if (signedUnits === 0n) return 0;
  const negative = signedUnits < 0n;
  const sign = negative ? SIGN_MASK : 0n;
  const magnitude = negative ? -signedUnits : signedUnits;
  const highestBit = bitLength(magnitude) - 1;
  let exponent = highestBit - 1074;

  if (exponent < -1022) return numberOfBits(sign | magnitude);

  const shift = highestBit - 52;
  let significand = shift > 0
    ? roundedQuotient(magnitude, 1n << BigInt(shift))
    : magnitude << BigInt(-shift);
  if (significand === TWO_TO_53) {
    significand >>= 1n;
    exponent++;
  }
  if (exponent > 1023) throw new RangeError("sum overflows binary64");

  const encodedExponent = BigInt(exponent + 1023) << 52n;
  return numberOfBits(sign | encodedExponent | (significand - HIDDEN_BIT));
}

/** Exactly sum finite binary64 candidate values, then round once to binary64. */
export function pythonFsum(values) {
  if (!Array.isArray(values)) throw new TypeError("values must be an array");
  let exactUnits = 0n;
  for (const value of values) {
    const bits = finiteNumberBits(value, "each value");
    const exponentBits = Number((bits >> 52n) & EXPONENT_MASK);
    const fraction = bits & FRACTION_MASK;
    const significand = exponentBits === 0 ? fraction : HIDDEN_BIT | fraction;
    if (significand === 0n) continue;
    const units = exponentBits === 0
      ? significand
      : significand << BigInt(exponentBits - 1);
    exactUnits += (bits & SIGN_MASK) === 0n ? units : -units;
  }
  return dyadicIntegerToBinary64(exactUnits);
}
